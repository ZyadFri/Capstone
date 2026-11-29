def test_health_identifies_promptly(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["service"] == "PROMPTLY"


def test_registry_is_promptly_only(client, auth_headers):
    response = client.get("/api/marketplace/agents", headers=auth_headers)
    assert response.status_code == 200
    names = {agent["name"] for agent in response.json()}
    assert "Paper to Dataset" in names
    assert "Data Scout" in names
