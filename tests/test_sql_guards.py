
"""Step 13-2: the SQL guards must block every attack and allow normal questions.

Run:  python -m pytest tests -v
"""
import psycopg
import pytest

from src.config import SQL_DATABASE_URL
from src.sql_guard import SQLGuardError, check_sql, run_sql

BLOCKED = [
    "",                                                          # empty
    "DELETE FROM course",                                        # change data
    "UPDATE course SET par = 0",
    "INSERT INTO course (name) VALUES ('x')",
    "DROP TABLE course",
    "SELECT 1; DROP TABLE course",                               # two statements
    "SELECT * FROM course -- hi\n; DELETE FROM course",          # hidden behind a comment
    "WITH d AS (DELETE FROM course RETURNING *) SELECT * FROM d",  # DELETE inside a WITH
    "SELECT * INTO stolen FROM course",                          # creates a new table
    "SELECT * FROM course FOR UPDATE",                           # locks rows
    "SET statement_timeout = 0",                                 # change settings
    "SELECT set_config('statement_timeout', '0', false)",
    "COPY course TO '/tmp/x'",                                   # write files
    "SELECT * FROM chunk",                                       # not a facts table
    "SELECT * FROM run_log",
    "SELECT * FROM pg_user",                                     # system tables
    "SELECT * FROM pg_catalog.pg_tables",
    "SELECT pg_sleep(10)",                                       # dangerous functions
    "SELECT pg_read_file('/etc/passwd')",
]

ALLOWED = [
    "SELECT name FROM course",
    "SELECT name FROM public.course",
    "SELECT c.name, t.slope FROM tee_set t JOIN course c USING (course_id) "
    "ORDER BY t.slope DESC NULLS LAST LIMIT 1",
    "WITH nv AS (SELECT * FROM course WHERE state = 'NV') SELECT name FROM nv",
    "SELECT month, avg_high_f FROM climate_norm WHERE course_id = 'x' ORDER BY month",
]


@pytest.mark.parametrize("sql", BLOCKED)
def test_guard_blocks(sql):
    with pytest.raises(SQLGuardError):
        check_sql(sql)


@pytest.mark.parametrize("sql", ALLOWED)
def test_guard_allows(sql):
    assert check_sql(sql).upper().startswith(("SELECT", "WITH"))


def test_limit_is_added_when_missing():
    assert "LIMIT 50" in check_sql("SELECT name FROM course")


def test_existing_limit_is_kept():
    safe = check_sql("SELECT name FROM course LIMIT 5")
    assert "LIMIT 5" in safe and "LIMIT 50" not in safe


# ---- lock 5: the database user itself (these need Docker running) ----

def test_run_sql_reads_facts():
    _, cols, rows = run_sql("SELECT count(*) AS n FROM course")
    assert cols == ["n"] and rows[0][0] == 50


def test_readonly_user_cannot_write_even_without_the_guard():
    # "WHERE false" deletes nothing even if it were allowed, so the test is harmless
    with psycopg.connect(SQL_DATABASE_URL) as conn:
        with pytest.raises(psycopg.Error):
            conn.execute("DELETE FROM course WHERE false")


def test_readonly_user_cannot_read_documents():
    with psycopg.connect(SQL_DATABASE_URL) as conn:
        with pytest.raises(psycopg.Error):
            conn.execute("SELECT count(*) FROM chunk")