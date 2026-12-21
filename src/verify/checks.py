"""Citation checks. identity and quote are deterministic and are also used to score every
variant in evaluation; support is a structured LLM judgment used only inside B3.

identity  verified / mismatch / unresolved  (src.corpus.lookup.resolve)
quote     the quoted text must occur in the cited decision (exact after normalisation,
          else fuzzy partial ratio >= threshold on one paragraph); records ¶, section, outcome
support   supports / partial / insufficient / contradicts, given the paragraph, its section
          label and the decision outcome
"""
from pathlib import Path

from rapidfuzz import fuzz

from src.corpus.lookup import SECTION_TR, doc, key, resolve

SUPPORT_PROMPT = Path("configs/prompts/verifier_support.txt")
SUPPORT_SCHEMA = {
    "type": "object",
    "properties": {"label": {"type": "string", "enum": ["supports", "partial", "insufficient", "contradicts"]},
                   "reason": {"type": "string"}},
    "required": ["label", "reason"], "additionalProperties": False,
}


def identity(claim) -> dict:
    c = claim.citation or {}
    status, doc_id = resolve(c.get("chamber", ""), c.get("esas_no", ""), c.get("karar_no", ""))
    return {"identity": status, "resolved_doc": doc_id if status == "verified" else None,
            "near_doc": doc_id if status == "mismatch" else None}


def quote(claim, doc_id: str | None, threshold: float = 0.90) -> dict:
    if not doc_id:
        return {"quote_ok": False, "quote_score": 0.0, "reason": "kimlik doğrulanmadı"}
    q = key(claim.quote or "")
    if len(q) < 15:
        return {"quote_ok": False, "quote_score": 0.0, "reason": "alıntı yok ya da çok kısa"}
    d = doc(doc_id)
    best, best_i = 0.0, None
    for i, p in enumerate(d["paragraphs"]):
        pk = key(p)
        s = 100.0 if q in pk else fuzz.partial_ratio(q, pk) if len(pk) >= len(q) * 0.5 else 0.0
        if s > best:
            best, best_i = s, i
        if s == 100.0:
            break
    ok = best >= threshold * 100
    res = {"quote_ok": ok, "quote_score": round(best / 100, 3)}
    if best_i is not None:
        res.update({"paragraph": best_i + 1, "section": d["sections"][best_i], "outcome": d["outcome"]})
    if not ok:
        res["reason"] = "alıntı kararda bulunamadı"
    return res


def support(claim, doc_id: str, paragraph: int, llm, state=None, seed=None) -> dict:
    d = doc(doc_id)
    i = paragraph - 1
    ctx = " ".join(d["paragraphs"][max(0, i - 1): i + 2])
    user = (f"İDDİA: {claim.text}\n\n"
            f"KARAR: {d['chamber']} {d['esas_no']} E., {d['karar_no']} K. — kararın sonucu: {d['outcome']}\n"
            f"PARAGRAF ¶{paragraph} — bölüm: {SECTION_TR.get(d['sections'][i], d['sections'][i])}\n"
            f"\"{d['paragraphs'][i]}\"\n\nÇEVRE METİN (önceki/sonraki paragraf dahil): {ctx[:2500]}")
    out = llm.chat([{"role": "system", "content": SUPPORT_PROMPT.read_text(encoding="utf-8")},
                    {"role": "user", "content": user}], schema=SUPPORT_SCHEMA, state=state, seed=seed,
                   max_tokens=300)
    return {"support": out["label"], "support_reason": out["reason"]}


def check_claim(claim, cfg: dict, llm=None, state=None, seed=None) -> dict:
    """All checks for one claim; ok only if identity verified, quote found and paragraph supports it."""
    res = identity(claim)
    doc_id = res["resolved_doc"]
    res.update(quote(claim, doc_id, cfg["checker"]["quote_threshold"]))
    if llm is not None and res["quote_ok"]:
        res.update(support(claim, doc_id, res["paragraph"], llm, state, seed))
    res["ok"] = bool(res["identity"] == "verified" and res["quote_ok"] and res.get("support") == "supports")
    return res
