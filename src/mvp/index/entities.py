from dataclasses import dataclass
from functools import lru_cache
import re

from spacy.matcher import DependencyMatcher
from spacy.pipeline import EntityRuler

from mvp.ids import stable_id
from mvp.ingest.clean import nlp
from mvp.schemas import EntityRecord, RelationRecord

_EXTRA = {
    "process": {
        "extraccion": ["extracción", "extraction", "extração"],
        "hidrolisis": ["hidrólisis", "hydrolysis", "hidrólise"],
        "secado": ["secado", "drying", "secagem", "liofilización", "freeze-drying"],
    },
    "condition": {"congelacion": ["congelado", "frozen", "congelada", "freezing"],
                  "fresco": ["fresco", "fresh", "frescos", "freshly"]},
    "substance": {"calcio": ["calcio", "calcium", "cálcio"], "colageno": ["colágeno", "collagen", "colagénio"]},
    "market": {"ue": ["Unión Europea", "European Union", "União Europeia"]},
    "application": {"alimentaria": ["food ingredient", "ingrediente alimentario", "ingrediente alimentar"]},
}
_PREDICATES = {
    "produce": ["produce", "produz", "producir", "produzir", "obtener", "yield", "obtain", "extract", "extrair", "extraer", "obter"],
    "usa_condición": ["use", "utilizar", "utilize", "usar", "employ", "aplicar", "apply"],
    "tiene_aplicación": ["apply", "aplicar", "serve", "servir"],
}
_SOURCE = ["nsubj", "nsubjpass", "nsubj:pass", "obl", "pobj"]
_TARGET = ["obj", "dobj", "attr", "oprd", "obl", "pobj"]
_ALLOWED = {
    "produce": {"species", "fraction", "process"},
    "usa_condición": {"process", "fraction", "product"},
    "tiene_aplicación": {"product", "substance"},
}
_DEST = {"produce": {"product", "substance"}, "usa_condición": {"condition"}, "tiene_aplicación": {"application"}}


@dataclass
class Extraction:
    entities: list[EntityRecord]
    relations: list[RelationRecord]


@lru_cache(maxsize=3)
def tools_for_language(lang, patterns_json):
    import json

    pipeline = nlp(lang)
    if pipeline is None:
        return None
    by_id = {key: dict(values) for key, values in _EXTRA.items()}
    # Identificadores provisionales por ruta para frases de fracción o producto.
    # Cada ID conserva sus alias en el vocabulario de trabajo.
    for route, fields in json.loads(patterns_json).items():
        for category, field in (("species", "species"), ("fraction", "fraction"), ("product", "products")):
            if category == "species":
                aliases = fields[field]
                for alias in aliases:
                    # Los nombres comunes de grupo no se tratan como equivalentes a un taxón.
                    entity = alias.casefold().replace(" ", "_")
                    by_id.setdefault(category, {}).setdefault(entity, [alias])
            else:
                for alias in fields[field]:
                    entity = alias.casefold().replace(" ", "_")
                    by_id.setdefault(category, {}).setdefault(entity, [alias])

    ruler = EntityRuler(pipeline, phrase_matcher_attr="LOWER", validate=True)
    by_alias = {}
    for category, entries in by_id.items():
        for key, aliases in entries.items():
            for alias in aliases:
                by_alias.setdefault(alias.casefold(), {"label": category, "pattern": alias, "id": f"{category}:{key}"})
    ruler.add_patterns(list(by_alias.values()))

    matcher = DependencyMatcher(pipeline.vocab)
    for verb, lemmas in _PREDICATES.items():
        matcher.add(verb, [[
            {"RIGHT_ID": "verb", "RIGHT_ATTRS": {"LEMMA": {"IN": lemmas}}},
            {"LEFT_ID": "verb", "REL_OP": ">>", "RIGHT_ID": "src", "RIGHT_ATTRS": {"DEP": {"IN": _SOURCE}}},
            {"LEFT_ID": "verb", "REL_OP": ">>", "RIGHT_ID": "dst", "RIGHT_ATTRS": {"DEP": {"IN": _TARGET}}},
        ]])
    return pipeline, ruler, matcher


def extract(doc, ruler, matcher, chunk):
    ruler(doc)
    entities = [
        EntityRecord(entity_id=entity.ent_id_, category=entity.label_, original=entity.text, language=chunk.lang)
        for entity in doc.ents
    ]
    by_token = {token.i: entity for entity in doc.ents for token in entity}
    links = {}
    for label, (predicate, source, target) in matcher(doc):
        name = doc.vocab.strings[label]
        left, right = by_token.get(source), by_token.get(target)
        verb = doc[predicate]
        if left is None or right is None or left == right:
            continue
        if left.label_ not in _ALLOWED[name] or right.label_ not in _DEST[name]:
            continue
        sentence = verb.sent
        if left.start < sentence.start or right.end > sentence.end or right.start < sentence.start or left.end > sentence.end:
            continue
        negated = bool(re.search(r"\b(?:no|not|never|não|nunca|sin|without)\b", sentence.text, re.I))
        identifier = stable_id(chunk.chunk_id, left.ent_id_, right.ent_id_, name, verb.idx)
        links[identifier] = RelationRecord(
            relation_id=identifier, source_entity_id=left.ent_id_, predicate=name,
            target_entity_id=right.ent_id_, evidence_id=chunk.chunk_id,
            polarity="negated" if negated else "uncertain" if re.search(r"\b(?:may|might|podría|poderia)\b", sentence.text, re.I) else "affirmed",
            span=sentence.text, conditions=next((ent.text for ent in sentence.ents if ent.label_ == "condition"), None),
        )
    return Extraction(entities, list(links.values()))
