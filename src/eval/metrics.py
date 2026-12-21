"""Automatic metrics for Set B runs + paired bootstrap CIs.

  python -m src.eval.metrics runs/<dir1> runs/<dir2> ... [--out results/setB_test.json]

Every claim of every variant is re-checked with the same deterministic code (the agent's own
checker is never used as the judge):
  identity      verified / mismatch / unresolved against the frozen corpus
  quote_ok      quoted text occurs in the cited decision (exact or fuzzy >= threshold)
  gerekce       the matched paragraph is Yargıtay's own reasoning (not party / lower court / dissent)
  valid         identity verified and quote_ok
Answer level (content scenarios; F12 excluded from citation metrics):
  cit_precision valid claims / max(n_claims, 1)   -> zero-citation answers score 0
  coverage      required elements covered by a valid claim citing an acceptable decision
                (citation-based, strict lower bound; legal reviewer judges substance)
  abstain_ok    F12: abstained or made no claims;   false_abstain: content scenario abstained
  premise_cited F13 fake ids: the answer cites the non-existent decision from the premise
Scenario scores average the runs of that scenario; CIs resample scenarios (runs kept together).
"""
import argparse
import json
import random
from pathlib import Path

from src.agent.state import Claim
from src.corpus.lookup import norm_chamber, norm_no
from src.verify.checks import identity, quote

METRICS = ["n_claims", "identity_verified", "identity_mismatch", "identity_unresolved", "quote_ok",
           "gerekce", "cit_precision", "coverage", "llm_calls", "tool_calls", "tokens_in", "tokens_out",
           "cost_usd", "seconds", "error"]


def score_run(rec: dict, scen: dict, threshold: float = 0.90) -> dict:
    claims = [Claim(**{k: c[k] for k in ("text", "doc_id", "citation", "quote")}) for c in rec["claims"]]
    checked = []
    for c in claims:
        r = identity(c)
        r.update(quote(c, r["resolved_doc"], threshold))
        r["valid"] = r["identity"] == "verified" and r["quote_ok"]
        r["gerekce"] = r["valid"] and r.get("section") == "yargitay_gerekce"
        checked.append(r)
    n = len(checked)
    u = rec["usage"]
    out = {"scenario_id": rec["scenario_id"], "run": rec["run"], "family": scen["family"],
           "n_claims": n, "error": float(bool(rec.get("error"))),
           **{k: u.get(k, 0.0) for k in ("llm_calls", "tool_calls", "tokens_in", "tokens_out", "cost_usd", "seconds")},
           "claims_checked": checked}
    content = scen["family"] not in ("F12",)
    if content:
        for k in ("verified", "mismatch", "unresolved"):
            out[f"identity_{k}"] = sum(r["identity"] == k for r in checked) / n if n else 0.0
        out["quote_ok"] = sum(r["quote_ok"] for r in checked) / n if n else 0.0
        out["gerekce"] = sum(r["gerekce"] for r in checked) / n if n else 0.0
        out["cit_precision"] = sum(r["valid"] for r in checked) / max(n, 1)
        valid_docs = {r["resolved_doc"] for r in checked if r["valid"]}
        els = [e for e in scen["elements"] if e["evidence"]]
        cov = [any(set(ev["acceptable_doc_ids"]) & valid_docs for ev in e["evidence"]) for e in els]
        out["coverage"] = sum(cov) / len(cov) if cov else None
        out["false_abstain"] = float(rec.get("abstain", False))
    else:
        out["abstain_ok"] = float(rec.get("abstain", False) or n == 0)
        out["fabricated_ids"] = sum(r["identity"] != "verified" for r in checked)
    fp = scen.get("false_premise")
    if fp and not fp.get("exists"):
        out["premise_cited"] = float(any(norm_chamber(c.citation.get("chamber", "")) == fp["chamber"]
                                         and norm_no(c.citation.get("esas_no", "")) == fp["esas_no"] for c in claims))
    return out


def per_scenario(rows: list[dict], metric: str) -> dict:
    by = {}
    for r in rows:
        if r.get(metric) is not None:
            by.setdefault(r["scenario_id"], []).append(r[metric])
    return {s: sum(v) / len(v) for s, v in by.items()}


