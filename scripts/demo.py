"""Live, readable demo of one agent run (for presentations / the video).

  PYTHONPATH=. python scripts/demo.py --id B14            # B3 on one Set B scenario, seed of run 0
  PYTHONPATH=. python scripts/demo.py --id B18 --variant b2 --no-pause
  PYTHONPATH=. python scripts/demo.py --id B14 --en       # English labels; agent output stays Turkish
  PYTHONPATH=. python scripts/demo.py --replay demo/B14_recorded.json --en   # saved run, shown at once

Prints the scenario, every search / read, each draft with its claims, the identity / quotation / support
checks of every claim, the repair rounds and the final answer. Afterwards the cited decisions are written
to demo/out/ with the quoted paragraph highlighted and the first one is opened in the browser.
The agent code is not modified: the demo only wraps AgentState.log to print events as they happen.
"""
import argparse
import json
import subprocess
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import src.agent.loop as loop  # noqa: E402
from export_decisions import render  # noqa: E402
from src.agent.state import AgentState  # noqa: E402
from src.config import load_config  # noqa: E402
from src.corpus.lookup import SECTION_TR, cite, corpus, doc  # noqa: E402
from src.llm.client import LLMClient  # noqa: E402

B, DIM, R, G, Y, C, M, X = "\033[1m", "\033[2m", "\033[31m", "\033[32m", "\033[33m", "\033[36m", "\033[35m", "\033[0m"
W = 100
PAUSE = True
EN = False   # --en: English labels for the on-screen frame (agent output and decisions stay Turkish)
LABELS = {
    "ONARIM TURU": "REPAIR ROUND", "denetimden geçemeyen iddialar ajana geri bildirildi": "failed claims fed back to the agent",
    "sorun": "problem", "Arama": "Search", "Karar okunuyor": "Reading decision", "Araştırma tamam": "Research done",
    "DÜZELTİLMİŞ TASLAK": "REVISED DRAFT", "TASLAK CEVAP": "DRAFT ANSWER", "İddia": "Claim", "atıf": "citation",
    "alıntı": "quote", "DENETİM": "CHECK", "künye · alıntı · destek": "identity · quote · support",
    "künye": "identity", "destek": "support", "GEÇTİ": "PASS", "KALDI": "FAIL", "SON CEVAP": "FINAL ANSWER",
    "sonuç": "outcome", "Doğrulanamadığı için cevaptan çıkarıldı": "Removed from the answer (could not be verified)",
    "OLAY": "SCENARIO", "varyant": "variant", "Soru": "Question", "ajanı başlat": "start the agent", "Hata": "Error",
    "model çağrısı": "model calls", "araç çağrısı": "tool calls", "sn": "s",
    "Atıf yapılan kararlar (alıntılanan paragraf sarı)": "Cited decisions (quoted paragraph in yellow)",
    "ilk kararı tarayıcıda aç": "open the first decision in the browser",
    "bozma": "reversed", "onama": "affirmed", "kısmen bozma": "partly reversed",
    "Yargıtay gerekçesi": "Court of Cassation reasoning", "İlk derece mahkemesi kararı": "First-instance decision",
    "Bölge Adliye Mahkemesi kararı": "Regional appeal court decision",
    "Alt mahkeme görüşü (Yargıtay'ın aktarımı)": "Lower court view (as summarised by the Court)",
    "Davacı iddiası": "Plaintiff's claim", "Davalı savunması": "Defendant's defence", "Karşı oy": "Dissent",
    "Sonuç": "Operative part", "Temyiz": "Appeal", "Başlık": "Header", "Belirlenemedi": "Unknown",
    "künye derlemde bulunamadı": "citation not found in the corpus",
    "künye derlemdeki bir kararla tam eşleşmiyor (esas/karar numarası yanlış olabilir)":
        "citation does not exactly match a decision in the corpus (docket numbers may be wrong)",
    "alıntı gösterilen kararda geçmiyor": "quote does not occur in the cited decision",
    "kayıtlı koşu": "recorded run", "DENETİM TURLARI": "CHECK ROUNDS", "Taslak": "Draft", "iddia": "claims",
    "geçti": "pass", "kaldı": "fail", "hepsi geçti": "all pass", "Onarım turu": "Repair round",
    "arama": "searches", "karar okundu": "decisions read", "maliyet": "cost",
}


