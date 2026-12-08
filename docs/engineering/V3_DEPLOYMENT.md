# V3 修复包说明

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
