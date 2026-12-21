"""Write LaTeX tables for the paper from results/*.json.

  python scripts/make_tables.py            -> paper/tables/{setb,contrasts,seta,cost,expert}.tex
"""
import json
from pathlib import Path

R, T = Path("results"), Path("paper/tables")
V = ["B1", "B2", "B2-extra", "B3"]
VN = {"B1": "B1", "B2": "B2", "B2-extra": "B2-extra", "B3": "B3"}


def pct(x):
    return "--" if not x else f"{100 * x['mean']:.1f} \\scriptsize[{100 * x['lo']:.1f}, {100 * x['hi']:.1f}]"


def num(x, d=1):
    return "--" if not x else f"{x['mean']:.{d}f}"


def main_table(res, caption, label, rows):
    s = res["summary"]
    vs = [v for v in V if v in s]
    out = ["\\begin{table*}[t]\\centering", f"\\caption{{{caption}}}\\label{{{label}}}",
           "\\begin{tabular}{l" + "c" * len(vs) + "}\\toprule",
           "Metric (\\%) & " + " & ".join(VN[v] for v in vs) + "\\\\\\midrule"]
    for key, name in rows:
        out.append(f"{name} & " + " & ".join(pct(s[v].get(key)) for v in vs) + "\\\\")
    out.append("\\midrule")
    rows_by = res["rows"]

    def pooled(v, f):
        rs = [r for r in rows_by[v] if r["family"] != "F12"]
        return f(rs)
    zero = lambda rs: 100 * sum(r["n_claims"] == 0 for r in rs) / len(rs)
    claimv = lambda rs: (100 * sum(c["valid"] for r in rs for c in r["claims_checked"])
                         / max(1, sum(len(r["claims_checked"]) for r in rs)))
    out.append("Answers without claims & " + " & ".join(f"{pooled(v, zero):.1f}" for v in vs) + "\\\\")
    out.append("Valid claims (claim level, pooled) & " + " & ".join(f"{pooled(v, claimv):.1f}" for v in vs) + "\\\\")
    out.append("Claims per answer & " + " & ".join(num(s[v]["n_claims"]) for v in vs) + "\\\\")
    out += ["\\bottomrule\\end{tabular}", "\\end{table*}"]
    return "\n".join(out)


ROWS = [("identity_verified", "Identity verified"), ("identity_mismatch", "Identity mismatch"),
        ("identity_unresolved", "Identity unresolved"), ("quote_ok", "Quotation accurate"),
        ("gerekce", "Quote from Yargıtay reasoning"), ("cit_precision", "Citation precision (valid / claims)"),
        ("coverage", "Required-element coverage (citation-based)")]


def contrasts(res):
    c = res["contrasts"]
    ms = [("identity_verified", "Identity"), ("quote_ok", "Quotation"), ("gerekce", "Reasoning quote"),
          ("coverage", "Coverage")]
    out = ["\\begin{table}[t]\\centering", "\\caption{Paired differences on Set B test (percentage points, 95\\% "
           "bootstrap CI over 30 scenarios; runs kept together).}\\label{tab:contrasts}",
           "\\resizebox{\\columnwidth}{!}{\\begin{tabular}{l" + "c" * len(ms) + "}\\toprule",
           "Contrast & " + " & ".join(n for _, n in ms) + "\\\\\\midrule"]
    for name in ["B3 - B2", "B3 - B2-extra", "B2-extra - B2", "B2 - B1"]:
        if name in c:
            cells = []
            for k, _ in ms:
                x = c[name].get(k)
                cells.append("--" if not x else f"{100 * x['diff']:+.1f} [{100 * x['lo']:+.1f}, {100 * x['hi']:+.1f}]")
            out.append(name.replace(" - ", " $-$ ") + " & " + " & ".join(cells) + "\\\\")
    out += ["\\bottomrule\\end{tabular}}", "\\end{table}"]
    return "\n".join(out)


