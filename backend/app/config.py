"""SQLLab configuration (all values come from environment variables). — YASHXCHI"""
import os

SECRET = os.environ["SESSION_SECRET"]  # signs session tokens + derives per-student DB passwords
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if o.strip()]

MYSQL_HOST = os.environ.get("MYSQL_HOST", "mysql")
MYSQL_PORT = int(os.environ.get("MYSQL_PORT", "3306"))
MYSQL_ROOT_PASSWORD = os.environ.get("MYSQL_ROOT_PASSWORD", "")

MSSQL_HOST = os.environ.get("MSSQL_HOST", "mssql")
MSSQL_PORT = int(os.environ.get("MSSQL_PORT", "1433"))
MSSQL_SA_PASSWORD = os.environ.get("MSSQL_SA_PASSWORD", "")

QUERY_TIMEOUT = int(os.environ.get("QUERY_TIMEOUT_SECONDS", "10"))
MAX_ROWS = int(os.environ.get("MAX_ROWS", "1000"))
MAX_SQL_CHARS = int(os.environ.get("MAX_SQL_CHARS", "20000"))
MAX_CONCURRENT = int(os.environ.get("MAX_CONCURRENT_QUERIES", "20"))
SESSION_TTL_HOURS = float(os.environ.get("SESSION_TTL_HOURS", "24"))
DATA_DIR = os.environ.get("DATA_DIR", "/data")
MAX_DATABASES = int(os.environ.get("MAX_DATABASES", "5"))  # databases each student may own per engine

ENABLED_ENGINES = [e.strip().lower() for e in os.environ.get("ENABLED_ENGINES", "mysql,mssql").split(",") if e.strip()]
