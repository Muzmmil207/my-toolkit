import os
from django import forms
from .models import SavedLesson
from .srt_utils import parse_srt

ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".webm", ".flac", ".aac"}
MAX_AUDIO_SIZE_BYTES = 100 * 1024 * 1024  # 100 MB
MAX_SRT_SIZE_BYTES = 10 * 1024 * 1024    # 10 MB


class SaveLessonForm(forms.ModelForm):
    class Meta:
        model = SavedLesson
        fields = ["title", "audio_file", "srt_file", "duration_seconds", "cue_count"]

    def clean_audio_file(self):
        audio = self.cleaned_data.get("audio_file")
        if not audio:
            raise forms.ValidationError("An audio file is required.")
        
        ext = os.path.splitext(audio.name)[1].lower()
        if ext not in ALLOWED_AUDIO_EXTENSIONS:
            allowed = ", ".join(sorted(ALLOWED_AUDIO_EXTENSIONS))
            raise forms.ValidationError(f"Unsupported audio format '{ext}'. Allowed: {allowed}")
            
        if audio.size > MAX_AUDIO_SIZE_BYTES:
            raise forms.ValidationError(f"Audio file exceeds maximum size limit of {MAX_AUDIO_SIZE_BYTES // (1024 * 1024)}MB.")
            
        return audio

    def clean_srt_file(self):
        srt = self.cleaned_data.get("srt_file")
        if not srt:
            raise forms.ValidationError("An SRT subtitle file is required.")
            
        ext = os.path.splitext(srt.name)[1].lower()
        if ext not in {".srt", ".vtt"}:
            raise forms.ValidationError("Only .srt (or .vtt) subtitle files are supported.")
            
        if srt.size > MAX_SRT_SIZE_BYTES:
            raise forms.ValidationError("SRT file is too large.")
            
        # Validate that the file actually contains valid subtitle cues
        try:
            content_bytes = srt.read()
            srt.seek(0)
            try:
                content_text = content_bytes.decode("utf-8-sig")
            except UnicodeDecodeError:
                content_text = content_bytes.decode("latin-1")
                
            cues = parse_srt(content_text)
            if not cues:
                raise forms.ValidationError("No valid timed subtitle cues found in the uploaded file.")
            self._parsed_cues = cues
        except forms.ValidationError:
            raise
        except Exception as e:
            raise forms.ValidationError(f"Failed to parse SRT file: {str(e)}")
            
        return srt

    def save(self, commit=True):
        instance = super().save(commit=False)
        if hasattr(self, "_parsed_cues") and self._parsed_cues:
            instance.cue_count = len(self._parsed_cues)
            if not instance.duration_seconds or instance.duration_seconds == 0:
                instance.duration_seconds = self._parsed_cues[-1]["end"]
        if commit:
            instance.save()
        return instance
