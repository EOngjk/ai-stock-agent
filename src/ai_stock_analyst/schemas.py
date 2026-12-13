"""
This module is for the LLM structure output models which will be used
by LangChain and for Yahoo Finance's API output models."""

from pydantic import BaseModel, Field, field_validator
from typing import Literal
from datetime import datetime, timezone
import math

# =====================================
# For the LLM Structure Output Models
# =====================================

class SQLQueryPlan(BaseModel):
    """
    Provides explaination of which tables/columns/joins to use
    """
    reasoning: str = Field(..., description="Reasoning behind the SQL query plan")
    sql: str = Field(..., description="Single read-only SQLite SELECT or WITH query.")

class ChartSpec(BaseModel):
    """
    Provides the chart specification for visualization
    """
    chart_type: Literal["line", "bar", "scatter", "area", "pie", "none"] = Field(..., description="Type of chart to be generated")
    x_col: str | None = Field(default=None, description="Column name for the x-axis")
    y_col: str | None = Field(default=None, description="Column name for the y-axis")
    color_col: str | None = Field(default=None, description="Optional column for grouping/color (e.g. ticker or sector)")
    title: str = Field(default=None, description="Title of the chart")

class InsightAndChart(BaseModel):
    """
    English summary highlighting the insights derived from the data and the corresponding chart specification
    """
    summary: str = Field(..., description="English summary highlighting the insights derived from the data")
    chart: ChartSpec = Field(..., description="Chart specification for visualization")


# =====================================
# Yahoo Finance (yfinanc) Ingestion Model
# =====================================

class CompanyRecord(BaseModel):
    """
    Represents a company's information and financial information from tickers, industry, sector, industry etc.
    """

    ticker: str = Field(..., description="Ticker symbol of the company")
    company_name: str | None = None
    sector: str | None = None
    industry: str | None = None
    currency: str | None = None
    recommendation_key: str | None = None

    market_cap: float | None = None
    trailing_pe: float | None = None
    forward_pe: float | None = None
    ev_to_ebitda: float | None = None
    price_to_sales: float | None = None
    price_to_book: float | None = None
    target_mean_price: float | None = None
    target_high_price: float | None = None
    target_low_price: float | None = None

    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat(), description="Timestamp when the record was last updated")

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator(
        "market_cap", "trailing_pe", "forward_pe", "ev_to_ebitda", "price_to_sales", "price_to_book", "target_mean_price", "target_high_price", "target_low_price",
        mode="before",
    )
    @classmethod
    def clean_numeric(cls, v):
        if v is None:
            return None
        try:
            num = float(v)
            return None if (math.isnan(num) or math.isinf(num)) else num
        except (TypeError, ValueError):
            return None


class NewsArticleRecord(BaseModel):
    """
    News Article about the company pulled from yfinance
    """
    article_id: str = Field(..., description="The article's id tied to a specific company ticker")
    ticker: str = Field(..., description="Ticker of the company")
    title: str = Field(..., description="Title of the article")

    summary: str | None = None
    publisher: str | None = None
    published_at: str | None = None
    url: str | None = None

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, v: str) -> str:
        return v.strip().upper()

    