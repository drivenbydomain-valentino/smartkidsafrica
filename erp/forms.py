from django import forms


class SchoolStudentImportForm(forms.Form):
    school_name = forms.CharField(
        max_length=160,
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "e.g. Victoria Island Model College",
            }
        ),
    )
    csv_file = forms.FileField(
        label="Students CSV File",
        widget=forms.FileInput(
            attrs={
                "class": "form-control",
                "accept": ".csv,text/csv",
            }
        ),
    )

    def clean_csv_file(self):
        f = self.cleaned_data["csv_file"]
        if not f.name.lower().endswith(".csv"):
            raise forms.ValidationError("Please upload a .csv file.")
        return f