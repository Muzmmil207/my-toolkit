"""
Django settings for my_toolkit project.

Local-first personal utility suite.
NOTE: These settings are configured for local development on the user's machine.
"""

import os
from pathlib import Path

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


# Safely load local .env into os.environ if present
def _load_env_file(filepath: Path) -> None:
    if not filepath.is_file():
        return
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip("'\"")
                if k and k not in os.environ:
                    os.environ[k] = v
    except OSError:
        pass


_load_env_file(BASE_DIR / ".env")

# -----------------------------------------------------------------------------
# Local Development Settings
# -----------------------------------------------------------------------------

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = 'django-insecure-zc)(h%y29rlfhzg1=e+d@lc*^2a7rgg-0nse5qksotlk8o@@^+'

# SECURITY WARNING: don't run with debug turned on in production!
# Debug is enabled for local single-user use.
DEBUG = True

ALLOWED_HOSTS = ['127.0.0.1', 'localhost', 'testserver']


# -----------------------------------------------------------------------------
# Application definition
# -----------------------------------------------------------------------------

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Platform core app
    'core.apps.CoreConfig',
    # Tool apps
    'tools.audio_tools.apps.AudioToolsConfig',
    'tools.youtube_tools.apps.YoutubeToolsConfig',
    'tools.media_tools.apps.MediaToolsConfig',
    'tools.tts_tools.apps.TtsToolsConfig',
    'tools.text_tools.apps.TextToolsConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'my_toolkit.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'django.template.context_processors.media',
                'core.context_processors.toolkit_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'my_toolkit.wsgi.application'


# -----------------------------------------------------------------------------
# Database & File Storage Locations
# -----------------------------------------------------------------------------

DATA_DIR = BASE_DIR / 'data'
MEDIA_ROOT = DATA_DIR / 'media'
MEDIA_URL = '/media/'
TEMP_DIR = BASE_DIR / 'temp'

# Ensure local directories exist automatically on startup
DATA_DIR.mkdir(parents=True, exist_ok=True)
MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
TEMP_DIR.mkdir(parents=True, exist_ok=True)

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': DATA_DIR / 'db.sqlite3',
        'TEST': {
            'NAME': DATA_DIR / 'test_db.sqlite3',
        },
    }
}


# -----------------------------------------------------------------------------
# Password validation
# -----------------------------------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# -----------------------------------------------------------------------------
# Internationalization
# -----------------------------------------------------------------------------

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


# -----------------------------------------------------------------------------
# Static files (CSS, JavaScript, Images)
# -----------------------------------------------------------------------------

STATIC_URL = '/static/'
STATICFILES_DIRS = [
    BASE_DIR / 'static',
]


# -----------------------------------------------------------------------------
# Default primary key field type
# -----------------------------------------------------------------------------

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# -----------------------------------------------------------------------------
# Tool Manifests Registry
#
# Register tool manifests here. Each entry is an import string formatted as:
#   "tools.<app_name>.manifest:<ATTRIBUTE>"
#
# Where <ATTRIBUTE> is either:
#   - A single ToolManifest instance (e.g. "TOOL" or "MY_TOOL")
#   - An iterable/list of ToolManifest instances (e.g. "TOOLS")
# -----------------------------------------------------------------------------

TOOL_MANIFESTS: list[str] = [
    'tools.audio_tools.manifest:TOOLS',
    'tools.youtube_tools.manifest:TOOLS',
    'tools.media_tools.manifest:TOOLS',
    'tools.tts_tools.manifest:TOOLS',
    'tools.text_tools.manifest:TOOLS',
]

# -----------------------------------------------------------------------------
# YouTube Tools Configuration
# -----------------------------------------------------------------------------
YOUTUBE_TRANSCRIPT_API_KEY = os.environ.get(
    'YOUTUBE_TRANSCRIPT_API_KEY',
    'Basic 69f89cafdd7992ce5dcec3de',
)

# Google YouTube Data API v3 key (Google Cloud console). No usable default:
# the metadata tool shows a setup hint until this is set in .env.
YOUTUBE_DATA_API_KEY = os.environ.get('YOUTUBE_DATA_API_KEY', '')

# -----------------------------------------------------------------------------
# ElevenLabs Text-to-Speech Configuration
# Comma-separated list of API keys in environment / settings
# -----------------------------------------------------------------------------
_elevenlabs_keys_env = os.environ.get('ELEVENLABS_API_KEYS', '')
ELEVENLABS_API_KEYS: list[str] = [
    k.strip() for k in _elevenlabs_keys_env.split(',') if k.strip()
]
