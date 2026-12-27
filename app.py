"""Streamlit dashboard for the Real-Time AI Stock Data Analyst."""

import os
import uuid

from dotenv import load_dotenv
import pandas as pd
from sqlalchemy import text
import streamlit as st

from ai_stock_analyst.analyst_engine import (
    DEFAULT_MODEL,
    analyze_question,
    get_db_context,
    get_readonly_engine,
)
from ai_stock_analyst.charts import build_chart
from ai_stock_analyst.data_loader import DEFAULT_DB_PATH, DEFAULT_TICKERS, init_db, sync_ticker

load_dotenv()

st.set_page_config(
    page_title="AI stock data analyst",
    page_icon=":material/monitoring:",
    layout="wide",
)

MODEL_OPTIONS = [
    "gemini-hydrogen",
    "gemini-helium",
    "gemini-3.8-flash",
]

SUGGESTIONS = {
    ":material/trending_up: Wall Street target upside": (
        "Which stocks have the highest implied upside to Wall Street's mean price target?"
    ),
    ":material/account_balance: FCF margin vs. leverage": (
        "Compare latest-quarter Free Cash Flow margin and Debt-to-Equity across all companies."
    ),
    ":material/show_chart: AAPL 20-day moving average": (
        "Show AAPL's daily closing price and 20-day moving average over the last 90 days."
    ),
    ":material/newspaper: Latest NVDA news & 5-day move": (
        "What are the latest 5 news headlines for NVDA?"
    ),
    ":material/bar_chart: Tech vs. Financials valuation": (
        "Compare trailing P/E, forward P/E, and price-to-book across all companies by sector."
    ),
}

TABLES = [
    "companies",
    "daily_prices",
    "quarterly_financials",
    "earnings_surprises",
    "dividends",
    "company_news",
]


@st.cache_data(ttl=60)
def load_db_stats() -> dict:
    """Fetch live table row counts, loaded tickers, and latest market date."""
    init_db(DEFAULT_DB_PATH)
    engine = get_readonly_engine(DEFAULT_DB_PATH)
    with engine.connect() as conn:
        tickers = [
            r[0] for r in conn.execute(text("SELECT ticker FROM companies ORDER BY ticker"))
        ]
        latest_date = conn.execute(text("SELECT MAX(trade_date) FROM daily_prices")).scalar()
        row_counts = {
            tbl: conn.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar() or 0
            for tbl in TABLES
        }
    return {
        "tickers": tickers,
        "latest_date": latest_date or "N/A",
        "row_counts": row_counts,
    }


def render_assistant_message(msg: dict) -> None:
    """Render a stored assistant message (trace, summary, Plotly chart, data table)."""
    latency_s = msg["latency_ms"] / 1000
    att = msg["attempts"]
    trace_label = f"Analyzed in {latency_s:.1f}s ({att} {'attempt' if att == 1 else 'attempts'})"

    with st.status(trace_label, type="compact", state="complete"):
        st.markdown(f"**Plan:** {msg['reasoning']}")
        st.code(msg["sql"], language="sql")

    st.markdown(msg["summary"])

    df: pd.DataFrame = msg["df"]
    fig = build_chart(df, msg["chart"])
    if fig is not None:
        st.plotly_chart(fig, key=f"chart_{msg['id']}", width="stretch")

    if not df.empty:
        with st.expander(f"View query results ({len(df)} rows)", icon=":material/table_chart:"):
            st.dataframe(df, width="stretch", hide_index=True)
            st.download_button(
                "Download CSV",
                data=df.to_csv(index=False).encode("utf-8"),
                file_name=f"stock_analysis_{msg['id'][:6]}.csv",
                mime="text/csv",
                icon=":material/download:",
                key=f"dl_{msg['id']}",
            )


# --- Initialize Session State ---
if "messages" not in st.session_state:
    st.session_state.messages = []

stats = load_db_stats()

