# EPMS Web 管理端

当前批次建立 React + TypeScript + Vite 前端基础，并实现平台控制平面基础页面。

## 技术栈

- React 18 + TypeScript
- Vite 6
- React Router 6
- Vitest + Testing Library
- Lucide icons

## 本地开发

进入 web 目录执行 npm install，再执行 npm run dev。默认地址为 http://localhost:3000。/api 请求会代理到 http://127.0.0.1:8000，并去掉 /api 前缀。可通过 EPMS_API_PROXY_TARGET 修改后端地址。

## 构建和测试

执行 npm run typecheck、npm test 和 npm run build。

## 身份边界

- 平台管理员登录使用 POST /auth/platform-token，得到独立 platform identity token。
- 租户用户登录使用 POST /auth/token，必须提供 tenant_slug，得到带租户上下文的 tenant access token。
- 两类 token 使用独立的内存态 session，不写入 localStorage/sessionStorage，不互相替代。
- 当前后端没有 refresh/revoke/logout token API；前端退出会清除当前页面的内存态 token，页面刷新需要重新登录。
- 受保护路由根据 session.kind 分离平台页面与租户页面。最终权限仍由后端每个请求重新验证，前端路由不能代替 API 授权。

## 当前已实现页面

- 平台管理员登录、租户用户登录
- 平台总览
- 租户目录和筛选
- 租户详情、暂停/恢复原因确认
- 租户最近审计记录
- 租户工作区基础壳

平台控制台 API 依赖后端 PR #20 合并。租户工作区业务模块将在后续批次实现。本批次不声称已经完成宿舍、财务、门禁或物业运营全流程。

## 公司宿舍业务页面

租户工作区的“公司宿舍”页面提供企业/宿舍组织选择、企业宿舍授权、部门与员工建档、床位管理、入住申请与审批、调宿、退宿及离职确认。员工新建使用后端原子化 onboard API，避免先创建 Person 后创建 EmployeeProfile 失败而留下孤立人员记录。离职操作有二次确认，并由后端执行住宿结束、人员停用和门禁撤权。

## 银行流水对账页面

租户端“银行对账”页面支持 UTF-8 CSV 预览、SHA-256 文件去重、按组织导入、批次列表、状态筛选和分页。对有建议的流水可人工选择 Payment 确认/拒绝，也可对未匹配 CREDIT 流水手工输入 Payment ID 后确认。DEBIT 手续费可忽略。浏览器只提交解析后的结构化数据，不上传原始文件；当前仅支持 USD。


## 设备管理

租户端“设备管理”页面仅对租户所有者和管理员开放。管理员可登记设备并一次性查看/复制设备密钥，查看设备状态、最近心跳、固件版本和心跳计数，并执行启用、停用、永久解绑、密钥轮换和显式撤销。设备密钥不会出现在列表接口或浏览器持久化存储中；请在注册/轮换响应后立即写入设备安全存储。设备通过 HTTPS 调用 `POST /device-gateway/{device_uid}/heartbeat`，使用 `X-Device-Key` 头认证。


## 物业资产管理

租户端“物业资产”页面支持创建组织（物业项目/企业/宿舍/出租物业）、楼栋和房间/单元，查看组织、楼栋与房间清单并按组织和楼栋筛选。创建操作仅对租户所有者/管理员开放；后端继续校验组织对象权限和套餐楼栋/房间配额。
