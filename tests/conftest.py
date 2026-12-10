import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Make the DAG helper package and the generator importable from tests.
sys.path[:0] = [
    str(ROOT),
    str(ROOT / "dags"),
    str(ROOT / "data_generator"),
    str(ROOT / "config" / "metabase"),
]


# Load the settings from .env (or .env.example), so tests use the same passwords.
def _load_dotenv() -> None:
    for name in (".env", ".env.example"):
        path = ROOT / name
        if path.exists():
            for line in path.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    os.environ.setdefault(key.strip(), value.strip())
            return


_load_dotenv()
