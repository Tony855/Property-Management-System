# 出租房 / 物业 / 公司 / 宿舍管理系统

面向出租房、物业、公司、宿舍等多种业态的统一管理后台 API,涵盖门禁权限、水电计费、宽带预付费、按人数收费、租金账单与现金/USDT 支付。

货币单位统一为 **USD($)**。

## 功能概览

- **组织管理**:支持物业(property)、出租房(rental)、公司(company)、宿舍(dormitory)四种组织类型
- **楼栋/房间管理**:支持多楼栋、多房间,设计目标为 **2500 房间** 规模运营级部署
- **人员管理**:租户、公司员工、宿舍人员,支持 **1000 户 / 20000 人员** 规模,支持按人员数量收费(company / dormitory)
- **租赁合同**:签约、退租,自动维护房间空置/占用状态
- **门禁管理**:门禁权限发放/撤销、开门尝试记录(软件层面记录权限与日志,不绑定具体硬件协议,可后续按需对接)
- **水电管理**:水表/电表登记,按抄表读数自动计算用量与账单金额
- **宽带预付费**:按带宽(Mbps)套餐包月预付费,支持续费、到期检测
- **账单与支付**:统一账单模型,支持现金(cash)与 USDT 两种支付方式,USDT 支付强制要求链上交易哈希
- **按人数收费**:公司/宿舍类型组织按当前在职/在住人数 × 单价自动生成账单

## 技术栈

- Python 3.12 + FastAPI + SQLAlchemy 2.0
- PostgreSQL(生产) / SQLite(本地开发与测试默认)
- Pytest 测试套件(含 2500 房间 / 2000+人员规模压测)
- Docker / docker-compose 一键部署

## 快速开始(本地开发,SQLite)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

访问交互式 API 文档: http://localhost:8000/docs

## 生产部署(PostgreSQL + Docker）

```bash
cp .env.example .env   # 按需修改数据库密码
docker compose up -d --build
```

默认服务监听 `http://localhost:8000`,数据库密码请务必在 `docker-compose.yml` / `.env` 中修改为强密码后再用于生产环境。

## 运行测试

```bash
pip install -r requirements.txt
pytest tests/ -v
```

测试套件包含:
- 出租房完整流程(签约→生成账单→现金/USDT 支付→退租)
- 门禁权限授予/撤销/拒绝场景
- 宽带预付费订阅与续费(按带宽包月计费)
- 公司/宿舍按人数收费(含人员离职/退宿后自动从计费人数中剔除)
- **2500 房间、2000+人员规模数据压测**,验证运营级部署下核心读写路径稳定

## 数据模型简述

| 模块 | 核心表 |
|---|---|
| 组织 | `organizations`(物业/公司/宿舍/出租房) |
| 房产 | `buildings`, `rooms` |
| 人员 | `persons`, `contracts` |
| 门禁 | `access_credentials`, `access_logs` |
| 水电 | `utility_meters`, `utility_readings` |
| 宽带 | `broadband_plans`, `broadband_subscriptions` |
| 账单支付 | `invoices`, `payments`, `headcount_billing_records` |

## 主要 API 一览

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/organizations` | 创建物业/公司/宿舍/出租房组织 |
| POST | `/buildings` `/rooms` | 创建楼栋/房间 |
| POST | `/persons` | 创建人员(租户/员工/宿舍人员) |
| POST | `/contracts` | 签订租赁合同 |
| POST | `/invoices/rent` | 生成租金账单 |
| POST | `/access/credentials` | 发放门禁权限 |
| POST | `/access/attempt` | 模拟一次刷卡/刷码,记录开门成功/拒绝 |
| POST | `/utilities/meters` | 登记水/电表 |
| POST | `/utilities/readings` | 提交抄表读数,自动生成水电账单 |
| POST | `/broadband/plans` | 创建宽带带宽套餐 |
| POST | `/broadband/subscriptions` | 开通宽带预付费订阅 |
| POST | `/broadband/subscriptions/{id}/renew` | 续费(现金/USDT) |
| POST | `/headcount-billing` | 按当前人数生成公司/宿舍管理费账单 |
| POST | `/payments` | 登记支付(现金/USDT) |

## 安全提示

- `docker-compose.yml` 中的数据库密码仅为示例,生产环境务必修改
- USDT 支付仅记录链上交易哈希,本系统不托管私钥、不发起链上转账,需自行核对到账
- 当前版本未内置用户认证/鉴权(登录、角色权限),生产部署前需在网关层或应用层增加身份认证与权限控制
