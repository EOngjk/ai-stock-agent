# Technical Design & Scope Plan: Real-Time AI Stock Data Analyst

## 1. Goal Description
Build a **Real-Time AI Stock Data Analyst** using **LangChain**, **Google Gemini**, **Pydantic v2**, **yfinance**, **SQLite/SQLAlchemy**, **Plotly**, and **Streamlit**.

Unlike static single-table Text-to-SQL tutorials, this project functions as a genuine **self-serve Equity Research & Financial Data Analytics Assistant**:
- Users **pull live market, 3-statement financial, consensus, and news data on demand** from Yahoo Finance (`yfinance`) into a normalized, 6-table SQLite database.
- Users ask **plain-English analytical questions** (including follow-ups) across **8 core financial analysis pillars** and receive **validated read-only SQL**, **executive insights**, **interactive Plotly visualizations**, and **downloadable tables**.
- Every LLM boundary uses **Pydantic v2 structured outputs** (`with_structured_output`) and **AST-level SQL guardrails** (`sqlglot`) for production-grade reliability.

---

## 2. Scope & Capabilities (8 Core Financial Analysis Pillars)

### In-Scope (v1 — Co-Building Target)
1. **Price Performance & Trend Analysis** (`daily_prices`): YTD/MTD returns, moving averages, cumulative returns vs. SPY, trading volume spikes.
2. **Risk & Volatility Metrics** (`daily_prices`): Daily return swings, high-low range volatility, single-day max drops, drawdowns.
3. **Profitability & Growth — Income Statement** (`quarterly_financials`): Revenue growth (QoQ/YoY), gross/operating/net margins, EPS trends.
4. **Financial Health & Cash Flow Quality — Balance Sheet & Cash Flow** (`quarterly_financials`): Free Cash Flow (FCF), FCF conversion (FCF / Revenue), Operating Cash Flow vs. Net Income, Debt-to-Equity, Cash vs. Total Debt.
5. **Full Valuation Multiples & Peer Benchmarking** (`companies`): Trailing P/E, Forward P/E, EV/EBITDA, Price-to-Sales (P/S), Price-to-Book (P/B), Market Cap comparisons by sector.
6. **Wall Street Consensus & Earnings Surprises** (`companies`, `earnings_surprises`): Implied upside/downside to consensus mean/high/low price targets, analyst recommendations, historical EPS beat/miss (`surprise_pct`).
7. **Dividends & Income Analysis** (`dividends`, `daily_prices`): Trailing 12-month dividends per share, estimated trailing dividend yield.
8. **Live News & Catalyst Context** (`company_news`): Latest Yahoo Finance headlines & summaries (`ticker.get_news(count=10, tab="news")`) enabling hybrid quantitative + news catalyst queries.

### Platform & Engineering Capabilities
- **Live Data Ingestion (`yfinance` → SQLite):** Pre-loaded watchlist (e.g., `AAPL, MSFT, NVDA, GOOGL, AMZN, JPM, GS, SPY`) plus an on-demand **"Add Ticker / Sync Live Data"** button in the Streamlit sidebar.
- **Safety & Self-Correction:** `sqlglot` AST parser enforcing single read-only `SELECT`/`WITH` statements + automatic `LIMIT 500`, read-only SQLite connection (`?mode=ro`), and a bounded 2-retry self-correction loop.
- **Interactive Visualization (Plotly):** LLM outputs a typed Pydantic `ChartSpec` (`line`, `bar`, `scatter`, `area`, or `none`) with safe column fallback.
- **Conversational Follow-Ups:** Retains recent chat turns (last 3–5 turns) for iterative analysis.
- **Testing & Evaluation:** `pytest` unit tests for SQL guardrails + a 15-question `eval/benchmark.py` measuring execution accuracy, retry recovery rate, and latency.

### Out-of-Scope for v1 (Future v2 Enhancements)
- Multi-agent **LangGraph** orchestration & **SEC 10-K/10-Q RAG** (full regulatory filing PDFs).
- Macroeconomic datasets (FRED API: CPI, Fed Funds Rate, GDP).
- Personal brokerage portfolio P&L tracking (`portfolio_trades` table).
- Cloud database migration (PostgreSQL / DuckDB) & user authentication.
- Price predictions or investment/buy-sell advice.

---

## 3. Data Model (6-Table Relational Schema)

Rolling core 3-statement metrics into `quarterly_financials` keeps SQL joins clean and reliable for Gemini while unlocking comprehensive equity research:

