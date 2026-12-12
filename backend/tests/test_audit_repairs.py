"""Comprehensive regression tests for all Prompt 1 audit findings and repairs."""
import io
import struct
import uuid
import zlib

import openpyxl
import pymupdf

from backend.app.core.security import redact_secrets


def _png_bytes(width: int = 12, height: int = 8) -> bytes:
    raw = (b"\x00" + (b"\x00\x88\xff" * width)) * height

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def test_secret_redaction_and_provider_key_validation(client, auth_headers):
    leaked = "400 Bad Request for https://example.test/v1beta/models?key=AIzaSyTestSecret1234567890abcd and sk-proj-TestOpenAiKey1234567890"
    scrubbed = redact_secrets(leaked)
    assert "AIzaSyTestSecret" not in scrubbed
    assert "sk-proj-TestOpenAiKey" not in scrubbed
    assert "[REDACTED]" in scrubbed

    # Reject pasting an OpenAI sk- key under Gemini
    bad_put = client.put(
        "/api/models",
        headers=auth_headers,
        json={
            "provider": "gemini",
            "model_name": "gemini-2.5-flash",
            "api_key": "sk-proj-FakeOpenAIKeyForGeminiMismatchCheck1234567890",
            "activate": False,
        },
    )
    assert bad_put.status_code == 400
    assert "OpenAI" in bad_put.json()["detail"]

    # Provider test error must never leak raw query keys
    test_res = client.post(
        "/api/models/test",
        headers=auth_headers,
        json={"provider": "gemini", "api_key": "AIzaSyInvalidDemoKeyForRedactionCheck_000000000"},
    )
    assert test_res.status_code == 200
    body = test_res.json()
    assert "AIzaSyInvalidDemoKey" not in body.get("message", "")


