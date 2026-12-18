import json

import numpy as np
from scipy.sparse import load_npz, save_npz
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer

from mvp.ids import atomic_json


def vectorizer(vocabulary=None):
    return TfidfVectorizer(
        tokenizer=str.split, preprocessor=None, token_pattern=None, lowercase=False,
        ngram_range=(1, 2), min_df=1, smooth_idf=True, sublinear_tf=True,
        norm="l2", dtype=np.float32, vocabulary=vocabulary,
    )


def build_lexical(texts, directory):
    tfidf = vectorizer()
    matrix = tfidf.fit_transform(texts)
    save_npz(directory / "tfidf.npz", matrix)
    atomic_json(directory / "vocabulary.json", tfidf.vocabulary_)
    np.save(directory / "idf.npy", tfidf.idf_, allow_pickle=False)
    if min(matrix.shape) < 2:
        return []
    svd = TruncatedSVD(n_components=2, random_state=42)
    values = svd.fit_transform(matrix)
    np.save(directory / "svd.npy", values, allow_pickle=False)
    return svd.explained_variance_ratio_.tolist()


def load_lexical(directory):
    vocabulary = json.loads((directory / "vocabulary.json").read_text(encoding="utf-8"))
    tfidf = vectorizer(vocabulary)
    tfidf.idf_ = np.load(directory / "idf.npy", allow_pickle=False)
    matrix = load_npz(directory / "tfidf.npz")
    if matrix.shape[1] != len(vocabulary):
        raise ValueError("Vocabulario incompatible con la matriz dispersa")
    return tfidf, matrix
