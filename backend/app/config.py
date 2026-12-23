import os


_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PROJECT_DIR = os.path.dirname(_BACKEND_DIR)


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    DATABASE_URL = os.environ.get(
        "DATABASE_URL",
        "mysql+pymysql://onetransfer:onetransfer@127.0.0.1:3306/onetransfer?charset=utf8mb4",
    )
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 3600}
    STORAGE_DIR = os.environ.get("STORAGE_DIR", os.path.join(_BACKEND_DIR, "storage"))
    FRONTEND_DIST = os.environ.get("FRONTEND_DIST", os.path.join(_PROJECT_DIR, "frontend", "dist"))
    MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", str(1024 * 1024 * 1024)))
    SESSION_IDLE_MINUTES = int(os.environ.get("SESSION_IDLE_MINUTES", "30"))
    SESSION_COOKIE_NAME = "ot_session"
    COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "false").lower() == "true"
    TRUSTED_PROXY_HOPS = int(os.environ.get("TRUSTED_PROXY_HOPS", "0"))
    BOOTSTRAP_ADMIN_USERNAME = os.environ.get("BOOTSTRAP_ADMIN_USERNAME")
    BOOTSTRAP_ADMIN_PASSWORD = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD")
    BOOTSTRAP_ADMIN_NAME = os.environ.get("BOOTSTRAP_ADMIN_NAME", "系统管理员")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
