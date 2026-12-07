import time
from fastapi.testclient import TestClient
from web.backend.app import app


def test_real_task_events_evidence_and_report():
    with TestClient(app) as c:
        samples=c.get('/api/agent/samples')
        assert samples.status_code == 200
        beat=samples.json()['samples'][0]['heartbeat_id']
        session=c.post('/api/agent/sessions',json={}).json()
        r=c.post('/api/agent/tasks',json={'session_id':session['session_id'],'heartbeat_id':beat,'policy_id':'fixed_fusion'})
        assert r.status_code == 202
        task=r.json()['task_id']
        for _ in range(100):
            data=c.get(f'/api/agent/tasks/{task}').json()
            if data['status'] in ('Completed','Failed'): break
            time.sleep(.05)
        assert data['status']=='Completed', data
        assert len(data['waveform']['filtered_amplitude_mv'])==253
        path=c.get(f'/api/agent/tasks/{task}/trajectory').json()['trajectory']
        assert [r['action'] for r in path]==['ANALYZE_RR','RUN_FUSION','ACCEPT']
        assert all('reward' not in r and 'label' not in r for r in path)
        report=c.get(f'/api/agent/tasks/{task}/report').json()
        assert report['prediction'] in 'NSVF' and report['cost']==.15
        events=c.get(f'/api/agent/tasks/{task}/events').text
        assert 'tool_started' in events and 'report_generated' in events
        assert 'ground_truth' not in events
        assert c.get('/api/rl/policies').status_code==200
        assert c.get('/api/rl/policies/../../secrets').status_code==404


def test_training_gate_validation_and_missing_policy(monkeypatch):
    monkeypatch.delenv('ECG_RL_ENABLE_TRAINING',raising=False)
    with TestClient(app) as c:
        assert c.post('/api/rl/training',json={}).status_code==403
        assert c.post('/api/rl/training',json={'steps':9999999}).status_code==422
        assert c.get('/api/rl/policies/unregistered').status_code==404
        assert c.get('/api/agent/tasks/invalid').status_code==404
