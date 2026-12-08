# 多市场行情 + 资产管理平台（PMS）架构设计

> 状态：M1（骨架 + 数据源配置 + ccxt 适配器）已实现，M2 及之后尚未开始。运行方式见 `README.md`。

## 1. 目标与范围

一个自用的单用户平台，解决两件事：

1. **看行情**：把 A 股、港股、美股、加密货币、预测市场（Polymarket / Kalshi 等）的行情，通过可配置的 API 数据源统一接入、统一落库、统一展示。
2. **算资产**：手工维护各品种的持仓数量，系统按最新价和汇率折算，得到总资产规模、分布和净值曲线。

明确不做（至少第一阶段不做）：下单交易、多用户/权限体系、逐笔/Level-2 级别的高频行情、策略回测。

## 2. 技术栈

| 层 | 选型 | 理由 |
|---|---|---|
| 前端 | React + TypeScript + Vite，TanStack Query，Ant Design，lightweight-charts（K 线）+ ECharts（分布图） | 表格/表单密集型后台，AntD 最省事；lightweight-charts 是 TradingView 开源的 K 线库 |
| 后端 | Python 3.12 + FastAPI，SQLAlchemy 2（async）+ Alembic，httpx，APScheduler | 行情生态（AkShare、Tushare、ccxt、yfinance）几乎都在 Python；FastAPI 原生 async 适合大量外部 API 调用 |
| 数据库 | **PostgreSQL 16 + TimescaleDB 扩展** | 见下 |
| 部署 | docker-compose（db / backend / frontend 三个容器） | 自用，一条命令起 |

**为什么是 PostgreSQL + TimescaleDB：** 这个系统同时有两种数据——持仓、账户、配置这类需要事务和外键的关系数据，以及行情这类只追加、按时间查询的时序数据。TimescaleDB 是 Postgres 的扩展，行情表建成 hypertable 后自动按时间分区、可压缩、可做连续聚合（1 分钟 → 日线），而业务表仍是普通 Postgres 表，两边可以直接 JOIN。一个库解决，不需要额外维护 InfluxDB / ClickHouse。

刻意不引入的组件：Redis、Celery、Kafka。单用户、几十到几百个标的、秒级到分钟级轮询，进程内调度器 + Postgres 足够；等真的遇到瓶颈再加。

## 3. 总体架构

```
┌──────────────────────────── React 前端 ────────────────────────────┐
│  行情看板(自选)   标的详情/K线   持仓与资产   数据源配置   任务监控   │
└───────────────────────────────┬────────────────────────────────────┘
                                │ REST + SSE(行情推送)
┌───────────────────────────────┴────────────────────────────────────┐
│                          FastAPI 后端                               │
│                                                                    │
│  API 层        /sources  /instruments  /quotes  /holdings  /nav    │
│  ───────────────────────────────────────────────────────────────   │
│  服务层   ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│           │ 行情服务      │  │ 组合/估值服务 │  │ 数据源管理    │     │
│           │ 查询/归一化   │  │ 市值/汇率/净值│  │ 配置/凭证/测试│     │
│           └──────┬───────┘  └──────┬───────┘  └──────┬───────┘     │
│  ───────────────────────────────────────────────────────────────   │
│  采集层   调度器(APScheduler) ──▶ 采集任务 ──▶ 适配器(Adapter)      │
│                                                                    │
│           ┌────────┬────────┬────────┬────────┬──────────┬──────┐  │
│           │AkShare │Tushare │ Futu   │yfinance│ ccxt/    │Poly- │  │
│           │        │        │OpenAPI │Polygon │ Binance  │market│  │
│           └────────┴────────┴────────┴────────┴──────────┴──────┘  │
└───────────────────────────────┬────────────────────────────────────┘
                                │
              ┌─────────────────┴─────────────────┐
              │   PostgreSQL + TimescaleDB         │
              │   业务表 │ 行情 hypertable │ 快照   │
              └───────────────────────────────────┘
```

数据流只有一个方向：**外部 API → 适配器 → 归一化 → 落库 → 服务层读库 → 前端**。前端和估值逻辑永远只读自己的库，不直接打外部 API——这样外部源挂了页面照常能看（只是数据变旧），也便于限流控制。

