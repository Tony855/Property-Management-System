# EPMS 剩余工作审计与交付台账

> 审计基准：2026-12-27（UTC+7）
> 仓库：Tony855/Property-Management-System
> 基线分支：main
> 当前 main HEAD：198633cd71eb3836e20205a01aa5867449e4951e
> 范围：只记录本独立仓库；旧仓库 Tony855/house-management-system 仅供历史参考，不得修改。

## 1. 执行摘要

- PR #1、#3–#34 已合并：其中 32 个产品交付 PR，PR #21 为台账文档 PR；PR #2 是历史同步 PR，已关闭但未合并。
- PR #20–#34 均已合并；PR #20 最终 merge commit 为 `0c11a5d67e3644ea859d96fa9d8eeb2f58eed56c`，其早期 PostgreSQL 测试失败已在后续修复后通过验证并合并。
- 最近完成 PR #26–#33：银行对账 Web、设备密钥/心跳、设备管理 Web、物业资产 Web、人员/合同/租金账单 Web、水电/宽带 Web、财务收款 Web、门禁凭证 Web。
- 当前 main HEAD：`198633cd71eb3836e20205a01aa5867449e4951e`。
- 当前唯一未合并产品 PR：#35，分支 `feature/maintenance-work-orders`；PR #34 租户成员/邀请 Web 已合并。
- 前端 Web 已具备平台控制台、租户成员/邀请和主要租户业务页面；维修工单正在 PR #35 验收，仍缺访客/停车、移动端和生产部署验收。
- 不将已合并 PR 数量等同于生产完成度；scheduler 生产启用、真实设备联调、备份恢复和 Debian 13 生产验收仍未完成。

## 2. 已交付范围（已合并）

| 能力域 | 已有实现 | 当前判断 |
|---|---|---|
| PostgreSQL 18+ | PostgreSQL-only URL 校验、版本检查、双 Alembic migration history、CI PostgreSQL 18 | 基础已具备；仍需升级/回滚与生产恢复演练 |
| 平台控制库 | 平台租户、用户、成员、订阅、设备、付款、账单、审计模型 | 基础已具备 |
| 租户数据库开通 | provisioning CLI、租户数据库/角色创建、凭据派生、迁移、状态流转 | 初步实现；生产级自动化、凭据轮换、备份恢复未验收 |
| 身份与成员 | 平台身份、租户 token、成员管理、已验证邀请 | 基础已具备；MFA、登录限流、refresh/revocation 等仍需补齐 |
| 组织和资源授权 | 人员、合同、发票、支付、水电、宽带、门禁等组织/资源范围检查 | 已有多批修复；仍需全路由矩阵式负向测试与对象级权限复核 |
| 订阅与 SaaS 计费 | 订阅、生命周期、配额、设备注册、人工付款审核 | 核心基础已具备；自动对账、通知、完整配额执行需继续验收 |
| 水电表计 | 读数递增、禁止倒退、同日唯一、账单事务一致性 | 已实现并有测试 |
| 宽带预付费 | 幂等续费、待支付冲突保护、到期停机入口 | 已实现；生产 scheduler 是否部署需现场验证 |
| 财务 | 退款、冲正、调整及审计记录 | 已实现基础 API；完整财务对账/权限/异常场景需扩展 |
| Scheduler | 每日 CLI、PostgreSQL advisory lock、systemd service/timer | 代码已合并；尚无生产主机安装、启用及运行证据 |
| 平台超级管理员 API | PR #20 overview、租户目录/详情、状态变更、审计日志 API | 已合并并有平台 Web 页面；生产部署与真实账号验收未完成 |

## 3. 未完成与风险台账

优先级定义：P0 = 生产上线阻断；P1 = 核心产品交付阻断；P2 = 运营增强/可用性完善。

| ID | 优先级 | 工作项 | 当前状态 | 完成标准 |
|---|---|---|---|---|
| EPMS-001 | P0 | PR #20 CI 失败定位与修复 | 阻塞 | 获取失败日志，修复根因，PostgreSQL 18 全套 CI 通过，Review/threads 清零或妥善处理，按最新 HEAD 合并 |
| EPMS-002 | P0 | 全路由认证/授权/租户隔离审计 | 部分完成 | 每个业务路由列出依赖、角色矩阵、对象范围、跨租户拒绝测试；确认没有绕过 tenant session 的旧 get_db 路径 |
| EPMS-003 | P0 | 平台与租户身份安全增强 | 部分完成 | MFA/管理员恢复、登录限流、密码策略、token 撤销/轮换、敏感操作二次确认、会话审计 |
| EPMS-004 | P0 | 租户数据库生命周期可靠性 | 部分完成 | 并发开通/重试/失败恢复、迁移锁、凭据轮换、连接池回收、租户备份恢复演练 |
| EPMS-005 | P0 | Scheduler 生产部署 | 仅有代码 | systemd timer 安装启用、真实运行记录、失败告警、重复执行/锁竞争/时区验收 |
| EPMS-006 | P0 | 生产部署与恢复 | 文档基础 | Debian 13 clean install、HTTPS、外部端口扫描、备份加密、异机恢复、升级/回滚演练 |
| EPMS-007 | P1 | Web 前端基础 | 已交付基础框架 | 管理端登录、token 生命周期、平台/租户分区、路由守卫、权限导航、API client、错误处理、响应式布局 |
| EPMS-008 | P1 | 超级管理员 Web 控制台 | 已有总览、租户列表/详情、状态操作和审计日志 UI；待真实账号验收 | 总览、租户列表/详情、状态操作、订阅/账单、审计日志、管理员管理、危险操作确认 |
| EPMS-009 | P1 | 物业运营端业务界面 | 部分完成：物业资产、人员合同、财务、水电宽带、设备、门禁、宿舍 Web 已交付；维修/访客/停车仍缺 | 组织/项目/楼栋/楼层/房屋、人员、合同、账单、收款、水电、宽带、门禁等完整业务流程 |
| EPMS-010 | P1 | 公司宿舍与员工住宿领域 | 已有员工档案、床位/住宿生命周期和 Web 基础；需完整端到端/并发/离职验收 | 企业/分支/部门/员工、宿舍区/楼栋/房间/床位、入住申请、审核、分配、调宿、退宿、离职联动、床位并发唯一占用、费用结算 |
| EPMS-011 | P1 | 住宅/园区/商业/出租场景边界 | 部分原型 | 各场景独立领域模型和状态机，禁止用单一 person/contract 字段混合不同业务语义 |
| EPMS-012 | P1 | 统一财务与对账 | 已有收款、部分付款、冲正、调整、银行对账建议和 Web；银行自动匹配/日结/审批分权仍待完善 | 部分付款、退款、冲正、调整、现金/转账/USDT凭证、银行流水匹配、重复凭证、审批分权、不可变审计和日结 |
| EPMS-013 | P1 | 移动端与外部集成 | 未开始 | 业主/住户/员工端、门禁设备、支付、HR、通知等版本化 API/事件集成 |
| EPMS-014 | P2 | 可观测性与运营 | 基础不足 | 结构化日志、request ID、指标、trace、告警、租户级健康状态、审计检索 |
| EPMS-015 | P2 | 性能与容量验收 | 未验收 | 并发登录/租户路由/账单生成/列表查询/批量导出压力测试，连接池与索引调优 |
| EPMS-016 | P2 | 发布治理 | 未验收 | 版本标签、变更日志、依赖扫描、SBOM、镜像扫描、发布回滚和兼容性矩阵 |

## 4. 关键审计发现

### 4.1 PR #20 不能合并

