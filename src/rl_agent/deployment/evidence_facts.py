"""Task-local immutable fact registry and backend-controlled numeric formatting."""
import math
import re
from .contracts import ClaimSchema, EvidenceSchema, FactSchema, ReportSchema, ToolResultSchema

PREDICTORS={'RUN_CNN','RUN_RF','RUN_LR','RUN_FUSION'}
FIELDS={
 'ANALYZE_RR': [('current_rr_s','s'),('previous_rr_s','s'),('current_over_previous','ratio'),('current_over_history_median','ratio'),('history_median_s','s'),('history_mad_s','s'),('relative_change','ratio')],
 'CHECK_QUALITY': [('diff_std_mv','mV'),('flat_fraction','ratio'),('above_5mv_fraction','ratio'),('variance_mv2','mV^2')],
 'ANALYZE_MORPHOLOGY':[('peak_to_peak_mv','mV'),('rms_mv','mV'),('maximum_mv','mV'),('minimum_mv','mV')],
}
def close(a,b):
    return math.isclose(a,b,rel_tol=1e-7,abs_tol=1e-8)

def format_numeric(value,unit,numeric_format='raw'):
    if numeric_format=='percent':
        if unit not in ('probability','ratio'): raise ValueError('Percent conversion requires probability/ratio')
        return f'{value*100:.2f}%',value*100
    return f'{value:.6g} {unit}'.strip(),value

class FactRegistry:
    def __init__(self,task_id,classes=None):
        self.task_id=task_id
        self.classes=classes or list('NSVF')
        self.facts={}
        self.successful=set()

    def add(self,tool,field,value,unit,evidence_id=None):
        if value is None or not math.isfinite(float(value)):return
        evidence_id=evidence_id or tool
        # Stable IDs bind task, evidence source and field, preventing cross-task reuse.
        import hashlib
        fid='FACT_'+hashlib.sha256(f'{self.task_id}|{evidence_id}|{field}'.encode()).hexdigest()[:20]
        self.facts[fid]=FactSchema(fact_id=fid,evidence_id=evidence_id,task_id=self.task_id,
            source_tool=tool,field=field,value=float(value),unit=unit)
        return fid

    def record(self,result):
        r=ToolResultSchema.model_validate(result)
        if r.task_id!=self.task_id:raise ValueError('Evidence task provenance mismatch')
        if r.status!='Completed':return
        self.successful.add(r.evidence_id)
        fields=[('probabilities.'+c,'probability') for c in self.classes] if r.source_tool in PREDICTORS else FIELDS[r.source_tool]
        for i,(field,unit) in enumerate(fields):
            if i<len(r.values):self.add(r.source_tool,field,r.values[i],unit,r.evidence_id)
        self.add(r.source_tool,'elapsed_ms',r.elapsed_ms,'ms',r.evidence_id)

    @classmethod
    def from_evidence(cls,task_id,evidence,scope=None,classes=None):
        obj=cls(task_id,classes)
        for tool,values in evidence.items():
            obj.record(ToolResultSchema(task_id=task_id,evidence_id=tool,source_tool=tool,
                status='Completed',values=values,elapsed_ms=0))
        if scope:
            obj.successful.add('TASK')
            for field,unit in [('budget','cost'),('cost','cost'),('remaining_budget','cost'),('tool_calls','count')]:
                if field in scope:obj.add('CONTROLLER',field,scope[field],unit,'TASK')
        return obj

    def export(self):
        return EvidenceSchema(task_id=self.task_id,facts=list(self.facts.values())).model_dump()

    def validate(self,report):
        result=ReportSchema.model_validate(report).model_dump()
        if self.facts and not result['claims']:raise ValueError('Report must cite an actual numeric fact')
        rendered=[]
        allowed_numbers=set()
        for claim in result['claims']:
            fact=self.facts.get(claim['fact_id'])
            if fact is None:raise ValueError('Unknown Fact ID')
            if fact.task_id!=self.task_id or fact.evidence_id not in self.successful:raise ValueError('Evidence provenance invalid')
            if fact.evidence_id!=claim['evidence_id']:raise ValueError('Evidence ID mismatch')
            if fact.unit!=claim['unit']:raise ValueError('Evidence unit mismatch')
            display,expected=format_numeric(fact.value,fact.unit,claim['numeric_format'])
            if not close(claim['value'],expected):raise ValueError('Evidence numeric mismatch')
            rendered.append({**claim,'field':fact.field,'source_tool':fact.source_tool,'display':display,'source_value':fact.value})
            for v in (fact.value,expected):
                allowed_numbers.update((f'{v:.6g}',f'{v:.2f}',str(v)))
        # Arbitrary medical interpretation is not validated by matching a scalar; disclose this scope.
        for token in re.findall(r'(?<![\w])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?',result['summary']):
            if token not in allowed_numbers:raise ValueError('Uncited numeric value in report summary')
        return {**result,'rendered_claims':rendered,'evidence_reference_accuracy':1.0 if rendered else None,
                'numeric_consistency':1.0 if rendered else None,
                'verification_scope':'Task/source/field/unit and numeric references verified; free-text medical entailment is not adjudicated.'}

    def deterministic_report(self):
        facts=list(self.facts.values())
        priority=[];seen=set()
        for fact in facts:
            if fact.evidence_id not in seen:
                priority.append(fact);seen.add(fact.evidence_id)
        priority += [fact for fact in facts if fact not in priority]
        claims=[ClaimSchema(fact_id=x.fact_id,evidence_id=x.evidence_id,value=x.value,unit=x.unit).model_dump()
                for x in priority[:20]]
        return self.validate({'summary':'已完成工具证据汇总；分类与拒识以决策控制器结果为准。','claims':claims})

