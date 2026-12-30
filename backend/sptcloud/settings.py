"""Django settings for SPTCloud. Every deployment-specific value comes from the environment."""

import os
from pathlib import Path

import pymysql
from django.core.exceptions import ImproperlyConfigured

from .secrets import read_secret

pymysql.install_as_MySQLdb()

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, "1" if default else "0").strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, "").split(",") if item.strip()]


# --- Core -------------------------------------------------------------------------------------
DEBUG = env_bool("DJANGO_DEBUG")
# The names of secrets in AWS Secrets Manager. The secrets themselves are never in a file.
if os.getenv("DJANGO_SECRET_ID"):
    SECRET_KEY = read_secret(os.environ["DJANGO_SECRET_ID"])["secret_key"]
elif not DEBUG:
    raise ImproperlyConfigured("DJANGO_SECRET_ID is required when DJANGO_DEBUG is off.")
else:
    SECRET_KEY = "development-only-key-that-is-never-used-in-production"

# The load balancer health check reaches Django through Nginx with the host "localhost".
ALLOWED_HOSTS = [*env_list("DJANGO_ALLOWED_HOSTS"), "localhost", "127.0.0.1"]
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
# Only needed when the frontend and the API are served from different origins.
CORS_ALLOWED_ORIGINS = env_list("DJANGO_CORS_ALLOWED_ORIGINS")
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "accounts",
    "workflow",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "sptcloud.urls"
WSGI_APPLICATION = "sptcloud.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --- Database: Aurora MySQL in production, SQLite for local development -------------------------
if os.getenv("DB_HOST"):
    DATABASES = {
        "default": {
            "ENGINE": "sptcloud.mysql",
            "HOST": os.environ["DB_HOST"],
            "PORT": os.getenv("DB_PORT", "3306"),
            "NAME": os.getenv("DB_NAME", "sptcloud"),
            # The secret holds "username" and "password", as Amazon RDS creates it.
            "SECRET_ID": os.environ["DB_SECRET_ID"],
            "CONN_MAX_AGE": 60,
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {
                # A paused Aurora database needs some 15 seconds to wake up. PyMySQL waits for 10.
                "connect_timeout": 30,
                "charset": "utf8mb4",
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }
elif DEBUG:
    DATABASES = {
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}
    }
else:
    raise ImproperlyConfigured("DB_HOST is required when DJANGO_DEBUG is off.")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.CustomUser"

# --- Authentication ---------------------------------------------------------------------------
COGNITO = {
    "REGION": os.getenv("COGNITO_REGION", "us-east-2"),
    "USER_POOL_ID": os.getenv("COGNITO_USER_POOL_ID", ""),
    "CLIENT_ID": os.getenv("COGNITO_CLIENT_ID", ""),
}
# Lets a developer run the interface without Cognito. Refused outside debug mode.
AUTH_DISABLED = env_bool("AUTH_DISABLED")
if AUTH_DISABLED and not DEBUG:
    raise ImproperlyConfigured("AUTH_DISABLED can only be used together with DJANGO_DEBUG.")
# Only these users may start and stop tasks and the GPU instance. An empty list means nobody.
TASK_RUNNER_EMAILS = {
    email.strip().lower()
    for email in os.getenv("TASK_RUNNER_EMAILS", "").split(",")
    if email.strip()
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "accounts.authentication.DevelopmentAuthentication"
        if AUTH_DISABLED
        else "accounts.authentication.CognitoAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["accounts.permissions.MayRunTasks"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "EXCEPTION_HANDLER": "workflow.errors.exception_handler",
}

# --- Compute plane ------------------------------------------------------------------------------
AWS_REGION = os.getenv("AWS_REGION", "us-east-2")

_root = os.getenv("SPTNET_ROOT", "/home/ubuntu/deployment_v1/SPTnet_AWS_deployment_v1").rstrip("/")
_matlab = os.getenv("MATLAB_ROOT", "/home/ubuntu/MATLAB").rstrip("/")
SPTNET = {
    # The EC2 instance that runs SPTnet. It is reached through AWS Systems Manager, never SSH.
    "INSTANCE_ID": os.getenv("COMPUTE_INSTANCE_ID", ""),
    # Holds data, models and parameters. The web interface accepts no path outside of it.
    "ROOT": _root,
    # The folder with SPTnet, see docs/manual-deployment.md
    "CODE": os.getenv("SPTNET_CODE", "/home/ubuntu/SPTnet").rstrip("/"),
    "LOG_DIR": os.getenv("SPTNET_LOG_DIR", "/var/log/sptnet/runs"),
    "STATE_DIR": os.getenv("SPTNET_STATE_DIR", "/var/run/sptnet"),
    "TRAINING_DATA_DIR": f"{_root}/trainingdata",
    "TESTING_DATA_DIR": f"{_root}/testingdata",
    "MODEL_DIR": f"{_root}/train/trainedmodel",
    # SPTnet writes its output next to the model that it used.
    "INFERENCE_DIR": f"{_root}/train/trainedmodel/inference_results",
    "PREVIEW_DIR": f"{_root}/preview",
    "RESULT_VIDEO_DIR": f"{_root}/train/videos",
    "PARAMS_DIR": f"{_root}/parameters",
    # The programs of this version, which every start copies to the instance
    "PROGRAMS_DIR": f"{_root}/programs",
    "PYTHON": os.getenv("SPTNET_PYTHON", "/opt/pytorch/bin/python"),
    "MATLAB": os.getenv("MATLAB_BIN", f"{_matlab}/bin/matlab"),
    "MATLAB_LIBRARY_PATH": os.getenv(
        "MATLAB_LIBRARY_PATH", f"{_matlab}/bin/glnxa64:{_matlab}/sys/os/glnxa64"
    ),
    # A license file, or port@host of the MATLAB Network License Manager
    "MATLAB_LICENSE": os.getenv("MLM_LICENSE_FILE", f"{_matlab}/licenses/license.lic"),
}

# --- Storage and asynchronous submission ----------------------------------------------------------
S3_BUCKET = os.getenv("S3_BUCKET", "")
S3_REGION = os.getenv("S3_REGION", AWS_REGION)
SQS_TASK_QUEUE_URL = os.getenv("SQS_TASK_QUEUE_URL", "")
# AWS Lambda keeps the status of the tasks in this table.
DYNAMODB_TASK_TABLE = os.getenv("DYNAMODB_TASK_TABLE", "")

# --- Static files (Django admin only, served by Nginx) --------------------------------------------
STATIC_URL = "/django-static/"
STATIC_ROOT = os.getenv("DJANGO_STATIC_ROOT", str(BASE_DIR / "staticfiles"))

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
