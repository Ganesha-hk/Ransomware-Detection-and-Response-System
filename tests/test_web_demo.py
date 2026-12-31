import yaml
from fastapi.testclient import TestClient
from app.api.main import create_app
from tests.conftest import wait_for


def test_web_demo(config_path, monkeypatch):
    config = yaml.safe_load(config_path.read_text())
    config["detection"]["window_seconds"] = 60
    names = ["finance", "hr", "customer-data", "legal", "backups"]
    roots = [config_path.parent / "data" / "sandbox"] + [
        config_path.parent / "data" / "sensitive-lab" / name for name in names
    ]
    config["monitor"] = {"watch_paths": [str(p) for p in roots]}
    config_path.write_text(yaml.safe_dump(config))
    monkeypatch.setenv("RDRS_ADMIN_TOKEN", "test-token")
    monkeypatch.setenv("RDRS_WEB_DEMO", "1")
    app = create_app(config_path)
    with TestClient(app) as c:
        assert c.post("/demo/run").status_code == 401
        auth = {"Authorization": "Bearer test-token"}
        result = c.post("/demo/run", headers=auth)
        assert result.status_code == 200, result.text
        assert len(result.json()["runs"]) == 6
        wait_for(lambda: len(app.state.runtime.store.rows("incidents")) == 6, timeout=45)
        incidents = app.state.runtime.store.rows("incidents")
        assert {i["root"] for i in incidents} == {str(p) for p in roots}
        assert all(i["peak_score"] >= 70 for i in incidents)
        assert all(i["known_simulator_processes"][0]["pid"] > 0 for i in incidents)
        assert all(i["attribution"] == "unknown" for i in incidents)
        assert all(list(p.glob("web-demo-*/fictional-record.csv")) for p in roots)
        assert c.post("/demo/run", headers=auth).status_code == 429
        assert c.post("/demo/clear", headers=auth).status_code == 200
        assert c.get("/health").status_code == 200
        assert c.get("/incidents").json() == []
        assert app.state.runtime.store.rows("settings_versions")
        monkeypatch.setenv("RDRS_WEB_DEMO", "0")
        assert c.post("/demo/run", headers=auth).status_code == 403