## 4. 核心设计：数据源适配器

这是"方便配置不同行情 API"的关键。每个数据源实现同一个接口，声明自己的能力；平台只面向接口编程。

```python
class MarketDataAdapter(Protocol):
    type: ClassVar[str]                      # "akshare" / "binance" / "polymarket" ...
    config_schema: ClassVar[type[BaseModel]] # 该源需要的配置项（api_key、base_url、代理等）
    capabilities: ClassVar[set[Capability]]  # QUOTE / BARS / SEARCH / FX
    asset_classes: ClassVar[set[AssetClass]] # 支持哪些市场

    async def test_connection(self) -> HealthResult
    async def search_instruments(self, keyword: str) -> list[InstrumentInfo]
    async def fetch_quotes(self, symbols: list[str]) -> list[Quote]
    async def fetch_bars(self, symbol: str, interval: str, start, end) -> list[Bar]
```

要点：

- **配置表单由后端驱动**：`config_schema` 是 Pydantic 模型，导出 JSON Schema 给前端自动渲染表单。新增一种数据源只需要写一个适配器类，前端零改动。
- **凭证加密**：API Key 用 Fernet 加密后存库，主密钥放环境变量；接口返回时一律打码。
- **两级扩展**：
  - 代码级适配器——针对有 SDK 或结构复杂的源（AkShare、ccxt、Futu）。
  - 通用 HTTP 适配器——在页面上填 URL 模板、请求头、JSONPath 字段映射（价格在哪个字段、时间在哪个字段），不写代码就能接一个简单的 REST 行情接口。建议放第二阶段。
- **符号映射**：同一标的在不同源里代码不同（腾讯：`0700.HK` / `HK.00700` / `00700`）。平台内部用统一 ID，`instrument_source` 表记录"这个标的在这个源里叫什么"，并带优先级，主源失败时自动降级到备源。
- **限流与容错**：每个源独立的令牌桶、超时、指数退避重试；连续失败则标记为 degraded 并在监控页展示。

### 建议的首批数据源

| 市场 | 首选（免费/易得） | 备选/进阶 |
|---|---|---|
| A 股 | AkShare | Tushare Pro（需积分 token） |
| 港股 | AkShare | Futu OpenAPI（需本地跑 OpenD，实时性好） |
| 美股 | yfinance | Polygon / Finnhub / Alpaca（需 key） |
| 加密货币 | ccxt（Binance / OKX 公共行情，无需 key） | CoinGecko（长尾币种） |
| 预测市场 | Polymarket Gamma + CLOB API（公开） | Kalshi API |
| 汇率 | Frankfurter（ECB 数据，免费无 key） | 用加密源取 USDT/USDC 价 |

> 这些都是我基于已知信息的建议，各源的免费额度、延迟、大陆网络可达性需要在实现时逐一实测。AkShare / yfinance 属于抓取型接口，稳定性不如正式 API，所以才需要上面的主备降级。

## 5. 数据模型

```
data_source            数据源实例：type、name、config(jsonb, 加密)、enabled、状态
instrument             统一标的：asset_class、market、symbol、name、currency、
                       multiplier、meta(jsonb)、expires_at
instrument_source      标的 ↔ 数据源映射：source_symbol、priority
watchlist / watchlist_item   自选分组

quote_latest           每个标的一行最新价（upsert）：price、prev_close、change_pct、
                       volume、ts、source_id            —— 看板和估值都读它
price_bar  [hypertable]  K 线：instrument_id、interval、ts、o/h/l/c、volume
fx_rate    [hypertable]  汇率：base、quote、ts、rate

account                账户/容器：券商户、交易所、钱包…  name、type、currency
holding                持仓：account_id、instrument_id、quantity、avg_cost
holding_change         持仓变更流水（每次手动改数量都记一笔，可审计、可回溯）
portfolio_snapshot [hypertable]  每日快照：总资产、按资产类别/币种/账户的拆分(jsonb)
holding_snapshot   [hypertable]  每日逐持仓快照：quantity、price、fx、market_value

collect_job / collect_run    采集任务配置与运行日志
```

