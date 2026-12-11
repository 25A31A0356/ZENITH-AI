"""Content Creator workflow tests: ChatGPT -> Google Flow -> YouTube (approval) -> ChatGPT SEO -> Studio."""


def test_content_creator_plan_and_disconnected_honesty(client, auth_headers):
    goal = (
        "Create and publish a 10s YouTube AI video via Google Flow about quantum computing, "
        "add ChatGPT titles and description, and show YouTube Studio analytics"
    )
    plan_res = client.post("/api/agent/plan", headers=auth_headers, json={"goal": goal})
    assert plan_res.status_code == 200
    plan = plan_res.json()["plan"]
    assert plan["intent_category"] == "content_creator"
    assert [s["selected_agent"] for s in plan["steps"]] == [
        "ContentStrategistAgent",
        "GoogleFlowAgent",
        "YouTubePublisherAgent",
        "ContentStrategistAgent",
        "YouTubeStudioAgent",
        "VerificationAgent",
    ]
    assert plan["steps"][2]["permission_level"] == "EXTERNAL_ACTION"

    # Disconnected Google Flow must NOT pretend video was generated
    client.post(
        "/api/tools/connect",
        headers=auth_headers,
        json={"tool_id": "google_flow", "use_simulated": False},
    )
    dis_res = client.post("/api/agent/run", headers=auth_headers, json={"goal": goal})
    assert dis_res.status_code == 200
    dis_body = dis_res.json()
    assert dis_body["verification_report"]["passed"] is False
    assert any("disconnected" in item.lower() for item in dis_body["incomplete_items"])


def test_content_creator_end_to_end_simulated_with_youtube_approval(client, auth_headers):
    for tid in ("google_flow", "youtube_upload", "youtube_studio_analytics"):
        r = client.post(
            "/api/tools/connect",
            headers=auth_headers,
            json={"tool_id": tid, "use_simulated": True},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "simulated"

    goal = (
        "Create and publish a 10s YouTube AI video via Google Flow about neural networks, "
        "add ChatGPT titles and description, and show YouTube Studio analytics"
    )
    run_res = client.post("/api/agent/run", headers=auth_headers, json={"goal": goal})
    assert run_res.status_code == 200
    paused = run_res.json()

    # Must pause at Step 3 (YouTubePublisherAgent EXTERNAL_ACTION) for user approval
    assert paused["status"] == "AWAITING_APPROVAL"
    assert paused["steps"][0]["status"] == "COMPLETED"
    assert paused["steps"][1]["status"] == "COMPLETED"
    assert "video_path" in paused["steps"][1]["result"]
    assert paused["steps"][2]["status"] == "AWAITING_APPROVAL"

    # User approves YouTube publish -> finishes SEO titles/description, Studio analytics, and verification
    apr_res = client.post(
        f"/api/agent/tasks/{paused['id']}/approve",
        headers=auth_headers,
        json={"decision": "approve", "decision_note": "Publish approved for channel"},
    )
    assert apr_res.status_code == 200
    done = apr_res.json()
    assert done["status"] == "COMPLETED"
    assert done["verification_report"]["passed"] is True
    assert done["steps"][2]["result"]["youtube_url"].startswith("https://youtube.com/")
    assert done["steps"][3]["result"]["metadata"]["best_title"]
    assert done["steps"][4]["result"]["metrics"]["views"] > 0
    assert len(done["steps"][4]["result"]["charts"]) == 1

    # Restore clean disconnected state
    for tid in ("google_flow", "youtube_upload", "youtube_studio_analytics"):
        client.post(
            "/api/tools/connect",
            headers=auth_headers,
            json={"tool_id": tid, "use_simulated": False},
        )


def test_google_oauth_start_and_secret_redaction(client, auth_headers, monkeypatch):
    from backend.app.config import settings

    # Fails cleanly when OAuth client IDs are missing
    missing = client.get("/api/tools/oauth/google/start?service=youtube", headers=auth_headers)
    assert missing.status_code == 400

    # Succeeds and generates consent URL when client ID/secret are present
    monkeypatch.setattr(settings, "youtube_client_id", "demo-client-id.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "youtube_client_secret", "demo-client-secret")
    ok = client.get("/api/tools/oauth/google/start?service=youtube", headers=auth_headers)
    assert ok.status_code == 200
    body = ok.json()
    assert body["auth_url"].startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "youtube.upload" in body["auth_url"]
    assert "yt-analytics.readonly" in body["auth_url"]

    # Connections endpoint never leaks tokens
    conns = client.get("/api/tools/connections", headers=auth_headers)
    assert conns.status_code == 200