def t(s):
    return LABELS.get(s, s) if EN else s


def sec_label(code):
    return t(SECTION_TR.get(code, code))


def fb(s):  # translate the fixed part of the checker feedback; the model's reason stays Turkish
    if not EN or not s:
        return s
    if " — " in s:                                    # "<claim> — <feedback>" in state.unresolved
        claim, f = s.rsplit(" — ", 1)
        return f"{claim} — {fb(f)}"
    if s.startswith("paragraf iddiayı desteklemiyor"):
        s = "paragraph does not support the claim" + s[len("paragraf iddiayı desteklemiyor"):].replace("bölüm:", "section:")
        for v in SECTION_TR.values():
            s = s.replace(v, t(v))
        return s
    return t(s)


def wrap(s, indent="   "):
    return textwrap.fill(" ".join(str(s).split()), W, initial_indent=indent, subsequent_indent=indent)


def head(s, col=C):
    print(f"\n{col}{B}{'─' * 3} {s} {'─' * max(0, W - len(s) - 5)}{X}")


def pause(msg):
    if PAUSE:
        input(f"\n{DIM}[Enter: {msg}]{X}")


def mark(ok):
    return f"{G}✓{X}" if ok else f"{R}✗{X}"


class DemoState(AgentState):
    def log(self, kind, **data):
        super().log(kind, **data)
        if not hasattr(self, "_seen"):
            self._seen, self._rounds = set(), 0
        if len(self.repair_history) > self._rounds:          # a repair round has started
            self._rounds = len(self.repair_history)
            head(f"{t('ONARIM TURU')} {self._rounds}: {t('denetimden geçemeyen iddialar ajana geri bildirildi')}", Y)
            for f in self.repair_history[-1]["failed"]:
                print(wrap(f"• {f['iddia']}"))
                print(f"     {R}{t('sorun')}: {fb(f['sorun'])}{X}")
        if kind == "action":
            if data["action"] == "search":
                print(f"\n {B}🔎 {t('Arama')}:{X} {data.get('query', '')}")
            elif data["action"] == "read":
                d_id = data.get("doc_id", "").strip()
                try:
                    print(f"\n {B}📖 {t('Karar okunuyor')}:{X} {cite(doc(d_id))}")
                except Exception:
                    print(f"\n {B}📖 {t('Karar okunuyor')}:{X} {d_id}")
            else:
                print(f"\n {B}✔ {t('Araştırma tamam')}{X}")
        elif kind == "observation" and data.get("tool") == "search":
            new = [p for pid, p in self.seen_passages.items() if pid not in self._seen]
            self._seen |= set(self.seen_passages)
            for p in new[:5]:
                sec = sec_label(p["section"])
                print(f"    {DIM}→ {p['chamber']} {p['esas_no']} E., {p['karar_no']} K. ({t(p['outcome'])}) "
                      f"¶{p['paragraphs'][0] + 1} [{sec}]{X}")
        elif kind == "draft":
            head(t("DÜZELTİLMİŞ TASLAK") if data.get("revise") else t("TASLAK CEVAP"), M)
            print(wrap(self.answer))
            for i, c in enumerate(self.claims, 1):
                ct = c.citation
                print(f"\n  {B}{t('İddia')} {i}:{X} " + wrap(c.text, "").strip())
                print(f"     {C}{t('atıf')}: {ct.get('chamber', '')} {ct.get('esas_no', '')} E., {ct.get('karar_no', '')} K.{X}")
                print(f"     {DIM}{t('alıntı')}: “{c.quote[:160]}{'…' if len(c.quote) > 160 else ''}”{X}")
        elif kind == "verify":
            head(f"{t('DENETİM')} {data['round'] + 1}: {t('künye · alıntı · destek')}", C)
            for i, c in enumerate(self.claims, 1):
                k = c.checks
                ident = k.get("identity")
                sup = k.get("support")
                sup_s = "—" if sup is None else (f"{G}{sup}{X}" if sup == "supports" else f"{R}{sup}{X}")
                sec = sec_label(k.get("section", "")) if k.get("quote_ok") else ""
                print(f"  {t('İddia')} {i}:  {t('künye')} {mark(ident == 'verified')} {DIM}{ident}{X}   "
                      f"{t('alıntı')} {mark(k.get('quote_ok'))} {DIM}{k.get('quote_score', 0):.2f}"
                      f"{' ¶' + str(k['paragraph']) + ' ' + sec if k.get('quote_ok') else ''}{X}   "
                      f"{t('destek')} {sup_s}   → {G + B + t('GEÇTİ') if k.get('ok') else R + B + t('KALDI')}{X}")
                if not k.get("ok") and k.get("feedback"):
                    print(f"     {R}{wrap(fb(k['feedback']), '').strip()}{X}")
        elif kind == "report":
            head(t("SON CEVAP"), G)
            print(wrap(self.answer))
            for i, c in enumerate(self.claims, 1):
                d = doc(c.checks["resolved_doc"]) if c.checks.get("resolved_doc") else None
                print(f"\n  {G}✓{X} {B}{t('İddia')} {i}:{X} " + wrap(c.text, "").strip())
                if d:
                    print(f"     {C}{cite(d)} · ¶{c.checks.get('paragraph')} "
                          f"[{sec_label(c.checks.get('section', ''))}] · {t('sonuç')}: {t(d['outcome'])}{X}")
            for u in self.unresolved:
                print(f"\n  {Y}⚠ {t('Doğrulanamadığı için cevaptan çıkarıldı')}:{X} " + wrap(fb(u), "").strip())


