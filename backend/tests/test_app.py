import hashlib
import io
from datetime import timedelta

import pytest

from app import create_app
from app.config import Config
from app.db import db
from app.models import AppSession, FileVersion, utcnow

PASSWORD = "Passw0rd!"


@pytest.fixture()
def app(tmp_path):
    class TestConfig(Config):
        TESTING = True
        SECRET_KEY = "test-secret"
        DATABASE_URL = f"sqlite:///{tmp_path / 'test.db'}"
        STORAGE_DIR = str(tmp_path / "storage")
        FRONTEND_DIST = str(tmp_path / "dist")
        MAX_UPLOAD_BYTES = 1024 * 1024
        TRUSTED_PROXY_HOPS = 0
        COOKIE_SECURE = False
        BOOTSTRAP_ADMIN_USERNAME = "admin"
        BOOTSTRAP_ADMIN_PASSWORD = "Admin12345"
        BOOTSTRAP_ADMIN_NAME = "系统管理员"

    return create_app(TestConfig)


class WebSession:
    def __init__(self, app, username, password=PASSWORD):
        self.client = app.test_client()
        self.csrf = None
        resp = self.client.post("/api/auth/login", json={"username": username, "password": password})
        assert resp.status_code == 200, resp.get_json()
        self.csrf = resp.get_json()["csrf_token"]

    def get(self, path, **kwargs):
        return self.client.get(path, **kwargs)

    def post(self, path, **kwargs):
        headers = dict(kwargs.pop("headers", None) or {})
        headers["X-CSRF-Token"] = self.csrf
        return self.client.post(path, headers=headers, **kwargs)

    def patch(self, path, **kwargs):
        headers = dict(kwargs.pop("headers", None) or {})
        headers["X-CSRF-Token"] = self.csrf
        return self.client.patch(path, headers=headers, **kwargs)

    def delete(self, path, **kwargs):
        headers = dict(kwargs.pop("headers", None) or {})
        headers["X-CSRF-Token"] = self.csrf
        return self.client.delete(path, headers=headers, **kwargs)


@pytest.fixture()
def admin(app):
    return WebSession(app, "admin", "Admin12345")


def _roles(admin):
    items = admin.get("/api/admin/roles").get_json()["items"]
    return {r["name"]: r for r in items}


def _create_user(admin, username, display_name):
    resp = admin.post(
        "/api/admin/users",
        json={"username": username, "display_name": display_name, "password": PASSWORD},
    )
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()["item"]


def _create_study(admin, code="STUDY-001", name="研究一"):
    resp = admin.post("/api/admin/studies", json={"code": code, "name": name})
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()["item"]


def _setup_team(app, admin):
    roles = _roles(admin)
    users = {}
    for username, name in [
        ("dm1", "数据管理员"),
        ("prog1", "程序员"),
        ("stat1", "统计师"),
        ("rand1", "随机员"),
        ("other1", "局外人"),
    ]:
        users[username] = _create_user(admin, username, name)
    study = _create_study(admin)
    mapping = {
        "dm1": "数据管理人员",
        "prog1": "编程人员",
        "stat1": "统计人员",
        "rand1": "随机人员",
    }
    for username, role_name in mapping.items():
        resp = admin.post(
            f"/api/admin/studies/{study['id']}/members",
            json={"user_id": users[username]["id"], "role_id": roles[role_name]["id"]},
        )
        assert resp.status_code == 201, resp.get_json()
    sessions = {username: WebSession(app, username) for username in users}
    return roles, users, study, sessions


def _upload(session, study_id, channel, filename, content, remark=""):
    data = {"file": (io.BytesIO(content), filename)}
    if remark:
        data["remark"] = remark
    return session.post(
        f"/api/studies/{study_id}/channels/{channel}/files",
        data=data,
        content_type="multipart/form-data",
    )


