"""Build Set A: decision-derived scenarios for automated source/quote auditing.

  python scripts/build_setA.py --n 100 --out eval/setA.jsonl

1. Sample decisions (seed 42, stratified by chamber) whose outcome is known and whose Yargıtay
   reasoning has substantive paragraphs; decisions used as Set B evidence are excluded.
2. The LLM writes a fictional fact pattern + question from the decision, with no names, numbers,
   dates or copied sentences, and picks the reasoning paragraph that answers the question.
3. Leakage check: any 8-gram shared between facts and the source decision -> regenerate (max 2 tries).
4. Gold: the source decision; acceptable alternatives = every corpus decision containing the gold
   paragraph's key sentence verbatim (same as Set B).
Same JSON layout as eval/setB.jsonl, so src.eval.metrics scores both.
"""
import argparse
import json
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import load_config  # noqa: E402
from src.corpus.lookup import corpus, doc, key  # noqa: E402
from src.llm.client import LLMClient, LLMError  # noqa: E402
from src.textutil import tr_lower  # noqa: E402

PROMPT = """Sen bir hukuk eğitimcisisin. Aşağıda bir Yargıtay kararı var. Bu karardan, bir hukuk araştırma
sistemini sınamak için KURGUSAL bir olay ve soru yaz. Yalnızca JSON döndür.

- "facts": 60-120 kelimelik kurgusal olay. Kararın uyuşmazlığını yansıtsın ama: kişi/şirket adı ("davacı",
  "işveren" de), şehir, tarih, esas/karar numarası, tutar YAZMA; karardan cümle KOPYALAMA, kendi cümlelerinle yaz.
  Olay ilk derece mahkemesinin kararıyla bitsin: temyizden, Yargıtay'dan ve onun vardığı sonuçtan SÖZ ETME.
- "question": Yargıtay'ın bu kararda çözdüğü hukuki meseleyi soran tek bir soru.
- "holding": Yargıtay'ın bu soruya verdiği cevabın bir cümlelik özeti.
- "gold_paragraph": cevabı en açık veren Yargıtay gerekçesi paragrafının numarası (aşağıdaki ¶ numaralarından)."""

SCHEMA = {"type": "object",
          "properties": {"facts": {"type": "string"}, "question": {"type": "string"},
                         "holding": {"type": "string"}, "gold_paragraph": {"type": "integer"}},
          "required": ["facts", "question", "holding", "gold_paragraph"], "additionalProperties": False}


_KEYED = None


def keyed():
    global _KEYED
    if _KEYED is None:
        _KEYED = list(zip(corpus().index, corpus()["text"].map(key)))
    return _KEYED


def ngrams(t, n=8):
    w = re.findall(r"\w+", tr_lower(t))
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def candidates(exclude: set) -> list[str]:
    out = []
    for d_id in corpus().index:
        if d_id in exclude:
            continue
        d = doc(d_id)
        if d["outcome"] == "bilinmiyor":
            continue
        g = [p for p, s in zip(d["paragraphs"], d["sections"]) if s == "yargitay_gerekce" and len(p) > 250]
        if len(g) >= 2 and sum(map(len, g)) < 9000:
            out.append(d_id)
    return out


def make(d_id: str, llm: LLMClient, idx: int) -> dict | None:
    d = doc(d_id)
    body = "\n".join(f"¶{i + 1} [{s}] {p}" for i, (p, s) in enumerate(zip(d["paragraphs"], d["sections"]))
                     if s in ("davaci_iddia", "davali_savunma", "ilk_derece", "yargitay_gerekce"))[:9000]
    src = ngrams(" ".join(d["paragraphs"]))
    for attempt in range(3):
        try:
            out = llm.chat([{"role": "system", "content": PROMPT},
                            {"role": "user", "content": f"KARARIN SONUCU: {d['outcome']}\n\n{body}"}],
                           schema=SCHEMA, seed=42 + attempt, max_tokens=700)
        except LLMError:
            continue
        gp = out["gold_paragraph"]
        if not (1 <= gp <= len(d["paragraphs"])) or d["sections"][gp - 1] != "yargitay_gerekce":
            continue
        leak = ngrams(out["facts"]) & src
        n_words = len(out["facts"].split())
        spoils = re.search(r"yargıtay|bozul|bozma|onan|temyiz", tr_lower(out["facts"]))
        named = re.search(r"\b(Ali|Ahmet|Mehmet|Ayşe|Fatma|Mustafa|Hasan|Hüseyin|Zeynep|Elif|Emre|Murat)\b", out["facts"])
        if leak or spoils or named or not 30 <= n_words <= 180 or re.search(r"\d{4}/\d+", out["facts"]):
            continue
        para = d["paragraphs"][gp - 1]
        sent = max(re.split(r"(?<=[.;])\s+", para), key=len)[:400]
        ks = key(sent)
        alts = [i for i, t in keyed() if ks in t]
        return {"id": f"A{idx:03d}", "family": "SA", "family_name": "Set A (karardan türetilmiş)", "split": "test",
                "type": "karardan", "source_doc": d_id, "facts": out["facts"], "question": out["question"],
                "expect_abstain": False, "generation_attempts": attempt + 1,
                "elements": [{"id": f"A{idx:03d}-E1", "text": out["holding"],
                              "evidence": [{"doc": d_id, "quote": sent, "paragraph": gp, "section": "yargitay_gerekce",
                                            "outcome": d["outcome"], "acceptable_doc_ids": alts or [d_id]}]}]}
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--out", type=Path, default=Path("eval/setA.jsonl"))
    ap.add_argument("--workers", type=int, default=12)
    a = ap.parse_args()
    setb = [json.loads(l) for l in Path("eval/setB.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    exclude = {ev["doc"] for s in setb for e in s["elements"] for ev in e["evidence"]}
    cand = candidates(exclude)
    by_ch = {}
    for d_id in cand:
        by_ch.setdefault(doc(d_id)["chamber"], []).append(d_id)
    rng = random.Random(42)
    for v in by_ch.values():
        rng.shuffle(v)
    # proportional to chamber size, oversampled 40% to absorb rejected generations
    total = sum(map(len, by_ch.values()))
    pool = []
    for ch, v in sorted(by_ch.items()):
        pool += v[: max(3, round(1.8 * a.n * len(v) / total))]
    rng.shuffle(pool)
    print(f"candidates {total}  by chamber { {k: len(v) for k, v in by_ch.items()} }  drawing from {len(pool)}")
    keyed()
    llm = LLMClient.from_config(load_config("b2")["llm"])
    with ThreadPoolExecutor(a.workers) as ex:
        res = list(ex.map(lambda t: make(t[1], llm, t[0] + 1), enumerate(pool)))
    ok = [r for r in res if r][: a.n]
    for i, r in enumerate(ok, 1):                      # renumber densely
        r["id"] = f"A{i:03d}"
        r["elements"][0]["id"] = f"A{i:03d}-E1"
    a.out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in ok) + "\n", encoding="utf-8")
    from collections import Counter
    print(f"generated {len(ok)} / tried {len(pool)}  rejected {sum(r is None for r in res)}")
    print("chambers:", Counter(doc(r["source_doc"])["chamber"] for r in ok))
    print("outcomes:", Counter(r["elements"][0]["evidence"][0]["outcome"] for r in ok))
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