当前失败并非 PostgreSQL 服务启动或 migration 阶段失败，而是 PostgreSQL 18 测试步骤失败。先获取 Actions 测试日志，确定失败用例、异常堆栈和数据清理行为，再修复。禁止以跳过测试、降低断言或改用 SQLite 的方式让 CI 变绿。

### 4.2 文档存在部署边界表述需要统一

- docs/PLATFORM_IDENTITY_AND_TENANT_ROUTING.md 后半段记录八类业务路由已切换到 get_tenant_db。
- docs/DEPLOYMENT_ARCHITECTURE.md 仍描述当前 API 路由使用单一 bootstrap tenant DATABASE_URL，尚未实现完整 request-scoped routing。
- 必须逐文件核对当前代码与运行配置，更新过时文档；不能仅凭某份文档断言已完成生产级隔离。

### 4.3 公司宿舍是正式产品范围

统一核心必须支持企业、分支机构、部门、员工身份、宿舍楼、宿舍房间和床位。入住、调宿、退宿必须形成可审计生命周期；床位占用必须通过数据库约束和事务避免并发重复分配。员工离职应联动退宿、门禁撤权和费用结算。

### 4.4 平台与租户安全边界

- 平台超级管理员身份与租户业务身份必须分离。
- 不能只依赖 token 内角色声明；敏感操作必须服务端重新读取身份状态和权限。
- 不能允许仅凭 username 把已存在的平台账号加入租户；必须继续使用已验证邀请流程。
- 平台控制库凭据、租户数据库凭据和 provisioner 高权限凭据必须分离。
- 禁止租户用户控制租户 ID、数据库名、连接字符串或数据库角色。

### 4.5 数据安全

- 迁移不得静默删除重复账单、支付、表计或历史审计数据。
- 任何历史数据修复先做只读盘点、备份和差异报告。
- 不删除 PostgreSQL named volume，不执行破坏性重建。
- 不把数据库卷删除或清空作为测试/升级方案。

## 5. 剩余交付计划（五个批次）

### 批次 A：控制平面 API 与安全收口（当前优先）
1. 获取 PR #20 Actions 失败日志并定位失败测试。
2. 修复测试/实现问题；补充普通平台用户、停用管理员、无效 token、租户状态竞争、无有效订阅、审计一致性等测试。
3. 复核所有平台管理接口是否有敏感信息泄露、越权、分页滥用和竞态。
4. 更新 API 文档与 OpenAPI 测试。
5. PostgreSQL 18 CI 全绿、Review 检查完成后合并。

验收：PR #20 合并，main HEAD 与 merge SHA 对齐；不跳过 CI。

### 批次 B：Web 前端与超级管理员控制台
1. 建立独立 Web 前端工程、构建和 CI。
2. 登录、平台身份 token、租户身份 token 分离；退出/过期/撤销处理。
3. 平台控制台：overview、tenant directory、tenant detail、状态管理、audit log。
4. 租户工作区：租户切换、角色路由、菜单权限、错误页。
5. 关键操作确认、原因输入、审计展示、分页/筛选和空状态。
6. 组件测试、API 契约测试、端到端测试。

验收：普通租户用户无法访问平台页面/API；只读角色不能触发写操作；敏感状态变更具备二次确认和审计。

### 批次 C：物业运营端与宿舍领域
1. 统一资产核心：组织、项目、楼栋、楼层、房间/单元、公共区域。
2. 企业人事：企业、分支、部门、员工档案、员工状态和同步接口。
3. 宿舍资源：宿舍区、宿舍楼、房间、床位、容量和规则。
4. 入住申请、审核、床位分配、调宿、续住、退宿。
5. 数据库唯一约束/锁，确保同一床位不能并发分配给两人。
6. 员工离职联动退宿、门禁撤权、押金和住宿费用结算。
7. 住宅、园区、商业、出租场景保持独立关系与状态机。
8. 物业费、租金、水电、宽带、维修、门禁、访客、停车等前端流程。

验收：端到端流程测试覆盖成功、重复提交、并发冲突、权限拒绝、回滚和历史记录。

### 批次 D：财务、集成与运营增强
1. 账单、部分付款、退款、冲正、手工调整、对账和日结统一审计。
2. 银行流水匹配建议、人工确认、重复匹配防护。
3. USDT 交易哈希作为凭证，不将链上交易凭证直接等同到账确认。
4. 设备身份、心跳、在线状态、门禁事件与密钥轮换。
5. HR、支付、短信/邮件/推送等通过版本化 API 或签名事件接入。
6. 结构化日志、指标、告警、租户级运营看板。

验收：资金不变量、幂等、重放防护、租户隔离、审计不可篡改和失败重试测试。

### 批次 E：生产安全、部署和验收
1. 全路由安全矩阵和跨租户攻击测试。
2. 登录限流、MFA、token 撤销、密钥轮换、管理员恢复。
3. Debian 13 全新安装和升级脚本测试；域名 HTTPS 与安全响应头。
4. PostgreSQL 18 备份、加密、异机恢复和恢复时间记录。
5. Scheduler 安装启用、时区核对、失败告警和执行审计。
6. 容量、性能、故障注入、连接池、磁盘和日志轮转测试。
7. 依赖漏洞、镜像扫描、SBOM、发布标签、回滚演练。
8. 最终生产验收报告；未满足门槛前不标记 Production Ready。

验收：所有 P0 关闭；关键端到端流程通过；备份恢复演练成功；安全/性能/部署证据可复核。

## 6. 进度口径

- 已合并 PR 数：18（PR #1、#3–#19）。
- 待处理当前 PR：1（PR #20）。
- 产品交付剩余批次：A–E 共 5 批。
- 不把 PR 数量等同于产品完成度；前端、宿舍领域、生产部署尚未交付。
- 模块百分比应在逐项测试/验收后更新；本台账不使用未经验证的“总体完成百分比”冒充真实验收率。

## 7. 合并与安全操作规则

1. 所有开发先在独立分支进行。
2. 每批使用 PostgreSQL 18 CI；至少检查测试、迁移、权限、依赖和文档。
3. 合并前确认 PR 最新 HEAD、base、mergeable 状态、所有检查、review 和未解决线程。
4. 使用 expected_head_sha 防止合并期间 HEAD 变化。
5. 验证合并结果和 main HEAD 后，才把批次状态改为完成。
6. 不绕过 CI，不强制合并，不直接向 main 提交未验证改动。
7. 不删除数据库卷、不静默清理历史数据。
8. 本台账是持续更新的交付记录；每次审计追加日期、PR、commit SHA、CI run、结果、风险和下一步。

## 8. 本次审计的待补证据

- [ ] PR #20 失败测试的完整 Actions 日志与失败断言。
- [ ] 当前 main 所有业务路由依赖清单（get_db / get_tenant_db）。
- [ ] 运行环境真实 PostgreSQL 版本、TLS、公开端口扫描结果。
- [ ] Scheduler 主机安装/启用/成功运行记录。
- [ ] 备份与异机恢复演练记录。
- [ ] 宿舍领域模型与端到端业务验收证据。
- [ ] Web 前端与移动端交付证据。



## 9. PR #20 CI 失败日志复核补充（2026-12-27）

已读取 GitHub Actions job 日志（PR run 51908916486，job 160489438134），将先前“失败根因待确认”更新为以下可复核结果：

- pytest 汇总：**2 failed, 110 passed, 116 warnings, 25 errors**。
- 两个明确失败用例：
  - `tests/test_platform_admin.py::test_platform_admin_can_suspend_tenant_and_audit_change`
  - `tests/test_platform_admin.py::test_platform_admin_can_reactivate_tenant_with_eligible_subscription`
