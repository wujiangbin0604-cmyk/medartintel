"""Observable user-specified acquisition goals for live tasks only."""
from src.rl_agent.envs.ecg_analysis_env import LiveECGAnalysisEnv
from src.rl_agent.envs.action_registry import NAMES

TOOLS=('RUN_CNN','RUN_RF','RUN_LR','ANALYZE_RR','RUN_FUSION','CHECK_QUALITY','ANALYZE_MORPHOLOGY')


class ScopedLiveECGAnalysisEnv(LiveECGAnalysisEnv):
    def __init__(self,*args,required_tools=(),**kwargs):
        self.required={TOOLS.index(name) for name in required_tools}
        if 4 in self.required:self.required.add(3)
        kwargs['training']=False
        super().__init__(*args,**kwargs)

    def scope(self):
        missing=self.required-set(getattr(self,'evidence',{}))
        feasible=all(self.source.available(self.index,a) for a in missing) and sum(self.costs[a] for a in missing)<=self.remaining+1e-8
        return {'required_tools':[NAMES[a] for a in sorted(self.required)],'unmet_tools':[NAMES[a] for a in sorted(missing)],
            'satisfied':not missing,'feasible':feasible,'budget':self.initial_budget,'cost':self.cost}

    def action_masks(self):
        mask=super().action_masks()
        if self.done:return mask
        scope=self.scope()
        if not scope['satisfied']:
            mask[7]=False
            if scope['feasible']:mask[8]=False
        return mask

    def _info(self):return {**super()._info(),'analysis_scope':self.scope()}
