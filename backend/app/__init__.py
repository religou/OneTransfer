import os

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from .audit import log_event
from .config import Config
from .db import db
from .models import Role, RolePermission, User
from .permissions import DEFAULT_ROLE_PERMISSIONS


def _register_error_handlers(app):
    @app.errorhandler(HTTPException)
    def handle_http_exception(exc):
        if request.path.startswith("/api/"):
            return jsonify(error=exc.description or exc.name), exc.code
        return exc

    @app.errorhandler(Exception)
    def handle_unexpected(exc):
        if not request.path.startswith("/api/"):
            raise exc
        db.session.rollback()
        app.logger.exception("Unhandled API error")
        return jsonify(error="服务器内部错误"), 500


def _register_frontend(app):
    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def serve_frontend(path):
        if path == "api" or path.startswith("api/"):
            return jsonify(error="接口不存在"), 404
        dist = app.config["FRONTEND_DIST"]
        if path and os.path.isfile(os.path.join(dist, path)):
            return send_from_directory(dist, path)
        index = os.path.join(dist, "index.html")
        if os.path.isfile(index):
            return send_from_directory(dist, "index.html")
        return "OneTransfer API is running. Frontend is not built yet.", 200


def _seed(app):
    if Role.query.count() == 0:
        db.session.add(Role(name="管理员", is_admin=True))
        for role_name, perms in DEFAULT_ROLE_PERMISSIONS.items():
            role = Role(name=role_name, is_admin=False)
            db.session.add(role)
            db.session.flush()
            for key in sorted(perms):
                db.session.add(RolePermission(role_id=role.id, perm_key=key))
        db.session.commit()

    username = app.config.get("BOOTSTRAP_ADMIN_USERNAME")
    password = app.config.get("BOOTSTRAP_ADMIN_PASSWORD")
    if username and password:
        has_admin = User.query.filter_by(is_admin=True, is_active=True).first()
        if has_admin is None:
            existing = User.query.filter_by(username=username).first()
            if existing is not None:
                existing.is_admin = True
                existing.is_active = True
                if not existing.check_password(password):
                    existing.set_password(password)
                user = existing
            else:
                user = User(
                    username=username,
                    display_name=app.config.get("BOOTSTRAP_ADMIN_NAME") or "系统管理员",
                    is_active=True,
                    is_admin=True,
                )
                user.set_password(password)
                db.session.add(user)
            db.session.commit()
            log_event(
                "account_created",
                actor=None,
                actor_username="system",
                actor_name="系统初始化",
                after={
                    "user_id": user.id,
                    "username": user.username,
                    "display_name": user.display_name,
                    "is_admin": True,
                },
            )


def create_app(config_object=Config):
    app = Flask(__name__, static_folder=None)
    app.config.from_object(config_object)
    app.config.setdefault("SQLALCHEMY_DATABASE_URI", app.config["DATABASE_URL"])
    os.makedirs(app.config["STORAGE_DIR"], exist_ok=True)
    os.makedirs(os.path.join(app.config["STORAGE_DIR"], "tmp"), exist_ok=True)
    db.init_app(app)

    from .routes.admin_routes import bp as admin_bp
    from .routes.auth_routes import bp as auth_bp
    from .routes.file_routes import bp as files_bp
    from .routes.study_routes import bp as study_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(study_bp)
    app.register_blueprint(files_bp)

    _health = app.route("/api/health")(lambda: jsonify(status="ok"))
    _register_error_handlers(app)
    _register_frontend(app)

    with app.app_context():
        db.create_all()
        _seed(app)

    return app