- 两个失败用例在 teardown 中调用 `_cleanup_tenant()`，尝试 DELETE `platform_audit_logs`，被数据库不可变审计触发器拒绝：`platform audit log rows are immutable`。
- reactivation 用例清理阶段还尝试删除被 `platform_subscriptions.plan_id` 引用的 `subscription_plans`，被 FK `ON DELETE RESTRICT` 拒绝。
- teardown 失败导致测试夹具清理未完成，随后出现大量 `platform_tenants.id='test-tenant'` 重复键错误，形成连锁错误。
- PostgreSQL 日志中其他重复 credential code、USDT hash 的报错来自对应唯一约束负向测试，不能单凭数据库 ERROR 日志认定为产品缺陷。

### 修复要求

1. 测试清理逻辑必须遵守审计不可变约束：不能 DELETE/UPDATE 审计行。测试可使用唯一 tenant ID，保留审计记录；若必须隔离测试数据，应使用独立测试数据库/事务策略，而不是破坏审计表。
2. 不能删除仍被订阅引用的计划。共享基础计划应保留；测试创建的订阅可在安全顺序下清理。
3. 修复 fixture teardown 的异常隔离，确保一个用例清理失败不会污染后续用例；优先使用每测试唯一标识和可回滚事务。
4. 修复后完整重跑 PostgreSQL 18 全量测试，不接受只重跑新增测试。
5. 保留审计不可变触发器和 FK RESTRICT 语义；不得通过删触发器、禁用约束或放宽外键来让 CI 通过。



## 10. 执行台账更新（2026-12-27）

### 10.1 台账 PR #21 已合并

- PR #21：docs: record remaining EPMS audit and delivery ledger。
- 合并 commit：`d4bbf15289b351b331ced5905628b79a6b35521f`。
- CI run `52071624157` success。
- 台账现已进入 main，作为后续批量执行依据。

### 10.2 批次 A / PR #20 已修复并合并

- PR #20 修复 HEAD：`41abfeb32d2cc56a214a52f27ce1b98ef24eae65`。
- 根因：测试 teardown 删除不可变 `platform_audit_logs`，并在未清理关联订阅时删除租户，造成外键/重复 fixture 连锁错误。
- 修复：只删除本测试创建的订阅和租户；保留不可变审计行；清理失败执行 rollback；没有删除审计记录、禁用触发器或放宽外键。
- Push CI run `52071911129` success；PR CI run `52071914893` success；PostgreSQL 18 版本验证、双 migration 和全量 pytest 均通过。
- PR #20 合并 commit / 当前 main 基线（该批完成时）：`0c11a5d67e3644ea859d96fa9d8eeb2f58eed56c`。
- PR #20 已关闭且 merged=true；平台超级管理员控制平面 API 已进入 main。此项仅为后端 API，不代表 Web 控制台已经完成。

### 10.3 批次 B / PR #22 Web 前端基础开发中

- PR #22：`feat(web): add EPMS platform console and tenant workspace shell`。
- 分支：`feature/web-platform-console-base`。
- 当前 HEAD：`445e7fdc12e3db086ab159484b0908e934925943`。
- 新增 `web/` React 18 + TypeScript + Vite 前端；平台身份和租户身份分别调用 `/auth/platform-token`、`/auth/token`；token 只保存在内存，按 expires_in 自动清除；平台/租户受保护路由分开。
- 页面：平台总览、租户目录/筛选、租户详情、暂停/恢复原因确认、最近审计记录、租户工作区基础壳。
- 新增 `.github/workflows/web-ci.yml`，执行依赖安装、TypeScript 类型检查、Vitest 单测和生产构建。
- Web CI push run `52072532344` success（typecheck、unit tests、production build 全部成功）。
- PR Web CI run `52072663467` 正在执行/待最终完成确认；PR backend CI run `52072663443` 与 push backend CI run `52072660562` 正在执行/待最终完成确认。
- PR #22 尚未合并；必须等同一最新 HEAD 的所有必要检查通过、确认 review/threads、mergeable 后再合并。

### 10.4 当前执行基线

- main 最新已确认 merge SHA：`0c11a5d67e3644ea859d96fa9d8eeb2f58eed56c`。
- 已合并产品批次：PR #1、#3–#20、#22–#34；PR #21 是台账文档。
- 下一步：完成 PR #22 验证并合并；然后启动批次 C 公司宿舍/员工住宿领域模型与生命周期，严格实施床位并发唯一占用、入住/调宿/退宿审计和员工离职联动。
- 生产部署、scheduler 主机启用、TLS、异机备份恢复仍未获得真实环境验收证据，不得标记为完成。


## 11. 后续批量执行更新（2026-12-27）

### 11.1 批次 B / PR #22 已合并

- PR #22：`feat(web): add EPMS platform console and tenant workspace shell`。
- 合并 commit：`78687bc89b1b033ca4af512c24161fb8dcf77560`。
- Web CI run `52072766852` success：TypeScript typecheck、Vitest unit tests、Vite production build 全部通过。
- PostgreSQL 18 backend PR CI run `52072766834` success；push run `52072761974` success；PostgreSQL 18 版本验证、tenant/platform migrations、pytest 全量通过。
- 已交付平台/租户独立登录、内存态 token 和到期清理、受保护路由、平台总览、租户目录/筛选、租户详情、暂停/恢复原因确认、平台审计记录、租户工作区基础壳。
- 当前前端仍未覆盖物业、财务、员工、宿舍、门禁等完整业务流程；没有 refresh/revoke 服务端 API，退出仅清理前端内存态会话。

### 11.2 批次 C / 公司宿舍与员工住宿领域开发中

- 分支：`feature/dormitory-employee-lifecycle`。
- 分支基线 main：`78687bc89b1b033ca4af512c24161fb8dcf77560`。
- 当前实现新增：Department、EmployeeProfile、DormitoryOrganizationLink、DormitoryBed、DormitoryStayRequest、DormitoryBedAssignment、DormitoryStayEvent。
- 新 migration：`0008_dormitory_lifecycle`，down_revision 为 `0007_finance_adjustments`。
- 新增 `/dormitory` API：部门/员工档案、企业-宿舍链接、床位管理、入住申请/审批/拒绝、入住分配列表、调宿、退宿、员工离职联动、住宿事件历史。
- PostgreSQL 部分唯一索引保证一个床位最多一个 ACTIVE 分配、一个员工最多一个 ACTIVE 分配、一个员工最多一个待审批申请；床位和员工行锁用于串行化审批/调宿。
- DormitoryStayEvent 由数据库触发器保护为不可变历史；离职流程在事务内结束住宿、停用 Person、撤销 ACTIVE 门禁凭证并写安全审计。
- 已扩展门禁凭证签发规则：仅允许在有效企业-宿舍链接下，为在职员工签发跨组织宿舍房间凭证；其他跨组织凭证仍拒绝。
- 新增文档 `docs/DORMITORY_EMPLOYEE_LIFECYCLE.md` 和集成测试 `tests/test_dormitory_lifecycle.py`。
- 当前仍需 PostgreSQL 18 CI 验证 migration、事务、唯一索引、触发器、API 和测试夹具；未通过前不得合并或标记完成。

### 11.3 当前 main / 下一步

- 最新 main：`78687bc89b1b033ca4af512c24161fb8dcf77560`。
- 已合并：PR #20 控制平面 API；PR #21 台账文档；PR #22 Web 基础。
- 下一步：完成批次 C 全量 CI，修复所有失败；复核跨组织权限和并发约束；PR #23 验证通过后合并。
- 批次 D 财务/设备/运营集成和批次 E 生产验收仍待完成；生产 scheduler、TLS、备份恢复和真实部署证据仍未取得。


### 11.4 批次 C 最新审计记录

