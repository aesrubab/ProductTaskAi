from django import forms

class MultiFileInput(forms.FileInput):
    allow_multiple_selected = True


class MultiFileField(forms.FileField):
    def to_python(self, data):
        # Əgər birdən çox fayl varsa, siyahı qaytar
        if not data:
            return []
        if isinstance(data, (list, tuple)):
            return data
        return [data]


class UploadForm(forms.Form):
    files = MultiFileField(
        widget=MultiFileInput(attrs={'multiple': True}),
        help_text="Excel/CSV (xlsx, xls, csv)"
    )
    sheet_name = forms.CharField(required=False)


class DateFilterForm(forms.Form):
    date_from = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    category = forms.CharField(required=False)
