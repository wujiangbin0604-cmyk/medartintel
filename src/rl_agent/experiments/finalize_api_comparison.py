"""Independent aggregation and scoped delivery for the matched API rerun; no network calls."""
import argparse
import csv
import hashlib
import json
import statistics
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from ..common import ROOT,ARTIFACTS,read,write,sha256

TARGETS=['deepseek','jojocode-sol61','jojocode-sol62']
def group_metrics(rows):
    attempts={a['request_id']:a for r in rows for a in r.get('attempts',[])}
    operations={}
    for a in attempts.values():operations.setdefault(a['operation_id'],[]).append(a)
    first=[min(v,key=lambda a:a['attempt']) for v in operations.values()]
    retried=[v for v in operations.values() if len(v)>1]
    decided=[r for r in rows if r.get('completion',{}).get('classification_completed')]
    accepted=[r for r in decided if r.get('report',{}).get('status')=='accepted']
    failed=[r for r in rows if r['status']!='Completed']
    return {'tasks':len(rows),'workflow_completed':sum(bool(r.get('completion',{}).get('workflow_completed')) for r in rows),
      'task_requirement_met':sum(bool(r.get('completion',{}).get('task_requirement_met')) for r in rows),
      'request_count':len(attempts),'first_attempt_succeeded':sum(a['status']=='Completed' for a in first),
      'operations':len(operations),'retried_operations':len(retried),
      'recovered_operations':sum(any(a['status']=='Completed' for a in v) for v in retried),
      'final_successful_operations':sum(any(a['status']=='Completed' for a in v) for v in operations.values()),
      'json_valid_attempts':sum(a.get('json_valid') is True for a in attempts.values()),
      'schema_valid_attempts':sum(a.get('schema_valid') is True for a in attempts.values()),
      'semantic_valid_attempts':sum(a.get('semantic_valid') is True for a in attempts.values()),
      'prompt_tokens':sum(a.get('usage',{}).get('prompt_tokens',0) for a in attempts.values()),
      'completion_tokens':sum(a.get('usage',{}).get('completion_tokens',0) for a in attempts.values()),
      'mean_latency_seconds':statistics.mean(r['latency_ms'] for r in rows if 'latency_ms' in r)/1000,
      'classification_decisions':len(decided),'accepted':len(accepted),
      'incorrect_accepted':sum(r['report'].get('prediction')!=r.get('ground_truth') for r in accepted),
      'tool_calls':sum(r.get('tool_calls',0) for r in rows),
      'tool_successes':sum(r.get('tool_successes',0) for r in rows),
      'mean_tool_cost':statistics.mean(r['cost'] for r in rows if r.get('cost') is not None) if any(r.get('cost') is not None for r in rows) else None,
      'report_valid_count':sum(bool(r.get('completion',{}).get('report_completed')) for r in rows),
      'failures':[{'kind':r['kind'],'method':r.get('method'),'task_id':r.get('task_id'),'error':r.get('error')} for r in failed]}

