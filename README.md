# Real-Time AI Stock Data Analyst

An interactive **Equity Research & Financial Data Analytics Agent** built with **LangChain**, **Google Gemini**, **Pydantic v2**, **yfinance**, **SQLite / SQLAlchemy**, **SQLGlot**, **Plotly**, and **Streamlit**.

Ask plain-English financial questions—from price trends and Free Cash Flow quality to Wall Street consensus targets, EPS surprises, bank-specific metrics (`P/B`, `ROE`), and latest news catalysts—and get **AST-validated read-only SQL**, **executive summaries**, **interactive Plotly visualizations**, and **downloadable CSV tables** backed by live Yahoo Finance data.

---

## Key Capabilities (8 Financial Analysis Pillars)

1. **Price Performance & Trends:** YTD/MTD returns, 20-day moving averages, volume spikes, relative performance vs. `SPY`.
2. **Risk & Volatility:** Daily return swings, intraday high-low range volatility, single-day max drops.
3. **Profitability & Growth (Income Statement):** Quarterly revenue growth, gross/operating/net margins, EPS trends.
4. **Financial Health & Cash Flow Quality (Balance Sheet + Cash Flow):** Free Cash Flow (FCF) margin, Operating Cash Flow vs. Net Income, Debt-to-Equity, Return on Equity (`ROE` for banks).
5. **Valuation Multiples & Peer Benchmarking:** Trailing P/E, Forward P/E, EV/EBITDA, P/S, P/B, and sector-level averages.
6. **Wall Street Consensus & Earnings Surprises:** Implied upside/downside to consensus price targets, analyst recommendations, and historical EPS beat/miss (`surprise_pct`).
7. **Dividends & Income:** Trailing 12-month dividends per share and estimated dividend yield.
8. **Live News & Catalysts:** Latest Yahoo Finance headlines and summaries (`ticker.get_news`) for hybrid quantitative + news analysis.

---

## Architecture

```mermaid
flowchart LR
    YF["yfinance Live API"] -->|Validate & Upsert| DL["data_loader.py"]
    DL --> DB[("SQLite (6 Tables)")]
    UI["Streamlit Dashboard (app.py)"] -->|Question + Chat History| ENG["analyst_engine.py\n(LangChain LCEL + Layered SKILL.md)"]
    DB -->|Live DDL + Synced Tickers| ENG
    ENG -->|Pydantic SQLQueryPlan| VAL["sql_validator.py\n(sqlglot AST + LIMIT 500)"]
    VAL -->|Retry <= 2 on error| ENG
    VAL -->|Safe SQL| EXEC["Read-Only SQLAlchemy (?mode=ro)"]
    EXEC -->|DataFrame| INS["Gemini InsightAndChart\n(Pydantic v2 Structured Output)"]
    INS --> VIZ["charts.py (Plotly Express)"]
    VIZ --> UI
```

### Engineering Highlights
- **Layered `SKILL.md` Architecture:** Decouples always-loaded business semantics & guardrails (`skills/base_context/SKILL.md` — raw dollar units, `SPY` ETF quirk, `JPM`/`GS` bank accounting rules) from task-specific skills (`skills/sql_analyst/SKILL.md` and `skills/insight_and_chart/SKILL.md`).
- **Defense-in-Depth SQL Security:** Combines `sqlglot` AST parsing (blocks mutating/stacked queries while avoiding regex false positives on text columns like `company_news`) with strict SQLite read-only URI execution (`?mode=ro&uri=true`) and automatic `LIMIT 500`.
- **Pydantic v2 Structured Outputs:** Every LLM call uses `.with_structured_output(...)` (`SQLQueryPlan`, `InsightAndChart`, `ChartSpec`) for reliable SQL extraction and automated Plotly chart selection.
- **Self-Correction Retry Loop:** Captures validation or SQLite runtime errors and feeds them back to Gemini for up to 2 automatic repairs.

---

## Evaluation & Verification Results

- **SQL Guardrail Unit Tests (`uv run pytest -v`):** `12/12` passed (covers valid `SELECT`/CTEs, `LIMIT` injection, regex false-positive string literals, stacked queries, and DDL/DML injection attempts).
- **12-Question Multi-Pillar Text-to-SQL Benchmark (`uv run python eval/benchmark.py`):**
  - **Execution Success (non-empty):** `12/12` (**100.0%**)
  - **First-Pass Accuracy:** `12/12` (**100.0%**)
  - **Average SQL Generation + Execution Latency:** `7.8s` (`7779 ms`)

---

## Quick Start (`uv`)

### 1. Sync Dependencies (Python 3.12+)
```powershell
uv sync
```

### 2. Configure Your Free Gemini API Key
Copy `.env.example` to `.env` and add your key from [Google AI Studio](https://aistudio.google.com/apikey):
```env
GOOGLE_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
```

### 3. Pull Live Watchlist Data (`yfinance` → SQLite)
```powershell
uv run python -m ai_stock_analyst.data_loader
```

### 4. Launch the Streamlit Dashboard
```powershell
uv run streamlit run app.py
```

### 5. Run Tests & Benchmark
```powershell
uv run pytest -v
uv run python eval/benchmark.py
```

---

## Project Structure
```text
ai-stock-analyst/
├── app.py                              # Streamlit interactive dashboard
├── IMPLEMENTATION_PLAN.md              # Technical design & scope plan
├── pyproject.toml                      # uv project metadata & dependencies
├── uv.lock                             # Reproducible lockfile
├── .env.example                        # Environment variable template
├── data/
│   └── market_analytics.db             # Local 6-table SQLite database (gitignored)
├── src/ai_stock_analyst/
│   ├── schemas.py                      # Pydantic v2 models (ingestion + LLM outputs)
│   ├── data_loader.py                  # Live yfinance API fetcher & SQLite upserter
│   ├── sql_validator.py                # sqlglot AST read-only SQL guardrail
│   ├── analyst_engine.py               # LangChain LCEL chains + self-correction retry loop
│   ├── charts.py                       # Plotly Express chart renderer
│   └── skills/
│       ├── base_context/SKILL.md       # Always-loaded identity, guardrails & data dictionary
│       ├── sql_analyst/SKILL.md        # SQLite rules, KPI formulas & few-shot examples
│       └── insight_and_chart/SKILL.md  # Executive summary & Plotly ChartSpec rules
├── tests/
│   └── test_sql_validator.py           # 12 unit tests for SQL security guardrails
└── eval/
    └── benchmark.py                    # 12-question Text-to-SQL accuracy & latency benchmark
```

---

## Build Status
- [x] **Step 0:** Scope, 6-table Equity Research schema & architecture finalized
- [x] **Step 1:** Python 3.12 + `uv` environment & dependencies configured
- [x] **Step 2:** `schemas.py` & `data_loader.py` (live `yfinance` ingestion + invalid ticker validation)
- [x] **Step 3:** `sql_validator.py` (`sqlglot` AST guardrail) & 12 passing `pytest` unit tests
- [x] **Step 4:** Layered `SKILL.md` prompts & `analyst_engine.py` (LangChain LCEL + Gemini + retry loop)
- [x] **Step 5:** `charts.py` (Plotly Express) & `app.py` (Streamlit dashboard with live sync)
- [x] **Step 6:** `eval/benchmark.py` (100% first-pass accuracy) & portfolio `README.md`
