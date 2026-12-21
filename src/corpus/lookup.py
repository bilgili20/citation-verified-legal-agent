"""Corpus access shared by tools, verifier and evaluation.

Paragraph numbers are 1-based everywhere the agent or a reviewer sees them
(same as the reviewer HTML and eval/setB.jsonl). Index files store 0-based numbers.
"""
import re
from functools import lru_cache
from pathlib import Path

import pandas as pd

from src.corpus.sections import label_paragraphs, outcome
from src.textutil import norm_ws, split_paragraphs, tr_lower

CORPUS = Path("data/corpus/corpus.parquet")
SECTION_TR = {
    "yargitay_gerekce": "Yargıtay gerekçesi", "ilk_derece": "İlk derece mahkemesi kararı",
    "bam": "Bölge Adliye Mahkemesi kararı", "alt_mahkeme_aktarimi": "Alt mahkeme görüşü (Yargıtay'ın aktarımı)",
    "davaci_iddia": "Davacı iddiası", "davali_savunma": "Davalı savunması", "karsi_oy": "Karşı oy",
    "sonuc": "Sonuç", "temyiz": "Temyiz", "header": "Başlık", "bilinmiyor": "Belirlenemedi",
}
CHAMBERS = ["9HD", "22HD", "7HD", "HGK"]


@lru_cache(maxsize=1)
def corpus() -> pd.DataFrame:
    return pd.read_parquet(CORPUS).set_index("doc_id", drop=False)


@lru_cache(maxsize=1)
def _by_citation() -> dict:
    df = corpus()
    return {(r.chamber, r.esas_no, r.karar_no): r.doc_id for r in df.itertuples()}


@lru_cache(maxsize=1)
def _by_esas() -> dict:
    out = {}
    for r in corpus().itertuples():
        out.setdefault((r.chamber, r.esas_no), []).append(r.doc_id)
    return out


@lru_cache(maxsize=1)
def _by_karar() -> dict:
    out = {}
    for r in corpus().itertuples():
        out.setdefault((r.chamber, r.karar_no), []).append(r.doc_id)
    return out


@lru_cache(maxsize=6000)
def doc(doc_id: str) -> dict:
    r = corpus().loc[doc_id]
    paras = split_paragraphs(r.text)
    return {"doc_id": doc_id, "chamber": r.chamber, "esas_no": r.esas_no, "karar_no": r.karar_no,
            "karar_tarihi": r.karar_tarihi, "outcome": outcome(r.text),
            "paragraphs": paras, "sections": label_paragraphs(r.text)}


def cite(d: dict) -> str:
    return f"{d['chamber']} {d['esas_no']} E., {d['karar_no']} K., {d['karar_tarihi']}"


def norm_chamber(s: str) -> str:
    t = tr_lower(s or "").replace(" ", "")
    if "genel" in t or t.startswith("hgk"):
        return "HGK"
    m = re.search(r"(\d+)", t)
    return f"{m.group(1)}HD" if m else (s or "").strip()


def norm_no(s: str) -> str:
    m = re.search(r"(\d{4})\s*/\s*(\d+)", s or "")
    return f"{m.group(1)}/{int(m.group(2))}" if m else (s or "").strip()


def resolve(chamber: str, esas_no: str, karar_no: str) -> tuple[str, str | None]:
    """Identity check against the corpus.

    verified    chamber + esas + karar all match one decision
    mismatch    chamber + esas or chamber + karar exists, but the full citation does not
    unresolved  nothing in the corpus matches (not proof of fabrication)
    """
    ch, e, k = norm_chamber(chamber), norm_no(esas_no), norm_no(karar_no)
    d = _by_citation().get((ch, e, k))
    if d:
        return "verified", d
    near = _by_esas().get((ch, e)) or _by_karar().get((ch, k))
    if near:
        return "mismatch", near[0]
    return "unresolved", None


def key(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("…", " ")
    return norm_ws(tr_lower(s)).strip(" .\"'")
