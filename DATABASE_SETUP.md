# 接入真实数据库说明

本仓库的 5 个项目默认使用**本地演示配置**（MySQL 端口 3306、密码 `root123456`、Redis 无密码、项目 03 默认 SQLite 文件）。这些配置只适合本地跑通与面试演示，**不能用于真实环境**。本文说明如何把它们切换到你自己的 MySQL / PostgreSQL / Redis 实例。

> 涉及数据库的项目：`01-ops-ticket-platform`（MySQL 8 + Redis）、`02-ecommerce-order-system`（MySQL 8 + Redis）、`03-dept-knowledge-qa`（SQLAlchemy，默认 SQLite，可切 MySQL / PostgreSQL + Redis）。`04-ai-dev-workflow` 与 `05-zhixuanpian-ai-photo` 无关系型数据库依赖。

---

## 一、先记住几条安全原则

1. **密码不进仓库**：所有凭据通过环境变量注入。`.gitignore` 已忽略 `.env` 和 `.env.*`，可以把本机变量写在 `.env` 里，但不要提交。
2. **一个项目一个库、一个最小权限账号**：不要三个项目共用 `root`。
3. **换掉演示账号**：`01` 的 `schema.sql` 预置了 `admin / engineer / reporter`，初始密码均为 `123456`（BCrypt）；接真实库时务必改密或删除演示用户。
4. **换掉 `JWT_SECRET`**：`01` 的默认值带 `change-me` 字样，生产环境必须用 ≥ 32 字节随机串。
5. **不要把 `spring.sql.init.mode` 设为 `always`**：那会在每次启动时执行建表脚本；生产应只在首次初始化时导入一次，后续用 Flyway / Liquibase 管理变更。

---

## 二、准备 MySQL 与 Redis

### 1. 创建独立数据库与账号

用管理员账号登录 MySQL 8，执行（请自行替换密码）：

```sql
-- 项目 01：智能运维工单平台
CREATE DATABASE IF NOT EXISTS ops_ticket DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
CREATE USER IF NOT EXISTS 'ops_app'@'%' IDENTIFIED BY '换成强密码_01';
GRANT SELECT, INSERT, UPDATE, DELETE ON ops_ticket.* TO 'ops_app'@'%';

-- 项目 02：电商订单系统
CREATE DATABASE IF NOT EXISTS order_db DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
CREATE USER IF NOT EXISTS 'order_app'@'%' IDENTIFIED BY '换成强密码_02';
GRANT SELECT, INSERT, UPDATE, DELETE ON order_db.* TO 'order_app'@'%';

-- 项目 03：部门知识库问答（若选择 MySQL）
CREATE DATABASE IF NOT EXISTS knowledge_qa DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
CREATE USER IF NOT EXISTS 'kb_app'@'%' IDENTIFIED BY '换成强密码_03';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX, ALTER ON knowledge_qa.* TO 'kb_app'@'%';
-- 说明：项目 03 启动时会调用 Base.metadata.create_all 自动建表，因此首次需要 DDL 权限；
--       建表完成后可收回 CREATE / ALTER，改用 Alembic 做迁移。

FLUSH PRIVILEGES;
```

> 如果 MySQL 与后端在同一台机器，把 `'@'%'` 收窄为 `'@'localhost'` 更安全。

### 2. 初始化表结构（项目 01 / 02）

仓库自带幂等的 `schema.sql`（`CREATE TABLE IF NOT EXISTS` + `INSERT IGNORE`），首次导入一次即可：

```bash
# 项目 01
mysql -h <MySQL主机> -u ops_app -p < 01-ops-ticket-platform/backend/src/main/resources/schema.sql

# 项目 02
mysql -h <MySQL主机> -u order_app -p < 02-ecommerce-order-system/backend/src/main/resources/schema.sql
```

> 注意：脚本里有 `CREATE DATABASE` 和 `USE` 语句，所以导入账号虽然不需要对全库有权限，但需要对目标库有 `CREATE` 权限；如果不想给 `CREATE`，可以手工删掉脚本前两行的 `CREATE DATABASE` / `USE`，再指定库名导入：
> `mysql -h <主机> -u ops_app -p ops_ticket < schema.sql`

### 3. Redis 侧

- 生产环境建议开启 `requirepass` 或 ACL，并限制仅内网访问。
- 三个项目都把 Redis 当作**缓存 / 幂等键**使用，Redis 不可用时 `01` 的权限缓存、`03` 的权限缓存会降级回源数据库，但 `02` 的支付回调幂等依赖 Redis，不能长期不可用。

