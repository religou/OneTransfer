import secrets
from datetime import timedelta
from functools import wraps

from flask import current_app, g, jsonify, request

from .db import db
from .models import AppSession, RolePermission, StudyMember, User, utcnow


def create_session_for(user):
    sess = AppSession(
        token=secrets.token_urlsafe(32),
        csrf_token=secrets.token_urlsafe(24),
        user_id=user.id,
        created_at=utcnow(),
        last_seen_at=utcnow(),
        revoked=False,
    )
    db.session.add(sess)
    db.session.commit()
    return sess


def revoke_sessions_for_user(user_id):
    AppSession.query.filter_by(user_id=user_id, revoked=False).update({"revoked": True})
    db.session.commit()


def load_current_session():
    token = request.cookies.get(current_app.config["SESSION_COOKIE_NAME"])
    if not token:
        return None, None
    sess = AppSession.query.filter_by(token=token).first()
    if sess is None or sess.revoked:
        return None, None
    user = db.session.get(User, sess.user_id)
    now = utcnow()
    idle = timedelta(minutes=current_app.config["SESSION_IDLE_MINUTES"])
    if user is None or not user.is_active or now - sess.last_seen_at > idle:
        sess.revoked = True
        db.session.commit()
        return None, None
    if (now - sess.last_seen_at).total_seconds() > 30:
        sess.last_seen_at = now
        db.session.commit()
    return sess, user


def auth_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        sess, user = load_current_session()
        if user is None:
            return jsonify(error="请先登录"), 401
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            csrf = request.headers.get("X-CSRF-Token", "")
            if not csrf or not secrets.compare_digest(csrf, sess.csrf_token):
                return jsonify(error="CSRF 校验失败，请刷新页面重试"), 403
        g.session = sess
        g.user = user
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):
    @auth_required
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not g.user.is_admin:
            return jsonify(error="需要管理员权限"), 403
        return fn(*args, **kwargs)

    return wrapper


def get_membership(user_id, study_id):
    return StudyMember.query.filter_by(user_id=user_id, study_id=study_id).first()


def role_perm_set(role_id):
    rows = RolePermission.query.filter_by(role_id=role_id).all()
    return {row.perm_key for row in rows}


def serialize_user(user):
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "is_active": user.is_active,
        "is_admin": user.is_admin,
        "created_at": user.created_at.isoformat() + "Z" if user.created_at else None,
    }


def serialize_user_brief(user):
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "is_active": user.is_active,
        "is_admin": user.is_admin,
    }


def active_admin_count(exclude_user_id=None):
    query = User.query.filter_by(is_admin=True, is_active=True)
    if exclude_user_id is not None:
        query = query.filter(User.id != exclude_user_id)
    return query.count()
