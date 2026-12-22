from flask import Blueprint, g, jsonify, request

from ..audit import apply_common_filters, iso_utc, log_event, paginate_events
from ..auth import (
    active_admin_count,
    admin_required,
    revoke_sessions_for_user,
    serialize_user_brief,
)
from ..db import db
from ..models import AuditEvent, FileEntry, FileVersion, Role, RolePermission, Study, StudyMember, User, utcnow
from ..permissions import ACTION_OPTIONS, ALL_PERMS, MENU_OPTIONS, normalize_perm_keys

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def _json():
    return request.get_json(silent=True) or {}


def _role_perm_keys(role_id):
    return sorted(rp.perm_key for rp in RolePermission.query.filter_by(role_id=role_id).all())


def _validate_username(raw):
    username = str(raw or "").strip()
    if not username or len(username) > 64 or any(ch.isspace() for ch in username):
        return None
    return username


def _validate_password(raw, field="密码"):
    password = str(raw or "")
    if len(password) < 8:
        raise ValueError(f"{field}长度至少 8 位")
    return password


# ---------------------------------------------------------------- users


@bp.get("/users")
@admin_required
def list_users():
    users = User.query.order_by(User.id.asc()).all()
    studies = {s.id: s for s in Study.query.all()}
    roles = {r.id: r for r in Role.query.all()}
    by_user = {}
    for member in StudyMember.query.all():
        study = studies.get(member.study_id)
        role = roles.get(member.role_id)
        if study is None or role is None:
            continue
        by_user.setdefault(member.user_id, []).append(
            {
                "study_id": study.id,
                "study_code": study.code,
                "study_name": study.name,
                "role_id": role.id,
                "role_name": role.name,
            }
        )
    items = []
    for user in users:
        row = serialize_user_brief(user)
        row["created_at"] = iso_utc(user.created_at)
        row["studies"] = by_user.get(user.id, [])
        items.append(row)
    return jsonify(items=items)


@bp.post("/users")
@admin_required
def create_user():
    data = _json()
    username = _validate_username(data.get("username"))
    if username is None:
        return jsonify(error="用户名必填，且不能包含空白字符（最长 64 字符）"), 400
    display_name = str(data.get("display_name") or "").strip()
    if not display_name or len(display_name) > 128:
        return jsonify(error="姓名必填，最长 128 字符"), 400
    try:
        password = _validate_password(data.get("password"))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    if User.query.filter_by(username=username).first() is not None:
        return jsonify(error="用户名已存在"), 409
    user = User(username=username, display_name=display_name, is_active=True, is_admin=False)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    log_event(
        "account_created",
        actor=g.user,
        after={"user_id": user.id, "username": user.username, "display_name": user.display_name},
    )
    return jsonify(item=serialize_user_brief(user)), 201