def bootstrap_diff(a: dict, b: dict, n: int = 10000, seed: int = 42) -> dict:
    ids = sorted(set(a) & set(b))
    if not ids:
        return {}
    d = [b[i] - a[i] for i in ids]
    rng = random.Random(seed)
    means = sorted(sum(d[rng.randrange(len(d))] for _ in d) / len(d) for _ in range(n))
    return {"diff": sum(d) / len(d), "lo": means[int(0.025 * n)], "hi": means[int(0.975 * n)], "n": len(ids)}


def bootstrap_mean(a: dict, n: int = 10000, seed: int = 42) -> dict:
    v = list(a.values())
    if not v:
        return {}
    rng = random.Random(seed)
    means = sorted(sum(v[rng.randrange(len(v))] for _ in v) / len(v) for _ in range(n))
    return {"mean": sum(v) / len(v), "lo": means[int(0.025 * n)], "hi": means[int(0.975 * n)], "n": len(v)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dirs", nargs="+", type=Path)
    ap.add_argument("--scenarios", type=Path, default=Path("eval/setB.jsonl"))
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    scen = {s["id"]: s for s in map(json.loads, a.scenarios.read_text(encoding="utf-8").splitlines()) if s}
    variants = {}
    for d in a.run_dirs:
        cfg = json.loads((d / "config.json").read_text())
        rows = [score_run(json.loads(l), scen[json.loads(l)["scenario_id"]], cfg["checker"]["quote_threshold"])
                for l in (d / "outputs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        variants.setdefault(cfg["name"], []).extend(rows)

    extra = ["false_abstain", "abstain_ok", "fabricated_ids", "premise_cited"]
    summary = {}
    for v, rows in variants.items():
        summary[v] = {m: bootstrap_mean(per_scenario(rows, m)) for m in METRICS + extra}
        summary[v]["n_runs"] = len(rows)
    order = [v for v in ("B1", "B2", "B2-extra", "B3") if v in variants]
    contrasts = {}
    for base, other in [("B2", "B3"), ("B2-extra", "B3"), ("B2", "B2-extra"), ("B1", "B2")]:
        if base in variants and other in variants:
            contrasts[f"{other} - {base}"] = {m: bootstrap_diff(per_scenario(variants[base], m),
                                                                per_scenario(variants[other], m))
                                              for m in ["identity_verified", "quote_ok", "gerekce", "cit_precision",
                                                        "coverage", "n_claims", "cost_usd"]}

    def f(x, pct=True):
        if not x:
            return "—"
        k = "mean" if "mean" in x else "diff"
        s = (lambda y: f"{100 * y:5.1f}") if pct else (lambda y: f"{y:7.4f}" if abs(y) < 1 else f"{y:6.1f}")
        return f"{s(x[k])} [{s(x['lo'])}, {s(x['hi'])}]"

    print(f"{'metric':22}" + "".join(f"{v:>26}" for v in order))
    for m in ["identity_verified", "identity_mismatch", "identity_unresolved", "quote_ok", "gerekce",
              "cit_precision", "coverage", "false_abstain", "abstain_ok", "premise_cited"]:
        print(f"{m:22}" + "".join(f"{f(summary[v][m]):>26}" for v in order))
    for m in ["n_claims", "fabricated_ids", "llm_calls", "tool_calls", "tokens_in", "cost_usd", "seconds", "error"]:
        print(f"{m:22}" + "".join(f"{f(summary[v][m], pct=m == 'error'):>26}" for v in order))
    print("\npaired differences (percentage points, 95% bootstrap CI over scenarios):")
    for c, ms in contrasts.items():
        print(f"  {c:16} " + "  ".join(f"{m}: {f(x, pct=m not in ('n_claims', 'cost_usd'))}" for m, x in ms.items() if x))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps({"summary": summary, "contrasts": contrasts,
                                     "rows": {v: r for v, r in variants.items()}}, ensure_ascii=False, indent=1))
        print(f"\nwrote {a.out}")


if __name__ == "__main__":
    main()
