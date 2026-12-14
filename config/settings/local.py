"""Settings for running the app on your own computer — the default for manage.py, wsgi.py and
asgi.py (D-173). Exactly the shared settings: the two PostgreSQL databases (with no address
set, the Docker ones on this computer, D-206), values from .env."""

from .base import *  # noqa: F403
