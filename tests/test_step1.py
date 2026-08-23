from fastapi.testclient import TestClient
from app.main import app
from app.config import settings

client = TestClient(app)

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "environment" in data
    assert "supabase_connected" in data

def test_config():
    assert settings.PORT == 8000
    assert settings.HOST == "127.0.0.1"
