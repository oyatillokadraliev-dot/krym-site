import os
import sys

os.environ["SECRET_KEY"] = "krym_astrakhan_2026_secret_984321xYz"
os.environ["TURSO_DATABASE_URL"] = "libsql://krym-db-oyatillokadraliev-dot.aws-eu-central-1.turso.io"
os.environ["TURSO_AUTH_TOKEN"] = ""
os.environ["GITHUB_TOKEN"] = ""

os.environ["FITNESS1C_BASE_URL"] = ""
os.environ["FITNESS1C_LOGIN"] = ""
os.environ["FITNESS1C_PASSWORD"] = ""
os.environ["FITNESS1C_APIKEY"] = ""
os.environ["FITNESS1C_CLUB_ID"] = ""

sys.path.insert(0, os.path.dirname(__file__))
from app import app as application
