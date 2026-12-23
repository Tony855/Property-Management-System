# Property Management — Independent SaaS

独立部署的物业管理 SaaS。当前仓库保留早期物业业务 API 原型作为后续领域重构基础；该原型尚不代表完整的生产级物业产品。

## 技术栈
- Python 3.12、FastAPI、SQLAlchemy 2
- PostgreSQL 18+（唯一支持的数据库）
- Alembic 数据库迁移
- Pytest 集成测试（CI 使用真实 PostgreSQL 18+）
- Docker Compose

应用、测试、迁移和部署均只使用 PostgreSQL。应用连接时会检查数据库服务器主版本，低于 18 将拒绝连接；迁移入口也执行相同版本检查。仓库不包含本地数据库文件或旧数据导入程序。

## 本地启动
1. 复制 .env.example 为 .env。
2. 设置强随机 POSTGRES_PASSWORD，并确保 DATABASE_URL 密码一致。
3. 执行 docker compose up -d --build。

Compose 按顺序启动 PostgreSQL 18、等待健康检查、执行 Alembic 迁移，最后启动 API。
API: http://localhost:8000
OpenAPI: http://localhost:8000/docs
Liveness: /health/live
Readiness（检查 PostgreSQL 连通性和最低版本）: /health/ready

## 手动迁移
执行 alembic upgrade head；使用 alembic current 和 alembic history 检查版本。
应用启动不调用 Base.metadata.create_all。所有生产 schema 变更必须通过 Alembic revision 管理。

## 测试
需要独立 PostgreSQL 18+ 测试数据库：
export TEST_DATABASE_URL=postgresql+psycopg2://pms:password@localhost:5432/pms_test
export DATABASE_URL="$TEST_DATABASE_URL"
pip install -r requirements.txt
alembic upgrade head
pytest -q

测试 fixture 使用事务隔离，严禁将 TEST_DATABASE_URL 指向生产数据库。CI 自动启动 PostgreSQL 18。

## 数据文件与升级
仓库当前版本不包含本地数据库文件，也不提供旧数据库导入器。部署数据使用 PostgreSQL 原生备份恢复工具（pg_dump/pg_restore），不要把数据库数据目录提交到 Git。
PostgreSQL 18 官方容器的数据卷挂载点为 /var/lib/postgresql，数据目录位于版本子目录。Compose 使用全新的 pms_pg18_data 卷名，避免错误复用旧主版本的数据目录。旧 Docker 卷不会被自动删除；确认备份和迁移验收后再由运维人员决定是否清理。

## 超级管理员与租户边界
超级管理员属于平台控制平面，负责租户生命周期、套餐与订阅、平台运营人员、平台审计和系统健康。物业客户的项目、房屋、住户、账单和门禁属于租户数据平面。
两者使用独立身份边界和数据库凭据。超级管理员不得通过普通物业 API 查询租户业务表；跨租户操作必须经过受审计的控制平面服务和受限租户连接代理。

## 当前限制
当前原型业务 API 尚未完成完整认证/RBAC、租户数据库隔离、产权/住户模型、退款对账和真实硬件集成。切换 PostgreSQL 18+ 不等于产品已达到生产验收标准。