---

## 三、项目 01：智能运维工单平台

配置项全部在 `01-ops-ticket-platform/backend/src/main/resources/application.yml`，通过环境变量覆盖：

| 环境变量 | 说明 | 默认值（演示） |
| --- | --- | --- |
| `MYSQL_HOST` / `MYSQL_PORT` | MySQL 地址与端口 | `localhost` / `3306` |
| `MYSQL_DB` | 库名 | `ops_ticket` |
| `MYSQL_USER` / `MYSQL_PASSWORD` | 账号密码 | `root` / `root123456` |
| `REDIS_HOST` / `REDIS_PORT` | Redis 地址与端口 | `localhost` / `6379` |
| `JWT_SECRET` | JWT 签名密钥，≥ 32 字节 | 含 `change-me` 的演示串 |
| `JWT_EXPIRE_MINUTES` | Token 有效期（分钟） | `720` |
| `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL` | 兼容 OpenAI Chat Completions 的故障分类模型；留空走关键词规则兜底 | 空 / 空 / `qwen-plus` |

**Linux / macOS 启动示例：**

```bash
export MYSQL_HOST=db.example.com MYSQL_PORT=3306 MYSQL_DB=ops_ticket
export MYSQL_USER=ops_app MYSQL_PASSWORD='你的强密码'
export REDIS_HOST=redis.example.com REDIS_PORT=6379
export JWT_SECRET='用 openssl rand -hex 32 生成的随机串'
cd 01-ops-ticket-platform/backend
mvn spring-boot:run
```

**Windows PowerShell 启动示例：**

```powershell
$env:MYSQL_HOST = "db.example.com"
$env:MYSQL_DB   = "ops_ticket"
$env:MYSQL_USER = "ops_app"
$env:MYSQL_PASSWORD = "你的强密码"
$env:REDIS_HOST = "redis.example.com"
$env:JWT_SECRET = "至少 32 字节的随机字符串"
cd 01-ops-ticket-platform/backend
mvn spring-boot:run
```

**如果要连带密码的 Redis 或启用 TLS**，Spring Boot 支持直接覆盖完整连接串：

- `SPRING_REDIS_PASSWORD=你的Redis密码`（Spring Boot 2.7 支持 `spring.redis.password`）
- `SPRING_DATASOURCE_URL='jdbc:mysql://db.example.com:3306/ops_ticket?useUnicode=true&characterEncoding=utf8&serverTimezone=Asia/Shanghai&useSSL=true&allowPublicKeyRetrieval=false'`

**Docker Compose 接入外部数据库**：`docker-compose.yml` 里把 `MYSQL_ROOT_PASSWORD`、`MYSQL_PASSWORD`、`JWT_SECRET` 写死了。接真实数据库时不要直接改这个文件，而是在同目录新建 `docker-compose.override.yml`（已被 `.gitignore` 忽略的 `.env` 也可配合使用）：

```yaml
services:
  mysql: # 不使用 compose 自带的 MySQL，改连外部实例
    profiles: ["disabled"]
  backend:
    environment:
      MYSQL_HOST: db.example.com
      MYSQL_PORT: 3306
      MYSQL_DB: ops_ticket
      MYSQL_USER: ops_app
      MYSQL_PASSWORD: ${MYSQL_PASSWORD:?请在环境变量中设置}
      REDIS_HOST: redis.example.com
      REDIS_PORT: 6379
      JWT_SECRET: ${JWT_SECRET:?请在环境变量中设置}
      AI_BASE_URL: ${AI_BASE_URL:-}
      AI_API_KEY: ${AI_API_KEY:-}
      AI_MODEL: ${AI_MODEL:-qwen-plus}
```

然后执行：`MYSQL_PASSWORD=... JWT_SECRET=... docker compose up -d --build backend frontend ai-mock redis`。

---

## 四、项目 02：电商订单系统

与项目 01 同样的 `MYSQL_*` / `REDIS_*` 变量，只是端口为 `8081`、默认库为 `order_db`：

```bash
export MYSQL_HOST=db.example.com MYSQL_PORT=3306 MYSQL_DB=order_db
export MYSQL_USER=order_app MYSQL_PASSWORD='你的强密码'
export REDIS_HOST=redis.example.com REDIS_PORT=6379
cd 02-ecommerce-order-system/backend
mvn spring-boot:run
```

可选业务参数（同样支持环境变量覆盖）：