- 首轮 CI run `52073861113` migration 成功，测试发现 5 个新接口 404；根因是模块已 import 但 `app/main.py` 未将 `dormitory.router` include_router。已修复，不以 404 失败结果作为通过。
- 修复后的 push CI run `52074053628` success：PostgreSQL 18.7、migration 0008 成功，pytest **141 passed**（2211 warnings）。该 run 对应 HEAD `f24093739105bd22c3faa43d6615bf1ac3044a3d`。
- 随后追加了资源/部门/员工档案/床位/申请创建的 SecurityAuditEvent；申请创建写入不可变 DormitoryStayEvent；补充测试断言；文档明确员工不能通过通用 Person DELETE 绕过 offboard。
- 当前最新分支 HEAD：`f1a3a07ef8f53c23bc54f0a9c0939b86ebb133fa`。上述最后追加的审计代码和测试尚需当前 HEAD CI 重新验证。
- 当前 PR #23 仍 OPEN；不因前一 HEAD 的 141 passed 提前合并。最终以当前 HEAD 的 Push + PR CI 均成功、Review/threads 检查通过为合并条件。


## 12. 批次 C 后续执行（2026-12-27）

### 12.1 PR #23 后端宿舍领域已合并

- PR #23：`feat(dormitory): implement employee stay and bed lifecycle`。
- 最新 HEAD：`7f855c172e6a07dcd19efdd60ca91219ca42f7ff`。
- 合并 commit / main HEAD：`cb3c41e4e3a1ff787c30f577b3f35c07dad5114a`。
- Push CI run `52074325361` success；PR CI run `52074332143` success。
- PostgreSQL 18.7、migration `0008_dormitory_lifecycle`、平台/租户迁移和 pytest 全量通过：141 passed。
- 后端已交付员工档案、企业-宿舍链接、床位、入住申请、审批、调宿、退宿、离职联动、门禁撤权、审计事件和权限隔离。

### 12.2 批次 C Web 业务界面继续开发（PR #24）

- 分支：`feature/web-dormitory-operations`，基于 main `cb3c41e4e3a1ff787c30f577b3f35c07dad5114a`。
- 新增租户端公司宿舍管理页面，包含企业/宿舍组织选择、建立组织链接、部门、员工建档、床位、入住申请/审批/拒绝、调宿、退宿和离职确认。
- 新增 `POST /dormitory/employees/onboard` 原子化员工建档接口，在同一事务创建 Person、EmployeeProfile 和审计记录，避免前端两次 API 调用失败造成孤立 Person。
- 通用 `DELETE /persons/{person_id}` 仍不能绕过在职员工离职流程。
- 新增原子建档冲突回滚测试；前端生产构建、TypeScript、Vitest 和 PostgreSQL 18 后端测试待最新 HEAD 验证。
- PR #24 尚未创建/合并；批次 C 尚不能标记完成，需前端 CI 和后端 CI 全部通过后合并。

### 12.3 当前主干基线

- main：`cb3c41e4e3a1ff787c30f577b3f35c07dad5114a`。
- PR #20、#21、#22、#23 已合并；批次 C 的 Web 操作界面仍在开发。
- 后续批次 D 财务/设备/运营集成、批次 E 生产部署与验收仍待执行。


## 13. 批次 C 完成与批次 D 启动（2026-12-27）

### 13.1 PR #24 Web 宿舍运营界面已合并

- PR #24：`feat(web): add company dormitory operations workflow`。
- 最终 HEAD：`8b51757ee033801caafdb0f3289751d78c854388`。
- 合并 commit / main HEAD：`2f96a2ee57bb370a441fef37e398ff73f40a8f96`。
- Web CI run `52075184734` success；Backend PR CI run `52075184759` success；Backend push CI run `52075180993` success。
- 前端 typecheck、Vitest、production build 通过；PostgreSQL 18 migrations 和 pytest 全量通过。
- 修复原子建档首轮失败：Person 父记录必须显式 flush 后再插入 FK 依赖的 EmployeeProfile；冲突时整个事务回滚，避免孤立 Person。最新 CI 已验证通过。
- 公司宿舍后端 + Web 操作页面均已交付，批次 C 完成。仍待后续补充 HR 自动同步、考勤/工资联动、批量导入和宿舍费用自动计费。

### 13.2 当前 main 与批次 D

- main：`2f96a2ee57bb370a441fef37e398ff73f40a8f96`。
- PR #20–#24 均已合并；PR #21 为审计台账文档。
- 批次 D 启动：银行流水导入与支付对账建议、人工确认、重复匹配保护、对账审计；后续继续设备心跳/在线状态、密钥轮换和运营可观测性。
- 当前分支：`feature/finance-reconciliation-operations`。
- 生产 scheduler 主机启用、TLS、备份恢复、外部集成与真实部署仍未取得证据，不得标记为完成。


## 14. 批次 D / 银行流水对账开发中（2026-12-27）

- 分支：`feature/finance-reconciliation-operations`，基线 main `2f96a2ee57bb370a441fef37e398ff73f40a8f96`。
- 新增模型：BankStatementImport、BankStatementLine、BankStatementMatchSuggestion、BankStatementMatchDecision。
- 新 migration：`0009_bank_recon`，down_revision `0008_dormitory_lifecycle`。
- 新 API：银行流水导入、批次/明细列表、候选匹配建议、候选拒绝、人工确认、忽略非收款流水。
- 对账候选限定同组织、金额精确到 USD 0.01、支付日期 ±3 天；参考号只提高建议分，不自动确认。
- 一笔 Payment 最多匹配一条流水；同文件 SHA-256 防重复；流水源字段、匹配建议、人工决策由 PostgreSQL 触发器保护为不可变。
- 人工确认只关联既有 Payment，不创建 Payment、不更新 Invoice paid_amount/status；已全额冲正的 Payment 不可匹配。
- 新增测试：导入/建议/确认、重复文件、重复支付匹配、跨组织拒绝、DEBIT 忽略、源字段和决策不可变、拒绝建议不再推荐。
- 新文档：`docs/BANK_STATEMENT_RECONCILIATION.md`。
- 当前 PR #25 计划用于批次 D 后端对账功能；PostgreSQL 18 CI 尚未完成，当前不能合并。
- 银行 CSV/Excel 解析 UI、银行 Open API、多币种、拆分/合并入账、设备心跳和在线状态仍待后续交付。


## 15. 批次 D 银行对账后端合并（2026-12-27）

- PR #25 已合并：`feat(finance): add bank statement reconciliation workflow`。
- 最终 HEAD：`b20e10c0065741e86a5b0ae2abbff6fbc9a13d18`。
- 合并 commit / main HEAD：`4e568ef6ee944de42328e9a7c7a239cbde0b344d`。
- Push CI run `52077509373` success；PR CI run `52077515268` success。
- PostgreSQL 18 全量测试：151 passed，2275 warnings；平台/租户迁移、0009_bank_recon、PaymentMethod BANK_TRANSFER enum 扩展和银行参考号约束通过。
- 早期失败已修复并在最终 HEAD 验证：Pydantic Field import；SessionLocal autoflush=False 导致状态统计/建议查询看不到 pending writes（改为显式状态标志和 flush）；银行流水与行锁统一为先锁 import 再锁 line；匹配候选 SQL 先限定组织再 limit。
- Payment 增加 BANK_TRANSFER 和 bank_reference；银行对账只允许 BANK_TRANSFER，现金/USDT 不可匹配；全额冲正支付不产生候选且不可确认。
- 批次 D 目前完成后端银行对账核心。Web 对账页面、设备心跳/在线状态/每设备密钥、运营可观测性和外部系统集成仍待完成。

## 16. 当前执行状态

