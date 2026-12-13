# Real-Time AI Stock Data Analyst

An interactive **Equity Research & Financial Data Analytics Agent** built with **LangChain**, **Google Gemini**, **Pydantic v2**, **yfinance**, **SQLite**, **Plotly**, and **Streamlit**.

Ask plain-English financial questions—from price performance and Free Cash Flow quality to Wall Street consensus targets, EPS surprises, and latest news catalysts—and get **AST-validated read-only SQL**, **executive summaries**, **interactive Plotly charts**, and **downloadable tables** backed by live Yahoo Finance data.

---

## Key Capabilities (8 Financial Analysis Pillars)

1. **Price Performance & Trends:** YTD/MTD returns, moving averages, volume spikes, relative performance vs. `SPY`.
2. **Risk & Volatility:** Daily return swings, high-low range volatility, single-day drops, drawdowns.
3. **Profitability & Growth (Income Statement):** Quarterly revenue growth (QoQ/YoY), gross/operating/net margins, EPS trends.
4. **Financial Health & Cash Flow Quality (Balance Sheet + Cash Flow):** Free Cash Flow (FCF), FCF margin, Operating Cash Flow vs. Net Income, Debt-to-Equity, Cash vs. Total Debt.
5. **Valuation Multiples & Peer Benchmarking:** Trailing P/E, Forward P/E, EV/EBITDA, P/S, P/B, and sector-level averages.
6. **Wall Street Consensus & Earnings Surprises:** Implied upside/downside to consensus price targets, analyst recommendations, and historical EPS beat/miss (`surprise_pct`).
7. **Dividends & Income:** Trailing 12-month dividends per share and estimated dividend yield.
8. **Live News & Catalysts:** Latest Yahoo Finance headlines and summaries for hybrid quantitative + news analysis.

---

## Architecture

```mermaid
flowchart LR
    YF["yfinance Live API"] -->|Normalize & Upsert| DL["src/data_loader.py"]
    DL --> DB[("SQLite (6 Tables)")]
    UI["Streamlit Dashboard (app.py)"] -->|Question + Chat History| ENG["LangChain Engine (src/analyst_engine.py)"]
    DB -->|DDL Schema| ENG
    ENG -->|Pydantic SQLQueryPlan| VAL["sqlglot AST Guardrail (src/sql_validator.py)"]
    VAL -->|Retry <= 2 on error| ENG
    VAL -->|Safe SQL| EXEC["Read-Only SQLAlchemy (?mode=ro)"]
    EXEC -->|DataFrame| INS["Gemini Insight + ChartSpec"]
    INS --> VIZ["Plotly Renderer (src/charts.py)"]
    VIZ --> UI
```

### Relational Database Schema (6 Tables)
- `companies` — Sector, market cap, valuation multiples, and Wall Street consensus targets.
- `daily_prices` — Daily OHLCV prices and trading volume.
- `quarterly_financials` — Unified 3-statement metrics (Income Statement, Balance Sheet, Cash Flow).
- `earnings_surprises` — Historical EPS estimates vs. actuals and surprise percentages.
- `dividends` — Ex-dividend dates and payout amounts.
- `company_news` — Latest Yahoo Finance headlines, summaries, publisher, and URLs.

---

## Tech Stack
- **LLM & Orchestration:** LangChain (`langchain-core`, `langchain-community`, `langchain-google-genai`), Google Gemini (`gemini-2.5-flash`)
- **Structured Outputs & Validation:** Pydantic v2 (`with_structured_output`), `sqlglot` AST SQL validator
- **Live Market Data & Storage:** `yfinance`, SQLAlchemy, SQLite (read-only query execution via `?mode=ro`)
- **Analytics & UI:** Pandas, Plotly Express, Streamlit
- **Testing & Evaluation:** `pytest`, custom Text-to-SQL accuracy benchmark (`eval/benchmark.py`)

---

## Quick Start

### 1. Create a Python 3.12 Virtual Environment & Install Dependencies
```powershell
uv venv --python 3.12 --clear .venv
uv pip install -r requirements.txt --python .venv\Scripts\python.exe
```

### 2. Configure Your Free Gemini API Key
Copy `.env.example` to `.env` and add your key from [Google AI Studio](https://aistudio.google.com/apikey):
```env
GOOGLE_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
```

### 3. Sync Initial Market Data *(Coming in Step 2)*
```powershell
.venv\Scripts\python.exe -m src.data_loader
```

### 4. Launch the Streamlit Dashboard *(Coming in Step 5)*
```powershell
.venv\Scripts\streamlit.exe run app.py
```

---

## Project Structure (Planned)
```text
ai-stock-analyst/
├── app.py                     # Streamlit interactive dashboard
├── IMPLEMENTATION_PLAN.md     # Detailed technical design & co-building plan
├── requirements.txt           # Python dependencies
├── .env.example               # Environment variable template
├── data/
│   └── market_analytics.db    # Local 6-table SQLite database (gitignored)
├── src/
│   ├── schemas.py             # Pydantic v2 models (ingestion + LLM outputs)
│   ├── data_loader.py         # Live yfinance API fetcher & SQLite upserter
│   ├── sql_validator.py       # sqlglot AST read-only SQL guardrail
│   ├── analyst_engine.py      # LangChain LCEL chains + self-correction retry loop
│   └── charts.py              # Plotly Express chart renderer
├── tests/
│   └── test_sql_validator.py  # Unit tests for SQL security guardrails
└── eval/
    └── benchmark.py           # 15-question Text-to-SQL accuracy & latency benchmark
```

---

## Build Status
- [x] **Step 0:** Scope, 6-table Equity Research schema & architecture finalized (`IMPLEMENTATION_PLAN.md`)
- [ ] **Step 1:** Python 3.12 `.venv`, dependencies, and `.env` setup
- [ ] **Step 2:** `src/schemas.py` & `src/data_loader.py` (live `yfinance` ingestion)
- [ ] **Step 3:** `src/sql_validator.py` & `tests/test_sql_validator.py`
- [ ] **Step 4:** `src/analyst_engine.py` (LangChain + Gemini + retry loop)
- [ ] **Step 5:** `src/charts.py` & `app.py` (Streamlit UI + Plotly)
- [ ] **Step 6:** `eval/benchmark.py` & final metrics in README