def write_pages(cited, open_first=True):
    """cited: (doc_id, paragraph) pairs. Writes highlighted decision pages to demo/out, opens the first."""
    out = Path("demo/out")
    out.mkdir(parents=True, exist_ok=True)
    by_doc, df = {}, corpus()
    for d_id, n in cited:
        if d_id and n and n not in by_doc.setdefault(d_id, []):
            by_doc[d_id].append(n)
    pages = []
    for d_id, ns in by_doc.items():
        html, _ = render(df.loc[d_id], [doc(d_id)["paragraphs"][n - 1][:200] for n in ns])
        html = html.replace("</body>", "<script>document.querySelector('mark')"
                                       "?.scrollIntoView({block:'center'})</script></body>")
        p = (out / f"{d_id}.html").resolve()
        p.write_text(html, encoding="utf-8")
        pages.append((cite(doc(d_id)), ", ".join(f"¶{n}" for n in ns), p))
    if pages:
        print(f"\n{t('Atıf yapılan kararlar (alıntılanan paragraf sarı)')}:")
        for title, n, p in pages:
            print(f"  {title} {n}  →  {p}")
        if open_first:
            pause(t("ilk kararı tarayıcıda aç"))
            subprocess.run(["open", str(pages[0][2])])


def replay(path, open_browser):
    """Show a saved run at once: question, every check round, the repairs and the final answer."""
    s = json.loads(Path(path).read_text(encoding="utf-8"))
    sc = s["scenario"]
    head(f"{t('OLAY')} {sc['id']}  ·  {s['variant']}  ·  {t('kayıtlı koşu')}", B)
    print(f"  {B}{t('Soru')}:{X} " + wrap(sc["question"], "").strip())
    acts = [x for x in s["trace"] if x["kind"] == "action"]
    u = s["usage"]
    print(f"  {DIM}{sum(x['action'] == 'search' for x in acts)} {t('arama')} · "
          f"{sum(x['action'] == 'read' for x in acts)} {t('karar okundu')} · {u['seconds']:.0f} {t('sn')} · "
          f"{t('maliyet')} ${u.get('cost_usd', 0):.4f}{X}")
    head(t("DENETİM TURLARI"), C)
    rounds = [x for x in s["trace"] if x["kind"] == "verify"]
    for r, v in enumerate(rounds):
        ok = v["ok"]
        marks = " ".join(mark(o) for o in ok)
        res = f"{G}{B}{t('hepsi geçti')}{X}" if all(ok) else \
              f"{sum(ok)} {t('geçti')}, {R}{len(ok) - sum(ok)} {t('kaldı')}{X}"
        pre = f"{Y}{t('Onarım turu')} {r} → {X}" if r else ""
        print(f"\n  {pre}{B}{t('Taslak')} {r + 1}:{X} {len(ok)} {t('iddia')}   {marks}   → {res}")
        if r < len(s["repair_history"]):
            for f in s["repair_history"][r]["failed"]:
                print(f"     {R}✗{X} " + textwrap.shorten(f["iddia"], 90, placeholder=" …"))
                print(f"       {R}{textwrap.shorten(fb(f['sorun']), 90, placeholder=' …')}{X}")
    head(t("SON CEVAP"), G)
    print(wrap(s["answer"]))
    for i, c in enumerate(s["claims"], 1):
        k = c["checks"]
        d = doc(k["resolved_doc"])
        print(f"\n  {G}✓{X} {B}{t('İddia')} {i}:{X} " + wrap(c["text"], "").strip())
        print(f"     {C}{cite(d)} · ¶{k['paragraph']} [{sec_label(k.get('section', ''))}] · "
              f"{t('sonuç')}: {t(d['outcome'])}{X}")
    for x in s["unresolved"]:
        print(f"\n  {Y}⚠ {t('Doğrulanamadığı için cevaptan çıkarıldı')}:{X} " + wrap(fb(x), "").strip())
    write_pages([(c["checks"].get("resolved_doc"), c["checks"].get("paragraph")) for c in s["claims"]], open_browser)


