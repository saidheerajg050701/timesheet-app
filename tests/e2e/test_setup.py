"""How the browser tests reach the database (Refactor R4b): never through a connection shared
with the test server, and never the owner's real databases."""

from django.db import connections

from tests.e2e.conftest import E2E

pytestmark = E2E


def test_browser_tests_do_not_share_a_database_connection(e2e_org, live_server):
    """T-343: in the browser tests the test and the test server each have their own database
    connection, to the separate test_ databases — never the real ones."""
    assert live_server.thread.connections_override == {}  # nothing is shared with the server
    for alias in ("default", "payroll"):
        assert str(connections[alias].settings_dict["NAME"]).startswith("test_")
