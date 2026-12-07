"""Recoverably dispatch the registered round-two analyses in dependency order."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import redirect_stderr, redirect_stdout
import json
import os
from pathlib import Path
import traceback

from ..common import ROOT, read, write

MANIFEST = ROOT / "experiments/rl_agent/extended_manifest.json"
TASK_DIR = ROOT / "experiments/rl_agent/tasks"
LOG_DIR = ROOT / "experiments/rl_agent/logs/registered"
STATE = ROOT / "experiments/rl_agent/registered_dispatch.json"

TRAIN_KINDS = ("ablation", "sensitivity", "risk", "external", "cost", "reward_confirmation")
EVAL_KIND = {
    "ablation": "evaluate_ablation",
    "reward_confirmation": "evaluate_rewards",
    "risk": "evaluate_risk",
    "external": "evaluate_external",
    "cost": "evaluate_cost",
}
EVAL_PREREQUISITES = {
    "evaluate_rewards": ("sensitivity", "reward_confirmation"),
}
FINAL_KINDS = ("robustness", "knowledge", "llm")


def status_of(job):
    path = TASK_DIR / f"{job['experiment_id']}.json"
    return read(path).get("status") if path.exists() else "Planned"


def run_one(job):
    log = LOG_DIR / f"{job['experiment_id']}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    try:
        from .run_registered_study import execute

        with log.open("a", encoding="utf-8") as stream, redirect_stdout(stream), redirect_stderr(stream):
            result = execute(job)
        return {"experiment_id": job["experiment_id"], "status": "Completed", "result": result, "log": str(log.relative_to(ROOT))}
    except Exception as exc:
        with log.open("a", encoding="utf-8") as stream:
            traceback.print_exc(file=stream)
        return {"experiment_id": job["experiment_id"], "status": "Failed", "error": f"{type(exc).__name__}: {exc}", "log": str(log.relative_to(ROOT))}


def json_safe(value):
    """Convert artifact return values into state-file-safe JSON data."""
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "item"):
        try:
            return json_safe(value.item())
        except (ValueError, TypeError):
            pass
    return str(value)


def dispatch(jobs, workers, completed):
    pending = [job for job in jobs if status_of(job) != "Completed"]
    for job in jobs:
        if status_of(job) == "Completed":
            completed[job["experiment_id"]] = "Completed"
    if not pending:
        return []
    failures = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run_one, job): job for job in pending}
        for future in as_completed(futures):
            job = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                result = {"experiment_id": job["experiment_id"], "status": "Failed", "error": f"{type(exc).__name__}: {exc}"}
            completed[result["experiment_id"]] = result["status"]
            write(STATE, json_safe({"status": "Running", "completed": completed, "last_result": result}))
            print(result["status"], result["experiment_id"], result.get("error", ""), flush=True)
            if result["status"] != "Completed":
                failures.append(result)
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--protocols", nargs="+", choices=("nsv", "nsvf"), default=("nsv", "nsvf"))
    parser.add_argument("--kinds", nargs="+", default=(*TRAIN_KINDS, *FINAL_KINDS))
    args = parser.parse_args()
    if not 1 <= args.workers <= 8:
        raise ValueError("Use 1 to 8 bounded workers")
    if set(args.kinds) - set(TRAIN_KINDS) - set(FINAL_KINDS):
        raise ValueError("Unknown study kind")

    os.environ.setdefault("OMP_NUM_THREADS", "2")
    os.environ.setdefault("MKL_NUM_THREADS", "2")
    jobs = [job for job in read(MANIFEST)["jobs"] if job["protocol"] in args.protocols]
    completed = read(STATE).get("completed", {}) if STATE.exists() else {}
    failed = []
    selected = set(args.kinds)

    for kind in TRAIN_KINDS:
        if kind not in selected:
            continue
        group = [job for job in jobs if job["kind"] == kind]
        failed.extend(dispatch(group, args.workers, completed))

    for train_kind, eval_kind in EVAL_KIND.items():
        required = EVAL_PREREQUISITES.get(eval_kind, (train_kind,))
        if not set(required).issubset(selected) or not any(job["kind"] == eval_kind for job in jobs):
            continue
        prerequisites = [job for job in jobs if job["kind"] in required]
        if any(status_of(job) != "Completed" for job in prerequisites):
            print("Skipped", eval_kind, "because its registered training set is incomplete", flush=True)
            continue
        group = [job for job in jobs if job["kind"] == eval_kind]
        failed.extend(dispatch(group, 1, completed))

    for kind in FINAL_KINDS:
        if kind not in selected:
            continue
        group = [job for job in jobs if job["kind"] == kind]
        failed.extend(dispatch(group, 1 if kind == "llm" else args.workers, completed))

    selected_eval_kinds = {eval_kind for source, eval_kind in EVAL_KIND.items() if source in selected}
    selected_kinds = selected | selected_eval_kinds
    remaining = [job["experiment_id"] for job in jobs
                 if job["kind"] in selected_kinds and status_of(job) != "Completed"]
    status = "CompletedWithFailures" if failed else "Partial" if remaining else "Completed"
    final = {"status": status, "selected_kinds": sorted(selected_kinds), "remaining": remaining,
             "completed": completed, "failures": failed}
    write(STATE, final)
    print(json.dumps({"status": final["status"], "completed": len(completed), "failures": len(failed)}, ensure_ascii=False))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