def test_login_session_and_csrf(app, admin):
    anon = app.test_client()
    assert anon.get("/api/auth/me").status_code == 401
    bad = anon.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert bad.status_code == 401

    me = admin.get("/api/auth/me").get_json()
    assert me["user"]["is_admin"] is True
    assert me["csrf_token"] == admin.csrf

    no_csrf = admin.client.post("/api/auth/logout")
    assert no_csrf.status_code == 403

    # expire session by idle timeout
    with app.app_context():
        sess = AppSession.query.first()
        sess.last_seen_at = utcnow() - timedelta(minutes=31)
        db.session.commit()
    assert admin.get("/api/auth/me").status_code == 401


def test_same_name_uploads_download_and_checksum(app, admin):
    roles, users, study, sessions = _setup_team(app, admin)
    sid = study["id"]
    dm = sessions["dm1"]
    prog = sessions["prog1"]
    stat = sessions["stat1"]

    content_first = b"subject,value\nS01,10\n"
    resp = _upload(dm, sid, "dm", "data.csv", content_first, "first")
    assert resp.status_code == 201, resp.get_json()
    first = resp.get_json()["item"]
    assert first["name"] == "data.csv"
    assert first["sha256"] == hashlib.sha256(content_first).hexdigest()
    assert "version_no" not in first

    # same name uploads again: kept as a separate file record, nothing overwritten
    content_second = b"subject,value\nS01,20\n"
    resp = _upload(dm, sid, "dm", "data.csv", content_second)
    assert resp.status_code == 201
    second = resp.get_json()["item"]
    assert second["id"] != first["id"]
    assert second["sha256"] == hashlib.sha256(content_second).hexdigest()

    files = prog.get(f"/api/studies/{sid}/channels/dm/files").get_json()
    assert files["can_upload"] is False
    assert files["can_download"] is True
    assert [f["id"] for f in files["files"]] == [second["id"], first["id"]]
    assert all(f["name"] == "data.csv" for f in files["files"])
    assert all("version_no" not in f and "versions" not in f and "latest" not in f for f in files["files"])

    admin_studies = admin.get("/api/admin/studies").get_json()["items"]
    assert next(s for s in admin_studies if s["id"] == sid)["file_count"] == 2

    assert _upload(prog, sid, "dm", "x.csv", b"x").status_code == 403
    assert prog.get(f"/api/studies/{sid}/channels/random/files").status_code == 403

    dl = stat.get(f"/api/file-versions/{first['id']}/download")
    assert dl.status_code == 200
    assert dl.data == content_first
    dl.close()

    # checksum mismatch blocks download and raises alert
    with app.app_context():
        record = db.session.get(FileVersion, first["id"])
        with open(f"{app.config['STORAGE_DIR']}/{record.storage_path}", "wb") as handle:
            handle.write(b"tampered")
    blocked = prog.get(f"/api/file-versions/{first['id']}/download")
    assert blocked.status_code == 409
    alerts = admin.get("/api/admin/alerts").get_json()
    assert alerts["total"] == 1
    assert alerts["items"][0]["event_type"] == "download_failed"
    assert alerts["items"][0]["reason"] == "checksum_mismatch"
    assert alerts["items"][0]["file_name"] == "data.csv"

    # the other same-name file is untouched and still downloads
    ok = prog.get(f"/api/file-versions/{second['id']}/download")
    assert ok.status_code == 200
    assert ok.data == content_second
    ok.close()

    audit = admin.get("/api/admin/audit").get_json()
    types = {item["event_type"] for item in audit["items"]}
    assert {"upload_success", "download_success", "download_failed"} <= types
    assert all("version_no" not in item for item in audit["items"])


