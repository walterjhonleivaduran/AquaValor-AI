from collections import defaultdict
from functools import lru_cache
import json
from pathlib import Path
import re

import numpy as np

from mvp.config import definitions, read_yaml
from mvp.ids import folded, sha256
from mvp.index.graph import load_graph, walk
from mvp.index.lexical import load_lexical
from mvp.index.semantic import encode
from mvp.index.structured import trade_series
from mvp.ingest.clean import language, prepared_tokens
from mvp.ingest.manifest import DB_NAMES, version_dir
from mvp.ingest.store import connection
from mvp.schemas import ChunkRecord, DocumentRecord, Domain, EvidenceRecord, Method
from .rrf import reciprocal_rank_fusion
from .profile import matching

_STORAGE = re.compile(r"\b(?:conserv|congel|fresc|froze|salt|salad|storage|armazen|refrig|precoc)\w*")
_METHOD = re.compile(
    r"\b(?:material(?:s|es|is)?|metod|method|extraction|extrac|extra[c\u00e7]|pretrat|pretreat|"
    r"hidrol|hydroly|enzim|enzym|produccion|production|boil|cocci|secado|drying|congel)\w*",
    re.I,
)
_CONDITION = re.compile(r"\b(?:fresc|fresh|salt|salad|freez|frozen|congel|temperatur|armazen|refrig)\w*|\u00b0C", re.I)
_VERB = re.compile(
    r"\b(?:foi|foram|was|were|is|are|obtained|maintained|produced|carried|used|"
    r"realizo|utilizo|realizada|obtuvieron|almacen|usaron|sometio|empleo|manteve|submetid)\w*",
    re.I,
)
_REFERENCES = re.compile(r"\b(?:references|bibliograf[i\u00ed]a|referencias bibliogr[a\u00e1]ficas|literature cited)\b", re.I)


def snapshot_pointer(settings, domain):
    return (settings.data_dir / "manifests" / f"{domain.value}-active.json").read_text(encoding="utf-8")


class DomainIndex:
    def __init__(self, settings, domain, pointer):
        self.domain = domain
        source_config = settings.config_dir / 'source_links.yaml'
        self.alternate_urls = read_yaml(source_config) if source_config.is_file() else {}
        state = json.loads(pointer)
        self.version = state["version"]
        parent = version_dir(settings.data_dir, domain, self.version)
        index_version = state["index_version"]
        if len(index_version) != 20 or not all(c in "0123456789abcdef" for c in index_version):
            raise ValueError("Versión de índice inválida")
        self.directory = parent / ("index-" + index_version)
        self.database = parent / DB_NAMES[domain]
        meta = json.loads((self.directory / "index.json").read_text(encoding="utf-8"))
        if meta["version"] != self.version or any(
            Path(name).name != name or sha256(self.directory / name) != value
            for name, value in meta["checksums"].items()
        ):
            raise ValueError("Huellas de índice incompatibles")
        self.ids = json.loads((self.directory / "ids.json").read_text(encoding="utf-8"))
        self.vectorizer, self.matrix = load_lexical(self.directory)
        self.dense = np.load(self.directory / "dense.npy", mmap_mode="r", allow_pickle=False)
        if len(self.ids) != self.matrix.shape[0] or self.dense.shape != (len(self.ids), 384) or len(set(self.ids)) != len(self.ids):
            raise ValueError("El índice y los identificadores no están alineados")
        with connection(self.database) as db:
            self.documents = {
                r["id"]: DocumentRecord.model_validate_json(r["payload"])
                for r in db.execute("SELECT id,payload FROM documents WHERE active=1")
            }
            self.chunks = {
                r["id"]: ChunkRecord.model_validate_json(r["payload"])
                for r in db.execute("SELECT id,payload FROM chunks")
            }
            self.graph = load_graph(db)
        if set(self.chunks) != set(self.ids):
            raise ValueError("SQLite e índices contienen pasajes distintos")
        self.document_ids = [self.chunks[i].doc_id for i in self.ids]
        self.by_document = defaultdict(list)
        for key in self.ids:
            self.by_document[self.chunks[key].doc_id].append(key)

    def _rank(self, values, limit, filters):
        # One best-scoring passage per document for each retriever.
        best = {}
        for index in np.argsort(-values, kind="stable"):
            score = float(values[index])
            if score <= 0:
                break
            key = self.document_ids[index]
            doc = self.documents.get(key)
            if doc is None or key in best or (filters and doc.route and doc.route not in filters):
                continue
            best[key] = (self.ids[index], score)
            if len(best) >= limit:
                break
        return [(key, score) for key, (_, score) in best.items()], best

    def lexical_rank(self, text, limit, filters=()):
        lang, _ = language(text, "es")
        vector = self.vectorizer.transform([" ".join(prepared_tokens(text, lang))])
        scores = np.asarray((self.matrix @ vector.T).toarray()).ravel()
        return self._rank(scores, limit, filters)

    def semantic_rank(self, query_vector, limit, filters=()):
        scores = np.asarray(self.dense @ query_vector).ravel()
        return self._rank(scores, limit, filters)

    def best_passage(self, default, doc_id, question, routes, filters):
        from .grounded import discovery_score

        source = self.documents[doc_id]
        if self.domain != Domain.tech or source.route not in filters:
            return default
        route = routes[source.route]
        query = folded(question)
        storage = bool(_STORAGE.search(query))
        best, best_score = default, -1.0
        for key in self.by_document[doc_id]:
            chunk = self.chunks[key]
            passage = chunk.clean_text
            text = folded(passage)
            if _REFERENCES.search(passage):
                continue
            priorities = sum(bool(matching(passage, route[k])) for k in ("species", "fraction", "products"))
            score = priorities * .85 + min(4, len(set(_METHOD.findall(text)))) * .55
            score += min(3, len(set(_VERB.findall(text)))) * .65
            if storage:
                score += min(4, len(set(_CONDITION.findall(text)))) * 1.0
            score += 6 * discovery_score(question, passage)
            if re.search(r"\\b(?:doi|retrieved|accessed|publishing|edition)\\b", text) and priorities < 3:
                score -= 2.5
            if key == default:
                score += .60
            if score > best_score:
                best, best_score = key, score
        return best

    def evidence(self, chunk_id, *, evidence_id=None, kind="chunk", span=None, score=None, ranks=None, scores=None, flags=()):
        chunk = self.chunks[chunk_id]
        doc = self.documents.get(chunk.doc_id)
        if doc is None:
            return None
        return EvidenceRecord(
            evidence_id=evidence_id or chunk.chunk_id, domain=self.domain, kind=kind, doc_id=doc.document_id,
            chunk_id=chunk_id, locator=chunk.locator, span=span or chunk.clean_text, title=doc.title,
            url=doc.source_url, alternate_url=self.alternate_urls.get(doc.document_id),
            corpus_version=doc.corpus_version, route=doc.route, grade=doc.grade,
            authors=doc.authors, year=doc.year, doi=doc.doi, source_format=doc.format,
            original_span=chunk.original_span,
            score=score, ranks=ranks or {}, method_scores=scores or {}, flags=chunk.flags + list(flags),
        )

    def source_exists(self, evidence):
        doc = self.documents.get(evidence.doc_id)
        if doc is None or doc.corpus_version != evidence.corpus_version or doc.source_url != evidence.url:
            return False
        if evidence.kind == "sql":
            return True
        return evidence.chunk_id in self.chunks


