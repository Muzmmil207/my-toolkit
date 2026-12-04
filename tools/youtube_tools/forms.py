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
    mode = forms.ChoiceField(
        label="Format",
        choices=(("video", "Video (MP4)"), ("audio", "Audio only (MP3)")),
        initial="video",
        widget=forms.Select(
            attrs={
                "class": (
                    "w-full h-11 px-3 rounded-lg bg-surface-container-low text-on-surface "
                    "font-body-md text-body-md focus:outline-none focus:ring-2 "
                    "focus:ring-primary/40 border border-outline-variant/40"
                ),
            }
        ),
    )
    quality = forms.ChoiceField(
        label="Video quality",
        choices=(
            ("best", "Best available"),
            ("1080", "1080p"),
            ("720", "720p"),
            ("480", "480p"),
            ("360", "360p"),
        ),
        initial="720",
        required=False,
        widget=forms.Select(
            attrs={
                "class": (
                    "w-full h-11 px-3 rounded-lg bg-surface-container-low text-on-surface "
                    "font-body-md text-body-md focus:outline-none focus:ring-2 "
                    "focus:ring-primary/40 border border-outline-variant/40"
                ),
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

