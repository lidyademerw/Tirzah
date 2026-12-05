"""Point tests at a private memory database before the app is imported."""

import os

os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient

from app.config import reload_settings
from app.db import reset_engine


@pytest.fixture()
def client():
    reload_settings()
    reset_engine()
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
    reset_engine()
