"""Score the legal reviewer's returned stage-2 sheet.

  PYTHONPATH=. python scripts/score_expert.py <returned stage-2 xlsx> [--out results/expert.json]

Layout of the sheet that was reviewed (one row per answer, 30 test scenarios x 4 variants, run 0):
  col 3 answer code, col 5 holding (Doğru / Hatalı / —),
  cols 11 and 17 support of up to two sampled claims (Destekliyor / Kısmen / Desteklemiyor / Çelişiyor),
  cols 18..27 the answer's first five retrieved decisions with İlgili / Kısmen ilgili / İlgisiz,
  cols 29-30 hidden claim ids "<code>-<claim index + 1>".
Only claims that passed the deterministic identity + quotation checks were shown; the rest count as
unsupported. Within a scenario a decision was asked once; decisions the reviewer had already approved in
stage 1 as supporting the scenario's answer elements were not asked again and count as relevant.

Codes are unblinded with eval/annotations/stage2_key.json; claims are rebuilt from the run outputs.
Per variant:
  support_conditional  Destekliyor / reviewed claims
  support_overall      (claims passing the checks / all claims) x support_conditional
  partial / unsupported / contradicts shares of reviewed claims
  holding_correct      Doğru / (Doğru + Hatalı)
  relevance_p5         mean over answers of (İlgili / decisions shown, at most 5); _lenient counts Kısmen ilgili
Paired bootstrap over scenarios for B3 - B2 and B3 - B2-extra.
"""
import argparse
import json
import random
import sys
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.corpus.lookup import corpus, doc  # noqa: E402
from src.eval.metrics import score_run  # noqa: E402

KEY = Path("eval/annotations/stage2_key.json")
RUNS = {"B1": "b1_test_main", "B2": "b2_test_main", "B2-extra": "b2_extra_test_main", "B3": "b3_test_main"}
VARIANTS = list(RUNS)
C_CODE, C_HOLD, C_NOTE = 3, 5, 28
SUP = [(11, 7, 8, 29), (17, 13, 14, 30)]        # (label, decision, paragraph, hidden id) per claim slot
REL = [(18 + 2 * j, 19 + 2 * j) for j in range(5)]  # (decision, label)


def cite_tr(d):  # as printed in the sheet, without the outcome
    names = {"9HD": "9. HD", "22HD": "22. HD", "7HD": "7. HD", "HGK": "HGK"}
    return f"Yargıtay {names.get(d['chamber'], d['chamber'])} {d['esas_no']} E., {d['karar_no']} K."


def boot(diffs, n=10000, seed=42):
    if not diffs:
        return None
    rng = random.Random(seed)
    m = sorted(sum(diffs[rng.randrange(len(diffs))] for _ in diffs) / len(diffs) for _ in range(n))
    return {"diff": sum(diffs) / len(diffs), "lo": m[int(.025 * n)], "hi": m[int(.975 * n)], "n": len(diffs)}


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def load_runs():
    scen = {s["id"]: s for s in map(json.loads, Path("eval/setB.jsonl").read_text(encoding="utf-8").splitlines()) if s}
    recs = {}
    for v, suffix in RUNS.items():
        d = next(p for p in sorted(Path("runs").iterdir()) if p.name.endswith(suffix))
        for line in (d / "outputs.jsonl").read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["run"] == 0:
                recs[(r["scenario_id"], v)] = (r, score_run(r, scen[r["scenario_id"]]))
    return scen, recs


