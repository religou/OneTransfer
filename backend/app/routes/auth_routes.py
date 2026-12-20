from flask import Blueprint, current_app, g, jsonify, request

from ..audit import log_event
from ..auth import auth_required, create_session_for, serialize_user
from ..db import db
from ..models import User

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username") or "").strip()
    password = str(data.get("password") or "")
    if not username or not password:
        return jsonify(error="请输入用户名和密码"), 400
    user = User.query.filter_by(username=username).first()
    if user is None or not user.check_password(password):
        log_event(
            "login_failed",
            "failed",
            actor=user,
            actor_username=username,
            actor_name=user.display_name if user is not None else None,
            reason="invalid_credentials",
        )
        return jsonify(error="用户名或密码错误"), 401
    if not user.is_active:
        log_event(
            "login_failed",
            "failed",
            actor=user,
            reason="account_disabled",
        )
        return jsonify(error="账号已被禁用"), 403
    sess = create_session_for(user)
    log_event("login_success", actor=user)
    resp = jsonify(user=serialize_user(user), csrf_token=sess.csrf_token)
    resp.set_cookie(
        current_app.config["SESSION_COOKIE_NAME"],
        sess.token,
        httponly=True,
        samesite="Lax",
        secure=current_app.config["COOKIE_SECURE"],
        path="/",
    )
    return resp


@bp.post("/logout")
@auth_required
def logout():
    actor = g.user
    log_event("logout", actor=actor)
    g.session.revoked = True
    db.session.commit()
    resp = jsonify(ok=True)
    resp.delete_cookie(current_app.config["SESSION_COOKIE_NAME"], path="/")
    return resp


@bp.get("/me")
@auth_required
def me():
    return jsonify(user=serialize_user(g.user), csrf_token=g.session.csrf_token)


@bp.post("/change-password")
@auth_required
def change_password():
    data = request.get_json(silent=True) or {}
    old_password = str(data.get("old_password") or "")
    new_password = str(data.get("new_password") or "")
    if not g.user.check_password(old_password):
        return jsonify(error="原密码不正确"), 400
    if len(new_password) < 8:
        return jsonify(error="新密码长度至少 8 位"), 400
    g.user.set_password(new_password)
    db.session.commit()
    log_event("password_changed", actor=g.user)
    return jsonify(ok=True)
