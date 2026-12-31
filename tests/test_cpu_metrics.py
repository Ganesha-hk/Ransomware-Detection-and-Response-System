from fastapi.testclient import TestClient
from app.api.main import create_app
from tests.conftest import wait_for


def test_cpu_samples_are_independent_of_detection_scores(config_path):
    app = create_app(config_path)
    with TestClient(app) as client:
        wait_for(lambda: len(client.get('/metrics').json()['cpu_samples']) >= 2)
        samples = client.get('/metrics').json()['cpu_samples']
        assert samples[0]['cpu_percent'] is None
        assert any(s['cpu_percent'] is not None for s in samples[1:])
        assert all(s['cpu_percent'] is None or s['cpu_percent'] >= 0 for s in samples)
        assert len({s['timestamp'] for s in samples}) == len(samples)
