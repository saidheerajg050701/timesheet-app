"""How the browser tests reach the database (Refactor R4b): never through a connection shared
with the test server, and never the owner's real databases."""

from pathlib import Path

from django.conf import settings
from django.db import connections

from tests.e2e.conftest import E2E

pytestmark = E2E


def test_browser_tests_do_not_share_a_database_connection(e2e_org, live_server):
    """T-343: in the browser tests the test and the test server each have their own database
    connection — on SQLite the test databases are throwaway files in pytest's temporary
    folder (not in memory, where a read that meets a write fails with "database table is
    locked" instead of waiting), never db.sqlite3 or payroll.sqlite3; on PostgreSQL they are
    the separate test databases."""
    assert live_server.thread.connections_override == {}  # nothing is shared with the server
    for alias in ("default", "payroll"):
        connection = connections[alias]
        name = str(connection.settings_dict["NAME"])
        if connection.vendor == "sqlite":
            assert not connection.is_in_memory_db()
            file = Path(name).resolve()
            assert file.name == f"test_{alias}.sqlite3" and file.is_file()
            assert Path(settings.BASE_DIR).resolve() not in file.parents  # outside the project
        else:
            assert name.startswith("test_")
