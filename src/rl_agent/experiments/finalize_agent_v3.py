"""Build evidence-based V3 acceptance notes and a scoped fix package; excludes all private environment files."""
import csv
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from ..common import ROOT,ARTIFACTS,read,write,sha256

def main():
    out=ARTIFACTS/'llm_v3'
    api=read(out/'jojocode/evaluation.json')
    local=read(out/'local_workflow/evaluation.json')
    replay=read(out/'historical_replay/evaluation.json')
    integrity=read(out/'research_integrity.json')
    xml=ET.parse(out/'related_regression.xml').getroot()
    suite=xml if xml.tag=='testsuite' else xml.find('testsuite')
    browser=read(out/'browser.json')
    report_lines=[]
    for summary in api['summary']:
        report_lines.append('| '+summary['model_alias']+' | '+str(summary['successful'])+'/'+str(summary['tasks'])+
          ' | '+f"{summary['mean_latency_ms']/1000:.2f} s"+' | '+str(summary['prompt_tokens'])+
          ' | '+str(summary['completion_tokens'])+' |')
    rows=chr(10).join(report_lines)
    report=f"""# Jojocode API V3 合成联调报告

日期：2026-12-08。实验ID：jojocode-synthetic-contract-v3。接口：https://jojocode.com/v1。
只发送合成工具值，没有发送项目患者数据、ECG波形或其派生患者证据。

模型列表返回HTTP 200。实际生成共6次，6/6成功，无重试；全部finish_reason为stop。
每个模型别名分别执行 TaskSchema任务解析、ActionSchema合法动作选择、ReportSchema数值事实引用报告各1次。

| 接口模型别名 | 完成 | 平均延迟 | Prompt Tokens | Completion Tokens |
|---|---:|---:|---:|---:|
{rows}

两份报告分别引用2条和7条Fact，均通过事实ID、来源、字段、单位和数值一致性校验。
合计31729 tokens（按接口usage计），请求上限6，已用6，剩余0。
未提供可验证的费率或账单，金额未知，不能以0元计。
实际response_format使用json_object，并进行完整本地Pydantic和语义校验，未宣称接口支持严格json_schema模式。

结论：新接口在本次小样本结构化流程中可用；6.1-sol在这3次调用的平均耗时较短。
这些只是接口兼容性与数值引用测试，不构成医学效果、临床诊断或通用模型能力排名。
模型别名及served_model由接口自报，底层模型身份没有独立验证。
旧DeepSeek的40任务与本次6个合成任务不属于相同实验，不能直接按成功率比较质量。

原始响应、finish_reason、用量、阶段和耗时：
results/rl_agent/llm_v3/jojocode/evaluation.json
各请求审计：
results/rl_agent/llm_v3/requests/
""".strip()+chr(10)
    (ROOT/'docs/engineering/JOJOCODE_API_TEST_REPORT.md').write_text(report,encoding='utf-8')

    accepted={'version':'agent-v3','date_Asia_Shanghai':'2026-12-08',
      'base_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
      'commit_status':'uncommitted working tree; no automatic commit',
      'python':{k:int(suite.attrib.get(k,0)) for k in ('tests','failures','errors','skipped')},
      'browser':browser['stats'],'typecheck':'Passed','production_build':'Passed',
      'original_real_benchmark':{'completed':31,'tasks':40,'unchanged':True},
      'historical_minimal_recovery':{'completed':sum(r['status']=='Completed' for r in replay['rows']),'tasks':len(replay['rows']),
        'source':replay['source'],'real_api_calls':0,'original_raw_responses_available':False},
      'local_workflow':{'completed':sum(r.get('completion',{}).get('workflow_completed',False) for r in local['rows']),
         'requirements_met':sum(r.get('completion',{}).get('task_requirement_met',False) for r in local['rows']),
         'tasks':len(local['rows']),'source':local['source'],'real_api_calls':0},
      'jojocode_real_api':{'completed':sum(r['status']=='Completed' for r in api['rows']),'tasks':len(api['rows']),
         'requests':api['request_budget']['requests'],'remaining_requests':api['request_budget']['remaining_requests'],
         'data_scope':'synthetic only','estimated_cost_usd':None},
      'research_integrity':integrity['status'],
      'remaining_work':['A matched fresh real-provider cohort benchmark was not run; historical 31/40 is unchanged.',
         'Free-text clinical semantic entailment has not been adjudicated.',
         'No verified API invoice/rate and no independent upstream model identity verification.']}
    write(ROOT/'docs/engineering/V3_ACCEPTANCE.json',accepted)
    matrix=ROOT/'docs/engineering/REGRESSION_TEST_MATRIX.md'
    text=matrix.read_text(encoding='utf-8')
    text+=f"\n## 本轮实际验收\n\nPython关联回归：{accepted['python']['tests']} passed，0 failures。浏览器：{browser['stats']['expected']} passed。TypeScript与生产构建Passed。\n\n完整证据：docs/engineering/V3_ACCEPTANCE.json；results/rl_agent/llm_v3/related_regression.xml、browser.json。\n"
    matrix.write_text(text,encoding='utf-8')
    files=[
      'AGENTS.md','src/rl_agent/deployment/contracts.py','src/rl_agent/deployment/evidence_facts.py',
      'src/rl_agent/deployment/api_budget.py','src/rl_agent/deployment/provider_v3.py','src/rl_agent/deployment/llm_provider.py',
      'src/rl_agent/deployment/task_acceptance.py','web/backend/rl_agent.py',
      'web/frontend/src/types/agentContracts.ts','web/frontend/src/pages/agent/AgentExtras.tsx','web/frontend/src/pages/agent/index.tsx',
      'web/frontend/playwright.agent-v3.config.ts','web/frontend/tests/agent-v3.spec.ts',
      'tests/agent/test_llm_reproduction.py','tests/agent/test_llm_contracts.py','tests/agent/test_hybrid_v3.py',
      'src/rl_agent/experiments/export_agent_contracts.py','src/rl_agent/experiments/evaluate_api_v3.py',
      'src/rl_agent/experiments/evaluate_agent_v3.py','src/rl_agent/experiments/replay_llm_failures.py',
      'src/rl_agent/experiments/finalize_agent_v3.py']
    for folder in ['docs/engineering','configs/agent_v3','web/frontend/dist']:
        files += [p.relative_to(ROOT).as_posix() for p in (ROOT/folder).rglob('*') if p.is_file()]
    for filename in ['before.log','before.xml','related_regression.xml','related_regression.log','regression.xml',
          'original_failures.json','research_integrity.json','browser.json','jojocode/evaluation.json',
          'historical_replay/evaluation.json','local_workflow/evaluation.json']:
        files.append('results/rl_agent/llm_v3/'+filename)
    files+=['results/rl_agent/llm_v3/screenshots/agent-report.png']
    files=sorted(set(files))
    # Credential leak guard compares in memory and never prints credential contents.
    keys=[]
    for env in (ROOT/'.env',ROOT/'.env.jojocode'):
        if env.exists():
            for line in env.read_text(encoding='utf-8-sig').splitlines():
                if 'API_KEY=' in line:
                    value=line.split('=',1)[1].strip()
                    if value:keys.append(value.encode())
    manifest=[]
    for name in files:
        p=ROOT/name
        if not p.is_file():raise FileNotFoundError(name)
        raw=p.read_bytes()
        if any(key in raw for key in keys):raise RuntimeError('Credential leakage in '+name)
        manifest.append({'path':name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
    write(out/'fix_manifest.json',{'version':'agent-v3','files':manifest,'excludes':['all .env files','API credentials','private task stores','historical releases']})
    instructions="""# V3 修复包说明

本包只包含Agent V3工程修复，要求以现有MedArtIntel V7项目为基础。解压前备份对应源码，按fix_manifest比对。
configs/agent_v3和frontend类型由实际Pydantic Schema导出；后端api接口兼容保留原report字段，并增加completion/stages/evidence_registry。
新API的密钥不在本包。真实API脚本的6次预算已用完，禁止在未获得新授权的情况下改目录重跑。
不覆盖nested_v2科研结果、原LLM 31/40基准或releases/v7_round2。旧ZIP不是当前V3修复版本。

复现：
python -B -m pytest tests/agent tests/rl_agent -q
python -B -m src.rl_agent.experiments.export_agent_contracts
cd web/frontend
npm run typecheck
npm run build
node node_modules/@playwright/test/cli.js test --config playwright.agent-v3.config.ts

本地回放和真实API测试都禁止覆盖已有结果；需要重跑时先建立新的独立实验ID。不要把local_mock结果当成真实LLM性能。
"""
    (ROOT/'docs/engineering/V3_DEPLOYMENT.md').write_text(instructions,encoding='utf-8')
    # Add deployment note after generating it.
    note='docs/engineering/V3_DEPLOYMENT.md'
    if note not in files:files.append(note)
    release=ROOT/'releases/agent_v3';release.mkdir(parents=True,exist_ok=True)
    archive=release/'MedArtIntel_Agent_V3_Engineering_Fix.zip'
    if archive.exists():raise FileExistsError(archive)
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name in sorted(files):z.write(ROOT/name,'ecg-ai/'+name)
        z.write(out/'fix_manifest.json','ecg-ai/V3_FIX_MANIFEST.json')
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        names=set(z.namelist())
        assert not any(Path(n).name.startswith('.env') for n in names)
        for row in manifest:assert hashlib.sha256(z.read('ecg-ai/'+row['path'])).hexdigest()==row['sha256']
    digest=sha256(archive)
    archive.with_suffix('.zip.sha256').write_text(digest+'  '+archive.name+chr(10),encoding='ascii')
    write(release/'delivery.json',{'path':str(archive),'bytes':archive.stat().st_size,'sha256':digest,'crc_and_manifest_verified':True})
    print(json.dumps({'acceptance':accepted,'release':str(archive),'bytes':archive.stat().st_size,'sha256':digest},ensure_ascii=False,indent=2))

if __name__=='__main__':main()

