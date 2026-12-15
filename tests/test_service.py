"""The service over HTTP and MCP, with a fake connector behind the real package."""

import json
from dataclasses import replace

import pytest
from starlette.testclient import TestClient

from scuti_lens import Lens
from scuti_lens.service.app import build_app
from scuti_lens.service.config import Settings

from test_lens import Fake, pdf, png
from tests.ready import PASSWORD, ready

USER = {"X-Requester-Username": "ann", "X-Internal-Token": "tok"}


@pytest.fixture
def fake():
    return Fake()


def client_for(settings, fake):
    ready(settings)
    lens = Lens(fake, dpi=72)
    return TestClient(build_app(settings, lens_factory=lambda: lens), base_url="http://127.0.0.1:29403")


@pytest.fixture
def client(tmp_path, fake):
    with client_for(Settings(data_dir=tmp_path), fake) as running:
        yield running


def upload(client, data, headers=USER):
    return client.post("/api/files", content=data, headers=headers)


def events(response):
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_health_and_upload(client):
    assert client.get("/health").json() == {"ok": True, "ready": True}
    reply = upload(client, pdf(2))
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["pages"] == 2 and len(body["file_id"]) == 32
    assert upload(client, pdf(2), {}).status_code == 401
    assert upload(client, b"nope").json()["error"] == "file_rejected"


def test_read_is_cached_and_owned(client, fake):
    file_id = upload(client, pdf(2)).json()["file_id"]
    first = client.post("/api/read", json={"file_id": file_id}, headers=USER)
    assert first.status_code == 200, first.text
    assert first.json()["text"] == "100x100\n\n100x100" and first.json()["cached"] is False
    assert first.json()["model"] == "fake:1"
    second = client.post("/api/read", json={"file_id": file_id}, headers=USER)
    assert second.json()["cached"] is True and len(fake.seen) == 2
    other = client.post("/api/read", json={"file_id": file_id}, headers={**USER, "X-Requester-Username": "bob"})
    assert other.status_code == 404 and other.json()["error"] == "file_not_found"


def test_read_refuses_bad_requests(client):
    file_id = upload(client, png()).json()["file_id"]
    for body, status in (({"file_id": file_id, "extra": 1}, 422), ({"file_id": "x"}, 422),
                         ({"file_id": file_id, "pages": [2]}, 400), ({"file_id": file_id, "pages": []}, 400),
                         ({"file_id": file_id, "regions": [[0, 0, 999, 1]]}, 400), ({"file_id": "0" * 32}, 404)):
        reply = client.post("/api/read", json=body, headers=USER)
        assert reply.status_code == status, (body, reply.text)
    assert client.post("/api/read", content=b"x" * 70_000, headers=USER).status_code == 413


def test_stream(client):
    file_id = upload(client, pdf(2)).json()["file_id"]
    got = events(client.post("/api/read/stream", json={"file_id": file_id}, headers=USER))
    assert [event["type"] for event in got] == ["start", "page", "page", "complete"]
    assert got[0]["total"] == 2 and got[-1]["result"]["page_count"] == 2
    missing = client.post("/api/read/stream", json={"file_id": "0" * 32}, headers=USER)
    assert missing.status_code == 404


def test_quota_and_size_limits(tmp_path, fake):
    settings = Settings(data_dir=tmp_path, max_bytes=200_000, quota_bytes=1024 * 1024)
    with client_for(settings, fake) as client:
        assert upload(client, b"%PDF" + b"0" * 300_000).status_code == 413
    with client_for(replace(settings, data_dir=tmp_path / "quota", max_bytes=2 * 1024 * 1024), fake) as client:
        big = png() + b"\0" * 700_000
        assert upload(client, big).status_code == 200
        reply = upload(client, big + b"1")
        assert reply.status_code == 413 and reply.json()["error"] == "quota_exceeded"


def test_busy(client):
    file_id = upload(client, png()).json()["file_id"]
    service = client.app.state.lens_service
    while service.acquire_job():
        pass
    assert client.post("/api/read", json={"file_id": file_id}, headers=USER).status_code == 429


def test_setup_is_needed_before_anything_opens(tmp_path, fake):
    settings = Settings(host="0.0.0.0", data_dir=tmp_path)
    with TestClient(build_app(settings, lens_factory=lambda: Lens(fake, dpi=72)), base_url="http://127.0.0.1:29403") as client:
        assert client.get("/health").status_code == 200
        assert client.get("/admin/state").json() == {"needs_setup": True}
        assert upload(client, png()).status_code == 403
        assert client.get("/admin/status", headers={"X-Admin-Password": PASSWORD}).status_code == 401


def test_admin_password_and_token_after_setup(tmp_path, fake):
    with client_for(Settings(data_dir=tmp_path), fake) as client:
        assert upload(client, png(), {"X-Requester-Username": "ann"}).status_code == 401
        status = client.get("/admin/status", headers={"X-Admin-Password": PASSWORD})
        assert status.status_code == 200, status.text
        assert client.get("/admin/icon.png").status_code == 200


def test_mcp_tool(client):
    file_id = upload(client, png()).json()["file_id"]
    headers = {"Accept": "application/json, text/event-stream", "X-Internal-Token": "tok"}

    def call(method, params, number):
        reply = client.post("/mcp", headers=headers,
                            json={"jsonrpc": "2.0", "id": number, "method": method, "params": params})
        assert reply.status_code == 200, reply.text
        if session := reply.headers.get("mcp-session-id"):
            headers["mcp-session-id"] = session
        return events(reply)[-1]["result"]

    call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                        "clientInfo": {"name": "test", "version": "1"}}, 1)
    client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    params = {"name": "tool_ocr_read", "arguments": {"file_id": file_id},
              "_meta": {"requester": {"username": "ann"}}}
    result = call("tools/call", params, 2)
    assert not result.get("isError"), result
    assert result["structuredContent"]["text"] == "60x40"
