"""Shared task acceptance and denominator-explicit metrics; failures remain in every task denominator."""
KINDS=('single_beat','compare','rr','conflict','multi_turn','report','budget','trace')
FLAGS=('workflow_completed','task_requirement_met','tools_completed','classification_completed',
       'report_completed','schema_valid','evidence_valid','numeric_consistent')
def initial_status():
    return {k:False for k in FLAGS}
def requirement_met(kind,task,has_previous=False):
    f=task.get('completion',{})
    report=task.get('report',{})
    ev=report.get('evidence',{})
    summary=report.get('llm_summary') or report.get('structured_report') or {}
    if not all(f.get(k,False) for k in ('classification_completed','report_completed','schema_valid','evidence_valid','numeric_consistent')):
        return False
    predictors=set(ev)&{'RUN_CNN','RUN_RF','RUN_LR','RUN_FUSION'}
    if kind=='single_beat':return bool(predictors) or report.get('status')=='abstained'
    if kind in ('compare','conflict'):
        cited={c['evidence_id'] for c in summary.get('claims',[])}
        return len(predictors)>=2 and len(predictors&cited)>=2
    if kind=='rr':return 'ANALYZE_RR' in ev and any(c['evidence_id']=='ANALYZE_RR' for c in summary.get('claims',[]))
    if kind=='multi_turn':return has_previous
    if kind=='report':return bool(summary.get('claims'))
    if kind=='budget':return report.get('cost',float('inf'))<=report.get('budget',-1)+1e-8
    if kind=='trace':return bool(task.get('trajectory')) and bool(summary.get('claims')) and all(
        x.get('action') and 'tool_elapsed_ms' in x for x in task['trajectory'])
    return False
def summarize(rows):
    def metric(n,d):return {'numerator':n,'denominator':d,'value':n/d if d else None}
    n=len(rows)
    result={'tasks':n}
    for flag in FLAGS:result[flag]=metric(sum(bool(r.get('completion',{}).get(flag)) for r in rows),n)
    for key in ('json_valid','schema_valid','semantic_valid'):
        attempts=[a for r in rows for a in r.get('attempts',[])]
        result['attempt_'+key]=metric(sum(a.get(key) is True for a in attempts),len(attempts))
    decisions=[r for r in rows if r.get('completion',{}).get('classification_completed')]
    accepted=[r for r in decisions if r.get('report',{}).get('status')=='accepted']
    labeled=[r for r in accepted if r.get('ground_truth') is not None]
    wrong=sum(r['report'].get('prediction')!=r['ground_truth'] for r in labeled)
    result['classification_coverage']=metric(len(accepted),len(decisions))
    result['selective_risk']=metric(wrong,len(labeled))
    attempts=[a for r in rows for a in r.get('attempts',[])]
    operations={}
    for a in attempts:operations.setdefault(a.get('operation_id',a.get('request_id')),[]).append(a)
    first=[min(a,key=lambda x:x.get('attempt',1)) for a in operations.values()]
    retried=[a for a in operations.values() if len(a)>1]
    result['first_attempt_success']=metric(sum(a.get('status')=='Completed' for a in first),len(first))
    result['retry_success']=metric(sum(any(x.get('status')=='Completed' for x in a[1:]) for a in retried),len(retried))
    result['final_generation_success']=metric(sum(any(x.get('status')=='Completed' for x in a) for a in operations.values()),len(operations))
    for name in ('evidence_valid','numeric_consistent'):
        applicable=[r for r in rows if r.get('completion',{}).get('report_completed')]
        result['report_'+name]=metric(sum(r['completion'].get(name) is True for r in applicable),len(applicable))
    result['tool_success']=metric(sum(r.get('tool_successes',0) for r in rows),sum(r.get('tool_calls',0) for r in rows))
    for name in ('latency_ms','tool_calls','cost'):
        values=[r.get(name) for r in rows if r.get(name) is not None]
        result['average_'+name]={'value':sum(values)/len(values) if values else None,'denominator':len(values)}
    result['scope']='Task completion denominators include every failed row; risk includes accepted decisions with reference labels only.'
    return result