- main：`4e568ef6ee944de42328e9a7c7a239cbde0b344d`。
- 已合并 PR #1、#3–#25（PR #2 是历史同步关闭未合并），PR #20–#25 均已合并。
- 当前新分支：`feature/web-finance-reconciliation`，继续批次 D 的银行流水 Web 管理界面。
- 批次 A、B、C 已交付；批次 D 部分完成；批次 E 生产部署和最终验收未开始。


### 16.1 银行对账 Web 页面开发（PR #26）

- 分支：`feature/web-finance-reconciliation`，基线 main `4e568ef6ee944de42328e9a7c7a239cbde0b344d`。
- 新增租户端银行对账页面：CSV 解析预览、SHA-256 去重导入、组织选择、批次列表、流水分页/状态筛选、匹配建议、候选拒绝、忽略、人工确认和未匹配 CREDIT 手工匹配。
- 新增批量查询建议 API，按导入批次和当前页 line_ids 一次取回建议，避免前端每条流水发起单独请求。
- 最新 HEAD 的前端 typecheck/Vitest/build 与 PostgreSQL 18 全量测试待验证；PR #26 未合并。


## 17. 批次 D 银行对账 Web 页面完成（2026-12-27）

- PR #26 已合并：`feat(web): add bank statement import and reconciliation workflow`。
- 最终 HEAD：`28c4c7ce9bf21231fbffd4adb2662432e6910828`。
- 合并 commit / main HEAD：`fdcc18f8f8ac84af1e91b04e263b93fb83961239`。
- Push run `52078422792` success；PR runs `52078427459`、`52078427570` success。
- Web typecheck、Vitest、production build 通过；PostgreSQL 18 全量测试：152 passed，2275 warnings。
- Web 支持 UTF-8 CSV 解析、5 MB/5000 行限制、SHA-256 文件去重、组织/批次管理、状态筛选、分页、批量建议加载、候选确认/拒绝、未匹配入账人工匹配、忽略支出流水。
- 对账写操作仅允许 TENANT_OWNER、TENANT_ADMIN、PROPERTY_MANAGER；STAFF/VIEWER 不能导入或修改对账记录。后端仍逐请求检查组织写权限。
- PR #26 新增批量 suggestions 查询 API，一次最多查询 100 条流水，避免 UI N+1 请求。

## 18. 设备心跳与每设备密钥（批次 D 后续）

- 当前基线 main：`fdcc18f8f8ac84af1e91b04e263b93fb83961239`。
- 新分支：`feature/device-heartbeat-security`。
- 目标：设备注册/密钥一次性签发、仅保存 SHA-256 hash、管理员轮换/撤销、设备独立鉴权心跳、last_seen/firmware version 更新、停用/解绑设备拒绝心跳、设备密钥不进入普通 API 响应或日志。
- 平台控制库有独立 Alembic 链（`platform_alembic`），本批次必须在平台 migration 中演进 PlatformDevice，不得错误地把平台字段加到租户 Alembic。
- 设备心跳不创建业务收款/不修改物业数据；遥测明细、告警和设备批量 OTA 暂列后续。


## 19. 批次 E 设备独立密钥与心跳（PR #27 待合并）

- 基线 main：`fdcc18f8f8ac84af1e91b04e263b93fb83961239`。
- 分支：`feature/device-heartbeat-security`。
- 平台控制库 migration `0007_device_credentials`：为 platform_devices 添加 key hash/version/rotation timestamp、firmware version、heartbeat count；唯一 partial index 和字段约束。无租户业务库 schema 改动。
- 注册时生成随机 256-bit key，数据库仅保存 SHA-256 hash；明文仅返回一次。管理员轮换时旧 key 即刻失效。
- 新增 `POST /device-gateway/{device_uid}/heartbeat`，通过 X-Device-Key + constant-time compare 验证；仅 ACTIVE 设备接受；更新 last_seen_at/firmware_version/heartbeat_count。
- 新增显式密钥撤销接口；撤销后 heartbeat 立即拒绝，重新轮换才可恢复。设备解绑清空密钥摘要；在线状态定义为最近 5 分钟成功心跳，未来时间戳不被视为在线。
- 新增网关测试：首次签发、列表不泄露密钥、有效/无效密钥、停用/解绑拒绝、轮换后旧密钥失效、未配置密钥拒绝、STAFF 不可管理设备密钥。
- PostgreSQL 18 全量 CI 当前成功（run `52079056505`，HEAD `d84b5e83f13c8de65b46927d9fd6d3eed6d48b01`）。尚需最新 HEAD 再跑 PR CI，review 检查后才可合并。


## 20. 批次 E 设备独立密钥与心跳完成（PR #27）

- PR #27 已合并：`feat(devices): add per-device credentials and authenticated heartbeat`。
- 最终 HEAD：`7852367d9f6f99a82a7bce8e9bb4f7386f2abafa`。
- 合并 commit / main HEAD：`90f6b0b08e1a4ae7f0ac65ca3bea6160c95839cf`。
- Push CI run `52087331157` success；PR CI run `52087340862` success。
- PostgreSQL 18 全量测试两次均为 158 passed，2275 warnings；tenant/platform migrations 成功。
- 完成设备首次密钥签发、hash-only 存储、一次性明文返回、管理员轮换/撤销、解绑撤权、X-Device-Key 心跳、固件版本/心跳计数、5 分钟在线判定。
- 批次 E 的设备 Web 管理页面尚未完成；生产部署和真实设备联调仍未进行。

## 21. 批次 E 设备管理 Web 页面（PR #28 开发中）

- 分支：`feature/web-device-management`，基线 main `90f6b0b08e1a4ae7f0ac65ca3bea6160c95839cf`。
- 新增租户端设备管理页面：设备登记、一次性密钥显示/复制、设备清单、在线/离线状态、心跳/固件、停用/启用、永久解绑、密钥轮换和撤销。
- 仅 TENANT_OWNER / TENANT_ADMIN 显示管理入口，后端仍执行权限检查。
- 审计发现并修复一个边界：未来时间戳的 last_seen 不应被判断为在线；新增回归测试。
- 当前分支尚待前端 typecheck/Vitest/build 与 PostgreSQL 18 全量测试通过；未合并。


## 22. 批次 E 设备管理 Web 页面完成（PR #28）

- PR #28 已合并：`feat(web): add tenant device registry and credential management`。
- 最终 HEAD：`28384c2352ec45590c76485ce6a8eb9d0e08bf30`。
- 合并 commit / main HEAD：`a1a5faec970b6686d595c67a12af7590d1285ea5`。
- Web Push/PR CI run `52088221601`、`52088227423` success；Backend Push/PR CI run `52088221703`、`52088227438` success。
- 前端 TypeScript、Vitest、production build 通过；PostgreSQL 18 全量测试：159 passed，2275 warnings。
- 设备页面支持登记、一次性密钥显示/复制、心跳状态、固件版本、心跳计数、启停、永久解绑、轮换和撤销；STAFF 无页面管理权限。
- 修复未来时间戳 last_seen 在线判定，增加回归测试。
- 生产环境 TLS、真实设备联调、密钥安全存储验证尚未完成。

## 23. 批次 F 物业资产 Web 基础（PR #29 开发中）

- 分支：`feature/web-property-assets`，基线 main `a1a5faec970b6686d595c67a12af7590d1285ea5`。
- 新增租户端物业资产页面：组织/项目创建、楼栋创建、房间/单元创建，资产列表和组织/楼栋筛选。
- 后端沿用既有 organizations/buildings/rooms API，按组织授权与套餐配额执行；本批不修改数据库 schema。
- 需要完成前端测试、TypeScript、Vitest、生产构建和 PostgreSQL 18 全量 CI；验证通过后再合并。


## 24. 批次 F 物业资产 Web 基础完成（PR #29）

