from functools import lru_cache
import re
import unicodedata

from lingua import Language, LanguageDetectorBuilder
import spacy

from mvp.ids import folded

MODEL = {"es": "es_core_news_sm", "en": "en_core_web_sm", "pt": "pt_core_news_sm"}
NEGATION = {"no", "sin", "not", "without", "never", "não", "sem", "neither", "ni"}
NUMBER = re.compile(
    r"(?:[−+\-]?\d+(?:[.,]\d+)?(?:\s*(?:±|[–−-]|a|to)\s*[−+\-]?\d+(?:[.,]\d+)?)?"
    r"(?:\s*(?:°\s*[CF]|%|mg/kg|g/kg|mL|µm|μm|kDa|kg|mg|MPa|ppm|g|h|min)\b|\s*%)?)"
)
FORMULA = r"(?:CaCO3|CaCO₃|Ca\(OH\)2|HCl|NaOH|NaCl|Ca10\(PO4\)6\(OH\)2|pH\s*[0-9]+(?:[.,][0-9]+)?)"
TAXON = r"(?:Oreochromis niloticus|Engraulis ringens|Katsuwonus pelamis|Thunnus [a-z]+)"
PROTECTED = re.compile(f"{FORMULA}|{TAXON}|{NUMBER.pattern}", re.IGNORECASE)
TOKEN = re.compile(r"[^\W_]+(?:[-/][^\W_]+)*", flags=re.UNICODE)
THAI = re.compile(r"[\u0e00-\u0e7f]")


@lru_cache(maxsize=1)
def detector():
    return LanguageDetectorBuilder.from_languages(Language.ENGLISH, Language.SPANISH, Language.PORTUGUESE).build()


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\u00ad", "")
    return re.sub(r"\s+", " ", text).strip()


def language(text: str, fallback: str | None = None) -> tuple[str, list[str]]:
    if sum(char.isalpha() for char in text) < 30:
        return fallback or "und", ["lengua_incierta"]
    if len(THAI.findall(text)) > max(12, len(text) * 0.10):
        return "th", ["lengua_fuera_de_modelos_spacy"]
    scores = detector().compute_language_confidence_values(text[:4000])
    if not scores or scores[0].value < .62 or scores[0].value - scores[1].value < .15:
        return fallback if fallback in MODEL else "und", ["lengua_incierta"]
    return scores[0].language.iso_code_639_1.name.lower(), []


@lru_cache(maxsize=3)
def nlp(lang: str):
    if lang not in MODEL:
        return None
    try:
        return spacy.load(MODEL[lang], exclude=["ner"])
    except OSError:
        return None


def prepared_tokens(text: str, lang: str, doc=None) -> list[str]:
    pipeline = nlp(lang)
    if doc is None and pipeline is not None:
        doc = pipeline(text)
    if doc is None:
        return [folded(m.group()) for m in TOKEN.finditer(text)]
    spans = list(PROTECTED.finditer(text))
    result = []
    index = 0
    emitted = set()
    for token in doc:
        while index < len(spans) and spans[index].end() <= token.idx:
            index += 1
        if index < len(spans) and token.idx + len(token.text) > spans[index].start():
            if index not in emitted:
                result.append(re.sub(r"\s+", "_", spans[index].group()))
                emitted.add(index)
            continue
        low = token.lower_
        if low in NEGATION or (not token.is_stop and any(x.isalnum() for x in token.text)):
            result.append(folded(token.lemma_ or token.text))
    return result
