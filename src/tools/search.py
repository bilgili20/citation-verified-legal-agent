"""search tool: BM25 over passages with metadata filters and per-decision diversity.

Hybrid (BM25 + embeddings, RRF) will plug in here once embeddings exist; the tool
signature stays the same.
"""
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from src.agent.state import AgentState
from src.index.bm25 import BM25
from src.tools.registry import Tool, register

INDEX_DIR = Path("data/index")
SNIPPET_CHARS = 500


@lru_cache(maxsize=1)
def _load(index_dir: str = str(INDEX_DIR)):
    passages = pd.read_parquet(Path(index_dir) / "passages.parquet")
    return passages, BM25.load(Path(index_dir) / "bm25")


def search_passages(query: str, k: int = 5, chamber: list[str] | None = None,
                    year_from: int | None = None, year_to: int | None = None,
                    sections: list[str] | None = None, per_doc: int = 2) -> list[dict]:
    passages, bm25 = _load()
    scores = bm25.scores(query)
    mask = scores > 0
    if chamber:
        mask &= passages["chamber"].isin(chamber).to_numpy()
    years = pd.to_numeric(passages["year"], errors="coerce").to_numpy()
    if year_from:
        mask &= years >= year_from
    if year_to:
        mask &= years <= year_to
    if sections:
        mask &= passages["section"].isin(sections).to_numpy()
    cand = np.flatnonzero(mask)
    order = cand[np.argsort(-scores[cand], kind="stable")]
    out, per = [], {}
    for i in order:
        r = passages.iloc[i]
        if per.get(r.doc_id, 0) >= per_doc:
            continue
        per[r.doc_id] = per.get(r.doc_id, 0) + 1
        out.append({"passage_id": r.passage_id, "doc_id": r.doc_id, "chamber": r.chamber,
                    "esas_no": r.esas_no, "karar_no": r.karar_no, "karar_tarihi": r.karar_tarihi,
                    "section": r.section, "outcome": r.outcome,
                    "paragraphs": [int(r.para_start), int(r.para_end)],
                    "score": round(float(scores[i]), 3), "text": r.text[:SNIPPET_CHARS]})
        if len(out) >= k:
            break
    return out


def _search(state: AgentState, query: str, k: int = 5, **filters) -> dict:
    results = search_passages(query, k=k, **filters)
    state.queries.append(query)
    for r in results:
        state.seen_passages[r["passage_id"]] = r
    return {"results": results}


def _cli():
    """python -m src.tools.search "imzalı bordro ihtirazi kayıt" [--k 5] [--all-sections]"""
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--all-sections", action="store_true",
                    help="include party claims, lower courts and dissents")
    a = ap.parse_args()
    secs = None if a.all_sections else ["yargitay_gerekce"]
    for r in search_passages(a.query, k=a.k, sections=secs):
        print(f"[{r['doc_id']}] {r['chamber']} {r['esas_no']} E. {r['karar_no']} K. {r['karar_tarihi']} "
              f"| {r['section']} | sonuç: {r['outcome']} | ¶{r['paragraphs'][0]}-{r['paragraphs'][1]} | {r['score']}")
        print("   ", r["text"], "\n")


SEARCH = register(Tool(
    name="search",
    description=("Search Yargıtay overtime decisions (passage level, keyword BM25). "
                 "Returns passages with citation, section label and decision outcome."),
    args_schema={
        "query": {"type": "string", "description": "Turkish keywords, e.g. 'imzalı bordro fazla mesai tanık'"},
        "k": {"type": "integer", "default": 5, "maximum": 10},
        "chamber": {"type": "array", "items": {"enum": ["9HD", "22HD", "7HD", "HGK"]}},
        "year_from": {"type": "integer"},
        "year_to": {"type": "integer"},
        "sections": {"type": "array", "items": {"type": "string"},
                     "description": "e.g. ['yargitay_gerekce'] to skip party claims and lower courts"},
    },
    fn=_search,
))


if __name__ == "__main__":
    _cli()
