"""Plain-text report builder used by every stage."""

from datetime import datetime
from pathlib import Path

# Width of the report's title and section lines.
WIDTH = 78


# Collects report lines and saves them as a .txt file.
# Each method returns the report itself, so calls can be chained.
class Report:
    # Start the report with a title block and the time it was generated.
    def __init__(self, title: str, subtitle: str = ""):
        self.lines = [
            "=" * WIDTH,
            title.upper(),
        ]
        if subtitle:
            self.lines.append(subtitle)
        self.lines += [
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "=" * WIDTH,
            "",
        ]

    # Start a new section with an underlined heading.
    def section(self, title: str):
        self.lines += ["", title, "-" * WIDTH]
        return self

    # Add one line of text (a blank line if no text is given).
    def line(self, text: str = ""):
        self.lines.append(text)
        return self

    # Add a bullet point.
    def bullet(self, text: str):
        self.lines.append(f"  - {text}")
        return self

    # Add a "label   value" line, with values lined up in one column.
    def kv(self, key: str, value, width: int = 40):
        self.lines.append(f"  {key:<{width}} {value}")
        return self

    # Add a fixed-width table. Cells longer than max_col_width are cut with "...".
    def table(self, headers, rows, max_col_width: int = 40):
        def cell(value):
            text = "" if value is None else str(value)
            return text if len(text) <= max_col_width else text[: max_col_width - 3] + "..."

        rows = [[cell(v) for v in row] for row in rows]
        headers = [cell(h) for h in headers]

        # Each column is as wide as its longest value.
        widths = [len(h) for h in headers]
        for row in rows:
            for i, value in enumerate(row):
                widths[i] = max(widths[i], len(value))

        fmt = "  " + "  ".join(f"{{:<{w}}}" for w in widths)
        self.lines.append(fmt.format(*headers))
        self.lines.append("  " + "  ".join("-" * w for w in widths))
        for row in rows:
            self.lines.append(fmt.format(*row))
        if not rows:
            self.lines.append("  (none)")
        return self

    # Return the whole report as one string.
    def text(self) -> str:
        return "\n".join(self.lines) + "\n"

    # Write the report to a file, creating the folder if needed.
    def save(self, path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.text(), encoding="utf-8")
        return path


# Format a share as a percentage, e.g. pct(1, 4) -> "25.0%". Avoids dividing by zero.
def pct(part, whole) -> str:
    return f"{(100.0 * part / whole):.1f}%" if whole else "0.0%"