- PR #29 已合并：`feat(web): add tenant property organization and room management`。
- 最终 HEAD：`225d0b15a0d33898f318e6b749c8e9abbaeb87a2`。
- 合并 commit / main HEAD：`ed1852733318fa892af4660fb14e85d4c1a9071e`。
- Web Push/PR CI run `52089366681`、`52089371151` success；Backend Push/PR CI run `52089366782`、`52089371112` success。
- 前端 TypeScript、Vitest、production build 通过；PostgreSQL 18 全量测试两次均为 159 passed，2275 warnings。
- 支持创建组织/物业项目、楼栋、房间/单元，资产数量和组织/楼栋筛选；后端继续执行对象权限和套餐配额。
- 初期测试发现测试间 DOM 未清理及 option label 包含类型后缀；修复后最终 CI 全绿。
- 下一批：租户人员档案、租赁合同、租金账单管理 Web 工作流。维修、门禁、支付操作等仍未完整接入 Web。

## 25. 批次 F 人员与租赁合同 Web（PR #30 开发中）

- 分支：`feature/web-people-contracts`，基线 main `ed1852733318fa892af4660fb14e85d4c1a9071e`。
- 新增租户端人员档案、合同创建/终止、租金账单生成和账单列表。
- 普通人员页面不创建 EMPLOYEE 类型；企业员工必须通过宿舍模块 onboard/offboard，防止绕过 EmployeeProfile、住宿、门禁和审计联动。
- 合同房间、人员、账单列表均使用现有组织授权 API；后端再次检查组织范围。
- 本批无 schema migration；需要前端与 PostgreSQL 18 后端全量 CI 验证。


## 26. 批次 F 人员与租赁合同 Web 完成（PR #30）

- PR #30 已合并：`feat(web): add people contracts and rental billing workflow`。
- 最终 HEAD：`25bf6e517a92bb52773820fe5a497ee6fc0d8bad`。
- 合并 commit / main HEAD：`68fe5f2daf85acf6ffa6e0fe00a2e3ac37963021`。
- Web Push/PR CI run `52089909631`、`52089931762` success；Backend Push/PR CI run `52089909645`、`52089931746` success。
- 前端 TypeScript、Vitest、production build 通过；PostgreSQL 18 全量测试两次均为 159 passed，2275 warnings。
- 人员页面支持住户/宿舍居住人员/物业员工档案、合同创建/终止、租金账单生成和账单查询。
- 明确不允许普通人员表单创建/停用 EMPLOYEE，企业员工必须通过员工住宿模块 onboarding/offboarding，保持 EmployeeProfile、住宿、门禁撤权与审计联动。
- 本批无 schema migration。

## 27. 批次 F 水电与宽带预付费 Web（PR #31 开发中）

- 分支：`feature/web-utilities-broadband`，基线 main `68fe5f2daf85acf6ffa6e0fe00a2e3ac37963021`。
- 新增水电表登记、读数提交、读数历史、用量/费用/账单展示。
- 新增宽带套餐创建、房间订阅、续费账单生成、只读状态查询和宽带账单列表。
- 沿用已有水电读数完整性和宽带预付费生命周期后端；GET 状态不触发停机/数据库写入，续费账单付款前不延长服务。
- 当前无 schema migration；前端测试与 PostgreSQL 18 CI 待完成。


## 28. 批次 F 水电与宽带预付费 Web 完成（PR #31）

- PR #31 已合并：`feat(web): add utility meter and prepaid broadband operations`。
- 最终 HEAD：`96b56607a20fbe8165ccbd11c4400d9e30f1e8f2`。
- 合并 commit / main HEAD：`5d42028202a437782a70a9bb6dea269927ccabb3`。
- Web Push/PR CI run `52090409265`、`52090424345` success；Backend Push/PR CI run `52090409273`、`52090424386` success。
- 前端 TypeScript、Vitest、production build 通过；PostgreSQL 18 全量测试两次均为 159 passed，2275 warnings。
- 支持水电表登记、读数提交/历史、用量金额账单；宽带套餐、订阅、续费账单、只读状态查询和宽带账单。
- 宽带状态查询不写数据库；续费付款前不延长服务；水电读数事务和递增约束由后端保持。
- 无 schema migration。

## 29. 批次 G 财务收款与账单 Web（PR #32 开发中）

- 分支：`feature/web-finance-operations`，基线 main `5d42028202a437782a70a9bb6dea269927ccabb3`。
- 新增账单列表/筛选、现金/银行转账/USDT 收款登记、部分支付余额、支付历史、退款/冲正、账单 CREDIT/DEBIT 审计调整、公司/宿舍按人数计费。
- 宽带支付仍按全额支付激活订阅；宽带退款/手工调整继续禁用，因为后端尚未实现服务权益冲回。
- 后端继续校验金额、余额、唯一交易哈希、银行参考号、组织访问和不可变审计日志；本批无 schema migration。
- 前端/后端 CI 尚待完成。


## 30. 批次 G 财务收款与账单 Web 完成（PR #32）

- PR #32 已合并：`feat(web): add tenant finance collection and audit operations`。
- 最终 HEAD：`fa8a1d5b148aff2dd24d6f505f65b74706b84426`。
- 合并 commit / main HEAD：`a25c911b8ea2c26756547cdeef66dc7672c0b2d5`。
- Web Push/PR CI run `52090996172`、`52091010024` success；Backend Push/PR CI run `52090996071`、`52091010065` success。
- 前端 TypeScript、Vitest、production build 通过；PostgreSQL 18 全量测试两次均为 159 passed，2275 warnings。
- 支持账单筛选、现金/银行转账/USDT 收款、部分支付、支付历史、支付冲正、CREDIT/DEBIT 审计调整、公司/宿舍人数账单。
- 宽带退款和人工调整按后端限制禁用；宽带权益不因生成账单提前延长。
- 无 schema migration。

## 31. 批次 G 门禁凭证与通行日志 Web（PR #33 开发中）

- 分支：`feature/web-access-control`，基线 main `a25c911b8ea2c26756547cdeef66dc7672c0b2d5`。
- 新增门禁凭证签发/撤销、随机凭证码生成、默认掩码显示、人员/房间筛选和最近通行日志。
- 不在 Web 端调用设备开门或模拟通行；真实门禁设备仍须使用独立设备认证头访问 `/access/attempt`。
- 后端继续验证人员与房间组织范围、ACTIVE 员工与有效企业宿舍关联、凭证日期、撤销和审计。
- 本批无 schema migration；CI 待验证。


## 32. 台账状态全面校准（2026-12-27）

本次逐一读取 GitHub PR #20–#33 状态并核对 main HEAD，确认全部已合并。此前台账顶部仍保留 PR #20 open/CI failed 的历史状态，与当前主干不一致，现已校准。

### 已合并批次与当前交付覆盖

- PR #20：平台超级管理员控制平面 API。
- PR #21：审计台账与交付计划文档。
- PR #22：平台控制台和租户工作区 Web 基础。
- PR #23：员工住宿与床位生命周期后端。
- PR #24：公司宿舍运营 Web。
- PR #25：银行流水对账后端。
- PR #26：银行流水对账 Web。
- PR #27：每设备独立密钥与认证心跳。
- PR #28：设备管理 Web。
- PR #29：组织/楼栋/房间资产 Web。
- PR #30：人员、租赁合同、租金账单 Web。
- PR #31：水电表、宽带预付费 Web。
- PR #32：财务收款、冲正、账单调整和人数计费 Web。
- PR #33：门禁凭证和通行日志 Web。

### 当前未完成重点（按优先级）

