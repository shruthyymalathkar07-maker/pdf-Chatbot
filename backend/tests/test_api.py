import io
import os
import tempfile

import fitz  # PyMuPDF
import pytest
from fastapi.testclient import TestClient

# Configure isolated test environment BEFORE importing app modules
_tmp_dir = tempfile.mkdtemp(prefix="ai_assistant_test_")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_tmp_dir}/test.db"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_PATH"] = f"{_tmp_dir}/storage"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["EMBEDDING_PROVIDER"] = "mock"
os.environ["IMAGE_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_REQUESTS_PER_MINUTE"] = "500"

from app.main import app  # noqa: E402


def _make_sample_pdf(text_pages: list[str]) -> bytes:
    doc = fitz.open()
    for page_text in text_pages:
        page = doc.new_page()
        page.insert_text((72, 72), page_text)
    buf = doc.tobytes()
    doc.close()
    return buf


def _make_sample_png() -> bytes:
    from PIL import Image
    img = Image.new("RGB", (64, 64), color=(169, 154, 229))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _register_and_headers(client: TestClient, email: str, name: str = "Test User") -> dict[str, str]:
    resp = client.post(
        "/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": name},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_auth_lifecycle(client: TestClient):
    headers = _register_and_headers(client, "alice@example.com", "Alice")
    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    logout = client.post("/auth/logout", headers=headers)
    assert logout.status_code == 200

    me_after = client.get("/auth/me", headers=headers)
    assert me_after.status_code == 401

    login = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    assert login.json()["access_token"]


def test_conversations_and_user_isolation(client: TestClient):
    h1 = _register_and_headers(client, "user1@example.com", "User One")
    h2 = _register_and_headers(client, "user2@example.com", "User Two")

    created = client.post("/conversations", json={"title": "Quantum Physics"}, headers=h1)
    assert created.status_code == 201
    conv_id = created.json()["id"]

    # User 2 cannot read or rename User 1's conversation
    assert client.get(f"/conversations/{conv_id}/messages", headers=h2).status_code == 404
    assert client.patch(f"/conversations/{conv_id}", json={"title": "Hacked"}, headers=h2).status_code == 404

    # Search works for User 1
    search = client.get("/conversations?q=Quantum", headers=h1)
    assert search.status_code == 200
    assert len(search.json()) == 1

    # Send message & regenerate
    send = client.post(
        "/messages/send",
        json={"conversation_id": conv_id, "content": "Explain wave-particle duality"},
        headers=h1,
    )
    assert send.status_code == 200
    assert "assistant_message" in send.json()

    regen = client.post(f"/messages/{conv_id}/regenerate", headers=h1)
    assert regen.status_code == 200

    # Delete conversation
    deleted = client.delete(f"/conversations/{conv_id}", headers=h1)
    assert deleted.status_code == 200


def test_pdf_rag_pipeline_and_isolation(client: TestClient):
    h1 = _register_and_headers(client, "rag_owner@example.com", "RAG Owner")
    h2 = _register_and_headers(client, "rag_other@example.com", "RAG Other")

    pdf_bytes = _make_sample_pdf(
        [
            "Chapter 1: Photosynthesis converts sunlight into chemical energy in chloroplasts.",
            "Chapter 2: The Calvin cycle fixes carbon dioxide into glucose in the stroma.",
        ]
    )
    upload = client.post(
        "/pdf/upload",
        files={"file": ("biology_notes.pdf", pdf_bytes, "application/pdf")},
        headers=h1,
    )
    assert upload.status_code == 201, upload.text
    doc_data = upload.json()
    assert doc_data["status"] == "ready"
    assert doc_data["page_count"] == 2
    doc_id = doc_data["id"]

    # Owner queries RAG
    rag_res = client.post(
        "/rag/query",
        json={"question": "Where does the Calvin cycle happen?", "document_ids": [doc_id], "style": "exam"},
        headers=h1,
    )
    assert rag_res.status_code == 200, rag_res.text
    body = rag_res.json()
    assert body["grounded"] is True
    assert len(body["citations"]) >= 1
    assert any(c["page_number"] == 2 for c in body["citations"])

    # Other user cannot access owner's PDF or retrieve its chunks
    assert client.get(f"/pdf/{doc_id}", headers=h2).status_code == 404
    other_rag = client.post(
        "/rag/query",
        json={"question": "Where does the Calvin cycle happen?", "document_ids": [doc_id]},
        headers=h2,
    )
    assert other_rag.status_code == 200
    assert other_rag.json()["grounded"] is False
    assert other_rag.json()["citations"] == []


def test_image_capabilities_and_free_tier_limit(client: TestClient):
    headers = _register_and_headers(client, "img_user@example.com", "Image User")

    # 1. Upload & Understand
    png_bytes = _make_sample_png()
    up = client.post(
        "/files/upload-image",
        files={"file": ("diagram.png", png_bytes, "image/png")},
        headers=headers,
    )
    assert up.status_code == 200
    file_id = up.json()["file_id"]

    und = client.post(
        "/images/understand",
        json={"file_id": file_id, "question": "What color is this image?"},
        headers=headers,
    )
    assert und.status_code == 200
    assert "analysis" in und.json()

    # 2. Edit image
    edit = client.post(
        "/images/edit",
        json={"source_file_id": file_id, "instruction": "Add a powder blue badge"},
        headers=headers,
    )
    assert edit.status_code == 200
    assert edit.json()["edited_file_id"] != file_id

    # 3. Generate image up to 3-per-24h limit
    for i in range(3):
        gen = client.post(
            "/images/generate",
            json={"prompt": f"Futuristic robot #{i+1}"},
            headers=headers,
        )
        assert gen.status_code == 200, gen.text
        assert gen.json()["allowance"]["remaining"] == 2 - i

    # 4th generation within 24h must be blocked with 429
    blocked = client.post(
        "/images/generate",
        json={"prompt": "Futuristic robot #4"},
        headers=headers,
    )
    assert blocked.status_code == 429
    assert "next_reset_at" in blocked.json()["detail"]

    # Usage endpoint reflects 0 remaining
    allowance = client.get("/usage/image-allowance", headers=headers)
    assert allowance.status_code == 200
    assert allowance.json()["remaining"] == 0
    assert allowance.json()["allowed"] is False


def test_settings_and_voice_config(client: TestClient):
    headers = _register_and_headers(client, "settings_user@example.com", "Settings User")
    s_get = client.get("/settings", headers=headers)
    assert s_get.status_code == 200
    assert s_get.json()["voice_output_enabled"] is True

    s_patch = client.patch(
        "/settings",
        json={"voice_output_enabled": False, "language": "en-GB"},
        headers=headers,
    )
    assert s_patch.status_code == 200
    assert s_patch.json()["voice_output_enabled"] is False
    assert s_patch.json()["language"] == "en-GB"

    vc = client.get("/voice/config")
    assert vc.status_code == 200
    assert "stt_provider" in vc.json()
