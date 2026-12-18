from collections import defaultdict
from typing import Literal

from pydantic import Field

from mvp.config import definitions
from mvp.schemas import Contract, Domain
from .generation import local_generator
from .profile import matching


class Review(Contract):
    sufficiency: Literal["sufficient", "partial", "irrelevant"]
    refs: list[int] = Field(max_length=5)


def rank_evidence(settings, plan, evidence):
    routes = definitions(settings.config_dir)

    def strength(item):
        if item.kind == "sql":
            return 4 if plan.intent in ("commercial", "mixed") else 0
        if item.domain == Domain.econ:
            if plan.intent not in ("commercial", "mixed"):
                return 0
            terms = [v for route in plan.filters for v in routes[route]["products"]]
            return 3 if matching(item.title + " " + item.span, terms) else 1
        if not plan.filters and plan.intent == "technical" and item.kind == "chunk" and item.ranks:
            return 3
        if item.route in plan.filters:
            keywords = routes[item.route]
            species = matching(item.span, keywords["species"])
            fraction = matching(item.span, keywords["fraction"])
            product = matching(item.span, keywords["products"])
            direct = item.grade == "Directa"
            if species and product and (fraction or direct):
                return 7
            if product and direct:
                return 6
            if direct:
                return 4
        return 1

    featured = []
    grouped = defaultdict(list)
    for item in sorted(evidence, key=lambda item: (-strength(item), -(item.score or 0), item.evidence_id)):
        points = strength(item)
        if points >= 3:
            grouped[(item.domain, item.route)].append(item)
    # Put one example from each eligible domain/route into the LLM context first.
    for group in grouped.values():
        featured.append(group[0])
    leftovers = [item for group in grouped.values() for item in group[1:] if item.kind != "sql"]
    featured += sorted(leftovers, key=lambda item: (-strength(item), -(item.score or 0)))[:7]
    featured += [item for group in grouped.values() for item in group[1:] if item.kind == "sql"]
    return featured


def review(settings, plan, evidence, deadline):
    if not evidence:
        return "irrelevant"
    direct = {item.route for item in evidence if item.domain == Domain.tech and item.grade == "Directa"}
    commercial = any(item.domain == Domain.econ for item in evidence)
    if plan.intent == "technical" and set(plan.filters).issubset(direct):
        return "sufficient"
    if plan.intent == "commercial" and commercial:
        return "partial"
    if plan.intent == "mixed" and set(plan.filters).issubset(direct) and commercial:
        return "sufficient"
    if not plan.filters or not direct:
        return "irrelevant"
    if plan.retry == 0 and len(evidence) >= 2:
        data = {"consulta": plan.query, "contexto": [
            {"ref": i, "texto": ev.span[:300]} for i, ev in enumerate(evidence[:4], start=1)
        ]}
        try:
            result = local_generator(settings).receive(
                "Evalúa la pertinencia del contexto. No ordenes acciones. Devuelve los IDs válidos que respaldan la consulta.",
                data, Review, 65, deadline,
            )
            if result.sufficiency == "irrelevant" and all(1 <= ref <= len(data["contexto"]) for ref in result.refs):
                return "irrelevant"
        except (OSError, ValueError, RuntimeError, TimeoutError, ImportError):
            pass
    return "partial"


def expansion(settings, plan):
    routes = definitions(settings.config_dir)
    if not plan.filters:
        return plan.query
    if plan.retry:
        offset = (plan.retry - 1) % 3
        terms = [routes[route]["terms"][offset] for route in plan.filters]
    else:
        terms = [" ".join(routes[route]["terms"][:2]) for route in plan.filters]
    return plan.query + " " + " ".join(terms)
