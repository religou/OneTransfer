from flask import Blueprint, g, jsonify, request

from ..audit import apply_common_filters, iso_utc, paginate_events
from ..auth import auth_required, get_membership, role_perm_set
from ..db import db
from ..models import AuditEvent, FileEntry, FileVersion, Role, Study, StudyMember
from ..permissions import (
    CHANNELS,
    CHANNEL_DOWNLOAD,
    CHANNEL_MENU,
    CHANNEL_UPLOAD,
    MENU_STUDY_LIST,
    TRANSFER_EVENT_TYPES,
)

bp = Blueprint("study", __name__, url_prefix="/api")


def _study_payload(study, *, role=None, perms=None, can_enter=True):
    perms = sorted(perms or [])
    return {
        "id": study.id,
        "code": study.code,
        "name": study.name,
        "status": study.status,
        "created_at": iso_utc(study.created_at),
        "locked_at": iso_utc(study.locked_at),
        "role": role,
        "can_enter": can_enter,
        "menus": [p for p in perms if p.startswith("menu:")],
        "actions": [p for p in perms if p.startswith("action:")],
    }


@bp.get("/studies")
@auth_required
def list_my_studies():
    if g.user.is_admin:
        studies = Study.query.order_by(Study.created_at.desc(), Study.id.desc()).all()
        return jsonify(
            is_admin=True,
            items=[_study_payload(s, role=None, perms=[], can_enter=False) for s in studies],
        )
    members = StudyMember.query.filter_by(user_id=g.user.id).all()
    items = []
    for member in members:
        study = db.session.get(Study, member.study_id)
        role = db.session.get(Role, member.role_id)
        if study is None or role is None:
            continue
        perms = role_perm_set(role.id)
        if MENU_STUDY_LIST not in perms:
            continue
        items.append(
            _study_payload(
                study,
                role={"id": role.id, "name": role.name},
                perms=perms,
                can_enter=True,
            )
        )
    items.sort(key=lambda s: s["created_at"] or "", reverse=True)
    return jsonify(is_admin=False, items=items)


@bp.get("/studies/<int:study_id>")
@auth_required
def get_study(study_id):
    study = db.session.get(Study, study_id)
    if study is None:
        return jsonify(error="研究不存在"), 404
    member = get_membership(g.user.id, study.id)
    if member is None:
        return jsonify(error="无权访问该研究"), 403
    role = db.session.get(Role, member.role_id)
    perms = role_perm_set(member.role_id)
    if MENU_STUDY_LIST not in perms:
        return jsonify(error="无权访问该研究"), 403
    return jsonify(
        item=_study_payload(
            study,
            role={"id": role.id, "name": role.name} if role else None,
            perms=perms,
            can_enter=True,
        )
    )


def _channel_context(study_id, channel):
    if channel not in CHANNELS:
        return None, None, None, (jsonify(error="通道不存在"), 404)
    study = db.session.get(Study, study_id)
    if study is None:
        return None, None, None, (jsonify(error="研究不存在"), 404)
    member = get_membership(g.user.id, study.id)
    if member is None:
        return None, None, None, (jsonify(error="无权访问该研究"), 403)
    perms = role_perm_set(member.role_id)
    if CHANNEL_MENU[channel] not in perms:
        return None, None, None, (jsonify(error="无权访问该通道"), 403)
    return study, member, perms, None


def _version_payload(version):
    return {
        "id": version.id,
        "version_no": version.version_no,
        "size_bytes": version.size_bytes,
        "sha256": version.sha256,
        "remark": version.remark,
        "uploader_username": version.uploader_username,
        "uploader_name": version.uploader_name,
        "uploaded_at": iso_utc(version.uploaded_at),
    }


@bp.get("/studies/<int:study_id>/channels/<channel>/files")
@auth_required
def list_channel_files(study_id, channel):
    study, _member, perms, error = _channel_context(study_id, channel)
    if error is not None:
        return error
    file_entries = FileEntry.query.filter_by(study_id=study.id, channel=channel).all()
    versions = (
        FileVersion.query.join(FileEntry, FileVersion.file_id == FileEntry.id)
        .filter(FileEntry.study_id == study.id, FileEntry.channel == channel)
        .all()
    )
    grouped = {}
    for version in versions:
        grouped.setdefault(version.file_id, []).append(version)
    rows = []
    for entry in file_entries:
        vs = sorted(grouped.get(entry.id, []), key=lambda v: v.version_no, reverse=True)
        if not vs:
            continue
        rows.append((entry, vs))
    rows.sort(key=lambda pair: pair[1][0].uploaded_at, reverse=True)
    files = []
    for entry, vs in rows:
        payloads = [_version_payload(v) for v in vs]
        files.append(
            {
                "id": entry.id,
                "name": entry.name,
                "latest": payloads[0],
                "versions": payloads,
            }
        )
    return jsonify(
        study={
            "id": study.id,
            "code": study.code,
            "name": study.name,
            "status": study.status,
            "locked_at": iso_utc(study.locked_at),
        },
        channel=channel,
        can_upload=(CHANNEL_UPLOAD[channel] in perms and study.status == "active"),
        can_download=(CHANNEL_DOWNLOAD[channel] in perms),
        files=files,
    )


@bp.get("/studies/<int:study_id>/channels/<channel>/records")
@auth_required
def list_channel_records(study_id, channel):
    study, _member, _perms, error = _channel_context(study_id, channel)
    if error is not None:
        return error
    query = AuditEvent.query.filter(
        AuditEvent.study_id == study.id,
        AuditEvent.channel == channel,
        AuditEvent.event_type.in_(TRANSFER_EVENT_TYPES),
    )
    action = (request.args.get("action") or "").strip()
    if action in ("upload", "download"):
        query = query.filter(AuditEvent.event_type.like(f"{action}_%"))
    elif action:
        return jsonify(error="操作类型筛选无效"), 400
    result = (request.args.get("result") or "").strip()
    if result in ("success", "failed"):
        query = query.filter(AuditEvent.result == result)
    elif result:
        return jsonify(error="结果筛选无效"), 400
    try:
        query = apply_common_filters(query, request.args)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(paginate_events(query, request.args))
