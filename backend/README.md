# SeatVerse 后端

FastAPI + SQLite，Python 3.13；依赖与任务由 uv / poe 管理。

## 目录

```text
backend/
├── app/
│   ├── types/      数据模型与响应结构
│   ├── repos/      数据库访问与迁移
│   ├── core/       业务用例
│   └── scope/      HTTP 入口（路由、参数校验）
├── main.py         应用入口、路由挂载与 CORS
├── scripts/        migrate.py、seed.py
└── pyproject.toml  uv 依赖与 poe 任务
```

## 环境变量

复制 `.env.example` 为 `.env`（`.env` 不入库）：

| 变量 | 作用 | 默认/示例 |
|---|---|---|
| `SEATVERSE_DATABASE_PATH` | SQLite 文件路径；相对路径按 `backend/` 解析 | `.db/data.db` |
| `SEATVERSE_JWT_SECRET` | JWT 签名密钥，至少 32 个字符 | `dev-only-change-me-0123456789abcdef` |

- 未设置数据库路径时使用 `backend/.db/data.db`，目录和文件已被 `.gitignore` 忽略。
- 生产环境必须显式设置 `SEATVERSE_JWT_SECRET`，不要使用示例值。

## 启动

```powershell
cd backend
uv sync
uv run poe dev
```

等价于 `uv run uvicorn main:app --reload`；启动后接口文档在 <http://localhost:8000/docs>。

## 路由与前缀

- 所有源码路由统一挂载在 `/api` 下（`APIRouter(prefix="/api")`），不使用 `--root-path`。
- 前端开发服务器把 `/api` 原样代理到后端，不做 rewrite。
- 生产网关不要剥掉 `/api` 前缀。
- CORS 允许 `http://localhost:5173` 与 `http://127.0.0.1:5173`。

## 常用任务

| 命令 | 作用 |
|---|---|
| `uv run poe dev` | 热重载启动 |
| `uv run poe start` | 直接启动 |
| `uv run poe check` | mypy 检查 `app`、`scripts`、`main.py` |
| `uv run poe test` | 运行 pytest；没有测试时退出码为 5 |
| `uv run poe migrate` | 执行数据库迁移 |
| `uv run poe seed` | 导入演示数据 |
| `uv run --frozen python -m scripts.report_concurrency` | 连续 5 轮，每轮 10 个账号同时抢同一座位 |
| `uv run --frozen python -m scripts.report_ticket_flow` | 核对报告表 5 的预约、取消和核验数据 |
| `uv run --frozen python -m scripts.report_seat_layouts` | 核对报告图 5 和表 6 的 3 种布局及 18 次推荐 |

三个实验均在 `backend/` 目录运行，各自启动临时服务和数据库，结束后自动清理。详见[项目报告实验复测记录](../docs/testing/SeatVerse_报告实验复测.md)。

## 种子数据

```powershell
uv run poe seed
```

此命令先迁移数据库，再从仓库的 `scripts/data/` 导入活动、固定场馆座位和开发账号；已存在的记录跳过，可以重复执行。运行后终端会打印账号；数据写入 `.db/`，不会进入仓库。只有明确需要清空全部本地数据时才使用 `--reset`。

前端选座与“我的预约”均读取上述数据库的真实接口，不再显示独立的前端模拟活动。已有业务数据的环境按现有数据库启动即可，无需重新导入种子数据。

## 预约通路

当前前端为 `frontend/`。座位、预约、筛选、统计、成功／失败样例及十用户真实 HTTP 并发命令见 [E → C 交接契约](../docs/contracts/seats-bookings.md)。

- `POST /api/bookings` 创建预约，座位占用、预约、座位明细和票号在同一事务中提交；抢座冲突返回业务码 `409`。
- `GET /api/bookings/me?page=1&pageSize=20` 只查询当前用户，包含取消记录，按创建时间及编号倒序排列。
- 上述查询支持可组合的 `eventId` 与逗号分隔 `status=reserved,used,cancelled`，先按本人筛选再分页；`GET /api/events/{id}/seat-statistics` 返回本场初始化座位的聚合计数。
- `POST /api/bookings/{id}/cancel` 校验本人、预约状态和活动开始时间；在一个事务中取消预约、释放座位并解除有效占用，不物理删除历史记录。
- 草稿发布时同步初始化场馆的活动座位；已有座位状态不会被重置。
- 参数校验失败返回 HTTP 200 的统一信封，业务码为 `400`；鉴权、资源和冲突语义见 `docs/contracts/`。