@bp.patch("/users/<int:user_id>")
@admin_required
def update_user(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        return jsonify(error="用户不存在"), 404
    data = _json()

    new_name = user.display_name
    if "display_name" in data:
        new_name = str(data.get("display_name") or "").strip()
        if not new_name or len(new_name) > 128:
            return jsonify(error="姓名必填，最长 128 字符"), 400

    new_active = user.is_active
    if "is_active" in data:
        new_active = bool(data.get("is_active"))

    if new_active != user.is_active and not new_active:
        if user.id == g.user.id:
            return jsonify(error="不能禁用当前登录的管理员账号"), 400
        if user.is_admin and active_admin_count(exclude_user_id=user.id) == 0:
            return jsonify(error="系统必须至少保留一个启用中的管理员账号"), 400

    old_name = user.display_name
    old_active = user.is_active
    user.display_name = new_name
    user.is_active = new_active
    db.session.commit()

    if new_name != old_name:
        log_event(
            "account_updated",
            actor=g.user,
            before={"user_id": user.id, "username": user.username, "display_name": old_name},
            after={"user_id": user.id, "username": user.username, "display_name": new_name},
        )
    if new_active != old_active:
        if not new_active:
            revoke_sessions_for_user(user.id)
        log_event(
            "account_enabled" if new_active else "account_disabled",
            actor=g.user,
            before={"user_id": user.id, "username": user.username, "is_active": old_active},
            after={"user_id": user.id, "username": user.username, "is_active": new_active},
        )
    return jsonify(item=serialize_user_brief(user))


@bp.post("/users/<int:user_id>/reset-password")
@admin_required
def reset_password(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        return jsonify(error="用户不存在"), 404
    data = _json()
    try:
        password = _validate_password(data.get("new_password"), "新密码")
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    user.set_password(password)
    db.session.commit()
    revoke_sessions_for_user(user.id)
    log_event(
        "password_reset",
        actor=g.user,
        after={"user_id": user.id, "username": user.username},
    )
    return jsonify(ok=True)


@bp.post("/users/<int:user_id>/admin-role")
@admin_required
def set_admin_role(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        return jsonify(error="用户不存在"), 404
    data = _json()
    if "is_admin" not in data:
        return jsonify(error="缺少 is_admin"), 400
    target = bool(data.get("is_admin"))
    if target == user.is_admin:
        return jsonify(item=serialize_user_brief(user))
    if not target:
        if user.id == g.user.id:
            return jsonify(error="不能撤销当前登录账号的管理员身份"), 400
        if user.is_admin and active_admin_count(exclude_user_id=user.id) == 0:
            return jsonify(error="系统必须至少保留一个启用中的管理员账号"), 400
    old_value = user.is_admin
    user.is_admin = target
    db.session.commit()
    log_event(
        "admin_role_changed",
        actor=g.user,
        before={"user_id": user.id, "username": user.username, "is_admin": old_value},
        after={"user_id": user.id, "username": user.username, "is_admin": target},
    )
    return jsonify(item=serialize_user_brief(user))


# ---------------------------------------------------------------- roles


def _serialize_role(role):
    if role.is_admin:
        perms = sorted(ALL_PERMS)
    else:
        perms = _role_perm_keys(role.id)
    member_count = StudyMember.query.filter_by(role_id=role.id).count()
    return {
        "id": role.id,
        "name": role.name,
        "is_admin": role.is_admin,
        "permissions": perms,
        "member_count": member_count,
        "created_at": iso_utc(role.created_at),
    }


@bp.get("/roles")
@admin_required
def list_roles():
    roles = Role.query.order_by(Role.is_admin.desc(), Role.id.asc()).all()
    return jsonify(
        items=[_serialize_role(r) for r in roles],
        permission_options={
            "menus": [{"key": k, "label": v} for k, v in MENU_OPTIONS.items()],
            "actions": [{"key": k, "label": v} for k, v in ACTION_OPTIONS.items()],
        },
    )


@bp.post("/roles")
@admin_required
def create_role():
    data = _json()
    name = str(data.get("name") or "").strip()
    if not name or len(name) > 64:
        return jsonify(error="角色名称必填，最长 64 字符"), 400
    if Role.query.filter_by(name=name).first() is not None:
        return jsonify(error="角色名称已存在"), 409
    try:
        perms = normalize_perm_keys(data.get("permissions") or [])
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    role = Role(name=name, is_admin=False)
    db.session.add(role)
    db.session.flush()
    for key in perms:
        db.session.add(RolePermission(role_id=role.id, perm_key=key))
    db.session.commit()
    log_event(
        "role_created",
        actor=g.user,
        after={"role_id": role.id, "name": role.name, "permissions": perms},
    )
    return jsonify(item=_serialize_role(role)), 201


@bp.patch("/roles/<int:role_id>")
@admin_required
def update_role(role_id):
    role = db.session.get(Role, role_id)
    if role is None:
        return jsonify(error="角色不存在"), 404
    if role.is_admin:
        return jsonify(error="管理员角色受保护，不可修改"), 400
    data = _json()

    new_name = role.name
    if "name" in data:
        new_name = str(data.get("name") or "").strip()
        if not new_name or len(new_name) > 64:
            return jsonify(error="角色名称必填，最长 64 字符"), 400
        exists = Role.query.filter(Role.name == new_name, Role.id != role.id).first()
        if exists is not None:
            return jsonify(error="角色名称已存在"), 409

    old_perms = _role_perm_keys(role.id)
    new_perms = old_perms
    if "permissions" in data:
        try:
            new_perms = normalize_perm_keys(data.get("permissions") or [])
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

    old_name = role.name
    role.name = new_name
    if new_perms != old_perms:
        RolePermission.query.filter_by(role_id=role.id).delete()
        for key in new_perms:
            db.session.add(RolePermission(role_id=role.id, perm_key=key))
    db.session.commit()

    if new_name != old_name:
        log_event(
            "role_renamed",
            actor=g.user,
            before={"role_id": role.id, "name": old_name},
            after={"role_id": role.id, "name": new_name},
        )
    if new_perms != old_perms:
        log_event(
            "role_permissions_changed",
            actor=g.user,
            before={"role_id": role.id, "name": role.name, "permissions": old_perms},
            after={"role_id": role.id, "name": role.name, "permissions": new_perms},
        )
    return jsonify(item=_serialize_role(role))


@bp.delete("/roles/<int:role_id>")
@admin_required
def delete_role(role_id):
    role = db.session.get(Role, role_id)
    if role is None:
        return jsonify(error="角色不存在"), 404
    if role.is_admin:
        return jsonify(error="管理员角色受保护，不可删除"), 400
    if StudyMember.query.filter_by(role_id=role.id).count() > 0:
        return jsonify(error="该角色正被研究成员使用，不能删除"), 409
    perms = _role_perm_keys(role.id)
    snapshot = {"role_id": role.id, "name": role.name, "permissions": perms}
    RolePermission.query.filter_by(role_id=role.id).delete()
    db.session.delete(role)
    db.session.commit()
    log_event("role_deleted", actor=g.user, before=snapshot)
    return jsonify(ok=True)


# ---------------------------------------------------------------- studies


def _serialize_admin_study(study):
    return {
        "id": study.id,
        "code": study.code,
        "name": study.name,
        "status": study.status,
        "created_at": iso_utc(study.created_at),
        "locked_at": iso_utc(study.locked_at),
        "member_count": StudyMember.query.filter_by(study_id=study.id).count(),
        "file_count": FileVersion.query.join(FileEntry, FileVersion.file_id == FileEntry.id)
        .filter(FileEntry.study_id == study.id)
        .count(),
    }


@bp.get("/studies")
@admin_required
def list_admin_studies():
    studies = Study.query.order_by(Study.created_at.desc(), Study.id.desc()).all()
    return jsonify(items=[_serialize_admin_study(s) for s in studies])


@bp.post("/studies")
@admin_required
def create_study():
    data = _json()
    code = str(data.get("code") or "").strip()
    name = str(data.get("name") or "").strip()
    if not code or len(code) > 64:
        return jsonify(error="研究代码必填，最长 64 字符"), 400
    if not name or len(name) > 128:
        return jsonify(error="研究名称必填，最长 128 字符"), 400
    if Study.query.filter_by(code=code).first() is not None:
        return jsonify(error="研究代码已存在"), 409
    if Study.query.filter_by(name=name).first() is not None:
        return jsonify(error="研究名称已存在"), 409
    study = Study(code=code, name=name, status="active", created_by=g.user.id)
    db.session.add(study)
    db.session.commit()
    log_event(
        "study_created",
        actor=g.user,
        study=study,
        after={"study_id": study.id, "code": study.code, "name": study.name, "status": study.status},
    )
    return jsonify(item=_serialize_admin_study(study)), 201


@bp.patch("/studies/<int:study_id>")
@admin_required
def update_study(study_id):
    study = db.session.get(Study, study_id)
    if study is None:
        return jsonify(error="研究不存在"), 404
    if study.status == "locked":
        return jsonify(error="研究已锁库，不可修改"), 409
    data = _json()
    if "name" not in data:
        return jsonify(error="缺少研究名称"), 400
    name = str(data.get("name") or "").strip()
    if not name or len(name) > 128:
        return jsonify(error="研究名称必填，最长 128 字符"), 400
    exists = Study.query.filter(Study.name == name, Study.id != study.id).first()
    if exists is not None:
        return jsonify(error="研究名称已存在"), 409
    old_name = study.name
    if old_name == name:
        return jsonify(item=_serialize_admin_study(study))
    study.name = name
    db.session.commit()
    log_event(
        "study_updated",
        actor=g.user,
        study=study,
        before={"study_id": study.id, "code": study.code, "name": old_name},
        after={"study_id": study.id, "code": study.code, "name": name},
    )
    return jsonify(item=_serialize_admin_study(study))


@bp.post("/studies/<int:study_id>/lock")
@admin_required
def lock_study(study_id):
    study = db.session.get(Study, study_id)
    if study is None:
        return jsonify(error="研究不存在"), 404
    if study.status == "locked":
        return jsonify(error="研究已锁库"), 409
    study.status = "locked"
    study.locked_at = utcnow()
    study.locked_by = g.user.id
    db.session.commit()
    log_event(
        "study_locked",
        actor=g.user,
        study=study,
        before={"study_id": study.id, "code": study.code, "status": "active"},
        after={"study_id": study.id, "code": study.code, "status": "locked"},
    )
    return jsonify(item=_serialize_admin_study(study))


@bp.get("/studies/<int:study_id>/members")
@admin_required
def list_members(study_id):
    study = db.session.get(Study, study_id)
    if study is None:
        return jsonify(error="研究不存在"), 404
    members = StudyMember.query.filter_by(study_id=study.id).all()
    items = []
    for member in members:
        user = db.session.get(User, member.user_id)
        role = db.session.get(Role, member.role_id)
        if user is None or role is None:
            continue
        items.append(
            {
                "user_id": user.id,
                "username": user.username,
                "display_name": user.display_name,
                "is_active": user.is_active,
                "role_id": role.id,
                "role_name": role.name,
                "added_at": iso_utc(member.created_at),
            }
        )
    items.sort(key=lambda x: x["user_id"])
    return jsonify(
        items=items,
        study={"id": study.id, "code": study.code, "name": study.name, "status": study.status},
    )


def _member_add_payload(user, role):
    return {
        "user_id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "role_id": role.id,
        "role_name": role.name,
    }


@bp.post("/studies/<int:study_id>/members")
@admin_required
def add_member(study_id):
    study = db.session.get(Study, study_id)
    if study is None:
        return jsonify(error="研究不存在"), 404
    if study.status == "locked":
        return jsonify(error="研究已锁库，成员与角色已冻结"), 409
    data = _json()
    user = db.session.get(User, data.get("user_id")) if data.get("user_id") is not None else None
    if user is None:
        return jsonify(error="用户不存在"), 404
    if not user.is_active:
        return jsonify(error="该账号已被禁用，不能加入研究"), 400
    role = db.session.get(Role, data.get("role_id")) if data.get("role_id") is not None else None
    if role is None:
        return jsonify(error="角色不存在"), 404
    if role.is_admin:
        return jsonify(error="管理员角色不能作为研究内角色"), 400
    if StudyMember.query.filter_by(study_id=study.id, user_id=user.id).first() is not None:
        return jsonify(error="该用户已是该研究成员，一项研究只能有一个角色"), 409
    member = StudyMember(study_id=study.id, user_id=user.id, role_id=role.id)
    db.session.add(member)
    db.session.commit()
    log_event(
        "study_member_added",
        actor=g.user,
        study=study,
        after=_member_add_payload(user, role),
    )
    return jsonify(item=_member_add_payload(user, role)), 201


@bp.patch("/studies/<int:study_id>/members/<int:user_id>")
@admin_required
def update_member(study_id, user_id):
    study = db.session.get(Study, study_id)
    if study is None:
        return jsonify(error="研究不存在"), 404
    if study.status == "locked":
        return jsonify(error="研究已锁库，成员与角色已冻结"), 409
    member = StudyMember.query.filter_by(study_id=study.id, user_id=user_id).first()
    if member is None:
        return jsonify(error="成员不存在"), 404
    data = _json()
    role = db.session.get(Role, data.get("role_id")) if data.get("role_id") is not None else None
    if role is None:
        return jsonify(error="角色不存在"), 404
    if role.is_admin:
        return jsonify(error="管理员角色不能作为研究内角色"), 400
    user = db.session.get(User, user_id)
    old_role = db.session.get(Role, member.role_id)
    if old_role is not None and old_role.id == role.id:
        return jsonify(item=_member_add_payload(user, role))
    member.role_id = role.id
    db.session.commit()
    log_event(
        "study_member_role_changed",
        actor=g.user,
        study=study,
        before={
            "user_id": user.id,
            "username": user.username,
            "role_id": old_role.id if old_role else None,
            "role_name": old_role.name if old_role else None,
        },
        after=_member_add_payload(user, role),
    )
    return jsonify(item=_member_add_payload(user, role))


@bp.delete("/studies/<int:study_id>/members/<int:user_id>")
@admin_required
def remove_member(study_id, user_id):
    study = db.session.get(Study, study_id)
    if study is None:
        return jsonify(error="研究不存在"), 404
    if study.status == "locked":
        return jsonify(error="研究已锁库，成员与角色已冻结"), 409
    member = StudyMember.query.filter_by(study_id=study.id, user_id=user_id).first()
    if member is None:
        return jsonify(error="成员不存在"), 404
    user = db.session.get(User, user_id)
    role = db.session.get(Role, member.role_id)
    snapshot = {
        "user_id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "role_id": role.id if role else None,
        "role_name": role.name if role else None,
    }
    db.session.delete(member)
    db.session.commit()
    log_event("study_member_removed", actor=g.user, study=study, before=snapshot)
    return jsonify(ok=True)


# ---------------------------------------------------------------- audit & alerts


@bp.get("/audit")
@admin_required
def audit_list():
    try:
        query = apply_common_filters(AuditEvent.query, request.args)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(paginate_events(query, request.args))


@bp.get("/alerts")
@admin_required
def alerts_list():
    query = AuditEvent.query.filter(
        AuditEvent.event_type == "download_failed",
        AuditEvent.reason == "checksum_mismatch",
    )
    try:
        query = apply_common_filters(query, request.args)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(paginate_events(query, request.args))