def test_channel_isolation_and_records(app, admin):
    roles, users, study, sessions = _setup_team(app, admin)
    sid = study["id"]
    dm = sessions["dm1"]
    prog = sessions["prog1"]
    stat = sessions["stat1"]
    rand = sessions["rand1"]
    other = sessions["other1"]

    assert _upload(dm, sid, "dm", "dm.csv", b"dm-data").status_code == 201
    assert _upload(rand, sid, "random", "rand.csv", b"rand-data").status_code == 201
    assert _upload(dm, sid, "random", "x.csv", b"x").status_code == 403
    assert _upload(rand, sid, "dm", "x.csv", b"x").status_code == 403

    dm_files = stat.get(f"/api/studies/{sid}/channels/dm/files").get_json()
    assert len(dm_files["files"]) == 1
    rand_files = stat.get(f"/api/studies/{sid}/channels/random/files").get_json()
    assert len(rand_files["files"]) == 1
    assert other.get(f"/api/studies/{sid}/channels/dm/files").status_code == 403
    assert other.get("/api/studies").get_json()["items"] == []

    dm_records = prog.get(f"/api/studies/{sid}/channels/dm/records").get_json()
    assert dm_records["total"] >= 1
    assert all(item["channel"] == "dm" for item in dm_records["items"])
    assert "rand.csv" not in [item["file_name"] for item in dm_records["items"]]

    rand_records = rand.get(f"/api/studies/{sid}/channels/random/records").get_json()
    assert rand_records["total"] >= 1
    assert all(item["channel"] == "random" for item in rand_records["items"])
    assert prog.get(f"/api/studies/{sid}/channels/random/records").status_code == 403

    # channel records never include platform events
    events = {item["event_type"] for item in dm_records["items"]}
    assert events <= {"upload_success", "upload_failed", "download_success", "download_failed"}


def test_study_lock_and_name_rules(app, admin):
    roles, users, study, sessions = _setup_team(app, admin)
    sid = study["id"]
    dm = sessions["dm1"]
    prog = sessions["prog1"]

    resp = _upload(dm, sid, "dm", "a.csv", b"aaa")
    vid = resp.get_json()["item"]["id"]

    _create_study(admin, "STUDY-002", "研究二")
    dup_code = admin.post("/api/admin/studies", json={"code": "STUDY-001", "name": "新名字"})
    assert dup_code.status_code == 409
    dup_name = admin.post("/api/admin/studies", json={"code": "STUDY-003", "name": "研究一"})
    assert dup_name.status_code == 409
    rename = admin.patch(f"/api/admin/studies/{sid}", json={"name": "研究一改名"})
    assert rename.status_code == 200
    rename_dup = admin.patch(f"/api/admin/studies/{sid}", json={"name": "研究二"})
    assert rename_dup.status_code == 409

    locked = admin.post(f"/api/admin/studies/{sid}/lock")
    assert locked.status_code == 200
    assert locked.get_json()["item"]["status"] == "locked"
    assert admin.post(f"/api/admin/studies/{sid}/lock").status_code == 409
    assert admin.patch(f"/api/admin/studies/{sid}", json={"name": "再来"}).status_code == 409

    failed = _upload(dm, sid, "dm", "a.csv", b"bbb")
    assert failed.status_code == 409
    log = admin.get(f"/api/admin/audit?study_code=STUDY-001").get_json()
    assert any(
        item["event_type"] == "upload_failed" and item["reason"] == "study_locked"
        for item in log["items"]
    )

    still = prog.get(f"/api/file-versions/{vid}/download")
    assert still.status_code == 200
    assert still.data == b"aaa"
    still.close()

    # locked study freezes members
    resp = admin.post(
        f"/api/admin/studies/{sid}/members",
        json={"user_id": users["other1"]["id"], "role_id": roles["编程人员"]["id"]},
    )
    assert resp.status_code == 409


