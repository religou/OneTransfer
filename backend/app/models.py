from datetime import datetime, timezone

from sqlalchemy import event
from werkzeug.security import check_password_hash, generate_password_hash

from .db import db


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    display_name = db.Column(db.String(128), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    is_admin = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Role(db.Model):
    __tablename__ = "roles"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    is_admin = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class RolePermission(db.Model):
    __tablename__ = "role_permissions"
    id = db.Column(db.Integer, primary_key=True)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=False, index=True)
    perm_key = db.Column(db.String(64), nullable=False)
    __table_args__ = (db.UniqueConstraint("role_id", "perm_key", name="uq_role_perm"),)


class Study(db.Model):
    __tablename__ = "studies"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(64), unique=True, nullable=False)
    name = db.Column(db.String(128), unique=True, nullable=False)
    status = db.Column(db.String(16), nullable=False, default="active")
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    locked_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    locked_at = db.Column(db.DateTime, nullable=True)


class StudyMember(db.Model):
    __tablename__ = "study_members"
    id = db.Column(db.Integer, primary_key=True)
    study_id = db.Column(db.Integer, db.ForeignKey("studies.id"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    __table_args__ = (db.UniqueConstraint("study_id", "user_id", name="uq_study_member"),)


class FileEntry(db.Model):
    __tablename__ = "files"
    id = db.Column(db.Integer, primary_key=True)
    study_id = db.Column(db.Integer, db.ForeignKey("studies.id"), nullable=False, index=True)
    channel = db.Column(db.String(8), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    __table_args__ = (db.UniqueConstraint("study_id", "channel", "name", name="uq_channel_file_name"),)


class FileVersion(db.Model):
    # 每行是一次上传形成的一条文件记录（见 docs/adr/0008）。表名与 version_no 列为兼容既有表结构而保留：
    # version_no 只是同名文件在 files 表分组下的内部序号，用于满足唯一约束，不对外暴露。
    __tablename__ = "file_versions"
    id = db.Column(db.Integer, primary_key=True)
    file_id = db.Column(db.Integer, db.ForeignKey("files.id"), nullable=False, index=True)
    version_no = db.Column(db.Integer, nullable=False)
    size_bytes = db.Column(db.BigInteger, nullable=False)
    sha256 = db.Column(db.String(64), nullable=False)
    storage_path = db.Column(db.String(512), nullable=False)
    remark = db.Column(db.String(500), nullable=True)
    uploaded_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    uploader_username = db.Column(db.String(64), nullable=False)
    uploader_name = db.Column(db.String(128), nullable=False)
    uploaded_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    __table_args__ = (db.UniqueConstraint("file_id", "version_no", name="uq_file_version"),)


class AuditEvent(db.Model):
    __tablename__ = "audit_events"
    id = db.Column(db.Integer, primary_key=True)
    event_type = db.Column(db.String(64), nullable=False, index=True)
    result = db.Column(db.String(16), nullable=False, default="success")
    reason = db.Column(db.String(128), nullable=True)
    detail = db.Column(db.Text, nullable=True)
    study_id = db.Column(db.Integer, db.ForeignKey("studies.id"), nullable=True, index=True)
    study_code = db.Column(db.String(64), nullable=True, index=True)
    channel = db.Column(db.String(8), nullable=True)
    actor_user_id = db.Column(db.Integer, nullable=True)
    actor_username = db.Column(db.String(64), nullable=True, index=True)
    actor_name = db.Column(db.String(128), nullable=True)
    ip = db.Column(db.String(64), nullable=True, index=True)
    file_name = db.Column(db.String(255), nullable=True)
    # 历史事件留存的版本号；去掉文件版本概念后不再写入、不再对外返回，列保留以兼容既有表结构。
    version_no = db.Column(db.Integer, nullable=True)
    checksum = db.Column(db.String(64), nullable=True)
    before_value = db.Column(db.Text, nullable=True)
    after_value = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)


@event.listens_for(AuditEvent, "before_update")
def _audit_no_update(mapper, connection, target):
    raise RuntimeError("审计账本只追加，不允许修改")


@event.listens_for(AuditEvent, "before_delete")
def _audit_no_delete(mapper, connection, target):
    raise RuntimeError("审计账本只追加，不允许删除")


class AppSession(db.Model):
    __tablename__ = "sessions"
    id = db.Column(db.Integer, primary_key=True)
    token = db.Column(db.String(128), unique=True, nullable=False)
    csrf_token = db.Column(db.String(64), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    last_seen_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    revoked = db.Column(db.Boolean, nullable=False, default=False)
