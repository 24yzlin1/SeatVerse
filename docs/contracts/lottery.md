# SeatVerse · 主办方抽奖契约（P2 · B5）

> 状态：已实现 ｜ 负责人：F ｜ 日期：2026-12-06
> 依据：`06_SeatVerse_P2任务清单` B5、`p2-api.md` §4.8—§4.10
> 适用：`backend/app/**/lotteries.py`、`frontend-alt/src/pages/organizer/Lottery.svelte`
> 说明：`api.md §3` 的 19—30 号索引待 A 合并；本文先固定 B5 的字段与规则。

---

## 1. 数据

两张表（`migrations/004_p2_lottery.sql`，全部 `CREATE TABLE IF NOT EXISTS`）：

| 表 | 关键字段 | 约束 |
|---|---|---|
| `event_lotteries` | `id`、`event_id`、`title`、`prize`、`winners_count`、`status`、`created_at`、`drawn_at` | 每个活动唯一一条；`status ∈ {open, drawn}`；`winners_count ∈ 1—50` |
| `lottery_winners` | `id`、`lottery_id`、`user_id`、`booking_id`、`drawn_at` | `UNIQUE (lottery_id, user_id)`：一人最多中一次 |

A1 之后一次预约只对应一个座位，同一用户可以有多条预约；**抽奖按 `user_id` 去重**，
`booking_id` 只保存该用户最低的一条有效预约，用于展示座位。

---

## 2. 接口

路径均以 `/api` 为前缀（由 `main.py` 的 `api_router` 统一挂载）；响应仍为
`{ code, message, payload }`，HTTP 恒 200。

| # | 方法 | 路径 | 权限 |
|---|---|---|---|
| 1 | GET | `/events/{id}/lottery` | 公开；携带归属主办方 token 时额外返回 `eligibleCount` |
| 2 | PUT | `/events/{id}/lottery` | 归属主办方 |
| 3 | POST | `/events/{id}/lottery/draw` | 归属主办方 |

### 2.1 `EventLottery`

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | integer | 抽奖编号 |
| `eventId` | integer | 活动编号 |
| `title` / `prize` | string | 标题 1—50 字、奖品 1—100 字（去首尾空白） |
| `winnersCount` | integer | 计划中奖人数，1—50 |
| `status` | `open` / `drawn` | 未开奖 / 已开奖 |
| `createdAt` | string | ISO 8601 |
| `drawnAt` | string \| null | 未开奖为 `null` |
| `eligibleCount` | integer \| null | 按用户去重的有效预约人数；**仅归属主办方可见**，公开请求为 `null` |
| `winners` | `LotteryWinner[]` | 未开奖为空数组；已开奖按中奖顺序 |

`LotteryWinner`：`userId`、`userName`、`seatLabel`（如 `3排5号`；对应预约被取消后为 `null`）、`drawnAt`。
公开响应**不含**邮箱、票号、预约编号。

### 2.2 配置（PUT）

请求体：

```json
{ "title": "现场抽奖", "prize": "定制帆布袋 × 2", "winnersCount": 2 }
```

语义：不存在则创建（`status = open`）；已存在且未开奖则覆盖；已开奖返回 `409`。
`winnersCount` 不是整数或越界返回 `400`。

### 2.3 开奖（POST）

无请求体。规则：

1. 与写中奖名单在同一 `BEGIN IMMEDIATE` 事务内完成；
2. 参与池 = 该活动 `bookings.status ∈ {reserved, used}`，按 `user_id` 去重；已取消不计入；
3. 参与人数 `< winnersCount` 时拒绝（`409`），不抽不满额；
4. 用 Python `random.sample` 抽取，保证一人一次；
5. 已开奖再次调用返回 `409`；P2 不提供重新开奖。

### 2.4 错误码

| code | 场景 |
|---|---|
| `400` | 字段为空/超长、`winnersCount` 越界、活动编号非法 |
| `401` | 配置或开奖未登录 |
| `403` | 已登录但不是本活动主办方 |
| `404` | 活动不存在；开奖时该活动未配置抽奖 |
| `409` | 已开奖再次配置/开奖；参与人数不足；并发开奖失败 |

后端 `message` 为英文（沿用当前后端统一风格），前端只展示 `toast`，不自行拼接文案。

---

## 3. 样例

| 文件 | 对应 |
|---|---|
| `samples/lottery-none.ok.json` | GET，未配置抽奖（`payload = null`） |
| `samples/lottery-get.ok.json` | GET，公开读取（`eligibleCount = null`） |
| `samples/lottery-save.ok.json` | PUT，归属主办方（`eligibleCount` 有值） |
| `samples/lottery-draw.ok.json` | POST draw，已开奖 + 中奖名单 |
| `samples/lottery-draw.error.409.json` | 重复开奖 |

---

## 4. 前端

- 路由：`/organizer/events/:id/lottery`（`organizer` 守卫）。
- 入口：主办方活动名单页顶栏的奖杯图标（`pages/organizer/Bookings.svelte`）。
- 页面：`pages/organizer/Lottery.svelte`，使用 `NavigationLayout` + `Description category="lottery"`，
  配置表单、开奖二次确认 `Drawer`、中奖名单 `Item`；加载态用 `Skeleton`，错误只 toast 或整页 `Error`。
- 未配置时表单为空，保存即创建；参与人数不足时“开始抽奖”按钮禁用并提示 `N/M`。

---

## 5. 验收与测试

`backend/tests/test_lotteries.py`（4 组，2026-12-06 全量 **53 passed**）：

1. 未配置返回 `null`；普通用户配置 `403`、未登录 `401`；负责人可创建/修改；非法字段 `400`；跨活动 `404`；他人主办方 `403`。
2. 同一用户两笔预约只占 1 个名额；开奖后 2 个不同用户中奖、座位标签非空；公开响应无邮箱/票号/`bookingId`；
   重复开奖 `409`、已开奖后配置 `409`；数据库 `lottery_winners` 行数/去重数与配置一致。
3. 已取消预约不计入参与池；人数不足开奖 `409`；降低人数后可开奖。
4. 未配置抽奖直接开奖返回 `404`。

```bash
cd backend
uv run pytest -q
uv run poe check      # pyright strict
cd ../frontend-alt
npm run check && npm run lint && npm run build
```

---

## 6. 变更记录

| 日期 | 变更 | 负责人 |
|---|---|---|
| 2026-12-06 | 首版：抽奖表、三个接口、按用户去重规则、前端页面与入口、4 组回归用例 | F |
