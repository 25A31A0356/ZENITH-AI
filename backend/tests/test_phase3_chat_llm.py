"""Phase 3 tests: Provider-independent LLM abstraction and basic chat persistence."""


def test_chat_creates_conversation_and_persists_messages(client, auth_headers):
    res = client.post(
        "/api/chat",
        headers=auth_headers,
        json={"message": "Hello ZENITH AI, explain how you verify outcomes."},
    )
    assert res.status_code == 200
    data = res.json()
    conv_id = data["conversation_id"]
    assert data["message"]["role"] == "assistant"
    assert data["message"]["meta"]["provider_used"] == "local"

    msgs = client.get(f"/api/conversations/{conv_id}/messages", headers=auth_headers)
    assert msgs.status_code == 200
    items = msgs.json()["messages"]
    assert len(items) == 2
    assert items[0]["role"] == "user"
    assert items[1]["role"] == "assistant"


def test_model_provider_test_endpoint(client, auth_headers):
    res_local = client.post(
        "/api/models/test",
        headers=auth_headers,
        json={"provider": "local"},
    )
    assert res_local.status_code == 200
    assert res_local.json()["ok"] is True

    res_missing = client.post(
        "/api/models/test",
        headers=auth_headers,
        json={"provider": "openai", "api_key": ""},
    )
    assert res_missing.status_code == 200
    assert res_missing.json()["ok"] is False
