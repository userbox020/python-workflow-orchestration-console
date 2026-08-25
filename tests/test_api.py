from fastapi.testclient import TestClient


def create_workflow(client: TestClient, name: str = "Prepare release") -> dict[str, object]:
    response = client.post(
        "/workflows",
        json={"name": name, "payload": {"version": "1.2.0"}},
    )
    assert response.status_code == 201
    return response.json()


def test_health_reports_sqlite(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "sqlite"}


def test_workflow_lifecycle_and_event_history(client: TestClient) -> None:
    created = create_workflow(client)
    workflow_id = created["id"]

    running = client.post(
        f"/workflows/{workflow_id}/transitions",
        json={"target_status": "running", "note": " Worker accepted "},
    )
    completed = client.post(
        f"/workflows/{workflow_id}/transitions",
        json={"target_status": "completed"},
    )
    events = client.get(f"/workflows/{workflow_id}/events")

    assert running.status_code == 200
    assert running.json()["status"] == "running"
    assert running.json()["version"] == 2
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert [event["to_status"] for event in events.json()] == [
        "pending",
        "running",
        "completed",
    ]
    assert events.json()[1]["note"] == "Worker accepted"


def test_lists_with_status_filter_and_pagination(client: TestClient) -> None:
    first = create_workflow(client, "First")
    create_workflow(client, "Second")
    client.post(
        f"/workflows/{first['id']}/transitions",
        json={"target_status": "running"},
    )

    pending = client.get("/workflows", params={"status": "pending", "limit": 1, "offset": 0})

    assert pending.status_code == 200
    assert len(pending.json()) == 1
    assert pending.json()[0]["name"] == "Second"


def test_returns_structured_not_found_and_transition_errors(client: TestClient) -> None:
    missing = client.get("/workflows/00000000-0000-0000-0000-000000000000")
    created = create_workflow(client)
    invalid = client.post(
        f"/workflows/{created['id']}/transitions",
        json={"target_status": "completed"},
    )

    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "workflow_not_found"
    assert invalid.status_code == 409
    assert invalid.json()["error"]["code"] == "invalid_transition"


def test_validates_inputs_with_consistent_error_envelope(client: TestClient) -> None:
    whitespace_name = client.post("/workflows", json={"name": "   ", "payload": {}})
    invalid_status = client.get("/workflows", params={"status": "unknown"})
    invalid_uuid = client.get("/workflows/not-a-uuid")
    oversized_payload = client.post(
        "/workflows",
        json={"name": "Large", "payload": {"content": "x" * (16 * 1024)}},
    )

    for response in (whitespace_name, invalid_status, invalid_uuid, oversized_payload):
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"


def test_openapi_describes_workflow_routes(client: TestClient) -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "Workflow Lifecycle Console API"
    validated_operations = [
        ("/workflows", "post"),
        ("/workflows", "get"),
        ("/workflows/{workflow_id}", "get"),
        ("/workflows/{workflow_id}/transitions", "post"),
        ("/workflows/{workflow_id}/events", "get"),
    ]
    for path, method in validated_operations:
        error_schema = schema["paths"][path][method]["responses"]["422"]["content"][
            "application/json"
        ]["schema"]
        assert error_schema == {"$ref": "#/components/schemas/ErrorResponse"}
