import time
import numpy as np
from fastapi.testclient import TestClient
from web.backend.app import app


def test_nested_live_report_ig_and_research_provenance():
    with TestClient(app) as client:
        samples=client.get('/api/agent/samples?protocol=nsvf&outer_fold=0').json()
        assert samples['classes']==list('NSVF') and 'nested' in samples['model_version']
        response=client.post('/api/agent/tasks',json={'heartbeat_id':samples['samples'][0]['heartbeat_id'],
            'policy_id':'fixed_fusion','protocol':'nsvf','outer_fold':0})
        assert response.status_code==202
        task_id=response.json()['task_id']
        for _ in range(200):
            task=client.get('/api/agent/tasks/'+task_id).json()
            if task['status'] in ('Completed','Failed'):break
            time.sleep(.05)
        assert task['status']=='Completed',task
        assert task['report']['calibration']=='independent patient temperature calibration'
        assert client.post('/api/agent/tasks/'+task_id+'/attribution').status_code==409
        attribution=client.post('/api/agent/tasks/'+task_id+'/attribution?action=RUN_FUSION')
        assert attribution.status_code==200,attribution.text
        values=attribution.json()['integrated_gradients']
        assert len(values)==253 and np.isfinite(values).all()
        assert task['report']['cost']==.15
        status=client.get('/api/rl/research/status').json()
        run=next(t for t in status['tasks'] if t['stage']=='train' and t['status']=='Completed')
        detail=client.get('/api/rl/research/runs/'+run['experiment_id']).json()
        assert detail['history'] and detail['run']['cache_sha256']
        assert client.get('/api/rl/research/runs/unregistered').status_code==404
        assert client.get('/api/rl/research/artifacts/unregistered/download').status_code==404