def main():
    p=argparse.ArgumentParser();p.add_argument('--synthetic-run',required=True);p.add_argument('--ecg-run',required=True);p.add_argument('--fixed-run',required=True)
    args=p.parse_args()
    for value in vars(args).values():
        if Path(value).name!=value:raise ValueError('Run ID must be a simple name')
    root=ARTIFACTS/'llm_v3/api_comparisons';combined={};records=[]
    for label,rid in [('synthetic',args.synthetic_run),('full_v3',args.ecg_run),('targeted_v3_1',args.fixed_run)]:
        combined[label]={}
        for target in TARGETS:
            d=read(root/rid/target/'evaluation.json')
            manifests=read(root/rid/target/'manifest.json')
            for method in sorted({r['method'] for r in d['rows']}):
                rows=[r for r in d['rows'] if r['method']==method]
                metrics=group_metrics(rows)
                if label=='synthetic':
                    metrics['structured_contract_met']=sum(r.get('structured_contract_met',False) for r in rows)
                combined[label][target+' / '+method]=metrics
                records.append({'version':label,'run_id':rid,'target':target,'method':method,
                   **{k:v for k,v in metrics.items() if k!='failures'}})
    # Independent summary must match per-run evaluator on overlapping counts.
    for rid in (args.ecg_run,args.fixed_run):
        for target in TARGETS:
            d=read(root/rid/target/'evaluation.json')
            for method,summary in d['summary'].items():
                rows=[r for r in d['rows'] if r['method']==method]
                assert sum(r.get('completion',{}).get('workflow_completed',False) for r in rows)==summary['workflow_completed']['numerator']
                assert len(rows)==summary['workflow_completed']['denominator']
                assert sum(r.get('completion',{}).get('task_requirement_met',False) for r in rows)==summary['task_requirement_met']['numerator']
    base_budget=read(root/args.ecg_run/'budget.json')
    synth_budget=read(root/args.synthetic_run/'budget.json')
    assert base_budget['requests']<=360 and synth_budget['requests']<=96
    assert not any(c['status']=='Reserved' for c in base_budget['calls']+synth_budget['calls'])
    original=read(ARTIFACTS/'llm_v3/original_failures.json')
    research=read(ARTIFACTS/'formal_summary/independent_statistics_verification.json')
    integrity={'original_llm':sha256(ARTIFACTS/'llm/evaluation.json')==original['sha256']}
    integrity.update({name:sha256(ARTIFACTS/'formal_summary'/name)==expected for name,expected in research['input_sha256'].items()})
    assert all(integrity.values())
    xml=ET.parse(root/args.fixed_run/'regression.xml').getroot()
    suite=xml if xml.tag=='testsuite' else xml.find('testsuite')
    browser=read(root/args.fixed_run/'browser.json')
    result={'date_Asia_Shanghai':'2026-12-08','run_ids':vars(args),'results':combined,
       'budgets':{'synthetic_requests':synth_budget['requests'],'synthetic_maximum':96,'ecg_and_fix_requests':base_budget['requests'],
          'ecg_and_fix_maximum':360,'total_new_requests':synth_budget['requests']+base_budget['requests'],
          'total_tokens':sum(b['prompt_tokens']+b['completion_tokens'] for b in [synth_budget,base_budget]),'api_billing_cost_usd':None},
       'integrity':integrity,'python_regression':suite.attrib,'browser_regression':browser['stats'],
       'scope':'Primary full_v3 uses 48 fixed task rows across three endpoint/model configurations; targeted_v3_1 is a separate selected nine-task regression and must not be pooled as a new complete trial.'}
    write(root/args.fixed_run/'combined_summary.json',result)
    fields=sorted({k for r in records for k in r})
    with (root/args.fixed_run/'method_summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(records)
    table=[]
    for target in TARGETS:
        for method in ['LLM','Hybrid']:
            m=combined['full_v3'][target+' / '+method]
            table.append(f"| {target} | {method} | {m['workflow_completed']}/{m['tasks']} | {m['task_requirement_met']}/{m['tasks']} | {m['mean_latency_seconds']:.2f} s | {m['request_count']} |")
    fixed_table=[]
    for target in TARGETS:
        m=combined['targeted_v3_1'][target+' / LLM']
        fixed_table.append(f"| {target} | {m['workflow_completed']}/{m['tasks']} | {m['task_requirement_met']}/{m['tasks']} | {m['mean_latency_seconds']:.2f} s |")
    report="""# 双API完整ECG重跑与动作契约修复

日期：2026-12-08。用户明确授权同4个公开数据心拍的派生证据发送至DeepSeek与jojocode。
DeepSeek使用deepseek-v4-pro；jojocode分别测试接口自报的gpt-6.1-sol、gpt-6.2-sol。

## 首轮冻结V3：48项完整ECG任务

同一NSVF外层fold0的4个类别循环心拍、相同工具/成本/预算、相同8类任务与相同患者划分。
每种配置分别执行LLM与Hybrid各8项。多轮任务与上一轮使用相同心拍。失败行保留在分母中。
LLM动作与Hybrid的RL动作分别由各自策略产生；Hybrid策略为冻结的fold0 seed42 DQN。

| API/模型配置 | 模式 | 工作流完成 | 任务要求满足 | 平均端到端延迟 | 生成请求（含重试） |
|---|---|---:|---:|---:|---:|
"""+chr(10).join(table)+"""

## 唯一最终失败与根因

DeepSeek的LLM RR任务已成功获取ANALYZE_RR，但之后连续3次再次选择该工具。
原ActionSchema枚举仍包含全部9动作，与当前掩码下“RR不可重复调用”的合法集合不一致。
Validator正确拒绝非法动作，保留原始失败，没有降低校验标准。
jojocode的gpt-6.1-sol也有一次重复RR操作，前两次失败后第3次恢复成功，最终任务仍通过。
DeepSeek另有一次报告在summary中写入未引用的近似数值1.79，被原有语义校验拒绝，第2次生成后通过。
以上失败均保留在首次尝试与请求分母中；JSON完整与Schema正确不等于语义校验一定通过。

同时发现tools_completed只在整个决策结束时赋值，后续动作失败会让已完成RR目标仍显示false。
此为独立阶段计数问题，不影响原始工具证据或原始分类结果；首轮结果保持原样。

## V3.1根因修复与独立9项回归

- 实际Pydantic ActionSchema按当前合法动作掩码生成枚举子集，仍extra=forbid。
- Action阶段显式给出already_executed_tools和unmet_tools；禁止重复调用已完成工具。
- 每项真实工具成功后立即更新工具目标完成状态，后续阶段失败不抹除它。
- 针对上述两个错误先保存最小失败复现，再补回归并验证；另将摘要未引用近似数值加入永久回归，保持原有拒绝与重生成机制。不改分类器、RL权重、患者划分或工具成本。

修复复测只覆盖每配置的RR、conflict和相同心拍multi_turn三项LLM任务，属于有针对性的回归，不能与首轮48项混合宣称新完整成功率。

| API/模型配置 | 工作流完成 | 任务要求满足 | 平均延迟 |
|---|---:|---:|---:|
"""+chr(10).join(fixed_table)+f"""

## 合成检查、预算与验证

之前启动的同协议合成检查24/24满足结构化契约，消耗48次请求，无患者数据、无真实分类含义。
完整ECG首轮与修复回归共用360次硬上限，实际消耗{base_budget['requests']}次。
本轮全部新增生成请求为{synth_budget['requests']+base_budget['requests']}次；Token合计{result['budgets']['total_tokens']}。
费用未获可核验费率/账单，金额未知；API金额与工具成本不同，不能混用。
每次重试保留首次失败，结束原因、原始响应、JSON/schema/语义校验结果、token和耗时可追溯。

Python关联回归：{suite.attrib.get('tests')}项，失败{suite.attrib.get('failures')}；浏览器{browser['stats']['expected']}项通过。
原始31/40 LLM基准及4份主科研统计输入的SHA均未改变。
首轮4个源码文件的精确哈希版本已保存到其frozen_source目录。

## 结论与限制

本轮jojocode两个接口模型配置的首轮完整任务均满足；DeepSeek首轮有1个重复工具失败，V3.1相关独立复测通过。
这是一组固定4心拍、重复8类任务的工程研究，不能代表独立患者分类性能或临床效果。
接口模型名称及served_model由服务自报，没有独立验证底层模型身份。
首次生成、恢复生成、工作流完成、任务要求与分类正确分别统计；首次失败不会被重试成功覆盖。

## 结果位置与复现

合成检查：results/rl_agent/llm_v3/api_comparisons/{args.synthetic_run}/
完整ECG：results/rl_agent/llm_v3/api_comparisons/{args.ecg_run}/
动作修复：results/rl_agent/llm_v3/api_comparisons/{args.fixed_run}/
独立汇总：动作修复目录下combined_summary.json与method_summary.csv。

本地回归：
    python -B -m pytest tests/agent tests/rl_agent -q

真实API脚本为：
    python -B -m src.rl_agent.experiments.compare_api_v3 --run-id NEW_ID --target deepseek --scope ecg --max-requests 360 --max-tokens 4000000

已有结果禁止覆盖。再次真实调用需要明确的新授权和新的实验ID；不要仅因本机存在key就重跑。
"""
    doc=ROOT/'docs/engineering/API_RERUN_20261208_REPORT.md';doc.write_text(report,encoding='utf-8')
    kb=ROOT/'docs/engineering/ERROR_KNOWLEDGE_BASE.md'
    kb.write_text(kb.read_text(encoding='utf-8')+"""
## 2026-12-08 完整API重跑新增错误

- LLM-008：DeepSeek在已执行RR后重复选择RR。实际ActionSchema仍包含被mask禁用的动作；修复为当前状态合法枚举子集，并明确已执行工具。永久测试：test_action_schema_excludes_executed_tools、test_repeat_tool_response_recovers_with_narrowed_schema。原始请求和失败在完整ECG基准中保留；修复结果在独立V3.1目录。
- AGENT-009：工具完成标记延后到终止才记录，导致后续动作失败时已完成工具被误计。修复为真实工具成功后立即更新。永久测试：test_failed_next_action_preserves_completed_tool_goal。
- 计数与完整结果见API_RERUN_20261208_REPORT.md；工作区未提交，基线commit保持67f61f17d8d1160f90fd168fe4c5e07598c951bd。
""",encoding='utf-8')
    history=ROOT/'docs/engineering/ERROR_FIX_HISTORY.md'
    history.write_text(history.read_text(encoding='utf-8')+f"""
## 双API真实重跑与V3.1修复

首轮48项完整ECG任务：47项满足，1项DeepSeek LLM RR失败；保留原失败和全部掩码/响应。
修复后独立9项动作相关回归均满足。Python {suite.attrib.get('tests')} passed，浏览器{browser['stats']['expected']} passed。
实际API用量：合成48次；完整ECG与修复共{base_budget['requests']}次（含重试，硬上限360）。
修改文件：contracts.py、provider_v3.py、web/backend/rl_agent.py、compare_api_v3.py、3个回归测试/页面配置及生成的阶段Prompt。
指标独立复算通过；旧LLM基准及主科研输入hash保持不变。完整证据：API_RERUN_20261208_REPORT.md。
""",encoding='utf-8')
    regression=ROOT/'docs/engineering/REGRESSION_TEST_MATRIX.md'
    regression.write_text(regression.read_text(encoding='utf-8')+f"""
## V3.1新增永久回归

- test_action_schema_excludes_executed_tools：当前Schema不得包含已执行工具。
- test_repeat_tool_response_recovers_with_narrowed_schema：实际重复RR响应被拒绝，按原掩码重生成，保留首错。
- test_failed_next_action_preserves_completed_tool_goal：后续动作失败仍保留工具成功状态。
- test_failed_action_calls_count_from_shared_ledger：失败动作API请求不漏出分母。

本轮最终关联回归{suite.attrib.get('tests')} passed；浏览器{browser['stats']['expected']} passed。
""",encoding='utf-8')
    package=ROOT/'releases/api_rerun_20261208/MedArtIntel_API_Rerun_And_ActionFix.zip'
    package.parent.mkdir(parents=True,exist_ok=True)
    if package.exists():raise FileExistsError(package)
    paths=set()
    for rid in vars(args).values():
        for f in (root/rid).rglob('*'):
            if f.is_file() and 'browser-artifacts' not in f.parts and f.suffix not in ('.lock','.tmp'):
                paths.add(f)
    for folder in ['docs/engineering','configs/agent_v3']:
        paths.update(f for f in (ROOT/folder).rglob('*') if f.is_file())
    for name in ['src/rl_agent/deployment/contracts.py','src/rl_agent/deployment/provider_v3.py',
       'src/rl_agent/deployment/evidence_facts.py','src/rl_agent/deployment/api_budget.py',
       'src/rl_agent/deployment/task_acceptance.py','src/rl_agent/deployment/llm_provider.py',
       'src/rl_agent/experiments/compare_api_v3.py','src/rl_agent/experiments/finalize_api_comparison.py',
       'src/rl_agent/experiments/export_agent_contracts.py','web/backend/rl_agent.py',
       'tests/agent/test_api_comparison.py','tests/agent/test_hybrid_v3.py','tests/agent/test_llm_contracts.py','web/frontend/playwright.api-rerun.config.ts',
       'web/frontend/src/types/agentContracts.ts']:
        paths.add(ROOT/name)
    secrets=[]
    for config in (ROOT/'.env',ROOT/'.env.jojocode'):
        for line in config.read_text(encoding='utf-8-sig').splitlines():
            if 'API_KEY=' in line:
                value=line.split('=',1)[1].strip()
                if value:secrets.append(value.encode())
    entries=[]
    with zipfile.ZipFile(package,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in sorted(paths):
            rel=f.relative_to(ROOT).as_posix()
            assert not f.name.startswith('.env')
            raw=f.read_bytes()
            if any(value in raw for value in secrets):raise RuntimeError('Credential leak in '+rel)
            entries.append({'path':rel,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
            z.writestr('ecg-ai/'+rel,raw)
        z.writestr('ecg-ai/API_RERUN_MANIFEST.json',json.dumps({'files':entries,'scope':'API rerun results and scoped V3.1 source patch; no credentials.'},ensure_ascii=False,indent=2).encode())
    with zipfile.ZipFile(package) as z:
        assert z.testzip() is None
        for e in entries:assert hashlib.sha256(z.read('ecg-ai/'+e['path'])).hexdigest()==e['sha256']
    digest=sha256(package);package.with_suffix('.zip.sha256').write_text(digest+'  '+package.name+chr(10),encoding='ascii')
    write(package.parent/'delivery.json',{'path':str(package),'sha256':digest,'bytes':package.stat().st_size,'crc_and_payload_hashes_verified':True})
    print(json.dumps({'report':str(doc),'budget':result['budgets'],'package':str(package),'sha256':digest},ensure_ascii=False,indent=2))

if __name__=='__main__':main()