几个关键决定：

- **`asset_class` 枚举**：`stock_cn` / `stock_hk` / `stock_us` / `crypto` / `prediction` / `cash` / `fund` / `custom`。差异化属性放 `meta` jsonb，不为每个市场建子表。
- **预测市场怎么建模**：每个 outcome（某事件的 YES 或 NO）是一个独立 instrument，价格 0~1，计价币 USDC，`expires_at` 为结算时间，`meta` 存事件标题、market/condition id。持仓市值 = 份额 × 当前价，和股票完全同构；结算后价格归 0 或 1。
- **现金也是标的**：`asset_class=cash`，价格恒为 1，币种即自身。这样"总资产"自然包含现金和稳定币，不用特殊分支。
- **`custom` 手动标的**：没有数据源的资产（私募、房产、借出款），价格手填，同样参与汇总。
- **持仓先手填，流水后补**：你的需求是"自定义数量"，所以第一阶段直接编辑 `holding.quantity`，系统自动写 `holding_change` 留痕。完整的交易流水（买卖、分红、手续费 → 推导持仓和已实现盈亏）是第二阶段的事，届时 `holding` 变成由流水派生，表结构不用推翻。
- **金额精度**：全链路 `Decimal` / `NUMERIC`，不用 float。加密货币数量用 `NUMERIC(38,18)`。
- **时间**：库里一律 UTC `timestamptz`；各市场的交易时段和时区放在 market 配置里，展示时再转换。

## 6. 采集调度

- 每个 `collect_job` = 数据源 + 标的范围（某个自选组 / 全部持仓）+ 频率 + 类型（quote / bars / fx）。
- **只采需要的**：采集范围 = 自选 ∪ 持仓，不做全市场落库。
- **按交易时段调度**：A/港/美股只在各自开盘时段内高频轮询（如 5~15 秒），收盘后停；加密和预测市场 7×24。收盘后跑一次日线补全。
- 报价写入：upsert `quote_latest`，同时按需追加到 `price_bar`（分钟级）。日线优先从源直接拉，其次由 TimescaleDB 连续聚合生成。
- 保留策略：分钟线保留 N 天后压缩/清理，日线永久。
- 第一阶段全部用 REST 轮询。加密货币的 WebSocket 推送作为后续优化，接口上留 `stream_quotes()` 的位置即可。

## 7. 估值与资产测算

```
持仓市值(计价币) = quantity × last_price × multiplier
持仓市值(本位币) = 持仓市值(计价币) × fx(计价币 → 本位币)
总资产          = Σ 所有持仓市值(本位币)
```

- **本位币可配置**（CNY / HKD / USD），页面上可一键切换查看币种。汇率走 `fx_rate`，交叉盘通过 USD 中转；USDT/USDC 默认按 1 USD，可选按实际价。
- **实时视图**：读 `holding` JOIN `quote_latest` JOIN 最新 `fx_rate`，现算。数据量小，不需要缓存。
- **每日快照**：定时任务（如每天 UTC 00:00，或各市场收盘后）把当时的持仓、价格、汇率、市值写入快照表，这是净值曲线和历史归因的数据来源。快照存"当时用的价格和汇率"，事后不重算，保证历史可复现。
- **产出指标**：总资产、今日盈亏、浮动盈亏（需要 avg_cost）、按资产类别/市场/币种/账户的分布、集中度（前 N 大持仓占比）、净值曲线。
- **价格陈旧标记**：每个持仓带上所用报价的时间戳；休市或源故障导致价格过期时，在界面上明确标出，避免对着旧价格误判。

## 8. 后端 API 草案

