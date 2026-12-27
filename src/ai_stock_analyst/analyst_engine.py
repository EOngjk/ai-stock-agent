"""LangChain + Gemini analytics engine with layered skills and self-correcting SQL."""

from dataclasses import dataclass
import os
from pathlib import Path
import time
from urllib.parse import quote

from dotenv import load_dotenv
from langchain_community.utilities import SQLDatabase
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from ai_stock_analyst.data_loader import DEFAULT_DB_PATH
from ai_stock_analyst.schemas import ChartSpec, InsightAndChart, SQLQueryPlan
from ai_stock_analyst.sql_validator import validate_and_limit_sql

load_dotenv()

SKILLS_DIR = Path(__file__).parent / "skills"
DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-helium")


@dataclass
class AnalysisResult:
    question: str
    sql: str
    reasoning: str
    df: pd.DataFrame
    summary: str
    chart: ChartSpec
    attempts: int
    latency_ms: int


def load_skill(skill_name: str) -> str:
    """Load a SKILL.md file and strip optional YAML frontmatter."""
    raw = (SKILLS_DIR / skill_name / "SKILL.md").read_text(encoding="utf-8").strip()
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            return parts[2].strip()
    return raw


def get_readonly_engine(db_path: Path = DEFAULT_DB_PATH) -> Engine:
    """Open SQLite in strict read-only URI mode (safe for Windows paths with spaces)."""
    posix_path = quote(db_path.resolve().as_posix(), safe="/:")
    return create_engine(
        f"sqlite:///file:{posix_path}?mode=ro&uri=true",
        connect_args={"uri": True},
    )


def get_db_context(db_path: Path = DEFAULT_DB_PATH) -> tuple[str, str]:
    """Return (live DDL schema string, live tickers & latest date summary)."""
    engine = get_readonly_engine(db_path)
    db = SQLDatabase(engine)
    schema_ddl = db.get_table_info()

    with engine.connect() as conn:
        tickers = [r[0] for r in conn.execute(text("SELECT ticker FROM companies ORDER BY ticker"))]
        latest_date = conn.execute(text("SELECT MAX(trade_date) FROM daily_prices")).scalar()

    db_summary = f"Loaded tickers: {', '.join(tickers)} | Latest trade_date in DB: {latest_date}"
    return schema_ddl, db_summary


def execute_readonly_sql(sql: str, db_path: Path = DEFAULT_DB_PATH) -> pd.DataFrame:
    """Execute a validated read-only SQL query and return a Pandas DataFrame."""
    engine = get_readonly_engine(db_path)
    with engine.connect() as conn:
        result = conn.execute(text(sql))
        return pd.DataFrame(result.fetchall(), columns=list(result.keys()))


def _format_chat_history(chat_history: list[dict] | None) -> str:
    if not chat_history:
        return "None"
    lines = []
    for turn in chat_history[-4:]:
        lines.append(f"User: {turn.get('question', '')}\nSQL: {turn.get('sql', '')}")
    return "\n\n".join(lines)


def generate_and_execute_sql(
    question: str,
    db_path: Path = DEFAULT_DB_PATH,
    model_name: str = DEFAULT_MODEL,
    chat_history: list[dict] | None = None,
    max_retries: int = 2,
) -> tuple[SQLQueryPlan, str, pd.DataFrame, int]:
    """Chain 1: Generate SQL with Gemini, validate via sqlglot, execute read-only, retry on error."""
    base_context = load_skill("base_context")
    sql_skill = load_skill("sql_analyst")
    schema_ddl, db_summary = get_db_context(db_path)

    llm = ChatGoogleGenerativeAI(model=model_name, temperature=0)
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "{base_context}\n\n{sql_skill}\n\n# Live Database Context\n{db_summary}\n\n# Live SQLite Schema (DDL)\n{schema}",
            ),
            (
                "human",
                "Recent conversation:\n{chat_history}\n\nCurrent question: {question}\n{error_feedback}",
            ),
        ]
    )
    sql_chain = prompt | llm.with_structured_output(SQLQueryPlan)

    error_feedback = ""
    last_error: Exception | None = None

    for attempt in range(1, max_retries + 2):
        plan: SQLQueryPlan = sql_chain.invoke(
            {
                "base_context": base_context,
                "sql_skill": sql_skill,
                "db_summary": db_summary,
                "schema": schema_ddl,
                "chat_history": _format_chat_history(chat_history),
                "question": question,
                "error_feedback": error_feedback,
            }
        )
        try:
            safe_sql = validate_and_limit_sql(plan.sql)
            df = execute_readonly_sql(safe_sql, db_path)
            return plan, safe_sql, df, attempt
        except Exception as exc:
            last_error = exc
            error_feedback = (
                f"\nYour previous SQL attempt failed.\n"
                f"Failed SQL: {plan.sql}\n"
                f"Error: {exc}\n"
                f"Please fix the SQL query so it executes cleanly in SQLite."
            )

    raise RuntimeError(f"Failed to generate valid SQL after {max_retries + 1} attempts: {last_error}")


def summarize_and_spec_chart(
    question: str,
    sql: str,
    df: pd.DataFrame,
    model_name: str = DEFAULT_MODEL,
) -> InsightAndChart:
    """Chain 2: Turn query results into a plain-English summary and Plotly ChartSpec."""
    if df.empty:
        return InsightAndChart(
            summary="No matching rows were returned for this query. If you asked about a ticker that isn't synced yet, add it in the sidebar.",
            chart=ChartSpec(chart_type="none", title=""),
        )

    base_context = load_skill("base_context")
    insight_skill = load_skill("insight_and_chart")

    llm = ChatGoogleGenerativeAI(model=model_name, temperature=0)
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "{base_context}\n\n{insight_skill}"),
            (
                "human",
                "User Question: {question}\n"
                "SQL Executed: {sql}\n"
                "Exact DataFrame Columns: {columns}\n"
                "Total Rows Returned: {row_count}\n"
                "Data Preview (top 25 rows):\n{preview}",
            ),
        ]
    )
    insight_chain = prompt | llm.with_structured_output(InsightAndChart)

    return insight_chain.invoke(
        {
            "base_context": base_context,
            "insight_skill": insight_skill,
            "question": question,
            "sql": sql,
            "columns": list(df.columns),
            "row_count": len(df),
            "preview": df.head(25).to_string(index=False),
        }
    )


def analyze_question(
    question: str,
    db_path: Path = DEFAULT_DB_PATH,
    model_name: str = DEFAULT_MODEL,
    chat_history: list[dict] | None = None,
    max_retries: int = 2,
) -> AnalysisResult:
    """End-to-end LangChain pipeline: Question -> SQL -> Validate -> Execute -> Insight & Chart."""
    start = time.perf_counter()

    plan, safe_sql, df, attempts = generate_and_execute_sql(
        question=question,
        db_path=db_path,
        model_name=model_name,
        chat_history=chat_history,
        max_retries=max_retries,
    )
    insight_and_chart = summarize_and_spec_chart(
        question=question,
        sql=safe_sql,
        df=df,
        model_name=model_name,
    )

    latency_ms = int((time.perf_counter() - start) * 1000)
    return AnalysisResult(
        question=question,
        sql=safe_sql,
        reasoning=plan.reasoning,
        df=df,
        summary=insight_and_chart.summary,
        chart=insight_and_chart.chart,
        attempts=attempts,
        latency_ms=latency_ms,
    )