import os
import tempfile
from pathlib import Path

# Must run before `app` is imported: point the engine at a throwaway SQLite
# file so tests don't need the Postgres container.
_db_file = Path(tempfile.mkdtemp()) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_db_file.as_posix()}"