# --- Sidebar ---
with st.sidebar:
    st.header("Market data & settings", anchor=False)

    # API key indicator
    if os.getenv("GOOGLE_API_KEY"):
        st.success("Gemini API key detected", icon=":material/check_circle:")
    else:
        st.error("Missing GOOGLE_API_KEY in .env", icon=":material/error:")

    # Model selector
    default_idx = MODEL_OPTIONS.index(DEFAULT_MODEL) if DEFAULT_MODEL in MODEL_OPTIONS else 0
    selected_model = st.selectbox(
        "Gemini model",
        options=MODEL_OPTIONS,
        index=default_idx,
    )

    st.divider()

    # Live yfinance ticker sync
    st.subheader("Live data sync", anchor=False)
    st.caption(f"Loaded: {', '.join(stats['tickers']) or 'None'}")

    with st.form("sync_ticker_form", clear_on_submit=True):
        new_ticker = st.text_input(
            "Add or refresh ticker",
            placeholder="e.g. TSLA, META, AMD",
        )
        submitted = st.form_submit_button(
            "Sync live data",
            icon=":material/sync:",
            width="stretch",
        )

    if submitted and new_ticker.strip():
        symbol = new_ticker.strip().upper()
        with st.spinner(f"Pulling live Yahoo Finance data for {symbol}..."):
            try:
                counts = sync_ticker(symbol)
                load_db_stats.clear()
                st.success(
                    f"Synced {symbol} ({counts['daily_prices']} prices, "
                    f"{counts['quarterly_financials']} quarters, {counts['company_news']} news)"
                )
                st.rerun()
            except Exception as exc:
                st.error(f"Could not sync {symbol}: {exc}")

    if st.button("Refresh default watchlist", icon=":material/refresh:", width="stretch"):
        with st.spinner("Refreshing default watchlist..."):
            for sym in DEFAULT_TICKERS:
                try:
                    sync_ticker(sym)
                except Exception:
                    pass
            load_db_stats.clear()
            st.rerun()

    st.divider()

    # Database inspector
    with st.expander("Database schema & counts", icon=":material/database:"):
        counts_df = pd.DataFrame(
            [{"Table": k, "Rows": v} for k, v in stats["row_counts"].items()]
        )
        st.dataframe(counts_df, width="stretch", hide_index=True)
        if stats["tickers"]:
            schema_ddl, _ = get_db_context(DEFAULT_DB_PATH)
            st.code(schema_ddl, language="sql")

    if st.button("Clear chat", icon=":material/delete_sweep:", width="stretch"):
        st.session_state.messages = []
        st.rerun()


# --- Main Header & KPI Strip ---
st.title("Real-time AI stock data analyst", anchor=False)
st.caption(
    "Ask plain-English equity research questions backed by live Yahoo Finance data, "
    "LangChain structured outputs, and AST-validated read-only SQL."
)

col1, col2, col3, col4 = st.columns(4)
with col1:
    with st.container(border=True):
        st.metric("Loaded tickers", len(stats["tickers"]))
with col2:
    with st.container(border=True):
        st.metric("Latest market date", stats["latest_date"])
with col3:
    with st.container(border=True):
        st.metric("Daily price rows", f"{stats['row_counts']['daily_prices']:,}")
with col4:
    with st.container(border=True):
        st.metric("News articles", f"{stats['row_counts']['company_news']:,}")

st.divider()

# --- Render Chat History ---
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.markdown(msg["content"])
        else:
            render_assistant_message(msg)

# --- Starter Suggestion Chips (only before first message) ---
prompt = st.chat_input(
    "Ask a financial question (e.g., Compare NVDA and AAPL quarterly revenue growth)...",
    submit_mode="disable",
)

if not st.session_state.messages:
    suggestions_slot = st.empty()
    picked = suggestions_slot.pills(
        "Try asking:",
        list(SUGGESTIONS.keys()),
        label_visibility="collapsed",
    )
    if picked:
        prompt = SUGGESTIONS[picked]
    if prompt:
        suggestions_slot.empty()

# --- Handle New Question ---
if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Build lightweight chat history for follow-ups
    sql_history = [
        {"question": m["question"], "sql": m["sql"]}
        for m in st.session_state.messages
        if m["role"] == "assistant"
    ]

    with st.chat_message("assistant"):
        with st.status(":shimmer[Analyzing market data...]", type="compact") as status:
            try:
                result = analyze_question(
                    question=prompt,
                    db_path=DEFAULT_DB_PATH,
                    model_name=selected_model,
                    chat_history=sql_history,
                )
                status.update(
                    label=f"Analyzed in {result.latency_ms / 1000:.1f}s "
                    f"({result.attempts} {'attempt' if result.attempts == 1 else 'attempts'})",
                    state="complete",
                )
            except Exception as exc:
                status.update(label="Analysis stopped", state="error")
                st.error(f"Could not complete analysis: {exc}")
                result = None

        if result is not None:
            assistant_msg = {
                "id": uuid.uuid4().hex,
                "role": "assistant",
                "question": result.question,
                "sql": result.sql,
                "reasoning": result.reasoning,
                "df": result.df,
                "summary": result.summary,
                "chart": result.chart,
                "attempts": result.attempts,
                "latency_ms": result.latency_ms,
            }
            st.session_state.messages.append(assistant_msg)
            st.rerun()