"""Agent control flow (Figure 1 of the proposal). The four variants differ only by config flags.

  B1        retrieval=false, verify=false
  B2        retrieval=true,  verify=false
  B3        retrieval=true,  verify=true   (bounded repair, max_repair_rounds)
  B2-extra  retrieval=true,  verify=false, extra_research_pass=true

Phases:
  research  PLANNER picks one JSON action per step (search / read / finish); TOOLS run it
  draft     DRAFTER writes <= max_claims claims, each with a citation and a verbatim quote
  verify    VERIFIER checks identity, quote and support for every claim (B3 only)
  repair    failed checks are fed back; the agent re-researches and revises (B3 only)
  report    final answer; B3 drops claims still failing after the last round and lists them
"""
import json
from pathlib import Path

from src.agent.state import AgentState, Claim
from src.corpus.lookup import SECTION_TR, cite, doc
from src.tools import read as _read_tool  # noqa: F401  (registers "read")
from src.tools import search as _search_tool  # noqa: F401  (registers "search")
from src.tools.registry import REGISTRY
from src.verify.checks import check_claim

PROMPTS = Path("configs/prompts")
EVIDENCE_CHARS = 14000

ACTION_SCHEMA = {
    "type": "object",
    "properties": {"thought": {"type": "string"},
                   "action": {"type": "string", "enum": ["search", "read", "finish"]},
                   "query": {"type": "string"}, "doc_id": {"type": "string"}},
    "required": ["thought", "action", "query", "doc_id"], "additionalProperties": False,
}


def _draft_schema(max_claims: int) -> dict:
    claim = {"type": "object",
             "properties": {k: {"type": "string"} for k in ("text", "chamber", "esas_no", "karar_no", "doc_id", "quote")},
             "required": ["text", "chamber", "esas_no", "karar_no", "doc_id", "quote"], "additionalProperties": False}
    return {"type": "object",
            "properties": {"answer": {"type": "string"}, "abstain": {"type": "boolean"},
                           "claims": {"type": "array", "items": claim, "maxItems": max_claims}},
            "required": ["answer", "abstain", "claims"], "additionalProperties": False}


def _prompt(name: str) -> str:
    return (PROMPTS / f"{name}.txt").read_text(encoding="utf-8")


def _case(state: AgentState) -> str:
    s = state.scenario
    return f"OLAY:\n{s['facts']}\n\nSORU: {s['question']}"


def _fmt_search(res: dict) -> str:
    if not res["results"]:
        return "Sonuç yok."
    lines = []
    for r in res["results"]:
        a, b = r["paragraphs"]
        lines.append(f"[{r['doc_id']}] {r['chamber']} {r['esas_no']} E., {r['karar_no']} K., {r['karar_tarihi']} | "
                     f"bölüm: {SECTION_TR.get(r['section'], r['section'])} | kararın sonucu: {r['outcome']} | "
                     f"¶{a + 1}{'' if a == b else f'-{b + 1}'}\n{r['text']}")
    return "\n\n".join(lines)


def _fmt_read(res: dict) -> str:
    if "error" in res:
        return res["error"]
    body = []
    for p in res["paragraphs"]:
        body.append(f"¶{p['n']} [{p['section']}] {p['text']}" if "n" in p else f"(¶{p['truncated_at']}'den sonrası kesildi)")
    return f"[{res['doc_id']}] {res['citation']} | kararın sonucu: {res['outcome']}\n" + "\n".join(body)


def over_budget(state: AgentState, cfg: dict) -> bool:
    b = cfg["budget"]
    return state.usage["llm_calls"] >= b["max_llm_calls"] or state.usage["tool_calls"] >= b["max_tool_calls"]


def research(state: AgentState, cfg: dict, llm, max_steps: int, instructions: str = "") -> None:
    msgs = [{"role": "system", "content": _prompt("planner")},
            {"role": "user", "content": _case(state) + (f"\n\n{instructions}" if instructions else "")}]
    for _ in range(max_steps):
        if over_budget(state, cfg):
            state.log("budget_stop")
            break
        act = llm.chat(msgs, schema=ACTION_SCHEMA, state=state, seed=cfg.get("run_seed"), max_tokens=300)
        state.log("action", **act)
        if act["action"] == "finish":
            break
        state.usage["tool_calls"] += 1
        if act["action"] == "search":
            q = act["query"].strip()
            if not q:
                obs = "Boş sorgu."
            else:
                obs = _fmt_search(REGISTRY["search"](state, query=q, k=cfg["agent"]["search_k"],
                                                     per_doc=cfg["agent"]["per_doc"]))
        else:
            obs = _fmt_read(REGISTRY["read"](state, doc_id=act["doc_id"].strip()))
        state.log("observation", tool=act["action"], chars=len(obs))
        msgs += [{"role": "assistant", "content": json.dumps(act, ensure_ascii=False)},
                 {"role": "user", "content": f"GÖZLEM:\n{obs}\n\nSıradaki eylem?"}]


def _evidence(state: AgentState) -> str:
    """Everything the agent has seen: read paragraphs first, then search snippets not already covered."""
    parts, used, covered = [], 0, set()
    for d_id, nums in state.read_docs.items():
        d = doc(d_id)
        ps = []
        for n in dict.fromkeys(nums):
            covered.add((d_id, n))
            sec = d["sections"][n - 1]
            if sec in ("header", "temyiz"):
                continue
            ps.append(f"¶{n} [{SECTION_TR.get(sec, sec)}] {d['paragraphs'][n - 1]}")
        parts.append(f"[{d_id}] {cite(d)} | kararın sonucu: {d['outcome']}\n" + "\n".join(ps))
    for p in sorted(state.seen_passages.values(), key=lambda r: -r["score"]):
        a = p["paragraphs"][0] + 1
        if (p["doc_id"], a) in covered:
            continue
        parts.append(f"[{p['doc_id']}] {p['chamber']} {p['esas_no']} E., {p['karar_no']} K., {p['karar_tarihi']} | "
                     f"kararın sonucu: {p['outcome']}\n¶{a} [{SECTION_TR.get(p['section'], p['section'])}] {p['text']}")
    out = []
    for part in parts:
        if used + len(part) > EVIDENCE_CHARS:
            break
        out.append(part)
        used += len(part)
    return "\n\n".join(out)