def cost(res):
    s = res["summary"]
    vs = [v for v in V if v in s]
    rows = [("llm_calls", "LLM calls", 1), ("tool_calls", "Tool calls", 1), ("tokens_in", "Input tokens (k)", 1),
            ("seconds", "Latency (s)", 1), ("cost_usd", "Cost (US\\$ $\\times 10^{-3}$)", 2)]
    out = ["\\begin{table}[t]\\centering", "\\caption{Mean usage per answer on Set B test.}\\label{tab:cost}",
           "\\begin{tabular}{l" + "c" * len(vs) + "}\\toprule", " & " + " & ".join(vs) + "\\\\\\midrule"]
    for k, n, d in rows:
        scale = 1e-3 if k == "tokens_in" else 1e3 if k == "cost_usd" else 1
        out.append(n + " & " + " & ".join(f"{s[v][k]['mean'] * scale:.{d}f}" for v in vs) + "\\\\")
    abst = " & ".join(pct(s[v].get("abstain_ok")).split(" ")[0] for v in vs)
    out.append("Out-of-corpus abstention (\\%) & " + abst + "\\\\")
    out += ["\\bottomrule\\end{tabular}", "\\end{table}"]
    return "\n".join(out)


def expert(e):
    vs = [v for v in V if v in e]
    f = lambda x: "--" if x is None else f"{100 * x:.1f}"
    rows = [("support_overall", "Supported, all claims$^a$"), ("support_conditional", "Supported, reviewed claims"),
            ("partial_share", "Partially supported, reviewed"), ("contradicts_share", "Contradicted, reviewed"),
            ("relevance_p5", "Relevant among top-5 decisions"),
            ("relevance_p5_lenient", "Relevant or partly relevant, top 5")]
    out = ["\\begin{table}[t]\\centering", "\\caption{Blind legal review of the prespecified run on the 30 Set B test "
           "scenarios (\\%). $^a$Claims failing the identity or quotation check count as unsupported. "
           "$^b$Answers that state no holding are marked not applicable.}\\label{tab:expert}",
           "\\resizebox{\\columnwidth}{!}{\\begin{tabular}{l" + "c" * len(vs) + "}\\toprule",
           " & " + " & ".join(vs) + "\\\\\\midrule"]
    for k, n in rows:
        out.append(n + " & " + " & ".join(f(e[v].get(k)) for v in vs) + "\\\\")
    out.append("Holding correct$^b$ (judged $n$) & " + " & ".join(
        f"{f(e[v]['holding_correct'])} ({e[v]['holding_judged']})" for v in vs) + "\\\\")
    out.append("Claims reviewed & " + " & ".join(str(e[v]["reviewed"]) for v in vs) + "\\\\")
    out += ["\\bottomrule\\end{tabular}}", "\\end{table}"]
    return "\n".join(out)


def main():
    T.mkdir(parents=True, exist_ok=True)
    b = json.loads((R / "setB_test.json").read_text())
    (T / "setb.tex").write_text(main_table(b, "Automatic citation metrics on Set B test (30 scenarios $\\times$ 3 runs; "
                                              "mean over scenarios, 95\\% bootstrap CI). F12 out-of-corpus scenarios are "
                                              "excluded from citation metrics.", "tab:setb", ROWS))
    (T / "contrasts.tex").write_text(contrasts(b))
    (T / "cost.tex").write_text(cost(b))
    if (R / "setA.json").exists():
        a = json.loads((R / "setA.json").read_text())
        rows = ROWS[:-1] + [("coverage", "Source decision cited (or verbatim equivalent)")]
        (T / "seta.tex").write_text(main_table(a, "Automatic metrics on Set A (100 decision-derived scenarios, 1 run).",
                                               "tab:seta", rows))
    if (R / "expert.json").exists():
        (T / "expert.tex").write_text(expert(json.loads((R / "expert.json").read_text())))
    print("tables:", sorted(p.name for p in T.glob("*.tex")))


if __name__ == "__main__":
    main()