```mermaid
erDiagram
    companies ||--o{ daily_prices : "daily OHLCV"
    companies ||--o{ quarterly_financials : "3-statement core"
    companies ||--o{ earnings_surprises : "EPS beats/misses"
    companies ||--o{ dividends : "payouts"
    companies ||--o{ company_news : "latest headlines"

    companies {
        TEXT ticker PK
        TEXT company_name
        TEXT sector
        TEXT industry
        TEXT currency
        REAL market_cap
        REAL trailing_pe
        REAL forward_pe
        REAL ev_to_ebitda
        REAL price_to_sales
        REAL price_to_book
        REAL target_mean_price
        REAL target_high_price
        REAL target_low_price
        TEXT recommendation_key
        TEXT updated_at
    }

    daily_prices {
        TEXT ticker PK,FK
        TEXT trade_date PK
        REAL open
        REAL high
        REAL low
        REAL close
        INTEGER volume
    }

    quarterly_financials {
        TEXT ticker PK,FK
        TEXT fiscal_quarter PK
        REAL total_revenue
        REAL gross_profit
        REAL operating_income
        REAL net_income
        REAL eps
        REAL total_assets
        REAL total_debt
        REAL cash_and_equivalents
        REAL stockholders_equity
        REAL operating_cash_flow
        REAL free_cash_flow
    }

    earnings_surprises {
        TEXT ticker PK,FK
        TEXT earnings_date PK
        REAL eps_estimate
        REAL eps_actual
        REAL eps_difference
        REAL surprise_pct
    }

    dividends {
        TEXT ticker PK,FK
        TEXT ex_date PK
        REAL dividend_amount
    }

    company_news {
        TEXT article_id PK
        TEXT ticker FK
        TEXT title
        TEXT summary
        TEXT publisher
        TEXT published_at
        TEXT url
    }
```

---

## 4. System Architecture

```mermaid
flowchart LR
    YF["yfinance Live API\n(Prices, 3-Statements,\nTargets, Earnings, News)"] -->|Fetch & Normalize| DL["src/data_loader.py\nPydantic Validation + Upsert"]
    DL --> DB[("data/market_analytics.db\nSQLite (6 Tables)")]

    UI["app.py\nStreamlit Dashboard"] -->|Question + History| ENG["src/analyst_engine.py\nLangChain LCEL + Gemini"]
    DB -->|DDL Schema + Sample Rows| ENG

    ENG -->|SQLQueryPlan| VAL["src/sql_validator.py\nsqlglot AST + LIMIT"]
    VAL -->|Invalid -> Retry <= 2| ENG
    VAL -->|Valid SQL| EXEC["Read-Only Execution\nSQLAlchemy ?mode=ro"]
    EXEC -->|DB Error -> Retry <= 2| ENG

    EXEC -->|Pandas DataFrame| INS["LangChain Insight Chain\nInsightAndChartSpec"]
    INS --> VIZ["src/charts.py\nPlotly Express Renderer"]
    VIZ --> UI
```

---

## 5. Co-Building Milestones

1. **Step 1 — Environment Setup:** Python 3.12 `.venv` via `uv`, install `requirements.txt` (including `pydantic>=2.0.0`), configure `.env` with `GOOGLE_API_KEY`.
2. **Step 2 — Pydantic Schemas (`src/schemas.py`) & Live API Loader (`src/data_loader.py`):** Define Pydantic v2 models and build `yfinance` ingestion for all 6 tables.
3. **Step 3 — AST-Based SQL Guardrails (`src/sql_validator.py`) & Unit Tests (`tests/test_sql_validator.py`):** Enforce read-only `SELECT`/`WITH` AST parsing and `LIMIT 500`.
4. **Step 4 — LangChain Analytics Engine (`src/analyst_engine.py`):** Build LCEL structured-output chains with Gemini, schema/few-shot grounding, and a 2-retry self-correction loop.
5. **Step 5 — Plotly Chart Renderer (`src/charts.py`) & Streamlit Dashboard (`app.py`):** Build the interactive dashboard with live ticker syncing, charts, SQL trace, and CSV export.
6. **Step 6 — Evaluation Benchmark (`eval/benchmark.py`) & README Polish:** Measure SQL accuracy, recovery rate, and latency across 15–20 financial questions.

---

## 6. Verification Plan

### Automated Tests
```powershell
.venv\Scripts\pytest tests/test_sql_validator.py -v
.venv\Scripts\python.exe -m src.data_loader
.venv\Scripts\python.exe eval/benchmark.py
```

### Manual Verification
- Run `.venv\Scripts\streamlit.exe run app.py`.
- Add a new ticker (e.g., `TSLA`) via the sidebar **"Sync Live Data"** button and confirm all 6 tables update cleanly.
- Test queries across multiple pillars (price trend, Free Cash Flow / Debt-to-Equity, consensus target upside, EPS surprises, and latest news catalysts) plus a conversational follow-up, verifying insights, Plotly charts, SQL trace, and CSV download.