```
GET/POST/PUT/DELETE /api/sources            数据源 CRUD
GET   /api/sources/types                    可用适配器类型 + 配置 JSON Schema
POST  /api/sources/{id}/test                测试连通性

GET   /api/instruments/search?q=&source=    经数据源搜索标的
POST  /api/instruments                      添加标的（自动建映射）
GET   /api/watchlists ...                   自选分组 CRUD

GET   /api/quotes?watchlist=                最新报价列表
GET   /api/quotes/stream                    SSE 推送报价更新
GET   /api/bars/{instrument_id}?interval=&start=&end=

GET/POST/PUT/DELETE /api/accounts
GET/POST/PUT/DELETE /api/holdings
GET   /api/portfolio/summary?base=CNY       总资产 + 各维度拆分
GET   /api/portfolio/nav?from=&to=          净值曲线

GET   /api/jobs, /api/jobs/{id}/runs        采集任务与运行日志
```

前端行情刷新：第一阶段用 TanStack Query 定时 refetch（实现最简单），之后换成 SSE。

## 9. 前端页面

1. **行情看板**：按自选分组/市场分 tab 的报价表，涨跌着色、迷你走势图、数据新鲜度标记。
2. **标的详情**：K 线 + 基本信息；预测市场显示事件描述、概率走势、到期时间。
3. **资产总览**：总资产大数字、今日盈亏、净值曲线、分布环形图（类别/币种/账户可切换）。
4. **持仓管理**：可内联编辑数量和成本的表格，按账户分组，显示市值和占比。
5. **数据源配置**：数据源列表、状态灯、按 schema 渲染的配置表单、"测试连接"按钮。
6. **任务监控**：各采集任务最近运行时间、成功率、错误信息。

## 10. 目录结构

```
pms/
├── ARCHITECTURE.md
├── docker-compose.yml
├── backend/
│   ├── pyproject.toml
│   ├── alembic/
│   └── app/
│       ├── main.py
│       ├── core/          配置、数据库会话、加密
│       ├── models/        SQLAlchemy 模型
│       ├── schemas/       Pydantic 模型
│       ├── adapters/      base.py + 每个数据源一个文件 + registry
│       ├── collector/     调度器、采集任务、限流
│       ├── services/      market / portfolio / valuation / fx
│       └── api/           路由
└── frontend/
    └── src/
        ├── api/           请求封装 + 类型
        ├── pages/         Dashboard / Instrument / Portfolio / Holdings / Sources / Jobs
        └── components/
```

## 11. 分期计划

| 阶段 | 内容 | 验收标准 |
|---|---|---|
| **M1 骨架** | docker-compose、数据库迁移、适配器基类与注册表、数据源配置 CRUD + 页面、首个适配器（ccxt，无需 key 最好调） | 页面上配一个 Binance 源，能测试连通 |
| **M2 行情** | 标的搜索与添加、自选、调度采集、落库、行情看板、K 线；补齐 AkShare（A/港）、yfinance（美股） | 四个市场的自选标的在看板上自动刷新 |
| **M3 资产** | 账户、持仓编辑、汇率源、实时估值、资产总览页 | 填完持仓后看到折算成本位币的总资产和分布 |
| **M4 历史** | 每日快照、净值曲线、预测市场适配器（Polymarket） | 净值曲线每天自动多一个点 |
| **M5 进阶（按需）** | 交易流水与已实现盈亏、通用 HTTP 适配器、WebSocket 行情、价格/资产预警、券商/交易所持仓自动同步 | — |

## 12. 待确认的问题

1. **部署位置**：跑在本地电脑、家里 NAS，还是云服务器？这决定了网络可达性——大陆网络直连 Binance / Polymarket / Yahoo 需要代理，境外服务器访问 A 股源则可能受限。适配器层面会支持按源配置代理。
2. **行情实时性**：延迟 15 分钟的免费行情够不够？如果港美股要实时，基本需要 Futu OpenAPI 或付费源。
3. **持仓录入方式**：第一阶段纯手填数量可以吗？还是希望一开始就能从券商/交易所 API 自动同步持仓（如 Binance 只读 key、Futu）？
4. **本位币**：默认用 CNY、HKD 还是 USD？
5. **已有的数据源账号**：手上有没有 Tushare token、Futu 账户、Polygon key 之类？有的话优先接。
6. **代码位置**：当前仓库是另一个不相关的项目（结构化抽取智能体），我先把设计放在 `pms/` 子目录。正式开工时是继续放这里，还是单独开一个新仓库？
