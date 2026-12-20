from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pooplesos.app import create_app
from pooplesos.config import DATA_DIR, Settings
from pooplesos.engine import PatrolEngine
from pooplesos.oui import OuiLookup
from pooplesos.signatures import SignatureDB
from pooplesos.store import Store


@pytest.fixture
def tmp_db(tmp_path: Path) -> Path:
    return tmp_path / "test.db"


@pytest.fixture
def settings(tmp_db: Path) -> Settings:
    return Settings(
        demo_mode=True,
        db_path=tmp_db,
        signatures_path=DATA_DIR / "signatures.json",
        oui_fallback_path=DATA_DIR / "oui_fallback.json",
        device_ttl_seconds=120,
    )


@pytest.fixture
def store(tmp_db: Path) -> Store:
    db = Store(tmp_db)
    yield db
    db.close()


@pytest.fixture
def signatures() -> SignatureDB:
    return SignatureDB.load(DATA_DIR / "signatures.json")


@pytest.fixture
def oui() -> OuiLookup:
    return OuiLookup(DATA_DIR / "oui_fallback.json")


@pytest.fixture
def engine(settings: Settings, store: Store) -> PatrolEngine:
    return PatrolEngine(settings, store=store)


@pytest.fixture
def client(settings: Settings):
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client
