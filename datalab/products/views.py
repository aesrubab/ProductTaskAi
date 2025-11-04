import os
import pandas as pd
from django.http import HttpResponse, FileResponse
from django.db.models import Count, Sum, Avg, ExpressionWrapper, F, DecimalField
from django.db.models.functions import TruncMonth, ExtractQuarter
from django.shortcuts import render
from django.conf import settings
import json
from django.core.serializers.json import DjangoJSONEncoder

from . import utils
from .forms import UploadForm, DateFilterForm
from .models import Product


def dashboard(request):
    kpi = Product.objects.aggregate(
        products=Count('id'),
        total_qty=Sum('quantity'),
        avg_price=Avg('price')
    )

    revenue_expr = ExpressionWrapper(F("price") * F("quantity"),
                                     output_field=DecimalField(max_digits=14, decimal_places=2))

    top_cats = (Product.objects.values("category")
                .annotate(revenue=Sum(revenue_expr), items=Count("id"))
                .order_by("-revenue")[:5])

    return render(request, "products/dashboard.html", {"kpi": kpi, "top_cats": top_cats})


def product_upload(request):
    ctx = {"form": UploadForm()}

    if request.method == "POST":
        form = UploadForm(request.POST, request.FILES)
        if form.is_valid():
            files = request.FILES.getlist("files")  # ✅ birdən çox fayl
            sheet = form.cleaned_data.get("sheet_name") or None
            updir = os.path.join(settings.MEDIA_ROOT, "uploads")
            os.makedirs(updir, exist_ok=True)

            total_rows = 0
            processed_files = []

            for up in files:
                fpath = os.path.join(updir, up.name)
                with open(fpath, "wb+") as dest:
                    for ch in up.chunks():
                        dest.write(ch)

                df = utils.read_any(fpath, sheet)
                df = utils.normalize_for_product(df)

                for r in df.to_dict("records"):
                    Product.objects.update_or_create(
                        sku=r["sku"],
                        defaults=dict(
                            name=r["name"],
                            price=r["price"],
                            quantity=int(r["quantity"]),
                            category=r.get("category") or "",
                            tx_date=r["tx_date"],
                        )
                    )
                total_rows += len(df)
                processed_files.append(up.name)

            ctx["msg"] = f"✅ Uploaded {len(files)} files ({', '.join(processed_files)}) — Total rows: {total_rows}"

    return render(request, "products/upload.html", ctx)

def product_list(request):
    form = DateFilterForm(request.GET or None)
    qs = Product.objects.all().order_by("-tx_date", "-id")

    if form.is_valid():
        df = form.cleaned_data.get("date_from")
        dt = form.cleaned_data.get("date_to")
        cat = form.cleaned_data.get("category")
        if df:
            qs = qs.filter(tx_date__gte=df)
        if dt:
            qs = qs.filter(tx_date__lte=dt)
        if cat:
            qs = qs.filter(category__icontains=cat)
    return render(request, "products/product_list.html", {"form": form, "qs": qs})


def product_export(request):
    qs = Product.objects.all().order_by("-tx_date", "sku")
    data = qs.values('sku', 'name', 'category', 'price', 'quantity', 'tx_date')
    df = pd.DataFrame.from_records(data)
    path = utils.df_to_excel_response(df, "products_export.xlsx")
    return FileResponse(open(path, "rb"), as_attachment=True, filename=os.path.basename(path))


def stats_view(request):
    revenue_expr = ExpressionWrapper(F("price") * F("quantity"),
                                     output_field=DecimalField(max_digits=14, decimal_places=2))

    monthly_qs = Product.objects.annotate(month=TruncMonth("tx_date")) \
        .values("month") \
        .annotate(revenue=Sum(revenue_expr), items=Count("id")) \
        .order_by("month")

    quarterly_qs = Product.objects.annotate(q=ExtractQuarter("tx_date")) \
        .values("q") \
        .annotate(revenue=Sum(revenue_expr), avg_price=Avg("price")) \
        .order_by("q")

    by_cat_qs = Product.objects.values("category") \
        .annotate(mean_price=Avg("price"), total_qty=Sum("quantity")) \
        .order_by("-total_qty")

    top_sku_qs = Product.objects.values("sku", "name", "category") \
        .annotate(revenue=Sum(revenue_expr), qty=Sum("quantity")) \
        .order_by("-revenue")[:10]

    low_stock_qs = Product.objects.filter(quantity__lte=5) \
        .values("sku", "name", "quantity") \
        .order_by("quantity", "name")[:10]

    ctx = dict(
        monthly=monthly_qs,
        quarterly=quarterly_qs,
        by_cat=by_cat_qs,
        top_sku=top_sku_qs,
        low_stock=low_stock_qs,

        monthly_json=json.dumps(list(monthly_qs), cls=DjangoJSONEncoder),
        quarterly_json=json.dumps(list(quarterly_qs), cls=DjangoJSONEncoder),
        by_cat_json=json.dumps(list(by_cat_qs), cls=DjangoJSONEncoder),
        top_sku_json=json.dumps(list(top_sku_qs), cls=DjangoJSONEncoder),
        low_stock_json=json.dumps(list(low_stock_qs), cls=DjangoJSONEncoder),
    )

    return render(request, "products/stats.html", ctx)
def download_template(request):
    cols = ["sku", "name", "category", "price", "quantity", "tx_date"]
    df = pd.DataFrame(columns=cols)

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="products_upload_template.xlsx"'
    df.to_excel(response, index=False)
    return response
