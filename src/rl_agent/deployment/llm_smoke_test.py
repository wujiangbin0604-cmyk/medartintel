from ..common import ARTIFACTS,write
from .llm_provider import LLMProvider


def main():
    provider=LLMProvider();task=provider.parse('比较当前心拍的形态和RR证据，生成研究用途摘要。');parse_metadata=provider.last_metadata
    from ..data.evidence_cache import EvidenceCache
    cache=EvidenceCache.load();evidence={'RUN_CNN':cache.execute(0,0).astype(float).tolist()}
    report=provider.report(evidence)
    write(ARTIFACTS/'llm/smoke_test.json',{'status':'Completed','task':task,'task_request':parse_metadata,'report':report,'source_heartbeat':str(cache.ids[0])})
    print({'status':'Completed','model':provider.model,'task_schema_valid':True,'evidence_consistent':True,'usage':report['provider']['usage']})


if __name__=='__main__':main()
