"""
File upload / download / list / delete endpoint tests.

Storage calls are fully mocked via the conftest fixture — no R2 needed.
python-magic is also mocked so we can inject arbitrary MIME bytes in tests
without needing real PDF/TXT content on disk.
"""

import pytest
from unittest.mock import patch
from httpx import AsyncClient

from tests.conftest import _login, _logout, _register

pytestmark = pytest.mark.asyncio

# Minimal valid bytes that python-magic will identify correctly.
# We mock magic.from_buffer so the actual bytes don't matter — but
# the upload must be non-empty.
_FAKE_PDF_BYTES = b"%PDF-1.4 fake"
_FAKE_TXT_BYTES = b"hello world"


def _pdf_upload(filename: str = "test.pdf", content: bytes = _FAKE_PDF_BYTES):
    return {"file": (filename, content, "application/pdf")}


def _txt_upload(filename: str = "test.txt", content: bytes = _FAKE_TXT_BYTES):
    return {"file": (filename, content, "text/plain")}


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------

async def test_upload_pdf(client: AsyncClient):
    await _register(client, "uploader@example.com", org="upload-org")
    await _login(client, "uploader@example.com")

    with patch("magic.from_buffer", return_value="application/pdf"):
        resp = await client.post("/api/v1/files", files=_pdf_upload())

    assert resp.status_code == 202
    data = resp.json()
    assert data["filename"] == "test.pdf"
    assert data["content_type"] == "application/pdf"
    assert "id" in data


async def test_upload_txt(client: AsyncClient):
    await _register(client, "txt-uploader@example.com", org="txt-org")
    await _login(client, "txt-uploader@example.com")

    with patch("magic.from_buffer", return_value="text/plain"):
        resp = await client.post("/api/v1/files", files=_txt_upload())

    assert resp.status_code == 202


async def test_upload_unsupported_type_rejected(client: AsyncClient):
    await _register(client, "bad-type@example.com", org="bad-type-org")
    await _login(client, "bad-type@example.com")

    with patch("magic.from_buffer", return_value="image/png"):
        resp = await client.post(
            "/api/v1/files",
            files={"file": ("photo.png", b"\x89PNG\r\n", "image/png")},
        )

    assert resp.status_code == 415


async def test_upload_empty_file_rejected(client: AsyncClient):
    await _register(client, "empty@example.com", org="empty-org")
    await _login(client, "empty@example.com")

    with patch("magic.from_buffer", return_value="application/pdf"):
        resp = await client.post(
            "/api/v1/files",
            files={"file": ("empty.pdf", b"", "application/pdf")},
        )

    assert resp.status_code == 400


async def test_upload_requires_auth(client: AsyncClient):
    with patch("magic.from_buffer", return_value="application/pdf"):
        resp = await client.post("/api/v1/files", files=_pdf_upload())
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# List
# ---------------------------------------------------------------------------

async def test_list_files_empty(client: AsyncClient):
    await _register(client, "lister@example.com", org="lister-org")
    await _login(client, "lister@example.com")
    resp = await client.get("/api/v1/files")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_list_files_returns_own_files(client: AsyncClient):
    await _register(client, "list2@example.com", org="list2-org")
    await _login(client, "list2@example.com")

    with patch("magic.from_buffer", return_value="text/plain"):
        await client.post("/api/v1/files", files=_txt_upload("a.txt"))
        await client.post("/api/v1/files", files=_txt_upload("b.txt"))

    resp = await client.get("/api/v1/files")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


# ---------------------------------------------------------------------------
# Get metadata
# ---------------------------------------------------------------------------

async def test_get_file_metadata(client: AsyncClient):
    await _register(client, "meta@example.com", org="meta-org")
    await _login(client, "meta@example.com")

    with patch("magic.from_buffer", return_value="application/pdf"):
        upload = (await client.post("/api/v1/files", files=_pdf_upload())).json()

    resp = await client.get(f"/api/v1/files/{upload['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == upload["id"]


async def test_get_other_users_file_returns_404(client: AsyncClient):
    await _register(client, "owner@files.com", org="files-org-a")
    await _login(client, "owner@files.com")

    with patch("magic.from_buffer", return_value="application/pdf"):
        upload = (await client.post("/api/v1/files", files=_pdf_upload())).json()
    await _logout(client)

    # second user in a different org — should not see the first user's file
    await _register(client, "intruder@files.com", org="files-org-b")
    await _login(client, "intruder@files.com")
    resp = await client.get(f"/api/v1/files/{upload['id']}")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

async def test_download_redirects(client: AsyncClient):
    await _register(client, "dl@example.com", org="dl-org")
    await _login(client, "dl@example.com")

    with patch("magic.from_buffer", return_value="application/pdf"):
        upload = (await client.post("/api/v1/files", files=_pdf_upload())).json()

    resp = await client.get(f"/api/v1/files/{upload['id']}/download", follow_redirects=False)
    assert resp.status_code == 307
    assert "fake-r2.example.com" in resp.headers["location"]


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

async def test_delete_file(client: AsyncClient):
    await _register(client, "delfile@example.com", org="delfile-org")
    await _login(client, "delfile@example.com")

    with patch("magic.from_buffer", return_value="application/pdf"):
        upload = (await client.post("/api/v1/files", files=_pdf_upload())).json()

    resp = await client.delete(f"/api/v1/files/{upload['id']}")
    assert resp.status_code == 204

    # confirm gone
    resp = await client.get(f"/api/v1/files/{upload['id']}")
    assert resp.status_code == 404


async def test_delete_other_users_file_returns_404(client: AsyncClient):
    await _register(client, "del-owner@files.com", org="del-org-a")
    await _login(client, "del-owner@files.com")

    with patch("magic.from_buffer", return_value="application/pdf"):
        upload = (await client.post("/api/v1/files", files=_pdf_upload())).json()
    await _logout(client)

    await _register(client, "del-intruder@files.com", org="del-org-b")
    await _login(client, "del-intruder@files.com")

    resp = await client.delete(f"/api/v1/files/{upload['id']}")
    assert resp.status_code == 404
