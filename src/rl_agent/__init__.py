"""V7 adaptive evidence acquisition. Labels never enter policy observations."""
from gymnasium.envs.registration import register, registry

if "ECGAnalysisEnv-v0" not in registry:
    register(id="ECGAnalysisEnv-v0", entry_point="src.rl_agent.envs.ecg_analysis_env:CachedECGAnalysisEnv")
