"""Minimal, deterministic BM25 over passages (scipy sparse; no extra dependency).

Build:  python -m src.index.bm25 data/index/passages.parquet data/index/bm25
Score:  idf(t) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl)), Lucene-style idf.
Weights are precomputed, so a query is a column sum over its terms.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

from src.textutil import tokenize


class BM25:
    def __init__(self, matrix: sparse.csc_matrix, vocab: dict[str, int]):
        self.m, self.vocab = matrix, vocab

    @classmethod
    def build(cls, texts, k1: float = 1.2, b: float = 0.75):
        docs = [Counter(tokenize(t)) for t in texts]
        vocab = {t: i for i, t in enumerate(sorted({t for d in docs for t in d}))}
        n = len(docs)
        dl = np.array([sum(d.values()) for d in docs], dtype=np.float64)
        avgdl = dl.mean()
        rows, cols, tfs = [], [], []
        for i, d in enumerate(docs):
            for t, tf in d.items():
                rows.append(i)
                cols.append(vocab[t])
                tfs.append(tf)
        rows, cols, tfs = np.array(rows), np.array(cols), np.array(tfs, dtype=np.float64)
        df = np.bincount(cols, minlength=len(vocab))
        idf = np.log(1 + (n - df + 0.5) / (df + 0.5))
        w = idf[cols] * tfs * (k1 + 1) / (tfs + k1 * (1 - b + b * dl[rows] / avgdl))
        m = sparse.csc_matrix((w, (rows, cols)), shape=(n, len(vocab)))
        return cls(m, vocab)

    def scores(self, query: str) -> np.ndarray:
        ids = [self.vocab[t] for t in tokenize(query) if t in self.vocab]
        if not ids:
            return np.zeros(self.m.shape[0])
        return np.asarray(self.m[:, ids].sum(axis=1)).ravel()

    def save(self, prefix: Path):
        sparse.save_npz(f"{prefix}.npz", self.m)
        Path(f"{prefix}.vocab.json").write_text(json.dumps(self.vocab, ensure_ascii=False))

    @classmethod
    def load(cls, prefix: Path):
        m = sparse.load_npz(f"{prefix}.npz").tocsc()
        vocab = json.loads(Path(f"{prefix}.vocab.json").read_text())
        return cls(m, vocab)


if __name__ == "__main__":
    passages = pd.read_parquet(sys.argv[1])
    idx = BM25.build(passages["text"].tolist())
    idx.save(Path(sys.argv[2]))
    print(f"BM25: {idx.m.shape[0]} passages x {len(idx.vocab)} terms, nnz={idx.m.nnz}")
