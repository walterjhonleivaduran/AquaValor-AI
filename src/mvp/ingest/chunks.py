from langchain_text_splitters import RecursiveCharacterTextSplitter

from mvp.ids import stable_id
from mvp.schemas import ChunkRecord
from .clean import PROTECTED, clean_text, language, nlp, prepared_tokens


def _spans(raw: str, size: int, overlap: int, doc):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=size, chunk_overlap=overlap, separators=["\n\n", "\n", ". ", " ", ""],
        add_start_index=True, strip_whitespace=False,
    )
    starts = [(span.start(), span.end()) for span in PROTECTED.finditer(raw)]
    sentences = [s.end_char for s in doc.sents] if doc is not None else []
    last = 0
    for part in splitter.create_documents([raw]):
        start = max(0, part.metadata["start_index"])
        end = start + len(part.page_content)
        closer = [s for s in sentences if end <= s <= end + 55]
        if closer:
            end = closer[0]
        for left, right in starts:
            if left < start < right:
                start = left
            if left < end < right:
                end = right
            if left > end:
                break
        if end > last:
            yield start, end
            last = end


def chunks(document, sections, settings):
    for section in sections:
        raw = section.text
        if not raw.strip():
            continue
        lang, flags = language(raw, document.language)
        pipeline = nlp(lang)
        doc = pipeline(raw) if pipeline and len(raw) < pipeline.max_length else None
        for start, end in _spans(raw, settings.chunk_size, settings.chunk_overlap, doc):
            original = raw[start:end]
            cleaned = clean_text(original)
            if len(cleaned) < 32:
                continue
            protected = [m.group() for m in PROTECTED.finditer(cleaned)]
            tokens = prepared_tokens(cleaned, lang)
            yield ChunkRecord(
                chunk_id=f"{document.document_id}:{stable_id(document.sha256, section.locator, start)}",
                doc_id=document.document_id, locator=section.locator, page_start=section.page, page_end=section.page,
                offset=start, lang=lang, original_span=original, clean_text=cleaned,
                lexical_tokens=tokens, protected_spans=protected, corpus_version=document.corpus_version,
                flags=list(section.flags) + flags + (["spacy_no_disponible"] if lang in {"es","en","pt"} and pipeline is None else []),
            )
