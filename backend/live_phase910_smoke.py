"""Opt-in real MySQL/SEC integration smoke test. Creates local test accounts and reports."""
from secrets import token_urlsafe
import os
from time import monotonic, sleep
from uuid import uuid4
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

os.environ["JWT_SECRET"] = token_urlsafe(48)
os.environ["AI_ENABLED"] = "true"
from fastapi.testclient import TestClient
from app.main import app

password = token_urlsafe(24)
email = "phase910-" + uuid4().hex + "@example.com"
def login(client, address):
    body = {"email": address, "full_name": "Phase 9-10 integration", "password": password}
    r = client.post("/api/auth/register", json=body)
    assert r.status_code == 201, r.status_code
    r = client.post("/api/auth/login", json={"email": address, "password": password})
    assert r.status_code == 200, r.status_code
    return {"Authorization": "Bearer " + r.json()["access_token"]}

def run(client, headers, question, conversation):
    r = client.post("/api/research", headers=headers, json={"question": question, "conversation_id": conversation})
    assert r.status_code == 202, r.status_code
    identifier = r.json()["research_id"]
    end = monotonic() + 100
    while monotonic() < end:
        status = client.get(f"/api/research/{identifier}", headers=headers).json()["status"]
        if status not in ("queued", "running"):
            break
        sleep(0.5)
    print("research outcome", status, flush=True)
    assert status == "completed", client.get(f"/api/research/{identifier}", headers=headers).json()
    report = client.get(f"/api/reports/{identifier}", headers=headers).json()
    assert report["verified_claims"] and report["execution_statistics"]["model_call_count"] == 0
    print("verified questions", report["companies"], [claim.get("metric") for claim in report["verified_claims"]], flush=True)
    events = client.get(f"/api/research/{identifier}/events", headers=headers).json()["events"]
    assert [e["sequence"] for e in events] == list(range(len(events)))
    stream = client.get(f"/api/research/{identifier}/stream", headers={**headers, "Last-Event-ID": str(len(events)-2)})
    assert stream.status_code == 200 and stream.text.count("event: research_completed") == 1
    return identifier

with TestClient(app) as client:
    headers = login(client, email)
    r = client.post("/api/conversations", headers=headers, json={"title": "FY 2026 Apple research"})
    assert r.status_code == 201
    conversation = r.json()["id"]
    first = run(client, headers, "What was Apple's revenue in fiscal year 2026?", conversation)
    second = run(client, headers, "What about its net profit margin?", conversation)
    third = run(client, headers, "Compare that with Microsoft.", conversation)
    assert client.post(f"/api/reports/{second}/save", headers=headers).status_code == 200
    assert client.get("/api/reports/saved", headers=headers).json()["total"] == 1
    assert client.get("/api/history", headers=headers).json()["total"] == 3
    assert client.post(f"/api/research/{second}/feedback", headers=headers, json={"rating": 5, "comment": "Integration verification"}).status_code == 200
    csrf = client.cookies["finsight_csrf"]
    r = client.post("/api/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    headers = {"Authorization": "Bearer " + r.json()["access_token"]}
    raw, csrf = client.cookies["finsight_refresh"], client.cookies["finsight_csrf"]
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 204
    client.cookies.set("finsight_refresh", raw)
    client.cookies.set("finsight_csrf", csrf)
    assert client.post("/api/auth/refresh", headers={"X-CSRF-Token": csrf}).status_code == 401
    client.cookies.clear()
    second_headers = login(client, "phase910-" + uuid4().hex + "@example.com")
    for path in [f"/api/research/{first}", f"/api/research/{first}/stream", f"/api/research/{first}/checkpoint",
                 f"/api/reports/{first}", f"/api/conversations/{conversation}"]:
        assert client.get(path, headers=second_headers).status_code == 404
    print("Auth, replay, conversation, saved report, feedback and isolation passed", flush=True)
    from app.auth.service import rotate_refresh
    from app.config import get_settings
    from app.core.exceptions import AppError
    from app.database.session import SessionLocal
    concurrent_token = client.cookies["finsight_refresh"]
    barrier = Barrier(2)
    def refresh_concurrently():
        with SessionLocal() as db:
            barrier.wait(timeout=10)
            try:
                _, replacement = rotate_refresh(db, concurrent_token, get_settings())
                return 200, replacement
            except AppError as error:
                return error.status_code, None
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: refresh_concurrently(), range(2)))
    assert sorted(result[0] for result in results) == [200, 401]
    replacement = next(result[1] for result in results if result[0] == 200)
    with SessionLocal() as db:
        try:
            rotate_refresh(db, replacement, get_settings())
        except AppError as error:
            assert error.status_code == 401
        else:
            raise AssertionError("Reused token family was not revoked")
    print("Concurrent MySQL refresh rotation and family revocation passed", flush=True)
# A new interpreter imports and starts the backend independently.
child_env = {**os.environ, "FIN_SIGHT_SMOKE_TOKEN": headers["Authorization"], "FIN_SIGHT_SMOKE_JOB": third}
subprocess.run([sys.executable, "-c", """
import os
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as client:
    checkpoint = client.get("/api/research/" + os.environ["FIN_SIGHT_SMOKE_JOB"] + "/checkpoint",
                            headers={"Authorization": os.environ["FIN_SIGHT_SMOKE_TOKEN"]})
    assert checkpoint.status_code == 200 and checkpoint.json()["status"] == "completed"
    print("Checkpoint restored after independent backend process restart", flush=True)
"""], env=child_env, check=True)