def main():
    global PAUSE, EN
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", default="B14")
    ap.add_argument("--scenarios", default="eval/setB.jsonl")
    ap.add_argument("--variant", default="b3", choices=["b1", "b2", "b3", "b2_extra"])
    ap.add_argument("--run", type=int, default=0, help="seed = cfg.seed + run (0 = the reviewed run)")
    ap.add_argument("--no-pause", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--en", action="store_true", help="English labels (for an English-speaking audience)")
    ap.add_argument("--replay", type=Path, help="show a saved run at once (e.g. demo/B14_recorded.json); no API call")
    a = ap.parse_args()
    PAUSE, EN = not a.no_pause, a.en
    if a.replay:
        PAUSE = False
        return replay(a.replay, not a.no_browser)

    scen = {s["id"]: s for s in map(json.loads, Path(a.scenarios).read_text(encoding="utf-8").splitlines()) if s}[a.id]
    cfg = load_config(a.variant)
    cfg["run_seed"] = cfg["seed"] + a.run
    llm = LLMClient.from_config(cfg["llm"])

    head(f"{t('OLAY')} {a.id}  ·  {t('varyant')} {cfg['name']}  ·  model {cfg['llm'][cfg['llm']['backend']]['model']}", B)
    print(wrap(scen["facts"]))
    print(f"\n  {B}{t('Soru')}:{X} " + wrap(scen["question"], "").strip())
    pause(t("ajanı başlat"))

    loop.AgentState = DemoState
    state = loop.run(scen, cfg, llm)
    if state.error:
        print(f"\n{R}{t('Hata')}: {state.error}{X}")
    u = state.usage
    print(f"\n{DIM}{u['llm_calls']} {t('model çağrısı')} · {u['tool_calls']} {t('araç çağrısı')} · "
          f"{u['tokens_in'] + u['tokens_out']} token · {u['seconds']:.0f} {t('sn')} · ${u.get('cost_usd', 0):.4f}{X}")

    out = Path("demo/out")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.id}_{a.variant}.json").write_text(json.dumps(state.to_dict(), ensure_ascii=False, indent=1))
    write_pages([(c.checks.get("resolved_doc"), c.checks.get("paragraph")) for c in state.claims], not a.no_browser)

if __name__ == "__main__":
    main()
