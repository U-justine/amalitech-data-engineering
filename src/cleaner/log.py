from src.utils import line_number


# Keeps a record of every change, every flag and every dropped row.
class CleaningLog:
    def __init__(self):
        self.changes = []   # one dict per changed value
        self.flags = {}     # row index -> list of flag names
        self.steps = []     # (step name, what it does, number of changes)
        self.dropped = []   # (line, customer_id, reason)

    # Record one changed value.
    def change(self, df, i, col, action, before, after):
        self.changes.append({
            "line": line_number(i), "customer_id": df.at[i, "customer_id"], "column": col,
            "action": action, "before": before, "after": after,
        })

    # Add a flag to a row (each flag only once).
    def flag(self, i, name):
        row_flags = self.flags.setdefault(i, [])
        if name not in row_flags:
            row_flags.append(name)
