# 财务退款、冲正与人工调整

## 设计原则
- 原始 `payments` 记录不修改、不删除；退款/冲正写入 `payment_reversals`。
- 账单金额变更写入 `invoice_adjustments`，保存调整类型、金额、调整前后金额、原因、操作者和时间。
- 两张财务审计表由 PostgreSQL trigger 禁止 UPDATE/DELETE；外键使用 RESTRICT，避免删除来源支付或账单。
- 每次操作先锁定账单行，再锁定支付行/写入审计行，在同一数据库事务内更新账单汇总。
- 冲正累计金额不得超过原支付金额；减免后的账单金额不得低于已入账金额。
- 所有金额为 USD，精确到 0.01；金额必须大于零；原因必须为 3–500 字符。

## API
- `POST /payments/{payment_id}/reversals`：全额或部分冲正/退款，参数 `amount_usd`、`reason`。
- `POST /invoices/{invoice_id}/adjustments`：账单金额人工调整，参数 `adjustment_type`（CREDIT/DEBIT）、`amount_usd`、`reason`。
- 两个接口均执行账单组织范围写权限检查，操作者取自已认证租户上下文，不接受客户端指定 actor。

## 明确限制
宽带账单暂不支持退款/人工调整。当前宽带权益按全额付款推进 `paid_until`；若仅冲回账款而不同时精确回滚权益，会造成财务与服务期限不一致。必须先实现逐笔续费权益台账和服务期冲回，再开放宽带退款。此处采取拒绝操作而不是产生不一致数据。

## 运维
迁移前先备份租户数据库。迁移不改写既有 payment/invoice 数据。降级会删除新增审计表，生产环境不得在有审计记录时执行 downgrade；应通过向前修复迁移处理。
