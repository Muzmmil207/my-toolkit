import re

from django import forms
from .api_client import extract_video_id


class TranscriptFetchForm(forms.Form):
    video_input = forms.CharField(
        label="YouTube URL or Video ID",
        required=True,
        widget=forms.TextInput(
            attrs={
                "class": (
                    "w-full h-11 px-4 rounded-lg bg-surface-container-low "
                    "text-on-surface font-body-md text-body-md placeholder:text-outline "
                    "focus:outline-none focus:ring-2 focus:ring-primary/40 border border-outline-variant/40"
                ),
                "placeholder": "Paste YouTube link (e.g. https://youtu.be/... or watch?v=...) or video ID",
                "autocomplete": "off",
                "autocorrect": "off",
                "spellcheck": "false",
                "data-lpignore": "true",
                "data-form-type": "other",
            }
        ),
    )
    api_key_override = forms.CharField(
        label="API Key Override (Optional)",
        required=False,
        widget=forms.TextInput(
            attrs={
                "type": "password",
                "class": (
                    "w-full h-10 px-3 rounded-lg bg-surface-container-low "
                    "text-on-surface font-body-sm text-body-sm placeholder:text-outline "
                    "focus:outline-none focus:ring-2 focus:ring-primary/40 border border-outline-variant/40"
                ),
                "placeholder": "Leave empty to use configured toolkit default",
                "autocomplete": "new-password",
                "data-lpignore": "true",
            }
        ),
    )
    force_refresh = forms.BooleanField(
        required=False,
        initial=False,
        label="Force re-fetch from API",
        widget=forms.CheckboxInput(
            attrs={
                "class": "rounded border-outline-variant text-primary focus:ring-primary/40",
            }
        ),
    )

    def clean_video_input(self) -> str:
        raw_val = self.cleaned_data.get("video_input", "").strip()
        video_id = extract_video_id(raw_val)
        if not video_id:
            raise forms.ValidationError(
                "Please enter a valid YouTube URL (e.g. https://www.youtube.com/watch?v=...) or an 11-character video ID."
            )
        return video_id


class VideoMetadataFetchForm(TranscriptFetchForm):
    """Same input contract as the transcript form: URL/ID, optional key, force refresh."""


class YouTubeDownloadForm(forms.Form):
    video_input = forms.CharField(
        label="YouTube URL or Video ID",
        required=True,
        widget=forms.TextInput(
            attrs={
                "class": (
                    "w-full h-11 px-4 rounded-lg bg-surface-container-low "
                    "text-on-surface font-body-md text-body-md placeholder:text-outline "
                    "focus:outline-none focus:ring-2 focus:ring-primary/40 border border-outline-variant/40"
                ),
                "placeholder": "Paste YouTube link (e.g. https://youtu.be/... or watch?v=...) or video ID",
                "autocomplete": "off",
                "autocorrect": "off",
                "spellcheck": "false",
                "data-lpignore": "true",
                "data-form-type": "other",
            }
        ),
    )

    def clean_video_input(self) -> str:
        raw_val = self.cleaned_data.get("video_input", "").strip()
        video_id = extract_video_id(raw_val)
        if not video_id:
            raise forms.ValidationError(
                "Please enter a valid YouTube URL (e.g. https://www.youtube.com/watch?v=...) or an 11-character video ID."
            )
        return video_id


class YouTubeDownloadSelectForm(forms.Form):
    """Validates the format chosen from a probe result before downloading."""

    video_input = forms.CharField(widget=forms.HiddenInput)
    format_id = forms.CharField(max_length=64, widget=forms.HiddenInput)
    mode = forms.ChoiceField(
        choices=(("video", "Video"), ("audio", "Audio")),
        widget=forms.HiddenInput,
    )
    needs_audio = forms.BooleanField(required=False, widget=forms.HiddenInput)
    label = forms.CharField(max_length=20, required=False, widget=forms.HiddenInput)

    def clean_video_input(self) -> str:
        video_id = extract_video_id(self.cleaned_data.get("video_input", "").strip())
        if not video_id:
            raise forms.ValidationError("Fetch the video options again.")
        return video_id

    def clean_format_id(self) -> str:
        format_id = self.cleaned_data.get("format_id", "").strip()
        if not re.match(r"^[A-Za-z0-9_.-]+$", format_id):
            raise forms.ValidationError("Choose a valid format from the list.")
        return format_id

