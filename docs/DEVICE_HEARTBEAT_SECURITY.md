# 设备独立密钥、心跳与在线状态

## 1. 设备身份和密钥

设备身份存储在平台控制库 `platform_devices`，设备 UID 全局唯一。设备注册由租户所有者/管理员执行，服务端生成 256-bit 随机密钥（URL-safe 编码），只在注册响应中返回一次。

平台控制库只保存密钥 SHA-256 摘要，不保存原始密钥。设备请求使用 `X-Device-Key`；网关对请求密钥计算 SHA-256 后使用 `hmac.compare_digest` 比较。原始密钥和摘要都不会进入普通设备列表或审计日志。

## 2. 生命周期

- ACTIVE：允许心跳。
- INACTIVE：拒绝心跳；密钥保留，管理员重新激活后可继续使用。
- UNBOUND：终态；立即清除密钥摘要，拒绝后续心跳；设备 UID 仍保留，不能重新注册或跨租户认领。
- rotate-key：ACTIVE/INACTIVE 设备可轮换；旧密钥立即失效，新密钥仅返回一次。
- 已有设备在本 migration 后没有 api_key_hash，必须由租户管理员执行密钥轮换/重新签发后才能心跳。

## 3. 心跳和在线状态

设备每 60 秒建议发送一次：

`POST /device-gateway/{device_uid}/heartbeat`

Header：`X-Device-Key: <one-time-issued-device-key>`

JSON：
`{"firmware_version":"1.4.2","uptime_seconds":3600}`

平台只更新 last_seen_at、firmware_version、heartbeat_count 和 updated_at，不把心跳写入每次一条的审计日志，避免心跳放大平台审计表。设备列表按 ACTIVE 且最近 5 分钟内有心跳计算 `is_online`。该在线状态是服务端计算值，不是设备自行上报的可信状态。

## 4. 管理 API

| 方法 | 路径 | 作用 |
|---|---|---|
| POST | /tenant/devices | 注册设备，响应一次性 device_api_key |
| GET | /tenant/devices | 查看设备、在线状态、固件版本、心跳计数和密钥版本，不返回密钥 |
| POST | /tenant/devices/{id}/rotate-key | 轮换密钥，响应一次性新密钥 |
| POST | /tenant/devices/{id}/activate | 重新激活 INACTIVE 设备 |
| POST | /tenant/devices/{id}/deactivate | 停用并拒绝心跳 |
| POST | /tenant/devices/{id}/unbind | 终态解绑并清除密钥摘要 |

设备注册、轮换、停用、激活和解绑由租户所有者/管理员执行；设备网关心跳不需要租户 JWT，只接受独立设备密钥。

## 5. 数据库与审计

平台 Alembic revision：`0007_device_credentials`，基于 `0006_member_invitations`。新增 api_key_hash、api_key_version、key_rotated_at、firmware_version、heartbeat_count，并对密钥摘要建立唯一部分索引和有效性约束。

密钥轮换记录平台审计事件，但不记录明文密钥或摘要。心跳只更新设备最新状态，不产生逐心跳审计记录。

## 6. 当前边界

本批次只提供设备注册密钥、轮换、心跳和在线状态；没有设备遥测历史、告警规则、批量 OTA 或设备证书。既有 `POST /access/attempt` 仍使用原有租户 bearer + 共享 `EPMS_ACCESS_DEVICE_API_KEY` 机制；本次独立设备密钥用于心跳网关，不宣称已经替换门禁访问尝试接口的共享密钥。后续应单独迁移门禁访问尝试到 device_uid + 每设备密钥，并保持租户数据库路由可信。


## 设备独立密钥与心跳

- 注册设备时生成 256-bit 随机设备密钥；明文只在注册响应中返回一次。平台库仅保存 SHA-256 十六进制摘要。
- 设备端安全保存密钥，通过 HTTPS 请求 `POST /device-gateway/{device_uid}/heartbeat`，在 `X-Device-Key` 头中发送密钥；请求体包含 `firmware_version`，可选 `uptime_seconds`。
- 心跳仅允许 ACTIVE 且持有正确设备密钥的设备。成功后更新 `last_seen_at`、固件版本和心跳计数。
- 在线定义：最近 5 分钟内收到成功心跳；未来时间戳不被视为在线。
- 租户管理员可调用 `POST /tenant/devices/{device_id}/rotate-key` 轮换密钥，或调用 `POST /tenant/devices/{device_id}/revoke-key` 撤销密钥。轮换后旧密钥立即失效；撤销后设备不能继续心跳，重新轮换可签发新密钥。新明文仅在轮换响应返回一次。
- 停用设备拒绝心跳；解绑为终态并清空密钥摘要。设备密钥不在列表、详情或审计日志中返回。
- 设备必须校验服务端 TLS 证书；禁止将密钥写入普通日志、崩溃报告或明文配置仓库。丢失密钥时由管理员轮换。
- 当前网关仅实现身份认证和在线状态，不接收业务计量数据，不创建物业账单，也不实现 OTA/告警。


## 设备管理 Web 操作

租户端“设备管理”仅对租户所有者和租户管理员开放。支持设备登记、一次性密钥展示和复制、设备清单、最近心跳、固件版本、心跳计数、启用/停用、永久解绑、密钥轮换和显式撤销。注册/轮换后必须立即安全保存密钥；页面不持久化密钥，列表接口也不返回密钥明文。永久解绑不可恢复，设备 UID 仍保留全局唯一占用。
