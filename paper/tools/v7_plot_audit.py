"""Independently match replotted CSV values to frozen source rows."""
from pathlib import Path
import json,hashlib,csv,math
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[2];V=ROOT/'paper/v7'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    catalog=json.loads((V/'figures/protocol/catalog.json').read_text(encoding='utf-8'))
    sources=catalog['source_integrity_checks']
    intervention=json.loads((V/'figures/intervention/catalog.json').read_text(encoding='utf-8'))[0]
    sources.update(intervention['source_files'])
    assert all(sha(p)==h for p,h in sources.items())
    cache={};matches=[];checks=0
    csv_paths=[ROOT/r['csv'] for r in catalog['figures']]
    for p in csv_paths:
        df=pd.read_csv(p)
        for i,row in df.iterrows():
            src=Path(row.source_file)
            if str(src) not in cache:
                cache[str(src)]=pd.read_csv(src) if src.suffix=='.csv' else json.loads(src.read_text(encoding='utf-8'))
            original=cache[str(src)]
            if isinstance(original,pd.DataFrame):
                index=int(row.source_csv_line)-2;original=original.iloc[index].to_dict();pointer=f'CSV row index {index}'
            else:
                pointer=str(row.source_pointer)
                for key in pointer.strip('/').split('/') if pointer.strip('/') else []:
                    original=original[int(key)] if isinstance(original,list) else original[key]
            scalar={}
            for key,value in row.items():
                if key not in original or key.startswith('source_'):continue
                raw=original[key]
                if isinstance(raw,(int,float,np.number)) and not isinstance(raw,bool):
                    if pd.isna(value):assert pd.isna(raw),(p.name,i,key,value,raw)
                    else:assert np.isclose(float(value),float(raw),rtol=1e-10,atol=1e-12,equal_nan=True),(p.name,i,key,value,raw)
                    scalar[key]=None if pd.isna(value) else float(value);checks+=1
                elif isinstance(raw,str) and not pd.isna(value):
                    assert str(value)==raw,(p.name,i,key,value,raw)
            matches.append({'figure':p.stem,'row':i,'source':str(src),'pointer':pointer,'metrics':scalar})
    src=Path(next(iter(intervention['source_files'])))
    raw=pd.DataFrame(json.loads(src.read_text(encoding='utf-8'))['rows'])
    df=pd.read_csv(V/'figures/intervention/intervention_nsvf_fold0.csv')
    for i,row in df.iterrows():
        mask=(raw.protocol==row.protocol)&(raw.fold==row.fold)&(raw.seed==row.seed)&(raw['mode']==row['mode'])&(raw.dose==row.dose)&(raw.random_control==row.random_control)
        selected=raw[mask];assert len(selected)==1
        scalar={}
        for key in ['reward_delta','action_change_rate_common_states','evaluated_patients','evaluated_beats']:
            assert np.isclose(row[key],selected.iloc[0][key],rtol=1e-10,atol=1e-12)
            scalar[key]=float(row[key]);checks+=1
        matches.append({'figure':'intervention_nsvf_fold0','row':i,'source':str(src),'pointer':'/rows/'+str(selected.index[0]),'metrics':scalar})
    assert len(matches)==806
    audit={'status':'PASS','frozen_sources':sources,'source_rows_matched':len(matches),'numeric_cells_matched':checks,
        'plot_csv_sha256':{str(p):sha(p) for p in csv_paths+[V/'figures/intervention/intervention_nsvf_fold0.csv']},
        'rows':matches,'new_training_runs':0,'new_api_calls':0,'scope':'Independent extraction/transcription verification; no new model evaluation or hypothesis tests'}
    (V/'FIGURE_AUDIT.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    evidence=json.loads((V/'EVIDENCE_MAP.json').read_text(encoding='utf-8'))
    evidence['records']=[r for r in evidence['records'] if r.get('verification')!='independent_plot_source_row_match']
    for row in matches:
        source=row['source'];section='6.12–6.16' if row['figure'] in ['nsvf_performance_cost','nsvf_ablation','nsvf_error_penalty','nsvf_risk_criteria'] else '7.4–7.8'
        evidence['records'].append({'section':section,'claim':row['figure']+' / plot row '+str(row['row']), 'metric':'frozen_plot_row_values','value':row['metrics'],
            'source':source,'source_sha256':sources[source],'source_pointer':row['pointer'],'protocol':'NSVF; figure-specific frozen subset',
            'denominator':'See figure CSV patient/beat/run identifiers and catalogue aggregation', 'method':'Match exported numeric cells to original JSON pointer or CSV row; no data fitting',
            'code':'paper/tools/v7_protocol_figures.py; paper/tools/v7_intervention_figure.py','verification':'independent_plot_source_row_match'})
    evidence['source_hashes'].update(sources)
    evidence['replotted_rows_verified']=len(matches);evidence['replotted_numeric_cells_verified']=checks
    (V/'EVIDENCE_MAP.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
    fields=['section','claim','metric','value','source','source_sha256','protocol','denominator','method','code','verification']
    with (V/'NUMERICAL_AUDIT.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
        for row in evidence['records']:w.writerow({**row,'value':json.dumps(row['value'],ensure_ascii=False),'denominator':str(row['denominator'])})
    print(json.dumps({k:v for k,v in audit.items() if k not in ['frozen_sources','plot_csv_sha256','rows']}))
if __name__=='__main__':main()
