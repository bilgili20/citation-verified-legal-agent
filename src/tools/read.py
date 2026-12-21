"""read tool: numbered paragraphs of one decision, with section labels and outcome."""
from src.agent.state import AgentState
from src.corpus.lookup import SECTION_TR, cite, corpus, doc
from src.tools.registry import Tool, register

MAX_CHARS = 4000
SKIP = {"header", "temyiz"}


def read_decision(doc_id: str, para_from: int | None = None, para_to: int | None = None) -> dict:
    if doc_id not in corpus().index:
        return {"error": f"{doc_id} derlemde yok"}
    d = doc(doc_id)
    n = len(d["paragraphs"])
    lo, hi = max(1, para_from or 1), min(n, para_to or n)
    out, used = [], 0
    for i in range(lo - 1, hi):
        sec = d["sections"][i]
        if para_from is None and sec in SKIP:
            continue
        p = d["paragraphs"][i]
        if used + len(p) > MAX_CHARS:
            out.append({"truncated_at": i + 1, "note": "devamı için para_from kullan"})
            break
        out.append({"n": i + 1, "section": SECTION_TR.get(sec, sec), "text": p})
        used += len(p)
    return {"doc_id": doc_id, "citation": cite(d), "outcome": d["outcome"], "paragraphs": out}


def _read(state: AgentState, doc_id: str, para_from: int | None = None, para_to: int | None = None) -> dict:
    res = read_decision(doc_id, para_from, para_to)
    if "paragraphs" in res:
        state.read_docs.setdefault(doc_id, []).extend(p["n"] for p in res["paragraphs"] if "n" in p)
    return res


READ = register(Tool(
    name="read",
    description="Read one decision: numbered paragraphs with section labels and the decision outcome.",
    args_schema={"doc_id": {"type": "string"}, "para_from": {"type": "integer"}, "para_to": {"type": "integer"}},
    fn=_read,
))
