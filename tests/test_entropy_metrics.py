import json
from pathlib import Path
from fastapi.testclient import TestClient
from app.api.main import create_app


def test_entropy_samples_remain_without_live_score(config_path):
    sample = json.loads(Path('evidence/reports/local-demonstration.json').read_text())['event_timeline'][0]
    with TestClient(create_app(config_path)) as c:
        store = c.app.state.runtime.store
        store.save('events', dict(sample, id='measured', entropy=4.5))
        store.save('events', dict(sample, id='unreadable', entropy=None))
        metrics = c.get('/metrics').json()
        assert metrics['entropy_samples'] == [{'entropy': 4.5, 'timestamp': sample['timestamp']}]