- `APP_ORDER_STOCK_RETRY_TIMES`：库存乐观锁重试次数，默认 `3`
- `APP_ORDER_PAY_IDEMPOTENT_HOURS`：支付回调幂等键有效期（小时），默认 `24`

> 订单扣减使用 `version` 乐观锁、支付回调用 Redis `SETNX` 幂等，因此**数据库事务隔离级别保持 MySQL 默认 `REPEATABLE READ` 即可**，不需要额外改隔离级别；但请确保 Redis 与主库网络稳定。

---

## 五、项目 03：部门知识库问答系统

默认 `sqlite:///./knowledge_qa.db`，只需设置 `DATABASE_URL` 即可切换真实数据库，无需改代码（`app/database.py` 已按 URL 前缀处理 `connect_args` 并开启 `pool_pre_ping`）。

**切 MySQL**（需安装驱动，例如 `pip install pymysql`）：

```bash
pip install pymysql
export DATABASE_URL='mysql+pymysql://kb_app:你的强密码@db.example.com:3306/knowledge_qa?charset=utf8mb4'
export REDIS_URL='redis://:你的Redis密码@redis.example.com:6379/0'
cd 03-dept-knowledge-qa
python -m app.seed     # 首次建表并写入演示数据；已有数据时自动跳过
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

**切 PostgreSQL**（需 `pip install psycopg2-binary`）：

```bash
export DATABASE_URL='postgresql+psycopg2://kb_app:你的强密码@db.example.com:5432/knowledge_qa'
```

其他环境变量：`PERMISSION_CACHE_TTL`（默认 `600` 秒）、`LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`（留空走抽取式兜底）、`RETRIEVAL_TOP_K`、`LOG_LEVEL`。

> **生产注意**：`app/main.py` 在应用启动时调用 `init_db()`，其内部是 `Base.metadata.create_all()`——它只会**建缺失的表，不会修改已有表结构**。字段变更请引入 Alembic 做版本化迁移，且把演示用户 `alice / bob / carol` 与演示文档替换为真实数据。

---

## 六、上线前的检查清单

| 检查项 | 怎么做 |
| --- | --- |
| 无明文密码 | `git grep -n 'root123456\|change-me'` 确认只看得到 `application.yml` 的默认值和 `docker-compose.yml`，且环境变量已全部覆盖 |
| 演示用户处理 | 项目 01 修改 `admin/engineer/reporter` 的 BCrypt 密码或删除；项目 03 不运行 `python -m app.seed` |
| 传输加密 | MySQL 连接参数改 `useSSL=true`，Redis 启用密码并限制来源 IP / 安全组 |
| 备份 | 为 MySQL 配置定时逻辑备份（`mysqldump`），Redis 按是否需要持久化配置 RDB/AOF |
| 连接验证 | `mysql -h <HOST> -u <USER> -p -e "SELECT 1;"`；`redis-cli -h <HOST> -a <PWD> ping` |
| 应用验证 | 项目 01/02 访问 `/api/...` 或看启动日志无 `Communications link failure`；项目 03 访问 `/health` 返回 `{"status":"UP"}` |
| 密钥与配置 | 确认 `JWT_SECRET` 已替换、`.env` 未被 `git add`、仓库中无真实凭据 |

---

## 七、常见报错

- **`Public Key Retrieval is not allowed`**：MySQL 8 使用 `caching_sha2_password` 且未启用 SSL。本地可保留 `allowPublicKeyRetrieval=true`；生产建议配置 SSL 证书并改为 `useSSL=true&allowPublicKeyRetrieval=false`。
- **`Unknown database 'ops_ticket'`**：没有先执行 `schema.sql`，或 `MYSQL_DB` 与建库名不一致。
- **`Access denied for user 'ops_app'@'...'`**：账号主机白名单（`'@'%'` vs `'@'localhost'`）或授权库名不匹配。
- **`Communications link failure`**：检查主机端口、容器网络（Docker 内不能用 `localhost` 指宿主机，需用 `host.docker.internal` 或自定义网络服务名）、防火墙 / 安全组。
- **`ModuleNotFoundError: No module named 'pymysql'`**：项目 03 切换到 MySQL 但未安装驱动；PostgreSQL 对应 `psycopg2-binary`。
- **`RedisConnectionFailureException`**：检查 `REDIS_HOST` / `REDIS_PORT` 与密码；项目 01、03 的缓存会降级回源数据库，但项目 02 的支付幂等不能降级。
