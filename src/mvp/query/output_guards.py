import re

from mvp.schemas import Claim
from .guards import INSTRUCTIONS

_UNSAFE = re.compile(r"https?://|<[^>]+>|!\[[^\]]*]|\[[^\]]+\]\(", flags=re.I)


def verify_quotes(generated, allowed_evidence):
    catalog = {f"E{i}": item for i, item in enumerate(allowed_evidence, start=1)}
    seen = set()
    claims = []
    for quote in generated.quotations:
        item = catalog.get(quote.label)
        candidate = quote.quote.strip()
        if not item or candidate in seen or candidate not in item.span:
            continue
        if _UNSAFE.search(candidate) or INSTRUCTIONS.search(candidate):
            continue
        seen.add(candidate)
        claims.append(Claim(text=candidate, evidence_ids=[item.evidence_id]))
    return claims
