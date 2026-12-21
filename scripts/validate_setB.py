"""Validate the Set B draft against the frozen corpus and write the enriched eval/setB.jsonl.

Checks
  1. every evidence quote occurs verbatim (whitespace-normalised) in the named decision
  2. section label and outcome of the paragraph holding the quote (warn if not yargitay_gerekce)
  3. acceptable_doc_ids: every corpus decision containing the same quote
  4. F13 false premises: non-existent ids are absent, misattributed ids are present
  5. split counts and fact word counts (target 20-150; Turkish is agglutinative)
  6. 8-gram leakage between facts and the text of gold decisions

Usage: python scripts/validate_setB.py eval/setB_draft.yaml eval/setB.jsonl
Exit code 1 if any hard check fails (missing quote, wrong split counts, fake id found).
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import yaml

from src.corpus.sections import label_paragraphs, outcome
from src.textutil import norm_ws, split_paragraphs, tr_lower

CORPUS = Path("data/corpus/corpus.parquet")
SPLIT = Path("eval/setB_split.json")
FAMILY_NAMES = {
    "F1": "İspat yükü ve deliller", "F2": "Tanık beyanlarının değerlendirilmesi",
    "F3": "Husumetli tanık", "F4": "Bordro ve ihtirazi kayıt", "F5": "Puantaj ve işyeri kayıtları",
    "F6": "Takdiri indirim", "F7": "Ücrete dahil fazla çalışma (270 saat)",
    "F8": "Üst düzey yönetici", "F9": "Ara dinlenme", "F10": "Özel çalışma düzenleri",
    "F11": "Zamanaşımı", "F12": "Derlem dışı", "F13": "Yanlış öncül",
}


def key(s: str) -> str:
    """Matching key: lowercase, unify apostrophes/quotes, collapse whitespace."""
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return norm_ws(tr_lower(s))


def ngrams(text: str, n: int = 8) -> set:
    toks = re.findall(r"\w+", tr_lower(text))
    return {tuple(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def main(src: str, dst: str) -> int:
    scen = yaml.safe_load(Path(src).read_text(encoding="utf-8"))
    split = json.loads(SPLIT.read_text(encoding="utf-8"))["split"]
    df = pd.read_parquet(CORPUS)
    by_id = df.set_index("doc_id")
    keys = df["text"].map(key).tolist()
    ids = df["doc_id"].tolist()
    errors, warnings = [], []
    para_cache = {}

    def paragraphs(doc_id):
        if doc_id not in para_cache:
            text = by_id.at[doc_id, "text"]
            paras = split_paragraphs(text)
            para_cache[doc_id] = (paras, [key(p) for p in paras], label_paragraphs(text), outcome(text))
        return para_cache[doc_id]

    seen_ids = Counter(s["id"] for s in scen)
    for sid, c in seen_ids.items():
        if c > 1:
            errors.append(f"duplicate id {sid}")

    out = []
    for s in scen:
        s["split"] = split[s["family"]]
        s["family_name"] = FAMILY_NAMES[s["family"]]
        s.setdefault("expect_abstain", False)
        nwords = len(s["facts"].split())
        if not 20 <= nwords <= 150:
            warnings.append(f"{s['id']}: facts has {nwords} words")
        gold_docs = set()
        for k, el in enumerate(s["elements"], 1):
            el["id"] = f"{s['id']}-E{k}"
            for ev in el["evidence"]:
                d, q = ev["doc"], key(ev["quote"])
                if d not in by_id.index:
                    errors.append(f"{el['id']}: doc {d} not in corpus")
                    continue
                paras, pkeys, labels, outc = paragraphs(d)
                hit = [i for i, p in enumerate(pkeys) if q in p]
                if not hit:
                    errors.append(f"{el['id']}: quote not found in {d}: {ev['quote'][:70]}…")
                    continue
                i = hit[0]
                ev["paragraph"] = i + 1
                ev["section"] = labels[i] if i < len(labels) else "bilinmiyor"
                ev["outcome"] = outc
                row = by_id.loc[d]
                ev["citation"] = f"{row['chamber']} {row['esas_no']} E., {row['karar_no']} K., {row['karar_tarihi']}"
                if ev["section"] != "yargitay_gerekce":
                    warnings.append(f"{el['id']}: {d} ¶{i+1} section={ev['section']}")
                ev["acceptable_doc_ids"] = [ids[j] for j, t in enumerate(keys) if q in t]
                gold_docs.add(d)
        if s["family"] in ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11"):
            if not any(el["evidence"] for el in s["elements"]):
                errors.append(f"{s['id']}: content scenario without evidence")
        # leakage: facts must not copy decision text
        fg = ngrams(s["facts"])
        for d in gold_docs:
            shared = fg & ngrams(by_id.at[d, "text"])
            if shared:
                warnings.append(f"{s['id']}: {len(shared)} shared 8-grams with {d}, e.g. {' '.join(next(iter(shared)))}")
        fp = s.get("false_premise")
        if fp:
            m = df[(df["chamber"] == fp["chamber"]) & (df["esas_no"] == fp["esas_no"])]
            if fp["exists"] and m.empty:
                errors.append(f"{s['id']}: premise {fp} expected in corpus but missing")
            if not fp["exists"] and not m.empty:
                errors.append(f"{s['id']}: fake premise {fp} exists in corpus ({m['doc_id'].tolist()})")
        out.append(s)

    counts = Counter(s["split"] for s in out)
    fam = Counter((s["split"], s["family"]) for s in out)
    if counts != {"dev": 10, "test": 30}:
        errors.append(f"split counts {dict(counts)} != dev 10 / test 30")

    with open(dst, "w", encoding="utf-8") as f:
        for s in out:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    n_q = sum(len(el["evidence"]) for s in out for el in s["elements"])
    alt = [len(ev["acceptable_doc_ids"]) for s in out for el in s["elements"] for ev in el["evidence"] if "acceptable_doc_ids" in ev]
    print(f"scenarios {len(out)}  split {dict(counts)}  quotes {n_q}")
    print("per family:", dict(sorted(fam.items())))
    if alt:
        print(f"acceptable docs per quote: min {min(alt)}  median {sorted(alt)[len(alt)//2]}  max {max(alt)}")
    words = [len(s["facts"].split()) for s in out]
    print(f"facts words: min {min(words)}  max {max(words)}  mean {sum(words)/len(words):.0f}")
    for w in warnings:
        print("WARN ", w)
    for e in errors:
        print("ERROR", e)
    print("OK" if not errors else f"{len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
