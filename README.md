# OneTransfer 临床试验数据传输平台

单组织内网 Web 平台：按研究隔离的数据管理传输与随机数据传输，文件 SHA-256 校验码下载前复验，全量稽查轨迹。

设计术语与决策见 [GLOSSARY.md](GLOSSARY.md) 与 [docs/adr](docs/adr)。

## 技术栈

- 后端：Flask 3 + Flask-SQLAlchemy + MySQL（PyMySQL）+ Gunicorn
- 前端：React 18 + Vite + Ant Design 5
- 部署：Docker 单应用容器，文件字节存放在宿主机挂载磁盘卷

## 功能概览

- 登录后进入**研究列表**（普通用户仅见所属研究，管理员只读可见全部研究）
- 研究内两个相互隔离的通道：**数据管理传输**、**随机数据传输**
- 角色在管理后台「角色管理」维护，系统初始内置 4 个研究角色：数据管理人员、随机人员、编程人员、统计人员；以及受保护的管理员角色
- 上传同名文件自动生成新版本（v1、v2…），版本不可修改、不可删除
- 上传时平台计算 SHA-256；每次下载前从待发送字节重新计算并比对，不一致则拒绝下载（409）、记录审计并在「异常告警」展示
- 支持单文件与批量下载（按文件逐个校验、逐个审计，不打包压缩）
- 管理员后台：研究管理（创建、改名、成员、锁库）、用户管理、角色管理、审计日志、异常告警
- 审计账本只追加，不提供修改/删除接口

## 环境变量

参见 [.env.example](.env.example)：

| 变量 | 说明 | 默认值 |
| --- | --- | --- |
| `SECRET_KEY` | 会话/CSRF 签名密钥 | 开发默认值（生产必须修改） |
| `DATABASE_URL` | SQLAlchemy 连接串 | 本地 SQLite `backend/onetransfer.db` |
| `STORAGE_DIR` | 文件存储根目录 | `backend/storage`（容器内 `/data/files`） |
| `FRONTEND_DIST` | 前端构建产物目录 | `frontend/dist`（容器内 `/app/frontend/dist`） |
| `MAX_UPLOAD_BYTES` | 单文件上限（字节） | `1073741824`（1GB） |
| `SESSION_IDLE_MINUTES` | 会话空闲超时（分钟） | `30` |
| `COOKIE_SECURE` | Cookie 是否仅 HTTPS 发送 | `false` |
| `TRUSTED_PROXY_HOPS` | 可信代理跳数；`1` 表示直接前一层代理的 `X-Forwarded-For` 末位为真实客户端 IP | `0` |
| `BOOTSTRAP_ADMIN_USERNAME` | 首次启动创建的管理员用户名 | 无 |
| `BOOTSTRAP_ADMIN_PASSWORD` | 首次启动创建的管理员初始密码 | 无 |
| `BOOTSTRAP_ADMIN_NAME` | 首次启动创建的管理员姓名 | `系统管理员` |

首个管理员仅在系统不存在启用中的管理员时由上述环境变量创建，之后修改环境变量不会重置已有管理员密码。全新数据库首次启动还会自动写入内置角色与默认权限矩阵。

## 部署（Docker 单容器）

1. 准备内网 MySQL 实例与数据库：

   ```sql
   CREATE DATABASE onetransfer CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE USER 'onetransfer'@'%' IDENTIFIED BY 'change-me';
   GRANT ALL PRIVILEGES ON onetransfer.* TO 'onetransfer'@'%';
   ```

2. 复制环境变量并修改：

   ```bash
   cp .env.example .env
   ```

3. 构建并启动（`docker-compose.yml` 将 `/srv/onetransfer/files` 挂载为文件卷，请提前创建目录）：

   ```bash
   mkdir -p /srv/onetransfer/files
   docker compose build
   docker compose up -d
   ```

4. 公司统一代理把 HTTPS 请求转发到应用容器 `5000` 端口，并附加真实客户端 IP（`X-Forwarded-For`）。应用侧将 `TRUSTED_PROXY_HOPS=1`、`COOKIE_SECURE=true`，容器端口不直接暴露给终端用户，防止伪造 `X-Forwarded-For` 绕过 IP 审计。

5. 数据备份由运维负责：定期备份 MySQL 数据库与 `/srv/onetransfer/files` 挂载卷，两者需保持同一时间点一致。

## 本地开发与测试

后端（无 MySQL 时默认使用 SQLite）：

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
cd backend
../.venv/Scripts/python -m pytest tests -q
BOOTSTRAP_ADMIN_USERNAME=admin BOOTSTRAP_ADMIN_PASSWORD=Admin12345 ../.venv/Scripts/python -m flask --app wsgi:app run --port 5000
```

前端（Vite 开发服务器将 `/api` 代理到 `http://127.0.0.1:5000`）：

```bash
cd frontend
npm install
npm run dev
```

构建前端后，Flask 会直接托管 `frontend/dist` 静态资源并支持前端路由回退：

```bash
cd frontend && npm run build
```

## 接口与安全要点

- 会话：服务端会话表 + HttpOnly、SameSite=Lax Cookie（`ot_session`）；空闲 30 分钟失效；账号禁用或重置密码不会保留旧会话可用性（禁用立即吊销全部会话）
- CSRF：登录与 `/api/auth/me` 返回 `csrf_token`，所有非 GET 请求必须携带 `X-CSRF-Token`
- 权限：菜单权限（研究列表、数据管理传输、随机数据传输）与操作权限（上传/下载 × 两个通道）均由角色配置；管理员后台路由与接口仅管理员可访问
- 锁库：管理员不可逆操作，锁库后禁止上传与成员/角色变更，仍允许下载
- 文件存储：按 `{STORAGE_DIR}/{study_id}/{channel}/{uuid}` 落盘，避免文件名路径穿越；上传先流式写入临时目录并计算 SHA-256，成功后再原子移动
