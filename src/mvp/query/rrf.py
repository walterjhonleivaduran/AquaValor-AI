from collections import defaultdict


def reciprocal_rank_fusion(rankings, k=60):
    scores = defaultdict(float)
    ranks = defaultdict(dict)
    originals = defaultdict(dict)
    for method, hits in rankings.items():
        for rank, (key, score) in enumerate(hits, start=1):
            if method not in ranks[key]:
                scores[key] += 1 / (k + rank)
                ranks[key][method] = rank
                originals[key][method] = float(score)
    keys = sorted(scores, key=lambda key: (-scores[key], key))
    return [(key, scores[key], ranks[key], originals[key]) for key in keys]
