from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _TestRedis:
    """Deterministic Redis substitute for API tests that exercise ASGI directly."""

    async def eval(self, script, key_count, key, window):
        return [1, int(window)]


@pytest.fixture(autouse=True)
def provide_redis_for_asgi_tests():
    # ASGITransport does not run the FastAPI lifespan, so app.state.redis is
    # otherwise uninitialized. Production middleware still fails closed.
    try:
        from main import app
    except ImportError:
        yield
        return

    previous = getattr(app.state, "redis", None)
    app.state.redis = _TestRedis()
    try:
        yield
    finally:
        app.state.redis = previous
