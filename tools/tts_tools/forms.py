from django import forms
from .models import TTSVoicePreset


class TTSGenerateForm(forms.Form):
    PROVIDER_CHOICES = (
        ("elevenlabs", "ElevenLabs"),
        ("edge_tts", "Microsoft Edge (Free)"),
    )

    provider = forms.ChoiceField(
        choices=PROVIDER_CHOICES,
        initial="elevenlabs",
        widget=forms.Select(attrs={"class": "form-select w-full"}),
    )
    voice_id = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.HiddenInput(),
    )
    voice_name = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.HiddenInput(),
    )
    model_id = forms.CharField(
        max_length=100,
        required=False,
        initial="eleven_multilingual_v2",
        widget=forms.HiddenInput(),
    )
    text = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-textarea w-full rounded-lg border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100",
                "rows": 6,
                "placeholder": "Enter or paste your text here to convert into speech...",
            }
        ),
    )
    text_file = forms.FileField(
        required=False,
        widget=forms.FileInput(attrs={"accept": ".txt,.md", "class": "hidden"}),
    )

    # ElevenLabs voice settings
    stability = forms.FloatField(required=False, initial=0.5, min_value=0.0, max_value=1.0)
    similarity_boost = forms.FloatField(required=False, initial=0.75, min_value=0.0, max_value=1.0)
    style = forms.FloatField(required=False, initial=0.0, min_value=0.0, max_value=1.0)
    use_speaker_boost = forms.BooleanField(required=False, initial=True)

    # Edge-TTS settings
    rate = forms.CharField(required=False, initial="+0%")
    pitch = forms.CharField(required=False, initial="+0Hz")
    volume = forms.CharField(required=False, initial="+0%")

    def clean(self):
        cleaned_data = super().clean()
        text = cleaned_data.get("text", "")
        text_file = cleaned_data.get("text_file")

        if text_file:
            try:
                # Read text file content safely without stripping
                content = text_file.read().decode("utf-8", errors="replace")
                if content and content.strip():
                    cleaned_data["text"] = content
                    text = content
            except Exception as exc:
                raise forms.ValidationError(f"Could not read uploaded text file: {exc}")

        if not text or not text.strip():
            raise forms.ValidationError("Please provide text or upload a text file.")

        return cleaned_data


class TTSPresetForm(forms.ModelForm):
    class Meta:
        model = TTSVoicePreset
        fields = ["name", "provider", "voice_id", "voice_name", "model_id", "settings_json", "is_default"]
