import json
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_generate_qr_payload():
    response = client.get("/api/schedule/qr/TKT-12345678")
    assert response.status_code == 200
    body = response.json()
    assert body["ticket_id"] == "TKT-12345678"
    assert body["qr_payload"].startswith("TRANSPORT://VERIFY/TKT-12345678?sig=")
    assert len(body["qr_payload"].split("sig=")[1]) == 16


@patch("main.get_redis_client")
def test_get_routes_generated(mock_redis_fn):
    mock_redis = MagicMock()
    mock_redis.get.return_value = None
    mock_redis_fn.return_value = mock_redis

    response = client.get("/api/schedule/routes")
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "generated"
    assert len(body["routes"]) == 3
    mock_redis.setex.assert_called_once()


@patch("main.get_redis_client")
def test_get_routes_from_cache(mock_redis_fn):
    cached = [{"route": "М1", "type": "Автобус", "interval_min": 5, "price": 55}]
    mock_redis = MagicMock()
    mock_redis.get.return_value = json.dumps(cached)
    mock_redis_fn.return_value = mock_redis

    response = client.get("/api/schedule/routes")
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "redis_cache"
    assert body["routes"][0]["route"] == "М1"