def _claims_json(state: AgentState) -> str:
    return json.dumps([{"text": c.text, **c.citation, "doc_id": c.doc_id or "", "quote": c.quote,
                        **({"denetim": c.checks.get("feedback")} if c.checks.get("feedback") else {})}
                       for c in state.claims], ensure_ascii=False, indent=1)


def draft(state: AgentState, cfg: dict, llm, revise_note: str = "") -> None:
    ctx = _case(state)
    if cfg["retrieval"]:
        ev = _evidence(state)
        ctx += f"\n\nKANIT (derlemden bulduğun pasajlar):\n{ev if ev else 'Hiç kanıt bulunamadı.'}"
    else:
        ctx += "\n\nDerleme erişimin yok; yalnızca kendi bilgine dayan."
    if revise_note:
        ctx += f"\n\nÖNCEKİ TASLAK:\nCevap: {state.answer}\nİddialar:\n{_claims_json(state)}\n\n{revise_note}"
    out = llm.chat([{"role": "system", "content": _prompt("drafter")}, {"role": "user", "content": ctx}],
                   schema=_draft_schema(cfg["agent"]["max_claims"]), state=state, seed=cfg.get("run_seed"),
                   max_tokens=cfg["llm"]["max_tokens"])
    state.answer, state.abstain = out["answer"], bool(out["abstain"])
    state.claims = [Claim(text=c["text"], doc_id=c["doc_id"] or None, quote=c["quote"],
                          citation={k: c[k] for k in ("chamber", "esas_no", "karar_no")})
                    for c in out["claims"][: cfg["agent"]["max_claims"]]]
    state.log("draft", revise=bool(revise_note), n_claims=len(state.claims), abstain=state.abstain)


def _feedback(res: dict) -> str | None:
    if res["ok"]:
        return None
    if res["identity"] == "unresolved":
        return "künye derlemde bulunamadı"
    if res["identity"] == "mismatch":
        return "künye derlemdeki bir kararla tam eşleşmiyor (esas/karar numarası yanlış olabilir)"
    if not res["quote_ok"]:
        return "alıntı gösterilen kararda geçmiyor"
    sec = SECTION_TR.get(res.get("section", ""), res.get("section", ""))
    return f"paragraf iddiayı desteklemiyor ({res.get('support')}; bölüm: {sec}): {res.get('support_reason', '')}"


def verify(state: AgentState, cfg: dict, llm) -> None:
    for c in state.claims:
        if c.checks.get("ok"):
            continue
        c.checks = check_claim(c, cfg, llm, state, cfg.get("run_seed"))
        c.checks["feedback"] = _feedback(c.checks)
    state.log("verify", round=state.repair_round, ok=[c.checks["ok"] for c in state.claims])


def all_pass(state: AgentState) -> bool:
    return all(c.checks.get("ok") for c in state.claims)


def repair(state: AgentState, cfg: dict, llm) -> None:
    failed = [{"iddia": c.text, "sorun": c.checks["feedback"]} for c in state.claims if not c.checks.get("ok")]
    state.repair_history.append({"round": state.repair_round, "failed": failed})
    note = _prompt("repair") + "\n\nSORUNLU İDDİALAR:\n" + json.dumps(failed, ensure_ascii=False, indent=1)
    research(state, cfg, llm, cfg["agent"]["repair_steps"], instructions=note)
    passed = {c.text for c in state.claims if c.checks.get("ok")}
    old = {c.text: c.checks for c in state.claims}
    draft(state, cfg, llm, revise_note=note)
    for c in state.claims:                     # keep results for unchanged passing claims
        if c.text in passed:
            c.checks = old[c.text]


def report(state: AgentState, cfg: dict) -> AgentState:
    if cfg["verify"]:
        kept = [c for c in state.claims if c.checks.get("ok")]
        state.unresolved = [f"{c.text} — {c.checks.get('feedback')}" for c in state.claims if not c.checks.get("ok")]
        state.claims = kept
    state.log("report", n_claims=len(state.claims), n_unresolved=len(state.unresolved))
    return state


def run(scenario: dict, cfg: dict, llm) -> AgentState:
    state = AgentState(scenario=scenario, variant=cfg["name"])
    try:
        if cfg["retrieval"]:
            research(state, cfg, llm, cfg["agent"]["max_steps"])
        draft(state, cfg, llm)
        if cfg["extra_research_pass"]:
            research(state, cfg, llm, cfg["agent"]["extra_pass_steps"], instructions=_prompt("extra_pass"))
            draft(state, cfg, llm, revise_note=_prompt("extra_pass"))
        if cfg["verify"]:
            while True:
                verify(state, cfg, llm)
                if all_pass(state) or state.repair_round >= cfg["checker"]["max_repair_rounds"]:
                    break
                repair(state, cfg, llm)
                state.repair_round += 1
        return report(state, cfg)
    except Exception as e:                     # technical failure: recorded, counted in evaluation
        state.error = f"{type(e).__name__}: {e}"[:500]
        state.log("error", message=state.error)
        return state
