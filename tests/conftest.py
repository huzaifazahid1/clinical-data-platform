"""Builds each invented folder once, so the tests can share the result."""

from pathlib import Path

import duckdb
import pytest

from clinical_platform.pipeline import build

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session", autouse=True)
def no_real_settings():
    """Tests must not depend on the keys or settings of the person running them."""
    with pytest.MonkeyPatch.context() as patch:
        for name in ("ID_SECRET", "GEMINI_API_KEY", "GEMINI_MODEL"):
            patch.delenv(name, raising=False)
        yield


@pytest.fixture(scope="session")
def built(tmp_path_factory, no_real_settings):
    """built("small_clinic") returns the build folder for that fixture."""
    folders: dict[str, Path] = {}

    def get(name: str) -> Path:
        if name not in folders:
            folders[name] = tmp_path_factory.mktemp(name)
            build(FIXTURES / name, folders[name], say=lambda text: None)
        return folders[name]

    return get


@pytest.fixture
def open_database():
    """Open a finished database read-only, and close it after the test."""
    connections = []

    def connect(build_dir: Path) -> duckdb.DuckDBPyConnection:
        connections.append(duckdb.connect(str(build_dir / "clinic.duckdb"), read_only=True))
        return connections[-1]

    yield connect
    for connection in connections:
        connection.close()
