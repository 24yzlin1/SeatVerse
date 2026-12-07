# SeatVerse

SeatVerse 是面向校园活动的 3D 场馆选座与预约平台：参与者浏览活动、进入 3D 场馆选座并预约，主办方发布活动、查看名单并扫码核验电子票。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Svelte 5 + Vite + TypeScript + Tailwind CSS + shadcn-svelte |
| 3D | Threlte / Three.js（选座页） |
| 后端 | Python 3.13 + FastAPI + SQLite |
| 工程 | uv（后端）、npm（前端）、poe（后端任务） |

## 目录结构

```text
SeatVerse/
├── backend/                 FastAPI 后端
│   ├── app/                 四层：types / repos / core / scope
│   ├── main.py              应用入口
│   └── pyproject.toml       uv 依赖与 poe 任务
├── frontend-alt/            当前主前端（Svelte 5 + Vite）
├── frontend/                历史前端，保留作参考
│   └── src/                 App.svelte、app.css、common/、pages/、lib/
├── docs/
│   ├── collaboration.md     分支、提交信息与锁文件规范
│   ├── contracts/           接口、登录态、枚举、电子票、前端路由契约
│   └── requirements/        团队规划与规范文档副本
├── .github/                 PR 与 Issue 模板
└── README.md
```

当前主前端为 `frontend-alt/`，后续开发、启动与统一检查均使用该目录。座位与预约接口交接见 [E → C 契约](docs/contracts/seats-bookings.md)，选座运行与验收说明见 [新版选座模块](frontend-alt/src/pages/seatmap/README.md)。

## 启动三步

前置要求：

- Python 3.13 与 [uv](https://docs.astral.sh/uv/)
- Node.js 20+ 与 npm

```bash
# 1) 后端（终端 1）
cd backend && uv sync && uv run poe dev

# 2) 前端（终端 2，另开一个）
cd frontend-alt && npm ci && npm run dev

# 3) 浏览器打开
# http://localhost:5173
```

启动后：

- 前端：<http://localhost:5173>
- 后端：<http://localhost:8000>
- 前端通过 Vite 代理访问后端，浏览器请求统一走 `/api/...`；后端源码路由统一挂载在 `/api` 下（`APIRouter(prefix="/api")`），代理原样转发、不 rewrite。

首次使用空数据库时，在 `backend/` 执行 `uv run poe seed`，从仓库提供的后端数据初始化活动、场馆和座位。该命令跳过已有记录，不要通过 `--reset` 覆盖业务数据。选座应从活动列表进入实际活动；选座页和“我的预约”均请求后端，不再使用 1001 / 1002 的前端演示活动。

> 若 `npm ci` 因锁文件与 `package.json` 不同步而失败，先执行一次 `npm install` 重新生成锁文件，再按上面的命令启动。

## AI 助手与座位推荐

- **AI 助手对话**需要可用的模型 API。登录后，在活动详情页点击「AI 助手」即可提问。
- **AI 座位推荐**在未配置模型或模型调用失败时，仍会根据可用座位、人数和勾选的偏好给出规则推荐。配置模型后，模型会结合偏好和备注从候选座位中挑选一组，并给出推荐理由。登录后，打开活动的「立即选座」，点击「AI 推荐座位」，再点击「应用」将推荐结果填入选座。

### 本地配置模型

1. 在模型服务商处创建 API Key。两项功能共用一套后端配置。以下以 DeepSeek 为例。 [DeepSeek API 配置说明](https://api-docs.deepseek.com/)
2. 如果 `backend/.env` 不存在，将 [`backend/.env.example`](backend/.env.example) 复制为 `backend/.env`。在 `backend/.env` 中填写以下三项，将密钥占位符换成实际 API Key。该文件已被 Git 忽略。

   ```dotenv
   SEATVERSE_AI_BASE_URL=https://api.deepseek.com
   SEATVERSE_AI_API_KEY=YOUR_DEEPSEEK_API_KEY
   SEATVERSE_AI_MODEL=deepseek-flash
   ```

   使用 OpenAI 时，填入 OpenAI 的 API Key，将地址改为 `https://api.openai.com/v1`，模型可填 `gpt-4o-mini`。使用其他 OpenAI 兼容服务时，填写该服务的地址、密钥和模型名，并确认模型支持流式对话和 JSON 输出。后端会自动在地址后追加 `/chat/completions`。 [OpenAI 模型说明](https://developers.openai.com/api/docs/models/gpt-4o-mini)

3. 保存后，在 `backend/` 目录用 `uv run poe dev` 重启后端，再刷新页面试用。

`SEATVERSE_AI_TIMEOUT_SECONDS` 默认 20 秒，可调整后端等待模型的超时。`SEATVERSE_AI_DAILY_LIMIT` 默认每个账号每天 30 次，按 UTC 零点刷新。对话与推荐共用这份额度，规则推荐和失败的模型调用也可能计入。

## 检查入口

提交前跑一次统一检查。

Windows（PowerShell / cmd）：

```powershell
.\scripts\check.cmd
```

macOS / Linux / Git Bash：

```bash
bash scripts/check.sh
```

脚本依次执行前端 `check` / `lint` / `build`、禁用项扫描、同步端点扫描、后端 `mypy`、`pytest`（没有测试时容忍退出码 5），全部通过后输出 `ALL GREEN`。

检查链路包含禁用项扫描与同步端点扫描；接口文档快照归档在 [docs/api/openapi.json](docs/api/openapi.json)。

检查未通过不得合并；前端类型检查、后端 mypy 均要求零错误。

## 协作

- 分支模型、提交信息、锁文件规则与 PR 要求见 [docs/collaboration.md](docs/collaboration.md)。
- 接口与字段契约见 [docs/contracts/](docs/contracts/)；改接口前先改契约，再改实现。
- PR 模板与任务模板位于 `.github/`。
