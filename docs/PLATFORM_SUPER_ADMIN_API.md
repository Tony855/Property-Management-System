# 平台超级管理员控制台 API

所有接口位于 `/platform/admin`，使用 `POST /auth/platform-token` 获取的短时平台身份 Bearer token。该 token 不携带租户 ID；业务租户 token 不能替代平台身份 token。每次请求均重新读取平台用户并检查 `is_active` 和 `is_platform_super_admin`，不能仅依赖客户端角色字段。

## 接口

- `GET /overview`：租户状态分布、用户/成员、活跃设备、待审核付款、未结平台账单数量。
- `GET /tenants?q=&status=&limit=&offset=`：租户检索与分页；单页最多 100 条。
- `GET /tenants/{tenant_id}`：租户状态、活跃成员/设备和最近订阅概况。
- `PATCH /tenants/{tenant_id}/status`：只允许 ACTIVE 与 SUSPENDED 之间切换，必须提供 3–500 字符原因并写入平台审计日志。
- `GET /audit-logs?tenant_id=&action=&limit=&offset=`：按租户/动作筛选平台审计记录，单页最多 100 条。

## 安全与状态约束

- 未登录、无效平台身份 token、普通平台用户均不能访问。
- 恢复租户 ACTIVE 前，必须存在 TRIAL、ACTIVE 或 GRACE_PERIOD 订阅；否则拒绝。
- PROVISIONING、PENDING_MIGRATION、FAILED 等状态不能从控制台直接改为 ACTIVE，必须经过真实 provisioning/migration 流程。
- 状态变更锁定租户行，并与审计记录在同一事务提交。
- 本批次不创建租户数据库、不改写租户业务库、不提供删除租户或绕过迁移的操作。
