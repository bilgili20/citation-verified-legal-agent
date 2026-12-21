# Citation-Verified Agentic Legal Research (Turkish Court of Cassation)

**Video presentation:** https://youtu.be/AuwhGkGDEGs  
**Paper (IEEE format):** `Huseyin_Bilgili_Term_Paper.pdf`

Run outputs are packed as `runs.tar.xz` to keep the submission small; unpack them first with `tar -xf runs.tar.xz`.

DSAI 582 – Agentic AI term project. An agent searches Yargıtay decisions on the proof of overtime work and
writes cited answers. Four configurations (same model, corpus, tools and budgets) are compared:

| Variant | Retrieval | Verify + repair | Extra research pass |
|---|---|---|---|
| B1 closed-book | – | – | – |
| B2 retrieval agent | ✓ | – | – |
| B2-extra control | ✓ | – | ✓ (same budget as B3's repair research) |
| B3 verify-and-repair | ✓ | ✓ (identity, quote, support; ≤2 rounds) | – |

Model: Qwen3.5-9B via OpenRouter (`qwen/qwen3.5-9b`, provider pinned, thinking off). The same model runs
locally with Ollama (`qwen3.5:9b`) via `--backend local`.

## Layout
```
src/corpus/    build_corpus.py (HF -> frozen corpus), sections.py (paragraph section + outcome labels), lookup.py
src/index/     chunk.py (passages), bm25.py
src/tools/     search.py, read.py, registry.py
src/agent/     loop.py (planner / drafter / verify / repair / report), state.py
src/verify/    checks.py (identity, quotation, LLM support)
src/eval/      metrics.py (deterministic re-check of every claim, paired bootstrap)
src/llm/       client.py (one OpenAI-compatible client for API and Ollama)
configs/       base.yaml, variants/*.yaml, prompts/*.txt
eval/          setB_draft.yaml -> setB.jsonl (40 scenarios), setA.jsonl (100), splits, expert sample, annotations/
scripts/       validate_setB.py, build_setA.py, build_review_package.py, build_stage2_package.py,
               score_expert.py, make_tables.py, export_decisions.py
runs/          outputs.jsonl + config.json per run; FROZEN.json = hash manifest taken before the test runs
results/       metric JSONs;   paper/  IEEE LaTeX (main.tex, references.bib, tables/)
```

## Reproduce
```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
echo "OPENROUTER_API_KEY=..." > .env                      # never commit .env

huggingface-cli download erdem-erdem/Turkish-Law-Documents-700k-clustered --repo-type dataset \
  --revision 76f606deedb89158766d65e8ebfbd52532a8324e --local-dir data/raw/hf_700k
python -m src.corpus.build_corpus --data-dir data/raw/hf_700k/data --out-dir data/corpus   # frozen corpus (5,000 decisions)
python -m src.index.chunk data/corpus/corpus.parquet data/index/passages.parquet
python -m src.index.bm25 data/index/passages.parquet data/index/bm25
python scripts/validate_setB.py eval/setB_draft.yaml eval/setB.jsonl

for v in b1 b2 b2_extra b3; do
  python -m src.run --variant $v --scenarios eval/setB.jsonl --split test --runs 3 --tag main
  python -m src.run --variant $v --scenarios eval/setA.jsonl --split test --runs 1 --tag setA
done
python -m src.eval.metrics runs/*_test_main --out results/setB_test.json
python -m src.eval.metrics runs/*_setA --scenarios eval/setA.jsonl --out results/setA.json
PYTHONPATH=. python scripts/score_expert.py eval/annotations/stage2_returned.xlsx   # legal review -> results/expert.json
# The returned sheet uses the two-claim / per-decision-relevance layout documented in score_expert.py.
python scripts/make_tables.py                                # -> paper/tables/*.tex
```
Run with `PYTHONPATH=.` (or `pip install -e .`). Tests: `pytest`.

## Data and ethics
The source dataset (`erdem-erdem/Turkish-Law-Documents-700k-clustered`, revision `76f606d`) states no
licence, so decision texts are not redistributed; the corpus is rebuilt by `build_corpus.py` and checked
against `data/corpus/manifest.csv` hashes. Scenarios are fictional. Not legal advice.

## Contents of the submission package
Included: all code (`src/`, `scripts/`, `tests/`), configs and frozen prompts, scenario sets and splits
(`eval/`), the legal reviewer's returned sheets and the unblinding key (`eval/annotations/`), every reported
run (`runs/`, with `FROZEN.json`), metric outputs (`results/`), the paper source (`paper/`), reviewer
guides (`docs/`) and the corpus manifest (`data/corpus/manifest.csv`, decision ids and hashes).
Not included: the corpus, passage index and raw dataset (rebuild with the commands above), the review
packages with full decision texts, the virtual environment and `.env`. Run outputs, scenario files and
review sheets contain short quoted passages of Court of Cassation decisions, as needed to check citations.
The reported numbers can be recomputed from `runs/` without API access once the corpus is rebuilt.
