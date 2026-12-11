"""Phase 5 tests: Universal Tool Registry, explicit connection status, simulation, and guardrails."""
import uuid


def test_seeded_tools_and_disconnected_honesty(client, auth_headers):
    res = client.get("/api/tools", headers=auth_headers)
    assert res.status_code == 200
    tools = {t["id"]: t for t in res.json()["tools"]}
    expected = {
        "workspace_file_read",
        "workspace_file_write",
        "file_processor",
        "data_analyzer",
        "memory_lookup",
        "knowledge_search",
        "web_research",
        "gmail_draft",
        "gmail_send",
        "google_calendar",
        "github_api",
        "postgres_query",
        "custom_rest_api",
        "mcp_gateway",
    }
    assert expected.issubset(set(tools.keys()))

    # External services without credentials MUST be explicitly disconnected
    assert tools["github_api"]["connection"]["status"] == "disconnected"
    assert tools["gmail_send"]["connection"]["status"] == "disconnected"
    assert tools["web_research"]["connection"]["status"] == "disconnected"

    # Builtin workspace tools are ready locally
    assert tools["workspace_file_read"]["connection"]["status"] == "connected"


def test_disconnected_tool_fails_and_simulated_mode_succeeds(client, auth_headers):
    # Ensure disconnected web_research refuses fake success
    client.post(
        "/api/tools/connect",
        headers=auth_headers,
        json={"tool_id": "web_research", "use_simulated": False},
    )
    dis_res = client.post(
        "/api/tools/web_research/execute",
        headers=auth_headers,
        json={"arguments": {"query": "AI internships"}, "approved": True},
    )
    assert dis_res.status_code == 200
    assert dis_res.json()["ok"] is False
    assert dis_res.json()["disconnected"] is True

    # Enable explicit simulated mode
    sim_conn = client.post(
        "/api/tools/connect",
        headers=auth_headers,
        json={"tool_id": "web_research", "use_simulated": True},
    )
    assert sim_conn.status_code == 200
    assert sim_conn.json()["status"] == "simulated"

    sim_res = client.post(
        "/api/tools/web_research/execute",
        headers=auth_headers,
        json={"arguments": {"query": "AI engineering internships"}, "approved": True},
    )
    assert sim_res.status_code == 200
    body = sim_res.json()
    assert body["ok"] is True
    assert body["simulated"] is True
    assert len(body["results"]) >= 2

    # Restore clean disconnected state
    client.post(
        "/api/tools/connect",
        headers=auth_headers,
        json={"tool_id": "web_research", "use_simulated": False},
    )


def test_workspace_sandbox_write_read_and_traversal_block(client, auth_headers):
    # Invalid schema (missing content)
    bad_schema = client.post(
        "/api/tools/workspace_file_write/execute",
        headers=auth_headers,
        json={"arguments": {"path": "demo_p5.txt"}, "approved": True},
    )
    assert bad_schema.status_code == 200
    assert bad_schema.json()["ok"] is False

    # Traversal blocked
    traversal = client.post(
        "/api/tools/workspace_file_write/execute",
        headers=auth_headers,
        json={"arguments": {"path": "../../escape.txt", "content": "hack"}, "approved": True},
    )
    assert traversal.status_code == 200
    assert traversal.json()["ok"] is False
    assert "traversal" in traversal.json()["error"].lower()

    # Valid sandbox write & read
    write_ok = client.post(
        "/api/tools/workspace_file_write/execute",
        headers=auth_headers,
        json={"arguments": {"path": "phase5/hello.txt", "content": "ZENITH sandbox OK"}, "approved": True},
    )
    assert write_ok.status_code == 200
    assert write_ok.json()["ok"] is True

    read_ok = client.post(
        "/api/tools/workspace_file_read/execute",
        headers=auth_headers,
        json={"arguments": {"path": "phase5/hello.txt"}, "approved": True},
    )
    assert read_ok.status_code == 200
    assert read_ok.json()["content"] == "ZENITH sandbox OK"


def test_permission_block_and_dynamic_tool_registration(client, auth_headers):
    # Enable simulated gmail_send, then verify unapproved execution is blocked (403)
    client.post(
        "/api/tools/connect",
        headers=auth_headers,
        json={"tool_id": "gmail_send", "use_simulated": True},
    )
    blocked = client.post(
        "/api/tools/gmail_send/execute",
        headers=auth_headers,
        json={"arguments": {"to": "a@example.com", "subject": "Hi"}, "approved": False},
    )
    assert blocked.status_code == 403

    client.post(
        "/api/tools/connect",
        headers=auth_headers,
        json={"tool_id": "gmail_send", "use_simulated": False},
    )

    # Register custom simulated tool dynamically
    custom_id = f"custom_sim_{uuid.uuid4().hex[:6]}"
    reg = client.post(
        "/api/tools/register",
        headers=auth_headers,
        json={
            "id": custom_id,
            "name": "Custom Simulated Echo",
            "description": "Custom tool registered dynamically for Phase 5 verification.",
            "integration_type": "SIMULATED",
            "permission_level": "READ",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["status"] == "simulated"
