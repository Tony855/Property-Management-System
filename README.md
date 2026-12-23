# Property Management — Independent SaaS

独立部署的物业管理 SaaS。当前仓库保留早期出租房/物业/公司/宿舍 API 原型作为迁移来源；该原型尚不代表完整的生产级物业产品。

## 技术栈
- Python 3.12、FastAPI、SQLAlchemy 2
- PostgreSQL 16+（唯一支持的数据库）
- Alembic 数据库迁移
- Pytest 集成测试（CI 使用真实 PostgreSQL，不使用 SQLite）
- Docker Compose

SQLite 已从应用运行、开发和测试路径中移除。设置 SQLite DATABASE_URL 会在应用启动时直接报错。

## 本地启动
1. 复制 .env.example 为 .env。
2. 设置足够强的 POSTGRES_PASSWORD，并确保 DATABASE_URL 密码一致。
3. 执行 docker compose up -d --build。

Compose 按顺序启动 PostgreSQL、等待健康检查、执行 Alembic 迁移，最后启动 API。
API: http://localhost:8000
OpenAPI: http://localhost:8000/docs
Liveness: /health/live
Readiness（检查 PostgreSQL 连通性）: /health/ready

## 手动迁移
执行 alembic upgrade head；使用 alembic current 和 alembic history 检查版本。
应用启动不再调用 Base.metadata.create_all。所有生产 schema 变更必须通过 Alembic revision 管理。

## 测试
需要独立 PostgreSQL 测试数据库，数据库名必须包含 test：
export TEST_DATABASE_URL=postgresql+psycopg2://pms:password@localhost:5432/pms_test
export DATABASE_URL="$TEST_DATABASE_URL"
pip install -r requirements.txt
alembic upgrade head
pytest -q

测试 fixture 会重建测试数据库中的原型表，严禁将 TEST_DATABASE_URL 指向生产数据库。CI 自动启动 PostgreSQL 16。

## SQLite 原型数据
切换不会删除或自动覆盖旧 SQLite 文件。已有数据可按 docs/POSTGRESQL_MIGRATION.md 使用受保护的导入脚本：默认只做 dry-run，目标表必须为空，导入在单一事务中执行并核对行数；旧门禁日志中的 unknown 占位外键会转为 NULL。仍须先备份并演练回滚。首次 Alembic revision 只建立 PostgreSQL schema，不自动搬运历史数据。

## 超级管理员与租户边界
超级管理员属于平台控制平面，负责租户生命周期、套餐/订阅、平台运营人员、平台审计和系统健康。物业客户的项目、房屋、住户、账单和门禁属于 Property 租户数据平面。
两者使用独立身份边界和数据库凭据。超级管理员不得通过普通物业 API 查询租户业务表；跨租户操作必须经过受审计的控制平面服务和受限租户连接代理。独立部署时 Property 可使用本地租户引导配置，不依赖其他产品运行。

## 当前限制
当前原型业务 API 尚未完成认证/RBAC、租户隔离、完整产权/住户模型、退款对账和真实硬件集成。PostgreSQL 切换与迁移底座完成不等于产品已达到生产验收标准。
