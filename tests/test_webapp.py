"""The browser app's safety checks and the pages that need no model."""

from fastapi.testclient import TestClient

from fstlegal.webapp import PORT, create_app, results


def client() -> TestClient:
    return TestClient(create_app(svc=None), base_url=f"http://127.0.0.1:{PORT}")


def test_page_is_served_with_a_strict_policy():
    r = client().get("/")
    assert r.status_code == 200
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert r.headers["x-frame-options"] == "DENY"


def test_other_hosts_are_refused():
    r = TestClient(create_app(svc=None), base_url="http://attacker.example:8501").get("/")
    assert r.status_code == 403


def test_form_posts_and_foreign_origins_are_refused():
    c = client()
    assert c.post("/api/research", data={"question": "x"}).status_code == 403
    r = c.post("/api/research", json={"question": "abc"},
               headers={"Origin": "http://attacker.example"})
    assert r.status_code == 403


def test_results_come_from_the_report_files():
    r = results()
    names = [row["setup"] for row in r["long"]]
    assert "Graph RAG" in names and "LLM alone" in names
    best = max(r["retrieval"], key=lambda row: row["recall10"])
    assert best["setup"] == "Hybrid + graph"
