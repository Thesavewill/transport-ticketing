import json
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_health_check():
    response = client.get("/api/tickets/health")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "ticket-service"
    assert body["status"] == "ok"
    assert "container_id" in body


@patch("main.send_push_notification")
@patch("main.get_redis_client")
@patch("main.get_db_connection")
def test_buy_ticket(mock_db, mock_redis_fn, mock_push):
    mock_conn = MagicMock()
    mock_db.return_value = mock_conn
    mock_redis = MagicMock()
    mock_redis_fn.return_value = mock_redis

    response = client.post(
        "/api/tickets/buy",
        json={
            "user_phone": "+79991234567",
            "route_number": "М1",
            "transport_type": "Автобус",
            "price": 55,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ticket_id"].startswith("TKT-")
    assert body["status"] == "ACTIVE"
    assert body["price"] == 55
    mock_redis.setex.assert_called_once()
    mock_push.assert_called_once()


@patch("main.get_redis_client")
def test_verify_ticket_cache_hit(mock_redis_fn):
    cached_ticket = {
        "ticket_id": "TKT-12345678",
        "user_phone": "+79991234567",
        "route_number": "М1",
        "transport_type": "Автобус",
        "price": 55,
        "status": "ACTIVE",
    }
    mock_redis = MagicMock()
    mock_redis.get.return_value = json.dumps(cached_ticket)
    mock_redis_fn.return_value = mock_redis

    response = client.get("/api/tickets/TKT-12345678")
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "redis_cache"
    assert body["status"] == "ACTIVE"


@patch("main.get_db_connection")
@patch("main.get_redis_client")
def test_verify_ticket_cache_miss_postgresql(mock_redis_fn, mock_db):
    mock_redis = MagicMock()
    mock_redis.get.return_value = None
    mock_redis_fn.return_value = mock_redis

    mock_conn = MagicMock()
    mock_cursor = mock_conn.cursor.return_value.__enter__.return_value
    mock_cursor.fetchone.return_value = (
        "TKT-12345678",
        "+79991234567",
        "М1",
        "Автобус",
        55,
        "ACTIVE",
    )
    mock_db.return_value = mock_conn

    response = client.get("/api/tickets/TKT-12345678")
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "postgresql_db"
    assert body["transport_type"] == "Автобус"
    assert body["price"] == 55
    mock_redis.setex.assert_called_once()


@patch("main.get_db_connection")
@patch("main.get_redis_client")
def test_verify_ticket_not_found(mock_redis_fn, mock_db):
    mock_redis = MagicMock()
    mock_redis.get.return_value = None
    mock_redis_fn.return_value = mock_redis

    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value.fetchone.return_value = None
    mock_db.return_value = mock_conn

    response = client.get("/api/tickets/TKT-MISSING")
    assert response.status_code == 404