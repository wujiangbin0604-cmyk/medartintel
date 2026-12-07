from pathlib import Path
from ..common import ARTIFACTS, read, sha256
from ..policies.dqn import NeuralPolicy
from ..policies.baselines import RulePolicy, FixedPolicy, RandomPolicy


def list_policies():
    rows = [{"policy_id":"rule","algorithm":"RULE_AGENT","status":"Ready"},
            {"policy_id":"cnn_only","algorithm":"CNN_ONLY","status":"Ready"},
            {"policy_id":"fixed_fusion","algorithm":"FIXED_FUSION","status":"Ready"},
            {"policy_id":"random","algorithm":"RANDOM","status":"Ready"}]
    for path in sorted((ARTIFACTS / "runs").glob("*/result.json")):
        result = read(path)
        if result["status"] != "Completed":
            continue
        checkpoint = path.parent / "best.pt"
        if not checkpoint.is_file() or sha256(checkpoint) != result["checkpoint_sha256"]:
            continue
        rows.append({"policy_id":path.parent.name, "algorithm":result["algorithm"],"status":"Ready",
                     "sha256":result["checkpoint_sha256"], "seed":result["seed"],"steps":result["step"]})
        if result["algorithm"] == "qr_dqn":
            rows.append({"policy_id":"cvar_"+path.parent.name,"base_policy_id":path.parent.name,
                         "algorithm":"risk_sensitive_qr_dqn","status":"Ready","tau":.2,
                         "sha256":result["checkpoint_sha256"],"seed":result["seed"],"steps":result["step"]})
    for path in sorted((ARTIFACTS/'nested_v2').glob('*/fold*/runs/*/result.json')):
        result=read(path)
        if result.get('status')!='Completed':continue
        checkpoint=path.parent/'best.pt'
        if not checkpoint.is_file() or sha256(checkpoint)!=result['checkpoint_sha256']:continue
        fold_root=path.parents[2];protocol=fold_root.parent.name
        identifier=f'v2_{protocol}_{fold_root.name}_{path.parent.name}'
        entry={'policy_id':identifier,'algorithm':result['algorithm'],'status':'Ready','version':'nested_v2',
               'protocol':protocol,'outer_fold':int(fold_root.name[4:]),'seed':result['seed'],'steps':result['step'],
               'checkpoint':str(checkpoint),'cache_folder':str(fold_root/'cache'),'sha256':result['checkpoint_sha256']}
        rows.append(entry)
        if result['algorithm']=='qr_dqn':rows.append({**entry,'policy_id':'cvar_'+identifier,'algorithm':'risk_sensitive_qr_dqn','tau':.2})
    return rows


def load_policy(policy_id):
    if policy_id == "rule": return RulePolicy()
    if policy_id == "cnn_only": return FixedPolicy((0,))
    if policy_id == "fixed_fusion": return FixedPolicy((3,4))
    if policy_id == "random": return RandomPolicy()
    entry = next((p for p in list_policies() if p["policy_id"] == policy_id),None)
    if not entry:
        raise ValueError("Policy not registered or checkpoint integrity failed")
    if entry.get('version')=='nested_v2':
        folder=Path(entry['cache_folder']);protocol=read(Path(entry['checkpoint']).parent/'protocol.json')
        if protocol['cache_sha256']!=read(folder/'manifest.json')['cache_sha256']:raise ValueError('Nested policy/cache mismatch')
        policy=NeuralPolicy.load(entry['checkpoint'])
        if entry['algorithm']=='risk_sensitive_qr_dqn':policy.risk,policy.tau='cvar',entry['tau']
        return policy
    run_folder=ARTIFACTS / "runs" / entry.get("base_policy_id",entry["policy_id"])
    if read(run_folder / "protocol.json")["cache_sha256"] != read(ARTIFACTS / "cache/manifest.json")["cache_sha256"]:
        raise ValueError("Policy was trained against a different evidence cache")
    policy = NeuralPolicy.load(ARTIFACTS / "runs" / entry.get("base_policy_id",entry["policy_id"]) / "best.pt")
    if entry["algorithm"] == "risk_sensitive_qr_dqn":
        policy.risk,policy.tau="cvar",entry["tau"]
    return policy
