"""Web chart rendering using Plotly (replaces plotext for Streamlit)."""

import re

import plotly.express as px
import plotly.graph_objects as go
import pandas as pd


def _is_date(value: str) -> bool:
    """Check if a string looks like a date (YYYY-MM-DD or YYYY-MM)."""
    if not isinstance(value, str):
        return False
    return bool(re.match(r"^\d{4}-\d{2}(-\d{2})?$", value))


def _is_numeric(value) -> bool:
    """Check if a value is numeric."""
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, str):
        try:
            float(value)
            return True
        except ValueError:
            return False
    return False


def render_plotly_chart(result: dict) -> go.Figure | None:
    """Generate a Plotly figure from a query result dict.

    Returns a Plotly Figure on success, or None if the data is not chartable.
    """
    columns = result.get("columns", [])
    rows = result.get("rows", [])

    if not rows or len(columns) < 2:
        return None

    df = pd.DataFrame(rows, columns=columns)

    # Detect date column
    first_col_sample = [row[0] for row in rows[:5] if row[0] is not None]
    has_dates = bool(first_col_sample) and all(_is_date(str(v)) for v in first_col_sample)

    # Find numeric columns (skip first)
    numeric_cols = []
    for i in range(1, len(columns)):
        sample = [row[i] for row in rows[:5] if row[i] is not None]
        if sample and all(_is_numeric(v) for v in sample):
            numeric_cols.append(columns[i])

    if not numeric_cols:
        return None

    if has_dates:
        fig = px.line(
            df, x=columns[0], y=numeric_cols,
            title="Trend over time",
            markers=True,
        )
    else:
        display_df = df.head(20)
        fig = px.bar(
            display_df, x=columns[0], y=numeric_cols[0],
            title=f"{numeric_cols[0]} by {columns[0]}",
        )

    fig.update_layout(template="plotly_dark", height=400)
    return fig
