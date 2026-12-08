"""Generate JSON Schema, stage prompts and TypeScript directly from Pydantic models."""
import json
from pathlib import Path
from ..common import ROOT,write
from ..deployment.contracts import SCHEMAS,STAGE_SCHEMAS
from ..deployment.provider_v3 import PROMPTS,OUTPUT_TOKENS

def main():
    folder=ROOT/'configs/agent_v3/schemas'
    all_defs={}
    for name,model in SCHEMAS.items():
        schema=model.model_json_schema()
        write(folder/(name+'.json'),schema)
        all_defs.update(schema.get('$defs',{}));all_defs[name]=schema
    def ts(node):
        if '$ref' in node:return node['$ref'].split('/')[-1]
        if 'anyOf' in node:return ' | '.join(ts(v) for v in node['anyOf'])
        if 'enum' in node:return ' | '.join(json.dumps(v) for v in node['enum'])
        if 'const' in node:return json.dumps(node['const'])
        t=node.get('type')
        if t=='array':return '('+ts(node['items'])+')[]'
        return {'string':'string','number':'number','integer':'number','boolean':'boolean','null':'null'}.get(t,'unknown')
    lines=['// GENERATED from strict Pydantic contracts; run python -m src.rl_agent.experiments.export_agent_contracts.']
    for name,schema in all_defs.items():
        if schema.get('type')=='object':
            lines.append('export interface '+name+' {')
            required=schema.get('required',[])
            for field,node in schema.get('properties',{}).items():lines.append('  '+field+('' if field in required else '?')+': '+ts(node)+';')
            lines.append('}')
        else:lines.append('export type '+name+' = '+ts(schema)+';')
    lines.extend(['export interface TaskCompletion {','  workflow_completed: boolean;','  task_requirement_met: boolean;',
      '  tools_completed: boolean;','  classification_completed: boolean;','  report_completed: boolean;','  schema_valid: boolean;',
      '  evidence_valid: boolean;','  numeric_consistent: boolean;','}'])
    (ROOT/'web/frontend/src/types/agentContracts.ts').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    for stage,schema in STAGE_SCHEMAS.items():
        write(folder.parent/'prompts'/(stage.value+'.json'),{'stage':stage.value,'schema':schema.__name__,
          'system_prompt':PROMPTS[stage],'json_schema':schema.model_json_schema(),'max_output_tokens':OUTPUT_TOKENS[stage]})
    print('Exported six schemas, five stage prompts and frontend types.')

if __name__=='__main__':main()

