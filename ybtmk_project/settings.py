"""
Django settings for ybtmk_project project.
"""

import pymysql
pymysql.install_as_MySQLdb()

# Tambah 2 baris ini untuk mengabaikan semakan versi MySQL bagi TiDB
from django.db.backends.mysql.base import DatabaseWrapper
DatabaseWrapper.check_database_version_supported = lambda self: None

# --- TAMBAH 3 BARIS INI UNTUK BYPASS RALAT 1109 BLUEHOST ---
from django.db.backends.mysql.features import DatabaseFeatures
DatabaseFeatures.supports_column_check_constraints = False
DatabaseFeatures.can_introspect_check_constraints = False
# -----------------------------------------------------------

from pathlib import Path
import os

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = 'django-insecure-your-secret-key-here-change-in-production'

# ==============================================================================
# 1. SUIS KAWALAN PERSEKITARAN
# ==============================================================================
DEBUG = False  # <--- BUKA KEPADA TRUE SEMENTARA UNTUK KESAN RALAT DI RENDER

if DEBUG:
    ALLOWED_HOSTS = ['*']
    CSRF_TRUSTED_ORIGINS = ['https://ybtmk.michma.org', 'https://ybtmk.healomic.com']
    
    # KITA PAKSA IA BERSAMBUNG KE BLUEHOST SUPAYA RALAT SEBENAR MUNCUL
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.mysql',
            'NAME': 'healomic_ybtmkdb',
            'USER': 'healomic_dbadmin',
            'PASSWORD': '@Hpu_ybtmk2026',
            'HOST': 'box5692.bluehost.com',
            'PORT': '3306',
        }
    }
else:
    ALLOWED_HOSTS = ['ybtmk.michma.org', 'ybtmk.healomic.com', 'localhost', '127.0.0.1', 'ybtmk-project.onrender.com']
    CSRF_TRUSTED_ORIGINS = ['https://ybtmk.michma.org', 'https://ybtmk-project.onrender.com']
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.mysql',
            'NAME': 'healomic_ybtmkdb',
            'USER': 'healomic_dbadmin',
            'PASSWORD': '@Hpu_ybtmk2026',
            'HOST': 'box5692.bluehost.com',
            'PORT': '3306',
        }
    }

# Jika berjalan di pelayan Render (Linux), kekalkan laluan fail sijil ini
#if os.environ.get('RENDER'):
#    DATABASES['default']['OPTIONS']['ssl']['ca'] = '/etc/ssl/certs/ca-certificates.crt'
# ==============================================================================


# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'home',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'ybtmk_project.urls'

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
                'home.context_processors.menu_utama',  # menu utama ikut peranan (home/menu_utama.py)
            ],
        },
    },
]

WSGI_APPLICATION = 'ybtmk_project.wsgi.application'

# Auth redirects
LOGIN_URL = '/login/'
LOGIN_REDIRECT_URL = '/profiling/peta/'
LOGOUT_REDIRECT_URL = '/login/'

# ==============================================================================
# E-MEL (Lupa Kata Laluan & makluman)
# Render pelan percuma MENYEKAT port SMTP (25/465/587), jadi e-mel dihantar melalui
# Brevo HTTP API (port 443) - lihat home/emel.py. Set di Render > Environment:
#   BREVO_API_KEY   (wajib untuk menghantar e-mel)  kunci API Brevo - JANGAN tulis dalam kod
#   EMAIL_PENGIRIM  (pilihan) cth. "YBTMK Dashboard <no-reply@michma.org>" - domain mesti
#                   disahkan di Brevo (rekod DNS DKIM/DMARC) supaya tidak masuk Spam
# Tanpa BREVO_API_KEY, halaman Lupa Kata Laluan memaparkan "hubungi Admin".
# Di komputer sendiri: set EMAIL_KONSOL=1 untuk mencetak e-mel di terminal (ujian).
# ==============================================================================
BREVO_API_KEY = os.environ.get('BREVO_API_KEY', '').strip()
DEFAULT_FROM_EMAIL = os.environ.get('EMAIL_PENGIRIM', '').strip() or 'YBTMK Dashboard <no-reply@michma.org>'
SERVER_EMAIL = DEFAULT_FROM_EMAIL
if BREVO_API_KEY:
    EMAIL_BACKEND = 'home.emel.BrevoEmailBackend'
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
EMAIL_AKTIF = bool(BREVO_API_KEY) or os.environ.get('EMAIL_KONSOL', '') == '1'
DOMAIN_EMEL_RESET = 'moh.gov.my'      # hanya e-mel @moh.gov.my boleh tetapkan semula sendiri
PASSWORD_RESET_TIMEOUT = 60 * 60      # pautan tetapan semula sah 1 jam (lalai Django: 3 hari)

# Password validation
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

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static'] if (BASE_DIR / 'static').exists() else []

# Media files
MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# ==============================================================================
# STORAN FAIL MUAT NAIK (Cloudflare R2)
# Jika KEEMPAT-EMPAT environment variable R2 di bawah diset di Render, semua fail
# muat naik (dokumen profiling, wishlist, templat) disimpan dalam bucket R2 dan
# kekal walaupun Render redeploy/restart. Jika tidak diset, Django guna folder
# media/ tempatan seperti sebelum ini (sesuai untuk pembangunan di komputer).
#   R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET_NAME
# Bucket adalah PERSENDIRIAN: pautan fail ditandatangani dan tamat dalam 1 jam.
# ==============================================================================
R2_ACCOUNT_ID = os.environ.get('R2_ACCOUNT_ID', '').strip()
R2_ACCESS_KEY_ID = os.environ.get('R2_ACCESS_KEY_ID', '').strip()
R2_SECRET_ACCESS_KEY = os.environ.get('R2_SECRET_ACCESS_KEY', '').strip()
R2_BUCKET_NAME = os.environ.get('R2_BUCKET_NAME', '').strip()
GUNA_R2 = all([R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET_NAME])

STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

if GUNA_R2:
    from botocore.config import Config as BotoConfig

    STORAGES['default'] = {
        'BACKEND': 'storages.backends.s3.S3Storage',
        'OPTIONS': {
            'bucket_name': R2_BUCKET_NAME,
            'endpoint_url': f'https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com',
            'access_key': R2_ACCESS_KEY_ID,
            'secret_key': R2_SECRET_ACCESS_KEY,
            'region_name': 'auto',
            'default_acl': None,
            # Jangan tulis ganti fail yang sama nama (fail lama dipadam selepas simpan)
            'file_overwrite': False,
            # Bucket persendirian: pautan fail ditandatangani, sah selama 1 jam
            'querystring_auth': True,
            'querystring_expire': 3600,
            'client_config': BotoConfig(
                signature_version='s3v4',
                # boto3 >= 1.36 hantar checksum secara lalai; hadkan kepada yang wajib sahaja untuk R2
                request_checksum_calculation='when_required',
                response_checksum_validation='when_required',
                retries={'max_attempts': 3, 'mode': 'standard'},
            ),
        },
    }

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'