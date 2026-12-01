"""
Tuition Connect — Production Settings
=======================================
PostgreSQL database, Redis cache, security hardened.
"""

import os
from django.core.exceptions import ImproperlyConfigured
from .base import *  # noqa: F401, F403

DEBUG = False


ALLOWED_HOSTS = [
    host.strip() for host in os.getenv('DJANGO_ALLOWED_HOSTS', '').split(',') if host.strip()
]

# The Heroku router terminates TLS before forwarding requests to Daphne.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = True

# Prevent CSRF origin failures on production domains.
raw_csrf_origins = [
    origin.strip()
    for origin in os.getenv('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',')
    if origin.strip()
]
derived_csrf_origins = [f'https://{host}' for host in ALLOWED_HOSTS if host != '*']
CSRF_TRUSTED_ORIGINS = list(dict.fromkeys(raw_csrf_origins + derived_csrf_origins))

# ── Database (PostgreSQL) ──────────────────────────────
import dj_database_url

DATABASES = {
    'default': dj_database_url.config(
        default=os.getenv('DATABASE_URL'),
        conn_max_age=600,
        conn_health_checks=True,
    )
}

# ── Cache & Session Backend ───────────────────────────
REDIS_URL = os.getenv('REDIS_URL', '').strip()

if REDIS_URL:
    CHANNEL_LAYERS = {'default': {'BACKEND': 'channels_redis.core.RedisChannelLayer',
                                  'CONFIG': {'hosts': [REDIS_URL]}}}
    CACHES = {
        'default': {
            'BACKEND': 'django_redis.cache.RedisCache',
            'LOCATION': REDIS_URL,
            'OPTIONS': {
                'CLIENT_CLASS': 'django_redis.client.DefaultClient',
            },
        }
    }
    SESSION_ENGINE = 'django.contrib.sessions.backends.cache'
    SESSION_CACHE_ALIAS = 'default'
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'tuition-connect-production-fallback',
        }
    }
    SESSION_ENGINE = 'django.contrib.sessions.backends.db'

# ── Security ──────────────────────────────────────────
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_SSL_REDIRECT = os.getenv('SECURE_SSL_REDIRECT', 'True').lower() == 'true'
SECURE_REDIRECT_EXEMPT = [r'^health/$']
CORS_ALLOW_ALL_ORIGINS = False
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# ── Static Files ──────────────────────────────────────
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}

r2_account = os.getenv('R2_ACCOUNT_ID', '').strip()
r2_options = {
    'endpoint_url': f'https://{r2_account}.r2.cloudflarestorage.com' if r2_account else '',
    'bucket_name': os.getenv('R2_BUCKET_NAME', '').strip(),
    'access_key': os.getenv('R2_ACCESS_KEY_ID', '').strip(),
    'secret_key': os.getenv('R2_SECRET_ACCESS_KEY', '').strip(),
}
if any(r2_options.values()):
    if not all(r2_options.values()):
        raise ImproperlyConfigured('Private photo storage requires all four R2 settings.')
    STORAGES['default'] = {
        'BACKEND': 'apps.accounts.storage.PrivatePhotoStorage',
        'OPTIONS': {**r2_options, 'region_name': 'auto', 'signature_version': 's3v4',
                    'querystring_auth': True, 'file_overwrite': False},
    }
PHOTO_DATABASE_STORAGE = bool(os.getenv('DYNO')) and not r2_account

# ── Logging ───────────────────────────────────────────
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'WARNING',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
        'apps': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}
