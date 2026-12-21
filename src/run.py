"""Run a variant over a scenario set and write outputs + traces.

  python -m src.run --variant b2 --scenarios eval/setB.jsonl --split dev --runs 1 [--ids B04 B05] [--workers 8]

Every run writes runs/<timestamp>_<variant>_<split>/outputs.jsonl (one AgentState per line,
in completion order) and config.json (the exact merged config used).
Run r of every scenario uses seed = cfg.seed + r, so runs are paired across variants.
"""
import argparse
import copy
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from src.agent.loop import run
from src.config import load_config
from src.llm.client import LLMClient


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True, choices=["b1", "b2", "b3", "b2_extra"])
    ap.add_argument("--scenarios", required=True, type=Path)
    ap.add_argument("--split", default=None)
    ap.add_argument("--ids", nargs="*", default=None)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--backend", choices=["api", "local"], default=None)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()

    cfg = load_config(a.variant, overrides={"llm": {"backend": a.backend}} if a.backend else None)
    llm = LLMClient.from_config(cfg["llm"])
    scen = [json.loads(l) for l in a.scenarios.read_text(encoding="utf-8").splitlines() if l.strip()]
    if a.split:
        scen = [s for s in scen if s.get("split") == a.split]
    if a.ids:
        scen = [s for s in scen if s["id"] in set(a.ids)]
    scen = scen[: a.limit]

    name = f"{time.strftime('%Y%m%d-%H%M%S')}_{a.variant}_{a.split or 'all'}{'_' + a.tag if a.tag else ''}"
    out_dir = Path(cfg["paths"]["runs_dir"]) / name
    out_dir.mkdir(parents=True)
    (out_dir / "config.json").write_text(json.dumps({**cfg, "scenarios": str(a.scenarios), "runs": a.runs},
                                                    ensure_ascii=False, indent=2))
    tasks = [(s, r) for s in scen for r in range(a.runs)]
    lock, done, cost, errors = threading.Lock(), 0, 0.0, 0
    t0 = time.time()

    def one(s, r):
        c = copy.deepcopy(cfg)
        c["run_seed"] = cfg["seed"] + r
        return s, r, run(s, c, llm)

    with open(out_dir / "outputs.jsonl", "w", encoding="utf-8") as f, ThreadPoolExecutor(a.workers) as ex:
        for fut in as_completed([ex.submit(one, s, r) for s, r in tasks]):
            s, r, state = fut.result()
            rec = {"scenario_id": s["id"], "run": r, **state.to_dict()}
            with lock:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                done += 1
                cost += state.usage.get("cost_usd", 0.0)
                errors += bool(state.error)
                print(f"[{done}/{len(tasks)}] {s['id']} r{r} claims={len(state.claims)} "
                      f"calls={state.usage['llm_calls']} {'ERROR ' + state.error[:80] if state.error else ''}",
                      flush=True)
    print(f"wrote {out_dir}  ({len(tasks)} runs, {errors} errors, ${cost:.4f}, {time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