def test_roles_permissions_and_membership_rules(app, admin):
    roles, users, study, sessions = _setup_team(app, admin)
    sid = study["id"]
    prog = sessions["prog1"]

    # one role per study
    resp = admin.post(
        f"/api/admin/studies/{sid}/members",
        json={"user_id": users["prog1"]["id"], "role_id": roles["统计人员"]["id"]},
    )
    assert resp.status_code == 409
    # admin role cannot be a study role
    resp = admin.post(
        f"/api/admin/studies/{sid}/members",
        json={"user_id": users["other1"]["id"], "role_id": roles["管理员"]["id"]},
    )
    assert resp.status_code == 400

    # admin role protected
    admin_role_id = roles["管理员"]["id"]
    assert admin.patch(f"/api/admin/roles/{admin_role_id}", json={"name": "超管"}).status_code == 400
    assert admin.delete(f"/api/admin/roles/{admin_role_id}").status_code == 400
    # role in use cannot be deleted
    assert admin.delete(f"/api/admin/roles/{roles['编程人员']['id']}").status_code == 409

    # create role, use it, delete blocked, delete free role ok
    created = admin.post(
        "/api/admin/roles",
        json={"name": "临时角色", "permissions": ["menu:study_list", "menu:dm"]},
    )
    assert created.status_code == 201
    new_role = created.get_json()["item"]
    assert admin.delete(f"/api/admin/roles/{new_role['id']}").status_code == 200

    # permission change takes effect: remove dm menu from programmer
    prog_role = roles["编程人员"]
    new_perms = [p for p in prog_role["permissions"] if p != "menu:dm"]
    resp = admin.patch(f"/api/admin/roles/{prog_role['id']}", json={"permissions": new_perms})
    assert resp.status_code == 200
    assert prog.get(f"/api/studies/{sid}/channels/dm/files").status_code == 403
    restored = admin.patch(
        f"/api/admin/roles/{prog_role['id']}", json={"permissions": prog_role["permissions"]}
    )
    assert restored.status_code == 200
    assert prog.get(f"/api/studies/{sid}/channels/dm/files").status_code == 200

    # membership role change and removal
    resp = admin.patch(
        f"/api/admin/studies/{sid}/members/{users['prog1']['id']}",
        json={"role_id": roles["统计人员"]["id"]},
    )
    assert resp.status_code == 200
    resp = admin.delete(f"/api/admin/studies/{sid}/members/{users['prog1']['id']}")
    assert resp.status_code == 200
    assert prog.get(f"/api/studies/{sid}/channels/dm/files").status_code == 403


def test_account_and_admin_protections(app, admin):
    roles = _roles(admin)
    user = _create_user(admin, "u1", "用户一")
    s = WebSession(app, "u1")
    assert s.get("/api/auth/me").status_code == 200

    # self admin demote / disable blocked
    me_id = admin.get("/api/auth/me").get_json()["user"]["id"]
    assert admin.post(f"/api/admin/users/{me_id}/admin-role", json={"is_admin": False}).status_code == 400
    assert admin.patch(f"/api/admin/users/{me_id}", json={"is_active": False}).status_code == 400

    # grant admin, then demote last admin fails for the other admin
    assert admin.post(f"/api/admin/users/{user['id']}/admin-role", json={"is_admin": True}).status_code == 200
    assert admin.post(f"/api/admin/users/{me_id}/admin-role", json={"is_admin": False}).status_code == 400

    # disable user revokes sessions and blocks login
    resp = admin.patch(f"/api/admin/users/{user['id']}", json={"is_active": False})
    assert resp.status_code == 200
    assert s.get("/api/auth/me").status_code == 401
    relogin = app.test_client().post("/api/auth/login", json={"username": "u1", "password": PASSWORD})
    assert relogin.status_code == 403

    # audit filters
    log = admin.get("/api/admin/audit?operator=u1").get_json()
    assert log["total"] >= 1
    assert all("u1" in (item["actor_username"] or "") or "u1" in (item["actor_name"] or "") for item in log["items"])


def test_upload_limits_and_failed_audit(app, admin):
    roles, users, study, sessions = _setup_team(app, admin)
    sid = study["id"]
    dm = sessions["dm1"]
    large = b"0" * (app.config["MAX_UPLOAD_BYTES"] + 1)
    resp = _upload(dm, sid, "dm", "big.bin", large)
    assert resp.status_code == 413
    log = admin.get(f"/api/admin/audit?study_code=STUDY-001").get_json()
    assert any(item["event_type"] == "upload_failed" and item["reason"] == "too_large" for item in log["items"])
    files = dm.get(f"/api/studies/{sid}/channels/dm/files").get_json()
    assert files["files"] == []
