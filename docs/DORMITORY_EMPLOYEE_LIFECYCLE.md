# 公司宿舍与员工住宿生命周期

## 1. 领域边界

公司员工归属企业组织（`OrgType.COMPANY`）；宿舍楼、房间和床位归属独立的宿舍组织（`OrgType.DORMITORY`）。二者通过 `dormitory_organization_links` 明确建立授权关系。员工档案不直接把企业组织改成宿舍组织，房间也不直接挂到企业组织。

人员目录仍使用现有 Person 主体，但员工必须是 `PersonType.EMPLOYEE`，并且具有唯一 EmployeeProfile。员工号在企业组织内唯一；部门属于企业组织。床位是 Room 下的独立资源。

## 2. 数据模型与不变量

- Department：企业部门，支持同企业的父子部门关系。
- EmployeeProfile：员工号、部门、入职日、在职/休假/离职状态。
- DormitoryOrganizationLink：企业与宿舍组织的显式授权关系。
- DormitoryBed：宿舍房间内的床位编号；房间内编号唯一。
- DormitoryStayRequest：员工住宿申请和审批状态；每名员工最多一个待审批申请。
- DormitoryBedAssignment：床位占用历史、预计退宿日期、实际退宿日期。
- DormitoryStayEvent：入住、调宿、退宿、离职等追加式历史事件。

PostgreSQL 约束：

1. 同一床位最多一个 `ACTIVE` assignment（部分唯一索引）。
2. 同一员工最多一个 `ACTIVE` assignment（部分唯一索引）。
3. 同一员工最多一个 `PENDING` stay request（部分唯一索引）。
4. 床位编号在房间内唯一。
5. 员工编号在企业组织内唯一，Person 与 EmployeeProfile 一对一。
6. 日期约束禁止预计/实际退宿日期早于入住日期。
7. DormitoryStayEvent 由数据库触发器保护，禁止 UPDATE/DELETE。

审批时对申请、员工、床位加行锁，并依赖数据库部分唯一索引作为最终并发防线；不能只靠 API 查询来保证床位不重复。

## 3. 生命周期

### 员工建档
1. 创建 COMPANY 组织和部门。
2. 在 Person 中创建 `person_type=employee` 的人员。
3. 创建 EmployeeProfile，校验人员组织、部门组织和员工号唯一性。

### 宿舍资源
1. 创建 DORMITORY 组织。
2. 在该组织下创建 Building、Room。
3. 创建企业到宿舍组织的有效授权链接。
4. 为宿舍房间建立床位；床位状态 AVAILABLE / MAINTENANCE / INACTIVE。

### 入住申请与审批
1. 在职员工提交住宿申请，指定宿舍组织和日期。
2. 管理员审核并选择床位。
3. 系统验证企业-宿舍链接、组织访问、员工在职状态、床位状态和当前占用。
4. 同一事务中写入 assignment、更新申请状态并追加不可变事件。

### 调宿
1. 锁定当前 assignment、员工、旧床位和新床位。
2. 校验调宿生效日严格晚于原入住日。
3. 结束旧 assignment（前一日），建立新 assignment（生效日），在同一事务中追加转出/转入事件。
4. 任何目标床位冲突导致整个事务回滚。

### 退宿
1. 校验退宿日期不早于入住日。
2. 将 assignment 标记 ENDED，记录结束人、日期和原因。
3. 追加不可变退宿事件。历史分配不物理删除。

### 员工离职联动
1. 将 EmployeeProfile 标记 LEFT，记录离职日期。
2. 将 Person 标记非活跃。
3. 若存在有效床位分配，自动结束住宿并追加离职事件。
4. 撤销该人员所有 ACTIVE 门禁凭证。
5. 同一事务写入 SecurityAuditEvent 和 DormitoryStayEvent。

离职接口要求调用者同时拥有员工企业组织和实际宿舍组织的写权限；不允许以企业权限为由静默修改无权管理的外部宿舍资源。

## 4. API

所有业务 API 都要求租户 bearer token，并使用 tenant database session。

| 方法 | 路径 | 作用 |
|---|---|---|
| POST | /dormitory/departments | 创建企业部门 |
| GET | /dormitory/departments?organization_id= | 部门列表 |
| POST | /dormitory/employees | 将现有员工 Person 关联为员工档案 |
| POST | /dormitory/employees/onboard | 原子创建 Person 与 EmployeeProfile |
| GET | /dormitory/employees?organization_id= | 员工列表 |
| POST | /dormitory/organization-links | 授权企业使用宿舍组织 |
| POST | /dormitory/beds | 创建床位 |
| GET | /dormitory/beds?dormitory_organization_id= | 床位列表及占用状态 |
| PATCH | /dormitory/beds/{bed_id}/status | 设置可用/维修/停用 |
| POST | /dormitory/stay-requests | 创建入住申请 |
| GET | /dormitory/stay-requests?dormitory_organization_id= | 申请列表 |
| POST | /dormitory/stay-requests/{id}/approve | 审批并分配床位 |
| POST | /dormitory/stay-requests/{id}/reject | 拒绝申请 |
| GET | /dormitory/assignments?dormitory_organization_id= | 入住/历史分配列表 |
| POST | /dormitory/assignments/{id}/move | 调宿 |
| POST | /dormitory/assignments/{id}/checkout | 退宿 |
| POST | /dormitory/employees/{id}/offboard | 员工离职及联动清理 |
| GET | /dormitory/employees/{id}/events | 员工住宿事件历史 |

## 5. 权限和隔离

- 所有路由使用 `get_tenant_db`，不得回退到 bootstrap `DATABASE_URL` 业务 session。
- 写操作仅允许租户所有者、租户管理员或物业经理。
- 员工数据按企业组织范围过滤；宿舍床位按宿舍组织范围过滤。
- 入住申请和分配列表同时校验宿舍组织和员工所属企业组织，避免仅有宿舍访问权的用户读取其他企业员工标识。
- 跨企业/宿舍关系必须有有效 link；普通人员与房间的跨组织门禁授权仍被拒绝。
- 离职自动撤销门禁凭证；后续设备端尝试会因凭证状态已撤销而拒绝。

## 6. 当前范围限制

本批次交付后端领域模型、迁移、API 和集成测试。Web 界面尚未覆盖员工、部门、床位、申请审批、调宿和离职操作；HR 系统自动同步、工资/考勤联动、宿舍费用自动账单、批量导入和通知也不在本批次完成范围内。不能把后端 API 完成标记为完整宿舍产品上线。


## 7. 审计事件

部门、员工档案、企业-宿舍链接、床位创建和床位状态变更写入 SecurityAuditEvent。住宿申请创建、审批、拒绝、分配、调宿、退宿和离职写入 DormitoryStayEvent；离职同时写 SecurityAuditEvent。住宿事件由数据库触发器禁止更新/删除，保留员工住宿全生命周期轨迹。

员工离职必须使用专用 offboard API。现有 `DELETE /persons/{person_id}` 对具有未完成 EmployeeProfile 的员工返回 409，避免绕过住宿结束和门禁凭证撤销流程。


员工新建优先使用 `POST /dormitory/employees/onboard`。该接口在同一数据库事务中创建 Person、EmployeeProfile 和审计记录；员工号冲突时整体回滚，避免只创建人员主体而未创建员工档案。