@lru_cache(maxsize=4)
def cached_index(settings, domain, pointer):
    return DomainIndex(settings, domain, pointer)


def domain_index(settings, domain):
    return cached_index(settings, domain, snapshot_pointer(settings, domain))


def retrieve(settings, plan, search_text):
    indexes = {domain: domain_index(settings, domain) for domain in plan.domains}
    query_vector = None
    if Method.semantic in plan.methods:
        vectors, rejected = encode(settings, [search_text], "query")
        if not rejected:
            query_vector = vectors[0]
    results = []
    for domain, index in indexes.items():
        rankings = {}
        passages = {}
        if Method.lexical in plan.methods:
            rankings["lexical"], passages["lexical"] = index.lexical_rank(search_text, settings.document_k, plan.filters)
        if query_vector is not None:
            rankings["semantic"], passages["semantic"] = index.semantic_rank(query_vector, settings.document_k, plan.filters)
        fused = reciprocal_rank_fusion(rankings, settings.rrf_k)
        routes = definitions(settings.config_dir)
        for doc_id, score, ranks, originals in fused[:plan.top_k]:
            method = min(ranks, key=ranks.get)
            best = index.best_passage(passages[method][doc_id][0], doc_id, plan.query, routes, plan.filters)
            item = index.evidence(best, score=score, ranks=ranks, scores=originals)
            if item:
                results.append(item)
        if Method.graph in plan.methods:
            aliases = [word for route in plan.filters for group in ("species", "fraction", "products") for word in routes[route][group]]
            for relation in walk(index.graph, aliases, limit=3):
                item = index.evidence(
                    relation.evidence_id, evidence_id=f"rel:{relation.relation_id}",
                    kind="relation", span=relation.span, flags=(relation.polarity, relation.predicate),
                )
                if item and (not plan.filters or item.route in [None, *plan.filters]):
                    results.append(item)
        if domain == Domain.econ and Method.sql in plan.methods:
            results.extend(trade_series(index.database, plan.sql_params))
    return results, indexes
