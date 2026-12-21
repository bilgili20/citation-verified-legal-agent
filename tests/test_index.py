from pathlib import Path

import pandas as pd
import pytest

from src.config import load_config
from src.index.bm25 import BM25
from src.textutil import tokenize, tr_lower

HAS_CORPUS = Path("data/corpus/corpus.parquet").exists()
HAS_INDEX = Path("data/index/bm25.npz").exists()


def test_turkish_lower():
    assert tr_lower("İŞÇİ IŞIK") == "işçi ışık"


def test_tokenize_stems_suffixes():
    # agglutinative forms collapse to the same prefix stem; numbers stay whole
    assert tokenize("puantaj puantajı puantajlarda") == ["puant"] * 3
    assert "2016" in tokenize("2016/1234 E.")


def test_bm25_ranks_matching_passage_first():
    texts = ["fazla mesai tanık beyanı", "hafta tatili ücreti", "ara dinlenme süresi"]
    idx = BM25.build(texts)
    assert idx.scores("tanık beyanları").argmax() == 0
    assert idx.scores("bilinmeyen kelime").sum() == 0


def test_variant_config_keeps_checker_settings():
    cfg = load_config("b3")
    assert cfg["verify"] is True and cfg["checker"]["max_repair_rounds"] == 2
    assert load_config("b2_extra")["extra_research_pass"] is True


@pytest.mark.skipif(not HAS_CORPUS, reason="corpus not built")
def test_sections_flag_lower_court_quote_and_outcome():
    from src.corpus.sections import label_paragraphs, outcome
    text = pd.read_parquet("data/corpus/corpus.parquet").set_index("doc_id").loc["Y04301", "text"]
    labels = label_paragraphs(text)
    assert labels[24] == "alt_mahkeme_aktarimi"   # BAM view, reversed by Yargıtay
    assert labels[26] == "yargitay_gerekce"       # Yargıtay's own principle
    assert outcome(text) == "bozma"


@pytest.mark.skipif(not HAS_INDEX, reason="index not built")
def test_search_finds_principle_with_filters():
    from src.tools.search import search_passages
    res = search_passages("üst düzey yönetici fazla çalışma talimat", k=5,
                          sections=["yargitay_gerekce"], per_doc=1)
    assert res and all(r["section"] == "yargitay_gerekce" for r in res)
    assert len({r["doc_id"] for r in res}) == len(res)
    assert any("üst düzey" in r["text"] for r in res)
    only_hgk = search_passages("hakkaniyet indirimi", k=3, chamber=["HGK"])
    assert all(r["chamber"] == "HGK" for r in only_hgk)
