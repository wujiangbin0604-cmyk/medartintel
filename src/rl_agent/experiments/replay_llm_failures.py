"""Replay reconstructed minimal historical error signatures; no external calls and no claimed historical raw responses."""
import json
import os
from pathlib import Path
from unittest.mock import patch
from ..common import ROOT,ARTIFACTS,read,write,sha256
from ..deployment.api_budget import APIBudgetManager
from ..deployment.evidence_facts import FactRegistry
from ..deployment.provider_v3 import LLMProvider

def main():
    out=ARTIFACTS/'llm_v3/historical_replay'
    if (out/'evaluation.json').exists():raise RuntimeError('Replay exists; use a separate version')
    old=read(ARTIFACTS/'llm/evaluation.json')
    rows=[]
    for index,failure in enumerate(old['failures']):
        error=failure['error'];task='replay-'+str(index)
        registry=FactRegistry.from_evidence(task,{'RUN_LR':[.72,.08,.18,.02],'ANALYZE_RR':[.8,.82,.9756,1,.8,.02,.0244]})
        parse_stage='TaskSchema' in error
        if 'numeric fact' in error:bad=json.dumps({'summary':'Evidence acquired.','claims':[]})
        elif 'ReportSchema' in error or parse_stage:bad=json.dumps({'status':'accepted','prediction':'N','evidence':{}})
        elif 'Unterminated' in error:bad='{"summary":"unfinished'
        else:bad='{"summary":"evidence" "claims":[]}'
        repaired={'task_summary':'analyze RR','intent':'analyze','requested_tools':['ANALYZE_RR']} if parse_stage else registry.deterministic_report()
        if not parse_stage:repaired={k:repaired[k] for k in ('summary','claims')}
        replies=[bad,json.dumps(repaired,ensure_ascii=False)]
        class Response:
            status_code=200
            def __init__(self,raw):self.raw=raw
            def json(self):return {'choices':[{'finish_reason':'stop','message':{'content':self.raw}}],
                                  'usage':{'prompt_tokens':20,'completion_tokens':20},'model':'reconstructed-local-replay'}
        def post(*args,**kwargs):return Response(replies.pop(0))
        budget=APIBudgetManager(out/f'budget_{index}.json',max_requests=2,max_tokens=50000)
        with patch('src.rl_agent.deployment.provider_v3.load_environment'),patch('src.rl_agent.deployment.provider_v3.httpx.post',post),patch.dict(os.environ,
            {'ECG_LLM_MODEL':'local-replay','ECG_LLM_BASE_URL':'http://test.invalid/v1'}):
            provider=LLMProvider(task,budget=budget,max_attempts=2)
            try:
                result=provider.parse('request RR evidence') if parse_stage else provider.report({},registry=registry)
                status='Completed';final_error=None
            except Exception as exc:status='Failed';final_error=str(exc)
        rows.append({'historical_method':failure['method'],'historical_task':failure['task'],'historical_error':error,
            'fixture_scope':'reconstructed minimal error signature; original raw response was never logged',
            'status':status,'error':final_error,'first_success':provider.last_metadata.get('first_attempt_success'),
            'retry_success':provider.last_metadata.get('retry_success'),'attempts':provider.last_metadata.get('attempts',[])})
    write(out/'evaluation.json',{'status':'Completed' if all(r['status']=='Completed' for r in rows) else 'Failed',
        'source':'local_mock_replay','original_evaluation_sha256':sha256(ARTIFACTS/'llm/evaluation.json'),'rows':rows,
        'first_success_rate':sum(bool(r['first_success']) for r in rows)/len(rows),
        'retry_success_rate':sum(bool(r['retry_success']) for r in rows)/len(rows),
        'final_success_rate':sum(r['status']=='Completed' for r in rows)/len(rows),'actual_api_requests':0,
        'scope':'Recovery engineering checks only; cannot replace the original 31/40 real-provider result.'})
    print({'rows':len(rows),'final_successful':sum(r['status']=='Completed' for r in rows),'actual_api_requests':0})

if __name__=='__main__':main()

