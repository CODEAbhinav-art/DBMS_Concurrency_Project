from fastapi.testclient import TestClient


def test_health_check_endpoint(client: TestClient):
    """
    Test GET /api/v1/health:
    Verifies that the application responds 200 OK and live database query succeeds.
    """
    response = client.get("/api/v1/health")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "healthy"
    assert data["project"] == "SeatLock Reservation Platform"
    assert "database" in data
    assert data["database"]["connected"] is True
    assert data["database"]["dialect"] == "postgresql+psycopg"
    assert data["database"]["latency_ms"] >= 0
    assert "server_time" in data["database"]
