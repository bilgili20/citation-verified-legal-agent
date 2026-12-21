"""Agent memory: everything the agent has seen, decided and checked during one run."""
from dataclasses import asdict, dataclass, field


@dataclass
class Claim:
    text: str
    doc_id: str | None = None
    citation: dict = field(default_factory=dict)   # chamber, esas_no, karar_no, date as written
    quote: str = ""
    passage_id: str | None = None
    checks: dict = field(default_factory=dict)     # identity, quote_match, section, support


@dataclass
class AgentState:
    scenario: dict
    variant: str = ""
    answer: str = ""
    abstain: bool = False
    error: str | None = None
    queries: list[str] = field(default_factory=list)
    seen_passages: dict[str, dict] = field(default_factory=dict)   # passage_id -> passage
    read_docs: dict[str, list[int]] = field(default_factory=dict)  # doc_id -> paragraph numbers read
    claims: list[Claim] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)
    repair_round: int = 0
    repair_history: list[dict] = field(default_factory=list)
    trace: list[dict] = field(default_factory=list)
    usage: dict = field(default_factory=lambda: {"llm_calls": 0, "tool_calls": 0,
                                                  "tokens_in": 0, "tokens_out": 0, "seconds": 0.0})

    def log(self, kind: str, **data):
        self.trace.append({"step": len(self.trace), "kind": kind, **data})

    def to_dict(self) -> dict:
        return asdict(self)
