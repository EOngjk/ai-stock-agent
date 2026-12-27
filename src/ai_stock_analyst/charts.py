"""Plotly Express chart renderer driven by Pydantic ChartSpec with safe fallbacks."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from ai_stock_analyst.schemas import ChartSpec


def _resolve_col(col: str | None, df: pd.DataFrame) -> str | None:
    """Return exact column name if present (case-insensitive fallback), else None."""
    if not col:
        return None
    if col in df.columns:
        return col
    lower_map = {c.lower(): c for c in df.columns}
    return lower_map.get(col.lower())


def build_chart(df: pd.DataFrame, spec: ChartSpec) -> go.Figure | None:
    """Build a Plotly Figure from a DataFrame and validated ChartSpec, or None."""
    if df.empty or len(df) < 2 or spec.chart_type == "none":
        return None

    x_col = _resolve_col(spec.x_col, df)
    y_col = _resolve_col(spec.y_col, df)
    color_col = _resolve_col(spec.color_col, df)

    # Safe fallback if Gemini omitted or mismatched an axis
    if not x_col or not y_col:
        numeric_cols = df.select_dtypes(include="number").columns.tolist()
        non_numeric_cols = [c for c in df.columns if c not in numeric_cols]
        if not numeric_cols:
            return None
        y_col = y_col or numeric_cols[0]
        x_col = x_col or (non_numeric_cols[0] if non_numeric_cols else df.columns[0])

    title = spec.title or f"{y_col} by {x_col}"

    if spec.chart_type == "line":
        fig = px.line(df, x=x_col, y=y_col, color=color_col, markers=True, title=title)
    elif spec.chart_type == "bar":
        fig = px.bar(df, x=x_col, y=y_col, color=color_col, barmode="group", title=title)
    elif spec.chart_type == "scatter":
        fig = px.scatter(
            df,
            x=x_col,
            y=y_col,
            color=color_col,
            hover_name=color_col if color_col else None,
            title=title,
        )
        fig.update_traces(marker=dict(size=12))
    elif spec.chart_type == "area":
        fig = px.area(df, x=x_col, y=y_col, color=color_col, title=title)
    elif spec.chart_type == "pie":
        # Pie requires positive numeric values
        if (df[y_col].dropna() <= 0).any():
            fig = px.bar(df, x=x_col, y=y_col, color=color_col, title=title)
        else:
            fig = px.pie(df, names=x_col, values=y_col, title=title)
    else:
        return None

    fig.update_layout(
        template="plotly_white",
        margin=dict(l=20, r=20, t=50, b=20),
        legend_title_text=color_col or "",
    )
    return fig