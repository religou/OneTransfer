import json
from datetime import datetime, timezone

from flask import current_app, has_request_context, request

from .db import db
from .models import AuditEvent, utcnow


def iso_utc(dt):
    if dt is None:
        return None
    return dt.isoformat() + "Z"


def get_client_ip():
    remote = request.remote_addr if has_request_context() else None
    hops = current_app.config.get("TRUSTED_PROXY_HOPS", 0)
    if hops > 0 and has_request_context():
        forwarded = request.headers.get("X-Forwarded-For", "")
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if parts:
            return parts[-hops] if len(parts) >= hops else parts[0]
        real_ip = request.headers.get("X-Real-IP", "").strip()
        if real_ip:
            return real_ip
    return remote


def log_event(
    event_type,
    result="success",
    *,
    actor=None,
    actor_user_id=None,
    actor_username=None,
    actor_name=None,
    study=None,
    channel=None,
    file_name=None,
    version_no=None,
    checksum=None,
    reason=None,
    detail=None,
    before=None,
    after=None,
    commit=True,
):
    if actor is not None:
        actor_user_id = actor.id
        actor_username = actor.username
        actor_name = actor.display_name
    ev = AuditEvent(
        event_type=event_type,
        result=result,
        reason=reason,
        detail=detail,
        study_id=study.id if study is not None else None,
        study_code=study.code if study is not None else None,
        channel=channel,
        actor_user_id=actor_user_id,
        actor_username=actor_username,
        actor_name=actor_name,
        ip=get_client_ip(),
        file_name=file_name,
        version_no=version_no,
        checksum=checksum,
        before_value=json.dumps(before, ensure_ascii=False) if before is not None else None,
        after_value=json.dumps(after, ensure_ascii=False) if after is not None else None,
        created_at=utcnow(),
    )
    db.session.add(ev)
    if commit:
        db.session.commit()
    return ev


def _loads(raw):
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return raw


def serialize_event(ev):
    return {
        "id": ev.id,
        "created_at": iso_utc(ev.created_at),
        "event_type": ev.event_type,
        "result": ev.result,
        "reason": ev.reason,
        "detail": ev.detail,
        "study_code": ev.study_code,
        "channel": ev.channel,
        "actor_username": ev.actor_username,
        "actor_name": ev.actor_name,
        "ip": ev.ip,
        "file_name": ev.file_name,
        "version_no": ev.version_no,
        "checksum": ev.checksum,
        "before": _loads(ev.before_value),
        "after": _loads(ev.after_value),
    }


def parse_datetime_param(raw, *, end_of_day=False):
    if not raw:
        return None
    value = raw.strip()
    try:
        if len(value) == 10:
            dt = datetime.strptime(value, "%Y-%m-%d")
            if end_of_day:
                dt = dt.replace(hour=23, minute=59, second=59)
        else:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    except ValueError:
        raise ValueError(f"时间格式错误：{raw}")
    return dt


def paginate_events(query, args):
    try:
        page = max(1, int(args.get("page", 1)))
        page_size = int(args.get("page_size", 20))
    except ValueError:
        page = 1
        page_size = 20
    page_size = min(max(page_size, 1), 100)
    total = query.count()
    items = (
        query.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "items": [serialize_event(e) for e in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def apply_common_filters(query, args):
    study_code = (args.get("study_code") or "").strip()
    if study_code:
        query = query.filter(AuditEvent.study_code == study_code)
    operator = (args.get("operator") or "").strip()
    if operator:
        like = f"%{operator}%"
        query = query.filter(
            db.or_(AuditEvent.actor_username.like(like), AuditEvent.actor_name.like(like))
        )
    ip = (args.get("ip") or "").strip()
    if ip:
        query = query.filter(AuditEvent.ip == ip)
    start = parse_datetime_param(args.get("start"))
    if start is not None:
        query = query.filter(AuditEvent.created_at >= start)
    end = parse_datetime_param(args.get("end"), end_of_day=True)
    if end is not None:
        query = query.filter(AuditEvent.created_at <= end)
    return query
