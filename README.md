<div align="center">

# OneTransfer

**面向单一组织内网的临床试验数据传输平台**

以研究为单位，通过相互隔离的传输通道在各研究角色之间交接文件，<br>以 SHA-256 校验码与只追加稽查轨迹保证传输可信。

![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![Ant Design](https://img.shields.io/badge/Ant%20Design-5-1677FF?logo=antdesign&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-8-4479A1?logo=mysql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-single%20container-2496ED?logo=docker&logoColor=white)

</div>

---

## 界面预览

<!-- 截图占位：建议在此处补充 3~4 张脱敏截图（宽度 800 左右并排或纵向排列）
![研究列表](docs/screenshots/study-list.png)
![数据管理传输](docs/screenshots/channel.png)
![审计日志](docs/screenshots/audit.png)
-->

> 截图待补充。

## 功能特性

- **按研究隔离**：登录后进入研究列表（普通用户仅见所属研究，管理员只读可见全部研究），每项研究下设有两个相互隔离的传输通道：
  - **数据管理传输**
  - **随机数据传输**（访问范围默认收紧）
- **研究内角色**：角色在管理后台「角色管理」维护，系统初始内置 4 个研究角色——数据管理人员、随机人员、编程人员、统计人员，以及受保护的管理员角色；一名用户在一项研究中只有一个角色
- **不做文件版本**：每次上传直接生成一条独立的文件记录，同名文件可并存、互不冲突，各自独立校验与下载；文件记录不可修改、不可删除
- **下载前校验码复验**：上传时平台计算 SHA-256；每次下载前从待发送字节重新计算并比对，不一致则拒绝下载（409）、记录审计并在「异常告警」展示
- **单文件与批量下载**：按文件逐个校验、逐个审计，不打包压缩
- **锁库（不可逆）**：管理员执行锁库后研究只读——禁止上传、仍可下载，成员与角色冻结
- **管理员后台**：研究管理（创建、改名、成员、锁库）、用户管理、角色管理、审计日志、异常告警
- **只追加稽查轨迹**：平台唯一的事件账本，不提供修改/删除接口
- **会话与 CSRF 防护**：服务端会话 + HttpOnly / SameSite Cookie，非 GET 请求强制 `X-CSRF-Token`

## 快速开始

### 前置条件

- 一台可运行 Docker 与 Docker Compose 的内网服务器
- 一个内网 MySQL 实例及数据库
- 公司统一 HTTPS 代理（将请求转发到应用容器 `5000` 端口，并附加真实客户端 IP）

### 1. 初始化数据库

```sql
CREATE DATABASE onetransfer CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'onetransfer'@'%' IDENTIFIED BY 'change-me';
GRANT ALL PRIVILEGES ON onetransfer.* TO 'onetransfer'@'%';
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

至少修改 `SECRET_KEY`、`DATABASE_URL` 与 `BOOTSTRAP_ADMIN_*`。首个管理员仅在系统不存在启用中的管理员时创建，之后修改环境变量不会重置已有管理员密码；全新数据库首次启动还会自动写入内置角色与默认权限矩阵。

### 3. 构建并启动

`docker-compose.yml` 将 `/srv/onetransfer/files` 挂载为文件卷，请提前创建目录：

```bash
mkdir -p /srv/onetransfer/files
docker compose build
docker compose up -d
```

应用启动后可通过 `GET /api/health` 做健康检查（容器已内置 HEALTHCHECK）。

### 4. 接入统一代理

公司统一代理把 HTTPS 请求转发到应用容器 `5000` 端口并附加 `X-Forwarded-For`。应用侧设置 `TRUSTED_PROXY_HOPS=1`、`COOKIE_SECURE=true`；容器端口不应直接暴露给终端用户，防止伪造 `X-Forwarded-For` 绕过 IP 审计。

### 5. 数据备份

备份由运维负责：定期备份 MySQL 数据库与 `/srv/onetransfer/files` 挂载卷，两者需保持同一时间点一致。

## 配置

完整示例见 [.env.example](.env.example)。

| 变量 | 说明 | 默认值 |
| --- | --- | --- |
| `SECRET_KEY` | 会话/CSRF 签名密钥 | 开发默认值（生产必须修改） |
| `DATABASE_URL` | SQLAlchemy 连接串 | `mysql+pymysql://onetransfer:onetransfer@127.0.0.1:3306/onetransfer?charset=utf8mb4` |
| `STORAGE_DIR` | 文件存储根目录 | `backend/storage`（容器内 `/data/files`） |
| `FRONTEND_DIST` | 前端构建产物目录 | `frontend/dist`（容器内 `/app/frontend/dist`） |
| `MAX_UPLOAD_BYTES` | 单文件上限（字节） | `1073741824`（1GB） |
| `SESSION_IDLE_MINUTES` | 会话空闲超时（分钟） | `30` |
| `COOKIE_SECURE` | Cookie 是否仅 HTTPS 发送 | `false` |
| `TRUSTED_PROXY_HOPS` | 可信代理跳数；`1` 表示直接前一层代理的 `X-Forwarded-For` 末位为真实客户端 IP | `0` |
| `BOOTSTRAP_ADMIN_USERNAME` | 首次启动创建的管理员用户名 | 无 |
| `BOOTSTRAP_ADMIN_PASSWORD` | 首次启动创建的管理员初始密码 | 无 |
| `BOOTSTRAP_ADMIN_NAME` | 首次启动创建的管理员姓名 | `系统管理员` |

## 本地开发

### 后端（MySQL）

默认连接 `mysql+pymysql://onetransfer:onetransfer@127.0.0.1:3306/onetransfer?charset=utf8mb4`，可通过 `DATABASE_URL` 覆盖；测试套件使用临时 SQLite。

```bash
mysql -u root -p -e "
CREATE DATABASE IF NOT EXISTS onetransfer CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'onetransfer'@'%' IDENTIFIED BY 'onetransfer';
GRANT ALL PRIVILEGES ON onetransfer.* TO 'onetransfer'@'%';
FLUSH PRIVILEGES;"

python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
cd backend
../.venv/Scripts/python -m pytest tests -q
BOOTSTRAP_ADMIN_USERNAME=admin BOOTSTRAP_ADMIN_PASSWORD=Admin12345 ../.venv/Scripts/python -m flask --app wsgi:app run --port 5000
```

### 前端

Vite 开发服务器将 `/api` 代理到 `http://127.0.0.1:5000`：

```bash
cd frontend
npm install
npm run dev
```

构建前端后，Flask 会直接托管 `frontend/dist` 静态资源并支持前端路由回退：

```bash
cd frontend && npm run build
```

## 技术栈

- **后端**：Flask 3 + Flask-SQLAlchemy + MySQL（PyMySQL）+ Gunicorn
- **前端**：React 18 + Vite + Ant Design 5
- **部署**：Docker 单应用容器（多阶段构建），文件字节存放在宿主机挂载磁盘卷

## 安全与接口设计

- **会话**：服务端会话表 + HttpOnly、SameSite=Lax Cookie（`ot_session`）；空闲 30 分钟失效；禁用账号会立即吊销全部会话，禁用或重置密码不会保留旧会话可用性
- **CSRF**：登录与 `/api/auth/me` 返回 `csrf_token`，所有非 GET 请求必须携带 `X-CSRF-Token`
- **权限**：菜单权限（研究列表、数据管理传输、随机数据传输）与操作权限（上传/下载 × 两个通道）均由角色配置；管理员后台路由与接口仅管理员可访问
- **锁库**：管理员不可逆操作，锁库后禁止上传与成员/角色变更，仍允许下载
- **文件存储**：按 `{STORAGE_DIR}/{study_id}/{channel}/{uuid}` 落盘，避免文件名路径穿越；上传先流式写入临时目录并计算 SHA-256，成功后再原子移动

## 文档

- [GLOSSARY.md](GLOSSARY.md) —— 领域术语表（研究、传输通道、文件、校验码、稽查轨迹等）
- [docs/adr](docs/adr) —— 架构决策记录（只追加审计账本、下载前校验码复验、RBAC、研究级隔离、锁库、技术栈选型等）

## 参与贡献

1. 涉及领域模型或关键行为的改动，先补充或更新 [docs/adr](docs/adr) 中的决策记录
2. 后端改动需通过测试：`cd backend && ../.venv/Scripts/python -m pytest tests -q`
3. 术语使用与 [GLOSSARY.md](GLOSSARY.md) 保持一致

## 许可

内部平台，仅限组织内网部署与使用。
