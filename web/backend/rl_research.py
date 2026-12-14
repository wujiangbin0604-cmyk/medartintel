"""Round-two artifact-backed filters and provenance, separate from live task evidence."""
import hashlib
from pathlib import Path
import pandas as pd
from fastapi import APIRouter,HTTPException,Query
from typing import Literal
from fastapi.responses import FileResponse
from src.rl_agent.common import ROOT,ARTIFACTS,read


def create_research_v2_router():
    router=APIRouter(prefix='/api/rl/research',tags=['V7 formal research'])
    def index():
        paths=list(ARTIFACTS.glob('nested_v2/*/fold*/evaluation/*/metrics.json'))
        paths+=list(ARTIFACTS.glob('ablations_v2/*/fold*/*/evaluation/metrics.json'))
        paths+=list(ARTIFACTS.glob('reward_sensitivity_v2/*/fold*/*/evaluation/metrics.json'))
        paths+=list(ARTIFACTS.glob('reward_sensitivity_v2/*/fold*/confirmation/*/evaluation/metrics.json'))
        paths+=list(ARTIFACTS.glob('risk_sensitive_v2/*/fold*/*/evaluation/metrics.json'))
        paths+=list(ARTIFACTS.glob('external_v2/*/evaluation/*/metrics.json'))
        return {hashlib.sha256(p.relative_to(ROOT).as_posix().encode()).hexdigest()[:24]:p for p in paths}

    @router.get('/status')
    def status():
        path=ROOT/'experiments/rl_agent/status.json'
        return read(path) if path.exists() else {'counts':{'Planned':0,'Running':0,'Completed':0,'Failed':0},'tasks':[]}

    @router.get('/runs')
    def runs(protocol:str|None=None,outer_fold:int|None=None,seed:int|None=None,algorithm:str|None=None,status_filter:str|None=None):
        selected=[]
        for item in status().get('tasks',[]):
            if protocol and item.get('protocol')!=protocol:continue
            if outer_fold is not None and item.get('outer_fold')!=outer_fold:continue
            if seed is not None and item.get('seed')!=seed:continue
            if algorithm and item.get('algorithm')!=algorithm:continue
            if status_filter and item.get('status')!=status_filter:continue
            selected.append({k:v for k,v in item.items() if k not in ('model_hashes','config','result')})
        return {'runs':selected}

    @router.get('/runs/{identifier}')
    def run_detail(identifier:str):
        # Identifier is looked up, never interpolated into a filesystem path.
        item=next((v for v in status().get('tasks',[]) if v.get('experiment_id')==identifier),None)
        if item is None:raise HTTPException(404,'Run not found')
        path=item.get('result_path')
        history=[]
        if path:
            folder=(ROOT/path).resolve()
            if folder.is_relative_to(ARTIFACTS.resolve()) and (folder/'history.json').is_file():history=read(folder/'history.json')
        return {'run':item,'history':history}

    @router.get('/results')
    def results(protocol:str|None=None,outer_fold:int|None=Query(default=None,ge=0,le=4),seed:int|None=None,algorithm:str|None=None,dataset:str|None=None):
        rows=[]
        for identifier,path in index().items():
            d=read(path)
            if protocol and d.get('protocol')!=protocol:continue
            if outer_fold is not None and d.get('outer_fold')!=outer_fold:continue
            if seed is not None and d.get('seed')!=seed:continue
            if algorithm and algorithm not in d.get('method',''):continue
            if dataset and d.get('dataset','MIT-BIH')!=dataset:continue
            rows.append({k:v for k,v in d.items() if not isinstance(v,(list,dict))}|{'artifact_id':identifier,'source':str(path.relative_to(ROOT).as_posix())})
        return {'status':'Completed' if rows else 'Planned','results':rows}

    @router.get('/artifacts/{identifier}')
    def artifact(identifier:str):
        path=index().get(identifier)
        if path is None:raise HTTPException(404,'Artifact not found')
        return read(path)

    @router.get('/artifacts/{identifier}/download')
    def download(identifier:str):
        path=index().get(identifier)
        if path is None:raise HTTPException(404,'Artifact not found')
        return FileResponse(path,filename=identifier+'.json',media_type='application/json')

    @router.get('/data-audit')
    def audit():
        path=ARTIFACTS/'data_audit/audit.json'
        if not path.exists():return {'status':'Planned'}
        nested=path.parent/'class_flow_v2.csv'
        return {**read(path),'class_flow':pd.read_csv(path.parent/'class_flow.csv').fillna(0).to_dict('records'),
                'nested_flow':pd.read_csv(nested).fillna(0).to_dict('records') if nested.exists() else [],
                'patients':pd.read_csv(path.parent/'patient_class_counts.csv').fillna('').to_dict('records')}

    @router.get('/patient-splits')
    def splits(protocol:Literal['nsv','nsvf']='nsvf'):
        if protocol not in ('nsv','nsvf'):raise HTTPException(422,'Protocol must be nsv or nsvf')
        path=ARTIFACTS/'patient_splits'/f'{protocol}_nested_v2.json'
        return read(path) if path.exists() else {'status':'Planned'}

    @router.get('/statistics')
    def statistics():
        path=ARTIFACTS/'formal_summary/patient_statistics.json'
        return read(path) if path.exists() else {'status':'Planned','comparisons':[]}

    @router.get('/llm')
    def llm():
        path=ARTIFACTS/'llm/evaluation.json'
        if path.exists():return read(path)
        smoke=ARTIFACTS/'llm/smoke_test.json'
        return {'status':'Running' if smoke.exists() else 'Planned','smoke':read(smoke) if smoke.exists() else None}

    @router.get('/external')
    def external():
        values=[read(p) for p in ARTIFACTS.glob('external_v2/*/summary.json')]
        return {'status':'Completed' if len(values)==2 else 'Running' if values else 'Planned','protocols':values,
            'source_preprocessing_complete':(ROOT/'data/external/incart_processed/manifest.json').exists()}

    @router.get('/knowledge')
    def knowledge(protocol:Literal['nsv','nsvf']='nsvf',outer_fold:int=Query(default=0,ge=0,le=4)):
        roots={'probes':ARTIFACTS/'representation_v2'/protocol/f'fold{outer_fold}/probe_results.json',
            'similarity':ARTIFACTS/'representation_v2'/protocol/f'fold{outer_fold}/similarity.json',
            'consistency':ARTIFACTS/'policy_consistency_v2'/protocol/f'fold{outer_fold}/summary.json',
            'transitions':ARTIFACTS/'policy_consistency_v2'/protocol/f'fold{outer_fold}/conditional_transitions.json',
            'interventions':ARTIFACTS/'intervention_v2'/protocol/f'fold{outer_fold}/summary.json'}
        return {key:read(path) if path.exists() else {'status':'Planned','rows':[]} for key,path in roots.items()}

    @router.get('/figures')
    def figures():
        path=ARTIFACTS/'figure_manifest_v2.csv'
        return {'figures':pd.read_csv(path).fillna('').to_dict('records') if path.exists() else []}

    @router.get('/figures/{identifier}/{format}')
    def figure_file(identifier:str,format:Literal['png','svg','csv','json']):
        item=next((r for r in figures()['figures'] if r['figure_id']==identifier and r['status']=='Completed'),None)
        if item is None or not item.get(format):raise HTTPException(404,'Completed figure not found')
        path=(ROOT/item[format]).resolve()
        if not path.is_relative_to((ROOT/'figures').resolve()) or not path.is_file():raise HTTPException(404,'Figure file not found')
        return FileResponse(path,filename=path.name,media_type={'png':'image/png','svg':'image/svg+xml','csv':'text/csv','json':'application/json'}[format])

    return router
