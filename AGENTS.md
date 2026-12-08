# MedArtIntel development instructions

Before every new task, read:
1. docs/engineering/AGENT_DEVELOPMENT_RULES.md
2. docs/engineering/ERROR_KNOWLEDGE_BASE.md
3. docs/engineering/REGRESSION_TEST_MATRIX.md

Apply the user's 15 rules to Agent, LLM, RL, backend, experiments and frontend work.
Fix root causes; preserve strict validation and historical protocols/results. Add regression tests for observed errors.
Actual Pydantic schemas are the only source of structured contracts. Regenerate frontend types and JSON schemas with:
python -B -m src.rl_agent.experiments.export_agent_contracts

Keep real API calls, local mocks and reconstructed historical error replays in separate result directories.
Every external request and retry must reserve the shared request/token/cost/time budget before sending.
Do not infer fresh request authorization from available credentials or a configured quota.
Never print credentials or archive .env files.
V3 implementation and evidence live in results/rl_agent/llm_v3; never overwrite Round2's original llm/evaluation.json.
Record exact test commands, failures, fixes and actual verification results in docs/engineering.

