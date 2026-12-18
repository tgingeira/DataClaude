"""Terminal chart rendering using plotext."""

import re

import plotext as plt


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


def render_chart(result: dict) -> str | None:
    """Render a chart from a query result dict.

    Returns None on success, or an error message string.
    """
    columns = result.get("columns", [])
    rows = result.get("rows", [])

    if not rows or len(columns) < 2:
        return "Need at least 2 columns and some data to chart."

    # Check if first column values look like dates
    first_col_sample = [row[0] for row in rows[:5] if row[0] is not None]
    has_dates = bool(first_col_sample) and all(_is_date(str(v)) for v in first_col_sample)

    # Find numeric columns (skip first column which is labels/dates)
    numeric_cols = []
    for i in range(1, len(columns)):
        sample = [row[i] for row in rows[:5] if row[i] is not None]
        if sample and all(_is_numeric(v) for v in sample):
            numeric_cols.append(i)

    if not numeric_cols:
        return "No numeric columns found to chart."

    labels = [str(row[0]) for row in rows]

    plt.clear_figure()
    plt.theme("dark")

    if has_dates:
        # Line chart for time series
        for col_idx in numeric_cols:
            values = [float(row[col_idx]) if row[col_idx] is not None else 0 for row in rows]
            plt.plot(values, label=columns[col_idx])

        # Show a subset of date labels on x-axis
        step = max(1, len(labels) // 10)
        tick_indices = list(range(0, len(labels), step))
        plt.xticks(
            [i + 1 for i in tick_indices],
            [labels[i] for i in tick_indices],
        )
        plt.title("Trend over time")
    else:
        # Bar chart — truncate to top 20
        display_rows = rows[:20]
        display_labels = labels[:20]
        col_idx = numeric_cols[0]
        values = [float(row[col_idx]) if row[col_idx] is not None else 0 for row in display_rows]

        plt.bar(display_labels, values, label=columns[col_idx])
        plt.title(f"{columns[col_idx]} by {columns[0]}")

    plt.show()
    return None
