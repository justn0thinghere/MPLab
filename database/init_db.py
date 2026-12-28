"""Create the shared MPLab database (all groups' tables in one SQLite file).

Usage (from the repository root):

    MPLAB_DB=/srv/mplab/data/mplab.db python3 database/init_db.py
    python3 database/init_db.py                 # local: ./mplab.db
    python3 database/init_db.py --check         # check all tables exist, change nothing

Safe to run any number of times: every table uses CREATE TABLE IF NOT EXISTS,
so existing data is never touched. Run it once before starting the services,
and again after any group adds a table.

Each group still owns its own tables. There are no foreign keys between groups'
tables; services read other groups' data through their code or APIs.
"""

from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DB_ENV_VAR = "MPLAB_DB"
DEFAULT_DB_PATH = REPO_ROOT / "mplab.db"

# Group schema files, run in this order. Add new groups' schemas here.
SQL_SCHEMAS = [
    ("Group 6 (submissions)", REPO_ROOT / "services" / "submissions" / "schema.sql"),
]

# Tables created in code rather than from a .sql file. --check expects these too.
CODE_TABLES = [
    ("Group 4 (questions)", ["Questions", "Test_Cases"]),
]

_CREATE_TABLE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[\"`\[]?(\w+)", re.IGNORECASE)


def db_path() -> Path:
    return Path(os.environ.get(DB_ENV_VAR) or DEFAULT_DB_PATH)


def init_group4(path: Path) -> None:
    """Group 4 creates and migrates its own tables in code."""
    sys.path.insert(0, str(REPO_ROOT))
    from services.lecturer.question_storage import QuestionStorage

    QuestionStorage(str(path)).init_db()


def init_sql_schema(con: sqlite3.Connection, schema: Path) -> None:
    con.executescript(schema.read_text(encoding="utf-8"))


def expected_tables() -> list[tuple[str, list[str]]]:
    """Each group's name with the tables it should have."""
    groups = list(CODE_TABLES)
    for name, schema in SQL_SCHEMAS:
        if schema.exists():
            groups.append((name, _CREATE_TABLE.findall(schema.read_text(encoding="utf-8"))))
    return groups


def check(path: Path) -> int:
    """Report missing tables; exit code 1 if any table is missing."""
    if not path.exists():
        print(f"No database at {path}. Run without --check to create it.")
        return 1
    con = sqlite3.connect(path)
    present = set(list_tables(con))
    con.close()
    missing_any = False
    for name, tables in expected_tables():
        missing = [t for t in tables if t not in present]
        if missing:
            missing_any = True
            print(f"{name}: MISSING {', '.join(missing)}")
        else:
            print(f"{name}: ok ({', '.join(tables)})")
    print(f"\nDatabase: {path}")
    print("Result:   " + ("tables missing, run python3 database/init_db.py" if missing_any else "all tables present"))
    return 1 if missing_any else 0


def list_tables(con: sqlite3.Connection) -> list[str]:
    rows = con.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )
    return [name for (name,) in rows]


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the shared MPLab database.")
    parser.add_argument("--check", action="store_true",
                        help="check every group's tables exist (exit 1 if any are missing); change nothing")
    args = parser.parse_args()

    path = db_path()
    if args.check:
        return check(path)

    path.parent.mkdir(parents=True, exist_ok=True)

    # WAL lets several services read while one writes. It is stored in the
    # file, so setting it once here is enough.
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode = WAL")
    con.close()

    failed = False
    try:
        init_group4(path)
        print("Group 4 (questions): ok")
    except Exception as exc:  # report and carry on with the other groups
        print(f"Group 4 (questions): FAILED - {exc}")
        failed = True

    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys = ON")
    for name, schema in SQL_SCHEMAS:
        if not schema.exists():
            print(f"{name}: skipped - {schema.relative_to(REPO_ROOT)} not found")
            continue
        try:
            init_sql_schema(con, schema)
            con.commit()
            print(f"{name}: ok")
        except sqlite3.Error as exc:
            print(f"{name}: FAILED - {exc}")
            failed = True

    print(f"\nDatabase: {path}")
    print(f"Tables:   {', '.join(list_tables(con))}")
    con.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
