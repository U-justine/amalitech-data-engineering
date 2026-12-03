"""Builds the plain-text reports in a simple markdown style."""

from datetime import datetime
from pathlib import Path


# A report is a list of lines that gets saved as a .txt file.
class Report:
    # Title, what the report is about, and when it was made.
    def __init__(self, title, subtitle=""):
        self.lines = [f"# {title}"]
        if subtitle:
            self.lines.append(subtitle)
        self.lines.append(f"Run: {datetime.now():%Y-%m-%d %H:%M}")

    # A section heading.
    def section(self, title):
        self.lines += ["", f"## {title}"]
        return self

    # A smaller heading inside a section.
    def sub(self, title):
        self.lines += ["", f"### {title}"]
        return self

    # One line of text (or an empty line).
    def line(self, text=""):
        self.lines.append(text)
        return self

    # A bullet point.
    def bullet(self, text):
        self.lines.append(f"- {text}")
        return self

    # A "label: value" line.
    def kv(self, key, value):
        self.lines.append(f"- {key}: {value}")
        return self

    # A table with | between columns. Long cells are cut short with "...".
    def table(self, headers, rows, max_col_width=40):
        if not rows:
            self.lines.append("None found.")
            return self

        def cell(value):
            text = "" if value is None else str(value).replace("|", "/")
            if len(text) > max_col_width:
                text = text[: max_col_width - 3] + "..."
            return text

        rows = [[cell(v) for v in row] for row in rows]
        headers = [cell(h) for h in headers]

        # Make each column as wide as its longest value, so the table lines up.
        widths = [len(h) for h in headers]
        for row in rows:
            for i, value in enumerate(row):
                widths[i] = max(widths[i], len(value))

        def join(values):
            return "| " + " | ".join(v.ljust(w) for v, w in zip(values, widths)) + " |"

        self.lines.append(join(headers))
        self.lines.append("|" + "|".join("---" for _ in widths) + "|")
        for row in rows:
            self.lines.append(join(row))
        return self

    # The whole report as one string.
    def text(self):
        return "\n".join(self.lines) + "\n"

    # Save the report, creating the folder if needed.
    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.text(), encoding="utf-8")
        return path


# A share as a percentage, e.g. pct(1, 4) -> "25.0%".
def pct(part, whole):
    if not whole:
        return "0.0%"
    return f"{100 * part / whole:.1f}%"