def test_corrupt_and_empty_file_uploads_return_400_cleanly(client, auth_headers):
    empty = client.post(
        "/api/files/upload",
        headers=auth_headers,
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty.status_code == 400
    assert "empty" in empty.json()["detail"].lower()

    corrupt_pdf = client.post(
        "/api/files/upload",
        headers=auth_headers,
        files={"file": ("broken.pdf", b"not-a-valid-pdf-stream", "application/pdf")},
    )
    assert corrupt_pdf.status_code == 400

    corrupt_xlsx = client.post(
        "/api/files/upload",
        headers=auth_headers,
        files={
            "file": (
                "broken.xlsx",
                b"not-a-valid-zip-xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert corrupt_xlsx.status_code == 400

    corrupt_png = client.post(
        "/api/files/upload",
        headers=auth_headers,
        files={"file": ("broken.png", b"not-a-valid-png", "image/png")},
    )
    assert corrupt_png.status_code == 400


def test_chat_routing_fixes_vision_workflow_study_plan_and_persistence(client, auth_headers):
    # 1. PNG attachment + analyze image prompt must route to VisionAgent (not DocumentAgent)
    up_png = client.post(
        "/api/files/upload",
        headers=auth_headers,
        files={"file": ("diagram.png", _png_bytes(16, 10), "image/png")},
    )
    assert up_png.status_code == 201
    png_id = up_png.json()["document"]["id"]

    vis_chat = client.post(
        "/api/chat",
        headers=auth_headers,
        json={
            "message": "Analyze this PNG image and identify what is visible.",
            "run_as_agent": True,
            "background": False,
            "document_ids": [png_id],
        },
    )
    assert vis_chat.status_code == 200
    vis_task = client.get(f"/api/agent/tasks/{vis_chat.json()['task_id']}", headers=auth_headers).json()
    assert vis_task["intent_category"] == "vision"
    assert "VisionAgent" in vis_task["selected_agents"]
    assert vis_task["status"] == "COMPLETED"
    assert "16x10 px" in (vis_task["final_response"] or "")

    # 2. Study + Project Plan prompt must route to EducationAgent (not GeneralAssistant)
    edu_chat = client.post(
        "/api/chat",
        headers=auth_headers,
        json={
            "message": "Build a 4-week study and project plan for industrial IoT automation.",
            "run_as_agent": True,
            "background": False,
        },
    )
    assert edu_chat.status_code == 200
    edu_task = client.get(f"/api/agent/tasks/{edu_chat.json()['task_id']}", headers=auth_headers).json()
    assert edu_task["intent_category"] == "education"
    assert "EducationAgent" in edu_task["selected_agents"]
    assert edu_task["status"] == "COMPLETED"

    # 3. Workflow creation in Chat must route to WorkflowAutomationAgent and persist a runnable Workflow
    wf_chat = client.post(
        "/api/chat",
        headers=auth_headers,
        json={
            "message": "Create a workflow that accepts an Excel file, cleans missing values, detects duplicates, analyzes data, and generates a report.",
            "run_as_agent": True,
            "background": False,
        },
    )
    assert wf_chat.status_code == 200
    wf_task = client.get(f"/api/agent/tasks/{wf_chat.json()['task_id']}", headers=auth_headers).json()
    assert wf_task["intent_category"] == "workflow_automation"
    assert "WorkflowAutomationAgent" in wf_task["selected_agents"]
    assert wf_task["status"] == "COMPLETED"

    step0_res = wf_task["steps"][0]["result"]
    created_wf_id = step0_res.get("workflow_id")
    assert created_wf_id
    assert len(step0_res["workflow_graph"]["nodes"]) >= 6

    # Confirm created workflow is persisted and runnable in Workflow Studio with an uploaded XLSX dataset
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["unit", "yield_pct", "temp_c"])
    ws.append(["U1", 98.1, 71.2])
    ws.append(["U2", 95.4, 74.8])
    ws.append(["U2", 95.4, 74.8])
    xio = io.BytesIO()
    wb.save(xio)
    up_xlsx = client.post(
        "/api/files/upload",
        headers=auth_headers,
        files={
            "file": (
                f"plant_{uuid.uuid4().hex[:5]}.xlsx",
                xio.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up_xlsx.status_code == 201
    xlsx_id = up_xlsx.json()["document"]["id"]

    run_res = client.post(
        f"/api/workflows/{created_wf_id}/run",
        headers=auth_headers,
        json={"initial_input": {"document_ids": [xlsx_id]}, "background": False},
    )
    assert run_res.status_code == 200
    run_body = run_res.json()
    assert run_body["status"] == "COMPLETED"
    # data_analyzer tool node n2 must now compute real quality score + charts!
    n2_out = run_body["node_results"]["n2"]
    assert n2_out["ok"] is True
    assert "quality=" in n2_out["summary"]
    assert len(n2_out.get("charts") or []) >= 1

    # PDF upload & analysis sanity check
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "ZENITH Audit Report PDF Evidence Line 1.")
    pbytes = pdf.tobytes()
    pdf.close()
    up_pdf = client.post(
        "/api/files/upload",
        headers=auth_headers,
        files={"file": ("repair_test.pdf", pbytes, "application/pdf")},
    )
    assert up_pdf.status_code == 201
    pdf_id = up_pdf.json()["document"]["id"]
    pdf_chat = client.post(
        "/api/chat",
        headers=auth_headers,
        json={
            "message": "Summarize this PDF document and extract important findings.",
            "run_as_agent": True,
            "background": False,
            "document_ids": [pdf_id],
        },
    )
    assert pdf_chat.status_code == 200
    pdf_task = client.get(f"/api/agent/tasks/{pdf_chat.json()['task_id']}", headers=auth_headers).json()
    assert pdf_task["intent_category"] == "document"
    assert pdf_task["status"] == "COMPLETED"

    # Cleanup
    client.delete(f"/api/workflows/{created_wf_id}", headers=auth_headers)
    for did in (png_id, xlsx_id, pdf_id):
        client.delete(f"/api/files/{did}", headers=auth_headers)
