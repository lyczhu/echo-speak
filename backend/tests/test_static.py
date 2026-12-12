from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import SPAStaticFiles


@pytest.fixture
def spa_client(tmp_path: Path) -> TestClient:
    (tmp_path / "index.html").write_text("<h1>spa</h1>", encoding="utf-8")
    (tmp_path / "asset.txt").write_text("real", encoding="utf-8")
    app = FastAPI()
    app.mount("/", SPAStaticFiles(directory=tmp_path, html=True), name="web")
    return TestClient(app)


def test_serves_index_for_client_route(spa_client):
    resp = spa_client.get("/drill/abc")
    assert resp.status_code == 200
    assert resp.text == "<h1>spa</h1>"


def test_keeps_404_for_missing_file(spa_client):
    resp = spa_client.get("/missing.js")
    assert resp.status_code == 404


def test_keeps_404_for_unknown_api_path(spa_client):
    resp = spa_client.get("/api/unknown")
    assert resp.status_code == 404


def test_serves_real_file(spa_client):
    resp = spa_client.get("/asset.txt")
    assert resp.status_code == 200
    assert resp.text == "real"
