from pathlib import Path

from django import forms

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
MAX_FILES = 20
MAX_FILE_BYTES = 15 * 1024 * 1024

NUMBER_CLASS = (
    "w-full h-11 px-3 rounded-lg bg-surface-container-low text-on-surface "
    "font-body-md text-body-md focus:outline-none focus:ring-2 focus:ring-primary/40 "
    "border border-outline-variant/40"
)
SELECT_CLASS = NUMBER_CLASS + " pr-8"
CHECKBOX_CLASS = "rounded border-outline-variant text-primary focus:ring-primary/40"
FILE_CLASS = (
    "block w-full text-body-sm text-on-surface-variant cursor-pointer "
    "file:mr-4 file:py-2.5 file:px-4 file:rounded-lg file:border-0 "
    "file:bg-primary file:text-on-primary file:font-label-md file:text-label-md "
    "hover:file:bg-primary-container"
)


class MultipleFileInput(forms.FileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.FileField):
    """FileField that accepts several uploads and validates each one."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault(
            "widget",
            MultipleFileInput(attrs={"accept": "image/*", "class": FILE_CLASS}),
        )
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_clean = super().clean
        if isinstance(data, (list, tuple)):
            files = [single_clean(item, initial) for item in data if item]
        else:
            files = [single_clean(data, initial)] if data else []

        if not files:
            raise forms.ValidationError("Choose at least one image.")
        if len(files) > MAX_FILES:
            raise forms.ValidationError(f"Upload at most {MAX_FILES} images per run.")

        for upload in files:
            suffix = Path(upload.name).suffix.lower()
            if suffix not in ALLOWED_EXTENSIONS:
                raise forms.ValidationError(
                    f"'{upload.name}' is not a supported image type "
                    f"({', '.join(sorted(ALLOWED_EXTENSIONS))})."
                )
            if upload.size > MAX_FILE_BYTES:
                raise forms.ValidationError(
                    f"'{upload.name}' is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB."
                )

        return files


class ImageResizeForm(forms.Form):
    images = MultipleImageField(label="Images")
    width = forms.IntegerField(
        label="Width",
        required=False,
        min_value=1,
        max_value=10000,
        widget=forms.NumberInput(
            attrs={"class": NUMBER_CLASS, "placeholder": "Auto", "min": 1, "max": 10000}
        ),
    )
    height = forms.IntegerField(
        label="Height",
        required=False,
        min_value=1,
        max_value=10000,
        widget=forms.NumberInput(
            attrs={"class": NUMBER_CLASS, "placeholder": "Auto", "min": 1, "max": 10000}
        ),
    )
    keep_aspect = forms.BooleanField(
        label="Keep aspect ratio",
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={"class": CHECKBOX_CLASS}),
    )
    allow_upscale = forms.BooleanField(
        label="Allow upscaling",
        required=False,
        initial=False,
        widget=forms.CheckboxInput(attrs={"class": CHECKBOX_CLASS}),
    )
    output_format = forms.ChoiceField(
        label="Output format",
        choices=(
            ("keep", "Keep original format"),
            ("jpeg", "JPEG"),
            ("png", "PNG"),
            ("webp", "WebP"),
        ),
        initial="keep",
        widget=forms.Select(attrs={"class": SELECT_CLASS}),
    )
    quality = forms.IntegerField(
        label="Quality",
        required=False,
        min_value=1,
        max_value=100,
        initial=85,
        widget=forms.NumberInput(
            attrs={"class": NUMBER_CLASS, "min": 1, "max": 100}
        ),
    )

    def clean(self):
        cleaned = super().clean()
        width = cleaned.get("width")
        height = cleaned.get("height")

        if not width and not height:
            raise forms.ValidationError("Enter a width, a height, or both.")
        if not cleaned.get("keep_aspect") and not (width and height):
            raise forms.ValidationError(
                "Provide both width and height, or keep 'Keep aspect ratio' checked."
            )
        if cleaned.get("quality") is None:
            cleaned["quality"] = 85

        return cleaned