1. 租户成员/邀请管理 Web：新增账号、已有账号安全邀请、邀请撤销、平台身份接受邀请流程。
2. 维修工单领域：报修、分派、处理、验收、费用、审计。
3. 访客与停车：预约、授权、进出记录、停车位/车辆/费用。
4. 门禁凭证安全：当前 UI 默认掩码，但后端 access credential 仍以原始编码存储/返回；需要后续评估 hash-only、一次性签发和设备侧校验方案。
5. 财务增强：银行流水自动/半自动匹配、审批分权、日结和宽带权益退款冲回。
6. 生产上线：Debian 13、HTTPS、scheduler 启用、备份恢复、外部安全扫描、容量和故障演练。
7. 移动端：业主/住户/员工 Flutter app 与设备/通知集成。

### 本次新批次

- PR #34（开发中）：租户成员管理与已验证邀请 Web，包括现有账号邀请接受页面。
- 分支：`feature/platform-admin-console`。
- 基线 main：`02dff0b2e49acb8acbf08979af4993bb6a55b75d`。


## 33. PR #33 门禁凭证与通行日志 Web 完成

- PR #33 已合并：`feat(web): add access credential and entry log management`。
- HEAD：`a71e128af41ef6aaa466bcb972bbae87aab8d39d`；merge commit / main：`02dff0b2e49acb8acbf08979af4993bb6a55b75d`。
- Web Push/PR CI `52091424755`、`52091438856` success；Backend Push/PR CI `52091424763`、`52091438849` success。
- 前端 TypeScript/Vitest/production build 通过；PostgreSQL 18 全量测试：159 passed，2275 warnings。
- 门禁页面支持随机编码生成、签发/撤销、有效期、掩码显示、人员/房间筛选和最近 500 条通行日志。
- 安全风险保留：后端 access credential 当前仍保存原始 credential_code；UI 掩码不是存储层保护。需后续实施 hash-only 存储与一次性签发，并兼容设备侧验证。

## 34. 批次 H 租户成员与邀请 Web（PR #34 开发中）

- 分支：`feature/platform-admin-console`，基线 main `02dff0b2e49acb8acbf08979af4993bb6a55b75d`。
- 新增租户成员列表、创建新成员账号、邀请已存在平台账号、邀请撤销和邀请令牌一次性展示/复制。
- 新增独立平台身份邀请接受页面；必须使用被邀请的现有平台账号 token，邀请 token 通过 POST body 发送，不放入 URL。
- 接受成功响应补充 tenant_slug，便于受邀用户退出平台身份后登录目标租户。
- 不提供 username-only 绑定已有账号；不允许邀请平台超级管理员；保留邀请到期、一次性接受、租户订阅和用户配额事务约束。
- 本批需要 TypeScript/Vitest/build 和 PostgreSQL 18 全量 CI 验证；后端新增 tenant_slug 响应字段。


## 35. PR #34 租户成员与邀请 Web 完成

- PR #34 已合并：`feat(web): add tenant member management and verified invitation acceptance`。
- HEAD：`55c42cdbd6846e48adb6eb0c867ceea9ea737dea`；merge commit / main：`198633cd71eb3836e20205a01aa5867449e4951e`。
- Web Push/PR CI run `52092353008`、`52092355947` success；Backend Push/PR CI run `52092353011`、`52092355946` success。
- Web TypeScript/Vitest/production build 全通过；PostgreSQL 18 全量测试 Push/PR 均为 159 passed，2275 warnings。
- 支持成员列表、新账号创建、已有平台账号安全邀请、撤销待处理邀请、一次性令牌展示、平台身份接受邀请。
- 接受邀请响应增加 tenant_slug；原有账号精确匹配、一次性 token digest、到期、租户订阅、配额和审计逻辑保持不变。

## 36. 批次 H 维修工单领域（PR #35 开发中）

- 分支：`feature/maintenance-work-orders`，基线 main `198633cd71eb3836e20205a01aa5867449e4951e`。
- 新增 tenant DB MaintenanceWorkOrder / MaintenanceWorkOrderEvent 模型与 migration `0010_maintenance_work_orders`。
- 工单状态机：SUBMITTED → ACCEPTED → IN_PROGRESS ↔ WAITING_PARTS → COMPLETED；REJECTED/CANCELLED 为终态。
- 组织范围访问、房间与人员归属校验、租户有效成员分派、VIEWER 不可执行、分派员工进度权限复核。
- 创建/分派/状态变更/备注写入事件表；PostgreSQL trigger 禁止工单事件 UPDATE/DELETE。
- Web 页面支持提交报修、组织/状态筛选、分派、状态推进、备注和审计时间线。
- 不自动修改房间占用状态，不自动生成维修费用账单；费用审批/结算作为后续批次。
- 需要 PostgreSQL 18 migration、全量 pytest、Web TypeScript/Vitest/build 验证后合并。

 
## 37. PR #35 权限复核补充（2026-12-27）

- PR #35 最新审计基线 HEAD：`6f5cc21db6095e14d82f28af6e5a33a794a63a5d`；基线 main：`198633cd71eb3836e20205a01aa5867449e4951e`。
- 最新 Push 后端 CI `52093819327` success；PR Web CI `52093825378` success；PR Backend CI `52093825347` success。PostgreSQL 18 migration 与 pytest、Web typecheck/Vitest/production build 均通过。
- Review submissions 和 inline review threads 当前为空；Codex 自动审查因额度限制未完成，不作为审查通过证据。
- 独立代码复核发现：分派接口此前只验证租户成员有效且非 VIEWER，没有验证目标成员对工单所属组织具备 `can_read` 权限；会造成“分派成功但被分派人无法读取/推进工单”的死路。
- 已在 PR #35 分支追加修复：非租户管理员成员分派前必须具有该组织读取授权；新增回归测试覆盖无授权拒绝、有授权成功。
- 修复后的新 HEAD 必须重新通过 Push/PR 后端 PostgreSQL 18 全量测试、Web CI，并重新检查 review/threads 和 mergeable。通过前不得合并。
- 仍需评估维修工单是否需要单独的管理人员完工验收状态；当前 `COMPLETED` 可由被分派员工设置，不能将其误称为“管理员验收通过”。


## 38. PR #35 维修工单完成与总台账校准（2026-12-27）

- PR #35 已通过最新 HEAD 的全部三组 CI 并以 squash 合并：<https://github.com/Tony855/Property-Management-System/pull/35>。
- PR 最终 HEAD：`48e75de53aae4d46615ce7bbce2a12c29720d8f0`；合并提交及当前 main：`a1dd3a82f5a16083270641ee53633a7dad728922`。
- 最新 HEAD CI：Web PR run `52097224606` success；Backend PR run `52097224611` success；Backend Push run `52097219168` success。
- 合并前检查 PR state=open、mergeable=true、head/base SHA 与预期一致；Review submissions 和 inline review threads 为空。没有把空 Review 列表描述成人工审查通过。
- PR #35 独立复核发现并修复维修工单分派授权缺口：非租户管理员目标成员必须对工单组织拥有 `can_read` 权限；无授权返回 422，并新增“无授权拒绝/有授权成功”回归测试。
- 已交付：维修报修、组织/房间关联、优先级、分派、员工状态推进、备注、不可变事件时间线、组织访问控制和租户成员校验；新增 tenant migration `0010_maintenance_work_orders`。
- 业务边界：当前被分派员工可将工单设为 `COMPLETED`，这不是独立的管理人员验收。维修费用生成、审批和结算也未包含在本 PR。
- 交付统计校准：PR #1、#3–#35 已合并，共 34 个 PR，其中 PR #21 为台账/文档交付，另外 33 个为产品功能交付；PR #2 历史同步 PR 未合并。
- 本次合并后没有开放 PR（2026-12-27 检查）；下一阶段应以当前 main 为基线，优先开展访客管理与停车管理领域审计/实现，并同步处理门禁凭证原始编码存储的高风险问题。
- 生产上线仍未完成：没有服务器部署证据；Scheduler 尚未证明已在生产启用；备份恢复、真实门禁设备协议联调、移动端和容量/故障演练仍属于后续交付。


