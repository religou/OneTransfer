import hashlib
import os
from uuid import uuid4

from flask import Blueprint, current_app, g, jsonify, request, send_file

from ..audit import log_event
from ..auth import auth_required, get_membership, role_perm_set
from ..db import db
from ..models import FileEntry, FileVersion, Study
from ..permissions import CHANNELS, CHANNEL_DOWNLOAD, CHANNEL_MENU, CHANNEL_UPLOAD
from ..storage import sha256_of_file, storage_abs

bp = Blueprint("files", __name__, url_prefix="/api")

CHUNK_SIZE = 1024 * 1024
MULTIPART_OVERHEAD = 1024 * 1024


def _clean_filename(raw):
    if not raw:
        return None
    name = str(raw).replace("\\", "/").split("/")[-1].strip()
    if not name or len(name) > 255 or "\x00" in name:
        return None
    return name


def _version_payload(version):
    return {
        "id": version.id,
        "version_no": version.version_no,
        "size_bytes": version.size_bytes,
        "sha256": version.sha256,
        "remark": version.remark,
        "uploader_username": version.uploader_username,
        "uploader_name": version.uploader_name,
        "uploaded_at": version.uploaded_at.isoformat() + "Z",
    }


@bp.post("/studies/<int:study_id>/channels/<channel>/files")
@auth_required
def upload_file(study_id, channel):
    if channel not in CHANNELS:
        return jsonify(error="通道不存在"), 404
    study = db.session.get(Study, study_id)
    if study is None:
        return jsonify(error="研究不存在"), 404
    member = get_membership(g.user.id, study.id)
    if member is None:
        return jsonify(error="无权访问该研究"), 403
    perms = role_perm_set(member.role_id)
    if CHANNEL_MENU[channel] not in perms or CHANNEL_UPLOAD[channel] not in perms:
        return jsonify(error="无权上传该通道文件"), 403
    if study.status == "locked":
        log_event(
            "upload_failed",
            "failed",
            actor=g.user,
            study=study,
            channel=channel,
            file_name=_clean_filename(request.files.get("file").filename)
            if request.files.get("file")
            else None,
            reason="study_locked",
            detail="研究已锁库，禁止上传",
        )
        return jsonify(error="研究已锁库，禁止上传"), 409

    max_bytes = current_app.config["MAX_UPLOAD_BYTES"]
    if request.content_length is not None and request.content_length > max_bytes + MULTIPART_OVERHEAD:
        log_event(
            "upload_failed",
            "failed",
            actor=g.user,
            study=study,
            channel=channel,
            reason="too_large",
            detail=f"请求体超过大小限制（单文件上限 {max_bytes} 字节）",
        )
        return jsonify(error=f"文件超过大小上限（{max_bytes} 字节）"), 413

    upload = request.files.get("file")
    if upload is None:
        log_event(
            "upload_failed",
            "failed",
            actor=g.user,
            study=study,
            channel=channel,
            reason="missing_file",
            detail="请求中未包含文件",
        )
        return jsonify(error="请选择要上传的文件"), 400
    name = _clean_filename(upload.filename)
    if name is None:
        log_event(
            "upload_failed",
            "failed",
            actor=g.user,
            study=study,
            channel=channel,
            reason="invalid_filename",
            detail="文件名无效",
        )
        return jsonify(error="文件名无效"), 400
    remark = str(request.form.get("remark") or "").strip()
    if len(remark) > 500:
        log_event(
            "upload_failed",
            "failed",
            actor=g.user,
            study=study,
            channel=channel,
            file_name=name,
            reason="invalid_remark",
            detail="备注超过 500 字符",
        )
        return jsonify(error="备注最长 500 字符"), 400

    tmp_dir = os.path.join(current_app.config["STORAGE_DIR"], "tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    tmp_path = os.path.join(tmp_dir, uuid4().hex)
    digest = hashlib.sha256()
    size = 0
    too_large = False
    try:
        with open(tmp_path, "wb") as out:
            while True:
                chunk = upload.stream.read(CHUNK_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    too_large = True
                    break
                digest.update(chunk)
                out.write(chunk)
    except OSError:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        log_event(
            "upload_failed",
            "failed",
            actor=g.user,
            study=study,
            channel=channel,
            file_name=name,
            reason="io_error",
            detail="写入临时文件失败",
        )
        return jsonify(error="保存文件失败"), 500

    if too_large:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        log_event(
            "upload_failed",
            "failed",
            actor=g.user,
            study=study,
            channel=channel,
            file_name=name,
            reason="too_large",
            detail=f"文件超过大小上限（{max_bytes} 字节）",
        )
        return jsonify(error=f"文件超过大小上限（{max_bytes} 字节）"), 413

    final_path = None
    try:
        file_entry = (
            FileEntry.query.filter_by(study_id=study.id, channel=channel, name=name)
            .with_for_update()
            .first()
        )
        if file_entry is None:
            file_entry = FileEntry(study_id=study.id, channel=channel, name=name)
            db.session.add(file_entry)
            db.session.flush()
        max_no = (
            db.session.query(db.func.max(FileVersion.version_no))
            .filter(FileVersion.file_id == file_entry.id)
            .scalar()
            or 0
        )
        version_no = max_no + 1
        rel_path = f"{study.id}/{channel}/{uuid4().hex}"
        final_path = storage_abs(rel_path)
        os.makedirs(os.path.dirname(final_path), exist_ok=True)
        os.replace(tmp_path, final_path)
        version = FileVersion(
            file_id=file_entry.id,
            version_no=version_no,
            size_bytes=size,
            sha256=digest.hexdigest(),
            storage_path=rel_path,
            remark=remark or None,
            uploaded_by=g.user.id,
            uploader_username=g.user.username,
            uploader_name=g.user.display_name,
        )
        db.session.add(version)
        db.session.commit()
    except Exception:
        db.session.rollback()
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        if final_path and os.path.exists(final_path):
            os.remove(final_path)
        log_event(
            "upload_failed",
            "failed",
            actor=g.user,
            study=study,
            channel=channel,
            file_name=name,
            reason="server_error",
            detail="保存文件版本失败",
        )
        return jsonify(error="保存文件失败"), 500

    log_event(
        "upload_success",
        "success",
        actor=g.user,
        study=study,
        channel=channel,
        file_name=name,
        version_no=version.version_no,
        checksum=version.sha256,
    )
    return jsonify(item=_version_payload(version), file_name=name), 201


@bp.get("/file-versions/<int:version_id>/download")
@auth_required
def download_version(version_id):
    version = db.session.get(FileVersion, version_id)
    if version is None:
        return jsonify(error="文件版本不存在"), 404
    file_entry = db.session.get(FileEntry, version.file_id)
    if file_entry is None:
        return jsonify(error="文件不存在"), 404
    study = db.session.get(Study, file_entry.study_id)
    if study is None:
        return jsonify(error="研究不存在"), 404
    member = get_membership(g.user.id, study.id)
    if member is None:
        return jsonify(error="无权访问该研究"), 403
    perms = role_perm_set(member.role_id)
    channel = file_entry.channel
    if CHANNEL_MENU[channel] not in perms or CHANNEL_DOWNLOAD[channel] not in perms:
        return jsonify(error="无权下载该通道文件"), 403

    abs_path = storage_abs(version.storage_path)
    actual = sha256_of_file(abs_path)
    if actual is None or actual != version.sha256:
        log_event(
            "download_failed",
            "failed",
            actor=g.user,
            study=study,
            channel=channel,
            file_name=file_entry.name,
            version_no=version.version_no,
            checksum=version.sha256,
            reason="checksum_mismatch",
            detail=f"存储文件校验码不一致，实际值：{actual or '文件缺失'}",
        )
        return jsonify(error="文件校验失败，已拒绝下载，并已通知管理员"), 409

    log_event(
        "download_success",
        "success",
        actor=g.user,
        study=study,
        channel=channel,
        file_name=file_entry.name,
        version_no=version.version_no,
        checksum=actual,
    )
    return send_file(
        abs_path,
        as_attachment=True,
        download_name=file_entry.name,
        mimetype="application/octet-stream",
    )
