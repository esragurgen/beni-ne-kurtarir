import pytest


@pytest.fixture
def anyio_backend() -> str:
    """Run async tests with asyncio, the event loop FastAPI uses."""
    return "asyncio"
