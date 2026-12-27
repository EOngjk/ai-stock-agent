"""Live yfinance API data loader and SQLite database manager."""

from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
import math
import pandas as pd
import yfinance as yf
from ai_stock_analyst.schemas import CompanyRecord, NewsArticleRecord

DEFAULT_DB_PATH = Path("data/market_analytics.db")
DEFAULT_TICKERS = ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "JPM", "GS", "SPY"]

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS companies (
        ticker TEXT PRIMARY KEY,
        company_name TEXT,
        sector TEXT,
        industry TEXT,
        currency TEXT,
        market_cap REAL,
        trailing_pe REAL,
        forward_pe REAL,
        ev_to_ebitda REAL,
        price_to_sales REAL,
        price_to_book REAL,
        target_mean_price REAL,
        target_high_price REAL,
        target_low_price REAL,
        recommendation_key TEXT,
        updated_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS daily_prices (
        ticker TEXT NOT NULL,
        trade_date TEXT NOT NULL,
        open REAL,
        high REAL,
        low REAL,
        close REAL,
        volume INTEGER,
        PRIMARY KEY (ticker, trade_date),
        FOREIGN KEY (ticker) REFERENCES companies(ticker)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS quarterly_financials (
        ticker TEXT NOT NULL,
        fiscal_quarter TEXT NOT NULL,
        total_revenue REAL,
        gross_profit REAL,
        operating_income REAL,
        net_income REAL,
        eps REAL,
        total_assets REAL,
        total_debt REAL,
        cash_and_equivalents REAL,
        stockholders_equity REAL,
        operating_cash_flow REAL,
        free_cash_flow REAL,
        PRIMARY KEY (ticker, fiscal_quarter),
        FOREIGN KEY (ticker) REFERENCES companies(ticker)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS earnings_surprises (
        ticker TEXT NOT NULL,
        earnings_date TEXT NOT NULL,
        eps_estimate REAL,
        eps_actual REAL,
        eps_difference REAL,
        surprise_pct REAL,
        PRIMARY KEY (ticker, earnings_date),
        FOREIGN KEY (ticker) REFERENCES companies(ticker)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dividends (
        ticker TEXT NOT NULL,
        ex_date TEXT NOT NULL,
        dividend_amount REAL,
        PRIMARY KEY (ticker, ex_date),
        FOREIGN KEY (ticker) REFERENCES companies(ticker)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS company_news (
        article_id TEXT PRIMARY KEY,
        ticker TEXT NOT NULL,
        title TEXT NOT NULL,
        summary TEXT,
        publisher TEXT,
        published_at TEXT,
        url TEXT,
        FOREIGN KEY (ticker) REFERENCES companies(ticker)
    )
    """,
]


def get_engine(db_path: Path = DEFAULT_DB_PATH) -> Engine:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(f"sqlite:///{db_path}")


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    engine = get_engine(db_path)
    with engine.begin() as conn:
        for stmt in SCHEMA_STATEMENTS:
            conn.execute(text(stmt))


def _clean_float(val) -> float | None:
    if val is None or pd.isna(val):
        return None
    try:
        num = float(val)
        return None if (math.isnan(num) or math.isinf(num)) else num
    except (TypeError, ValueError):
        return None


def _upsert_company(conn, ticker: str, info: dict) -> int:
    record = CompanyRecord(
        ticker=ticker,
        company_name=info.get("shortName") or info.get("longName"),
        sector=info.get("sector"),
        industry=info.get("industry"),
        currency=info.get("currency"),
        recommendation_key=info.get("recommendationKey"),
        market_cap=info.get("marketCap"),
        trailing_pe=info.get("trailingPE"),
        forward_pe=info.get("forwardPE"),
        ev_to_ebitda=info.get("enterpriseToEbitda"),
        price_to_sales=info.get("priceToSalesTrailing12Months"),
        price_to_book=info.get("priceToBook"),
        target_mean_price=info.get("targetMeanPrice"),
        target_high_price=info.get("targetHighPrice"),
        target_low_price=info.get("targetLowPrice"),
    )
    conn.execute(
        text(
            """
            INSERT OR REPLACE INTO companies (
                ticker, company_name, sector, industry, currency,
                market_cap, trailing_pe, forward_pe, ev_to_ebitda,
                price_to_sales, price_to_book, target_mean_price,
                target_high_price, target_low_price, recommendation_key, updated_at
            ) VALUES (
                :ticker, :company_name, :sector, :industry, :currency,
                :market_cap, :trailing_pe, :forward_pe, :ev_to_ebitda,
                :price_to_sales, :price_to_book, :target_mean_price,
                :target_high_price, :target_low_price, :recommendation_key, :updated_at
            )
            """
        ),
        record.model_dump(),
    )
    return 1


def _upsert_daily_prices(conn, ticker: str, hist: pd.DataFrame) -> int:
    if hist is None or hist.empty:
        return 0

    rows = []
    for dt, row in hist.iterrows():
        rows.append(
            {
                "ticker": ticker,
                "trade_date": pd.Timestamp(dt).strftime("%Y-%m-%d"),
                "open": _clean_float(row.get("Open")),
                "high": _clean_float(row.get("High")),
                "low": _clean_float(row.get("Low")),
                "close": _clean_float(row.get("Close")),
                "volume": int(row["Volume"]) if pd.notna(row.get("Volume")) else None,
            }
        )

    conn.execute(
        text(
            """
            INSERT OR REPLACE INTO daily_prices (
                ticker, trade_date, open, high, low, close, volume
            ) VALUES (
                :ticker, :trade_date, :open, :high, :low, :close, :volume
            )
            """
        ),
        rows, 
    )
    return len(rows)


def _get_metric(df: pd.DataFrame | None, row_names: list[str], col) -> float | None:
    """Safely look up a financial metric from a yfinance statement DataFrame."""
    if df is None or df.empty or col not in df.columns:
        return None
    for name in row_names:
        if name in df.index:
            return _clean_float(df.loc[name, col])
    return None


def _upsert_quarterly_financials(conn, ticker: str, yf_ticker: yf.Ticker) -> int:
    inc = yf_ticker.quarterly_income_stmt
    bal = yf_ticker.quarterly_balance_sheet
    cf = yf_ticker.quarterly_cash_flow

    # Collect all unique quarter-end dates across the 3 statements
    quarters = set()
    for df in (inc, bal, cf):
        if df is not None and not df.empty:
            quarters.update(df.columns)

    if not quarters:
        return 0

    rows = []
    for q in sorted(quarters):
        rows.append(
            {
                "ticker": ticker,
                "fiscal_quarter": pd.Timestamp(q).strftime("%Y-%m-%d"),
                "total_revenue": _get_metric(inc, ["Total Revenue", "Operating Revenue"], q),
                "gross_profit": _get_metric(inc, ["Gross Profit"], q),
                "operating_income": _get_metric(inc, ["Operating Income", "EBIT"], q),
                "net_income": _get_metric(inc, ["Net Income", "Net Income Common Stockholders"], q),
                "eps": _get_metric(inc, ["Basic EPS", "Diluted EPS"], q),
                "total_assets": _get_metric(bal, ["Total Assets"], q),
                "total_debt": _get_metric(bal, ["Total Debt", "Long Term Debt"], q),
                "cash_and_equivalents": _get_metric(
                    bal, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"], q
                ),
                "stockholders_equity": _get_metric(
                    bal, ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"], q
                ),
                "operating_cash_flow": _get_metric(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"], q),
                "free_cash_flow": _get_metric(cf, ["Free Cash Flow"], q),
            }
        )

    conn.execute(
        text(
            """
            INSERT OR REPLACE INTO quarterly_financials (
                ticker, fiscal_quarter, total_revenue, gross_profit, operating_income,
                net_income, eps, total_assets, total_debt, cash_and_equivalents,
                stockholders_equity, operating_cash_flow, free_cash_flow
            ) VALUES (
                :ticker, :fiscal_quarter, :total_revenue, :gross_profit, :operating_income,
                :net_income, :eps, :total_assets, :total_debt, :cash_and_equivalents,
                :stockholders_equity, :operating_cash_flow, :free_cash_flow
            )
            """
        ),
        rows,
    )
    return len(rows)


def _upsert_earnings_surprises(conn, ticker: str, yf_ticker: yf.Ticker) -> int:
    try:
        eh = yf_ticker.earnings_history
    except Exception:
        return 0
    if eh is None or eh.empty:
        return 0

    rows = []
    for dt, row in eh.iterrows():
        rows.append(
            {
                "ticker": ticker,
                "earnings_date": pd.Timestamp(dt).strftime("%Y-%m-%d"),
                "eps_estimate": _clean_float(row.get("epsEstimate")),
                "eps_actual": _clean_float(row.get("epsActual")),
                "eps_difference": _clean_float(row.get("epsDifference")),
                "surprise_pct": _clean_float(row.get("surprisePercent")),
            }
        )

    conn.execute(
        text(
            """
            INSERT OR REPLACE INTO earnings_surprises (
                ticker, earnings_date, eps_estimate, eps_actual, eps_difference, surprise_pct
            ) VALUES (
                :ticker, :earnings_date, :eps_estimate, :eps_actual, :eps_difference, :surprise_pct
            )
            """
        ),
        rows,
    )
    return len(rows)


def _upsert_dividends(conn, ticker: str, yf_ticker: yf.Ticker) -> int:
    divs = yf_ticker.dividends
    if divs is None or divs.empty:
        return 0

    # Keep the most recent 20 dividend payouts (5 years of quarterly dividends)
    recent_divs = divs.tail(20)
    rows = [
        {
            "ticker": ticker,
            "ex_date": pd.Timestamp(dt).strftime("%Y-%m-%d"),
            "dividend_amount": _clean_float(val),
        }
        for dt, val in recent_divs.items()
        if _clean_float(val) is not None
    ]
    if not rows:
        return 0

    conn.execute(
        text(
            """
            INSERT OR REPLACE INTO dividends (ticker, ex_date, dividend_amount)
            VALUES (:ticker, :ex_date, :dividend_amount)
            """
        ),
        rows,
    )
    return len(rows)


def _upsert_news(conn, ticker: str, yf_ticker: yf.Ticker, count: int = 10) -> int:
    try:
        raw_items = yf_ticker.get_news(count=count, tab="news") or []
    except Exception:
        return 0

    rows = []
    for item in raw_items:
        content = item.get("content") or {}
        article_id = item.get("id")
        title = content.get("title")
        if not article_id or not title:
            continue

        provider = content.get("provider") or {}
        url_obj = content.get("canonicalUrl") or content.get("clickThroughUrl") or {}

        record = NewsArticleRecord(
            article_id=str(article_id),
            ticker=ticker,
            title=title,
            summary=content.get("summary"),
            publisher=provider.get("displayName"),
            published_at=content.get("pubDate"),
            url=url_obj.get("url"),
        )
        rows.append(record.model_dump())

    if not rows:
        return 0

    conn.execute(
        text(
            """
            INSERT OR REPLACE INTO company_news (
                article_id, ticker, title, summary, publisher, published_at, url
            ) VALUES (
                :article_id, :ticker, :title, :summary, :publisher, :published_at, :url
            )
            """
        ),
        rows,
    )
    return len(rows)


def sync_ticker(
    ticker: str,
    db_path: Path = DEFAULT_DB_PATH,
    period: str = "2y",
) -> dict[str, int]:
    symbol = ticker.strip().upper()
    init_db(db_path)

    yf_ticker = yf.Ticker(symbol)
    info = yf_ticker.info or {}
    hist = yf_ticker.history(period=period)

    has_name = bool(info.get("shortName") or info.get("longName"))
    has_prices = hist is not None and not hist.empty
    if not has_name and not has_prices:
        raise ValueError(
            f"Ticker '{symbol}' was not found on Yahoo Finance (no profile or price data returned)."
        )

    engine = get_engine(db_path)
    with engine.begin() as conn:
        counts = {
            "companies": _upsert_company(conn, symbol, info),
            "daily_prices": _upsert_daily_prices(conn, symbol, hist),
            "quarterly_financials": _upsert_quarterly_financials(conn, symbol, yf_ticker),
            "earnings_surprises": _upsert_earnings_surprises(conn, symbol, yf_ticker),
            "dividends": _upsert_dividends(conn, symbol, yf_ticker),
            "company_news": _upsert_news(conn, symbol, yf_ticker),
        }
    return counts


def sync_watchlist(
    tickers: list[str] = DEFAULT_TICKERS,
    db_path: Path = DEFAULT_DB_PATH,
    period: str = "2y",
) -> dict[str, dict[str, int]]:
    results = {}
    for symbol in tickers:
        try:
            counts = sync_ticker(symbol, db_path=db_path, period=period)
            results[symbol] = counts
            print(f"[OK] {symbol}: {counts}")
        except Exception as exc:
            print(f"[ERROR] {symbol}: {exc}")
    return results


if __name__ == "__main__":
    sync_watchlist()