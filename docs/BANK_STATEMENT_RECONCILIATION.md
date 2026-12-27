# 银行流水导入与支付对账

## 1. 目标与财务边界

该模块用于把银行账户流水与系统内已登记的 Payment 对账。它只产生匹配建议和人工确认记录，不会自动创建 Payment、不会自动把 Invoice 标记为已支付，也不会修改原支付金额。必须先由收款流程登记支付，再由银行流水核对实际到账。只有 `BANK_TRANSFER` 支付方式可以参与银行流水匹配；登记银行转账时必须保存银行参考号 `bank_reference`。现金和 USDT 支付不会进入银行流水候选，也不能被人工确认成银行转账。

所有金额当前固定为 USD，支持 CREDIT（入账）和 DEBIT（出账）。本批次通过 JSON API 接收由银行 CSV/Excel 解析出的行；不直接连接银行，不保存银行账号密码，不宣称已接入任何银行 Open API。

## 2. 数据模型

- BankStatementImport：组织、源文件名、SHA-256、行数、收/支合计、导入人和状态。
- BankStatementLine：不可变源字段（日期、金额、方向、对方、参考号、描述、原始 JSON）；只允许更新对账状态和匹配结果。
- BankStatementMatchSuggestion：候选支付、置信分和匹配原因；数据库触发器禁止更新/删除。
- BankStatementMatchDecision：人工确认、拒绝或忽略的追加式决策历史；数据库触发器禁止更新/删除。

数据库约束：

1. 同一组织同一文件 SHA-256 只能导入一次。
2. 同一文件内行号唯一，金额必须大于 0，币种固定 USD。
3. 一笔 Payment 最多只能匹配一条银行流水（部分唯一索引）。
4. 一个流水行只能关联一个 Payment。
5. 源流水行的金额、日期、方向、参考号、描述和原始 payload 不允许更改或删除。
6. 匹配建议和人工决策不可更新或删除。

## 3. 匹配建议规则

当前自动建议只针对 CREDIT 入账行，候选 Payment 必须同时满足：

- Payment 金额与流水金额精确一致（精确到 USD 0.01）。
- Payment 所属 Invoice 与银行流水导入组织一致。
- 支付日期在流水日期前后 3 天内。
- Payment 未经其他银行流水匹配。
- 候选未被人工拒绝。

置信分由金额、日期差和参考号匹配组成。参考号精确等于 Payment 的 bank_reference、payment ID、invoice ID 或已有 USDT tx hash 时增加分数。建议只用于人工审核，不会自动确认。

DEBIT 行不能匹配客户付款，可被标记为 IGNORED，例如银行手续费。

## 4. 人工确认与冲突处理

人工确认前再次锁定流水行和 Payment，重新检查组织、金额、冲正金额和唯一匹配状态。成功后在同一事务中：

1. 设置流水 matched_payment_id、MATCHED、匹配人和时间。
2. 插入不可变 BankStatementMatchDecision。
3. 插入 SecurityAuditEvent。
4. 重新计算导入批次状态。

唯一索引是并发确认的最终防线。若两个管理员同时匹配同一 Payment，只允许一个事务成功。

拒绝建议只追加 REJECTED 决策，不改写建议历史；忽略流水追加 IGNORED 决策。已匹配流水不能忽略。

## 5. API

| 方法 | 路径 | 作用 |
|---|---|---|
| POST | /finance/bank-statements/import | 导入 USD 流水 JSON 行 |
| GET | /finance/bank-statements?organization_id= | 导入批次列表 |
| GET | /finance/bank-statements/{id}/lines | 流水行分页 |
| POST | /finance/bank-statements/{id}/suggest-matches | 生成候选建议 |
| GET | /finance/bank-statement-lines/{id}/suggestions | 查看候选和最新决策 |
| POST | /finance/bank-statement-lines/{id}/confirm | 人工确认支付匹配 |
| POST | /finance/bank-statement-lines/{id}/reject | 拒绝候选 |
| POST | /finance/bank-statement-lines/{id}/ignore | 忽略非收款流水 |

导入请求需要 organization_id、source_file_name、64 位十六进制 file_sha256 和 lines 数组。每行提供 line_number、transaction_date、amount_usd、direction，counterparty/reference/description/raw_payload 可选。

## 6. 安全和限制

- 全部 API 使用租户数据库 session；导入、建议、确认、拒绝、忽略均校验组织读写权限。
- 候选 Payment 只从当前组织对应的 Invoice 中检索，确认时再次校验组织归属，避免跨租户或跨组织匹配。
- 不把银行流水描述/参考号当作可信指令；它们只作为数据参与比较和审计。
- 不自动确认高置信建议；最终确认必须由授权用户操作并填写原因。
- 已全额冲正的 Payment 不允许匹配。
- 当前只支持 USD、JSON 行导入和精确金额匹配；多币种、汇率、拆分/合并入账、银行 API、CSV 文件上传、自动对账调度和银行账户余额核对留待后续批次。


## 7. Web 页面操作

租户导航“银行对账”支持 UTF-8 CSV 解析（最大 5 MB、最多 5000 行）、预览、SHA-256 去重导入、批次选择、流水分页/状态筛选、批量建议读取、人工选择候选或输入 Payment ID 手工确认、拒绝和忽略。CSV 至少需要日期和金额列；方向可由 CREDIT/DEBIT、CR/DR、入账/出账字段提供，负数金额在未提供方向时识别为 DEBIT。浏览器端不上传原始文件，只提交行数据和文件 SHA-256。