def approved(s):
    return {d for e in s.get("elements", []) for ev in e.get("evidence", []) for d in ev.get("acceptable_doc_ids", [])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx", type=Path)
    ap.add_argument("--out", type=Path, default=Path("results/expert.json"))
    a = ap.parse_args()
    key = json.loads(KEY.read_text())
    scen, recs = load_runs()
    by_cite = {}
    for d_id in corpus().index:
        by_cite.setdefault(cite_tr(doc(d_id)), d_id)

    ws = load_workbook(a.xlsx)["Değerlendirme"]
    rows, rel_lab, problems, notes = {}, {}, [], []
    for row in ws.iter_rows(min_row=2, values_only=True):
        code = row[C_CODE - 1]
        if not code:
            continue
        info = key["answers"][code]
        rec, sc = recs[(info["scenario"], info["variant"])]
        sups = []
        for c_lab, c_doc, c_par, c_id in SUP:
            cid = row[c_id - 1]
            if not cid:
                continue
            i = int(cid.rsplit("-", 1)[1]) - 1
            chk = sc["claims_checked"][i]
            if not chk["valid"] or cite_tr(doc(chk["resolved_doc"])) not in str(row[c_doc - 1]) \
                    or int(row[c_par - 1]) != chk["paragraph"]:
                problems.append(f"{cid}: shown claim does not match run output")
            if row[c_lab - 1] in (None, ""):
                problems.append(f"{cid}: support left empty")
            sups.append(row[c_lab - 1])
        for c_doc, c_lab in REL:
            if row[c_doc - 1] and row[c_lab - 1]:
                cite = str(row[c_doc - 1]).split("(")[0].strip()
                d_id = by_cite.get(cite)
                if d_id is None:
                    problems.append(f"{code}: decision not found: {cite}")
                    continue
                prev = rel_lab.setdefault(info["scenario"], {}).setdefault(d_id, row[c_lab - 1])
                if prev != row[c_lab - 1]:
                    problems.append(f"{code}: {d_id} labelled {prev} and {row[c_lab - 1]}")
        if row[C_NOTE - 1]:
            notes.append({"code": code, "scenario": info["scenario"], "variant": info["variant"], "note": row[C_NOTE - 1]})
        rows[code] = {"hold": row[C_HOLD - 1], "sups": sups}

    per_answer, rel_missing, rel_stage1 = {}, [], 0
    for code, info in key["answers"].items():
        l = rows.get(code)
        if l is None:
            problems.append(f"{code}: row missing")
            continue
        sid, v = info["scenario"], info["variant"]
        rec, sc = recs[(sid, v)]
        nc, nv = len(rec["claims"]), sum(c["valid"] for c in sc["claims_checked"])
        sups = [s for s in l["sups"] if s]
        cond = mean([float(s == "Destekliyor") for s in sups])
        p5 = p5l = None
        top5 = key["relevance_by_answer"].get(code, [])
        if top5:
            labs = []
            for d_id in top5:
                lab = rel_lab.get(sid, {}).get(d_id)
                if lab is None and d_id in approved(scen[sid]):
                    lab, rel_stage1 = "İlgili", rel_stage1 + 1
                if lab is None:
                    rel_missing.append(f"{code}:{d_id}")
                labs.append(lab)
            p5 = sum(x == "İlgili" for x in labs) / len(labs)
            p5l = sum(x in ("İlgili", "Kısmen ilgili") for x in labs) / len(labs)
        per_answer[code] = {
            "scenario": sid, "variant": v, "n_claims": nc, "n_valid": nv, "sups": sups, "cond": cond,
            "overall": (nv / nc * (cond or 0.0)) if nc else None,
            "hold": l["hold"], "hold_ok": None if l["hold"] not in ("Doğru", "Hatalı") else float(l["hold"] == "Doğru"),
            "p5": p5, "p5_lenient": p5l}

    out = {}
    for v in VARIANTS:
        rs = [r for r in per_answer.values() if r["variant"] == v]
        labs = [s for r in rs for s in r["sups"]]
        nc, nv = sum(r["n_claims"] for r in rs), sum(r["n_valid"] for r in rs)
        share = lambda x: (sum(s == x for s in labs) / len(labs)) if labs else None
        cond = share("Destekliyor")
        out[v] = {"answers": len(rs), "reviewed": len(labs), "answers_reviewed": sum(bool(r["sups"]) for r in rs),
                  "claims_all": nc, "claims_valid": nv,
                  "support_conditional": cond,
                  "support_overall": (nv / nc * cond) if nc and cond is not None else (0.0 if nc else None),
                  "partial_share": share("Kısmen"), "unsupported_share": share("Desteklemiyor"),
                  "contradicts_share": share("Çelişiyor"),
                  "holding_correct": mean([r["hold_ok"] for r in rs]),
                  "holding_judged": sum(r["hold_ok"] is not None for r in rs),
                  "holding_na": sum(r["hold"] == "—" for r in rs),
                  "relevance_p5": mean([r["p5"] for r in rs]),
                  "relevance_p5_lenient": mean([r["p5_lenient"] for r in rs])}

    def paired(metric, base):
        by = {}
        for r in per_answer.values():
            by.setdefault(r["scenario"], {})[r["variant"]] = r[metric]
        return boot([x["B3"] - x[base] for x in by.values() if x.get("B3") is not None and x.get(base) is not None])

    out["contrasts"] = {f"B3 - {b}": {m: paired(m, b) for m in ("overall", "hold_ok", "p5")}
                        for b in ("B2", "B2-extra")}
    out["relevance_labels"] = sum(len(x) for x in rel_lab.values())
    out["relevance_from_stage1"], out["relevance_missing"] = rel_stage1, rel_missing
    out["problems"], out["notes"], out["per_answer"] = problems, notes, per_answer
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1))

    f = lambda x: "—" if x is None else f"{100 * x:.1f}"
    for v in VARIANTS:
        o = out[v]
        print(f"{v:9} claims {o['reviewed']:2} (answers {o['answers_reviewed']:2})  overall {f(o['support_overall'])}  "
              f"cond {f(o['support_conditional'])}  partial {f(o['partial_share'])}  contra {f(o['contradicts_share'])}  "
              f"holding {f(o['holding_correct'])} (n={o['holding_judged']}, na={o['holding_na']})  "
              f"P@5 {f(o['relevance_p5'])} / {f(o['relevance_p5_lenient'])}")
    print(json.dumps(out["contrasts"], indent=1))
    print(f"relevance labels {out['relevance_labels']}, from stage 1 {rel_stage1}, missing {len(rel_missing)}")
    print(f"problems ({len(problems)}):", *problems[:20], sep="\n  ")
    print(f"notes: {len(notes)}; wrote {a.out}")


if __name__ == "__main__":
    main()
