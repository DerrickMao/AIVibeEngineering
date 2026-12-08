# 多市场行情 + 资产管理平台（PMS）

把 A 股、港股、美股、加密货币、预测市场的行情通过可配置的数据源接进来、落库，并据此测算持仓资产。整体设计见 [ARCHITECTURE.md](ARCHITECTURE.md)。

## 当前进度

已完成 **M1**：

- 数据源配置页：添加、编辑、删除、测试连接，配置表单由后端适配器声明自动生成
- 适配器框架，以及第一个适配器：加密货币交易所（ccxt，支持 Binance / OKX / Bybit / Gate / Coinbase / Kraken）
- API Key 加密保存，接口不回传密钥
- PostgreSQL（TimescaleDB 镜像）+ Alembic 迁移，docker-compose 一键启动

还没做：标的与自选、定时采集与行情落库、行情看板、持仓与资产测算（M2 起）。适配器里取报价、K 线、搜索标的的方法已经写好，但还没有页面和采集任务调用它们。

## 启动

需要 Docker。

```bash
cd pms
cp .env.example .env      # 然后按文件里的说明生成并填写 PMS_SECRET_KEY
docker compose up -d --build
```

打开 http://127.0.0.1:8080 。要在手机上通过局域网访问，把 `.env` 里的 `PMS_BIND` 改成 `0.0.0.0`。系统没有登录功能，不要暴露到公网。

## 本地开发

后端（Python 3.12+，需要一个 PostgreSQL）：

```bash
cd pms/backend
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
export PMS_SECRET_KEY=...                       # 同上
export PMS_DATABASE_URL=postgresql+asyncpg://pms:pms@localhost:5432/pms
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload
.venv/bin/pytest                                # 测试用 SQLite 和假交易所，不需要数据库和网络
```

前端（Node 22+）：

```bash
cd pms/frontend
npm install
npm run dev        # http://localhost:5173 ，/api 会转发到本机 8000 端口
```

## 接入一个新的数据源

1. 在 `backend/app/adapters/` 下新建一个文件，写一个 `MarketDataAdapter` 子类，加上 `@register`。
2. 用 Pydantic 模型声明它的 `Config`：`title` 是表单标签，`description` 是说明文字，`Literal` 类型会变成下拉框，`json_schema_extra={"secret": True}` 的字段会加密保存。
3. 在 `backend/app/adapters/__init__.py` 里导入这个文件。

前端不用改，新类型会自动出现在"添加"列表里。可以对照 `ccxt_adapter.py`。

## 目录

```
pms/
├── ARCHITECTURE.md        架构设计
├── docker-compose.yml
├── mockups/               早期的界面原型（静态 HTML）
├── backend/
│   ├── alembic/           数据库迁移
│   ├── app/
│   │   ├── adapters/      适配器接口、注册表、表单生成、ccxt 适配器
│   │   ├── api/           HTTP 接口
│   │   ├── core/          配置、数据库会话、加密
│   │   ├── models/        表结构
│   │   ├── schemas/       接口的输入输出
│   │   └── services/      配置校验与密钥处理
│   └── tests/
└── frontend/
    └── src/
        ├── api/           请求封装
        ├── components/    数据源卡片、类型选择、配置表单
        └── pages/         数据源页
```
