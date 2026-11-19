from django import forms

from .slug_utils import MAX_MAX_LENGTH, MAX_TEXT_LENGTH, SEPARATORS, generate_slug


class SlugForm(forms.Form):
    """Validate slug generator input and compute the resulting slug."""

    text = forms.CharField(
        required=True,
        max_length=MAX_TEXT_LENGTH,
        strip=False,
        widget=forms.Textarea,
    )
    separator = forms.ChoiceField(
        required=False,
        initial="-",
        choices=tuple(SEPARATORS.items()),
    )
    max_length = forms.IntegerField(
        required=False,
        min_value=1,
        max_value=MAX_MAX_LENGTH,
    )
    allow_unicode = forms.BooleanField(required=False, initial=False)

    def clean(self):
        cleaned = super().clean()
        text = cleaned.get("text")

        if text is None:
            return cleaned

        separator = cleaned.get("separator") or "-"
        max_length = cleaned.get("max_length")
        allow_unicode = bool(cleaned.get("allow_unicode"))

        slug = generate_slug(
            text,
            separator=separator,
            max_length=max_length,
            allow_unicode=allow_unicode,
        )

        if not slug:
            raise forms.ValidationError(
                "That text does not contain any letters or numbers to build a slug from."
            )

        cleaned["slug"] = slug
        return cleaned