## 39. 门禁凭证 hash-only 安全整改（PR #37 开发中）

- 审计基线 main：`cbff2933ebda0655c3fdfed71f7a2271b590761a`。
- 原实现问题：tenant DB 的 `access_credentials.credential_code` 保存明文；创建与列表共用同一响应模型，列表接口可返回完整凭证编码；Web 页面可再次显示已存储编码。界面掩码不构成数据库安全保护。
- 本批目标：tenant DB 只保存 SHA-256 digest；签发接口仅在创建响应中一次性返回原始编码；列表接口只返回凭证 ID、人员/房间、有效期和状态；设备尝试接口对输入编码计算 digest 后匹配。
- 新 migration：`0011_access_credential_hash_only`，将既有编码批量转换为 digest，建立 digest 唯一约束，然后删除原始 `credential_code` 列。迁移不可逆，回滚必须使用迁移前备份；不能从 digest 恢复原始编码。
- Web 列表不再读取或显示原始编码；只在签发成功时显示一次，现有设备请求仍使用原始凭证编码，后端在服务端计算 digest 后校验。
- 新增/更新 API 测试：签发响应返回编码、列表响应不包含编码或 digest、设备凭证校验仍有效、撤销后拒绝、重复编码冲突。
- PR #37 已合并：`security(access): hash credentials and return codes once`。合并 commit / main HEAD：`44b71e116c6033a4198d300545d5ba7712641dd1`。
- 最新 HEAD 的 PostgreSQL 18 migration + pytest：164 passed，2281 warnings；Web TypeScript、Vitest、production build 全部成功。两项 PR checks `tests`、`web` 均 success。
- Review submissions 和 inline review threads 为空；合并前确认最新 head/base SHA、mergeable=true，并使用 expected_head_sha squash 合并。
- 安全注意：SHA-256 digest 对高熵随机编码适用；迁移会为既有凭证生成 digest，但低熵/短编码仍有离线字典猜测风险。建议在设备兼容窗口内逐批轮换为系统生成的高熵随机编码。真实设备协议联调和生产 TLS/密钥管理仍未完成。


## 40. 访客预约与出入场管理（PR #38 开发中）

- 基线 main：`44b71e116c6033a4198d300545d5ba7712641dd1`。
- 审计确认仓库此前没有 visitor/parking API、模型、数据库迁移或租户 Web 页面。
- 本批访客管理范围：租户组织内访客预约；可选关联房间和接待人；访客姓名/可选联系电话/来访事由；带时区的预约起止时间；管理员/物业经理审批或拒绝；预约取消；授权员工/管理员在预约有效时段登记入场和离场；不可变事件时间线。
- 权限：租户数据库隔离；每个读写操作按组织授权；TENANT_OWNER/TENANT_ADMIN/PROPERTY_MANAGER 审批；具备组织写权限的 STAFF 可登记预约和办理入场/离场；VIEWER 只读。
- 新 tenant migration：`0012_visitor_management`，创建访客预约与事件表、状态/时间约束、查询索引和不可变事件触发器。
- 新增后端路由 `/visitors`、Pydantic schemas、PostgreSQL 测试；新增租户 Web 访客管理页、导航和首页入口。
- PR #38 已合并：`feat(visitor): add tenant visitor reservation and entry lifecycle`。合并 commit / main HEAD：`cd48d9fcc6a3af198af5be41039e7a1974198b5c`。
- 最新 HEAD 的 PostgreSQL 18 tenant/platform migration + pytest：170 passed，2294 warnings；Web TypeScript、Vitest、production build 全部成功。PR/Push backend runs `52098551708`、`52098526662` 和 Web run `52098551554` 均 success。
- 本批不包含访客自助小程序、二维码/动态通行令牌、门禁硬件协议、自动过期 Scheduler、停车位/车辆/停车收费；预约有效期由 check-in 接口强制校验。停车管理单独列为后续批次。


## 41. 停车场、车辆与停车收费（PR #39 开发中）

- 基线 main：`cd48d9fcc6a3af198af5be41039e7a1974198b5c`。
- 当前仓库尚无车辆档案、停车位、停车授权、车辆进出场或停车收费实现。
- 本批范围：组织级停车位/费率；组织级车辆档案并可选关联人员；车辆停车许可与有效期；入场时校验有效许可、车辆状态和停车位可用性；离场时计算按小时费用；费用大于零时生成现有财务模块的 OTHER invoice；记录不可变进出场事件。
- 权限：租户隔离、组织读写授权；租户管理员/物业经理管理停车位、车辆和许可；具备组织写权限的 STAFF/管理员办理车辆入场和离场。
- 新增 tenant migration `0013_parking_management`、后端 API、PostgreSQL 测试、租户 Web 停车管理页面。
- 费用规则：离场时按小时向上取整，最低计费 1 小时；按入场时费率快照计算；金额大于零时生成现有财务模块的 OTHER 类型未付款账单，零费率不生成账单。
- 并发控制：车辆/停车位/许可/停车记录使用行锁，数据库 partial unique indexes 阻止同一车辆或同一停车位同时存在多条 IN_PARKING 记录。
- PR #39 已合并：`feat(parking): add vehicle permits, entry exit and fee billing`。合并 commit / main HEAD：`8723f014dd2373b7209ffb0809dac58e037eb750`。
- 最新 HEAD `df7b5497e56bbfe40f2772557962eb2aa9dfa85b` 的 PostgreSQL 18 migration + pytest：174 passed，2304 warnings；Web TypeScript、Vitest、production build 全部成功。Push/PR backend 与 Push/PR Web checks 均 success。
- 首轮 Web 单元测试发现停车管理测试对重复车牌文本使用单元素查询；已修正测试查询，最新 HEAD 全部 checks 通过。
- 本批不实现车牌识别摄像头/道闸硬件协议、自动扣款、停车月卡支付网关或第三方支付；停车费用以账单形式进入既有财务收款流程。


## 42. 停车管理交付确认与累计进度校准（2026-12-27）

- PR #39 已完成 squash merge；当前 main：`8723f014dd2373b7209ffb0809dac58e037eb750`。合并后没有开放 PR。
- 交付数量：PR #1、#3–#39 共 38 个已合并 PR；其中 36 个产品功能 PR、2 个台账/文档 PR（#21、#36）；PR #2 未合并。
- 本阶段连续交付：PR #35 维修工单；PR #37 门禁凭证 hash-only；PR #38 访客预约/审批/进出场；PR #39 停车位/车辆/许可/进出场/费用账单。
- 当前工程功能完成度估算约 68–73%（按模块权重人工估算，不等同测试覆盖率或生产就绪率）。
- 当前剩余高优先级：认证登录限流与会话撤销；跨租户/跨组织授权矩阵全量测试；访问设备低熵凭证轮换、设备 TLS/真实协议联调；租户数据库备份/恢复演练；Scheduler 生产安装启用；生产监控/容量测试。
- 中优先级：移动端 Flutter；访客自助预约/动态二维码；停车摄像头/道闸硬件接入；维修独立管理验收及费用闭环。
- 生产状态：未部署生产环境、未完成真实设备联调、未验证备份恢复；Scheduler 虽有代码和 systemd unit，尚无生产启用证据。不得把功能合并视为生产上线。
- 下一批建议优先审计并实施认证安全：登录失败限流、平台身份/租户访问 token 生命周期、会话撤销与用户/租户/成员停用后的即时失效；随后补齐跨租户授权测试矩阵。
