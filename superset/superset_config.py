import os
from urllib.parse import quote_plus

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]
SQLALCHEMY_DATABASE_URI = (
    "postgresql+psycopg2://"
    f"{quote_plus(os.environ['POSTGRES_USER'])}:"
    f"{quote_plus(os.environ['POSTGRES_PASSWORD'])}"
    "@postgres:5432/superset"
)
WTF_CSRF_ENABLED = True
TALISMAN_ENABLED = False
ENABLE_PROXY_FIX = True
LOAD_EXAMPLES = False
SQLLAB_TIMEOUT = 120
SUPERSET_WEBSERVER_TIMEOUT = 120
CACHE_CONFIG = {"CACHE_TYPE": "SimpleCache", "CACHE_DEFAULT_TIMEOUT": 60}
DATA_CACHE_CONFIG = {"CACHE_TYPE": "SimpleCache", "CACHE_DEFAULT_TIMEOUT": 0}
FEATURE_FLAGS = {"ENABLE_TEMPLATE_PROCESSING": False}
LANGUAGES = {"en": {"flag": "us", "name": "English"}}
