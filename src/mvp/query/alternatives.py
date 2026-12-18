"""Build product variants and comparisons from source-checked process descriptions."""
from mvp.schemas import AnswerOption, EvidenceNote
from .scoring import assess_option, equipment_fit


def for_profile(settings, facts, evidence, materials, default, requested=None):
    sources = {item.evidence_id: item for item in evidence}
    variants = []
    for fact in facts:
        if not fact.product or fact.kind != "process":
            continue
        if requested and fact.id != requested:
            continue
        profile = materials.get(fact.route, default)
        market = [note for note in facts if note.kind in {"application", "market"} and note.product == fact.product]
        details = [note for note in facts if note.kind in {"equipment", "outcome"} and note.product == fact.product
                   and (not note.variant or note.variant == fact.id)]
        equipment = equipment_fit(fact.equipment, profile)
        assessment = assess_option(settings, fact, profile, [sources[key] for key in fact.refs],
                                   market, equipment)
        variants.append(AnswerOption(
            title=fact.title, option_id=fact.id, route_id=fact.route, product=fact.product,
            technology=fact.technology, scale=fact.scale, steps=fact.steps,
            description=fact.text, evidence_ids=fact.refs, equipment=fact.equipment,
            conditions=fact.conditions, assessment=assessment,
            applications=[EvidenceNote(text=note.text, evidence_ids=note.refs)
                          for note in market if note.kind == "application"],
            details=[EvidenceNote(text=note.text, evidence_ids=note.refs)
                     for note in details + [item for item in market if item.kind == "market"]],
            reuse=equipment[0], verify_equipment=equipment[1], acquire=equipment[2],
        ))
    return variants
