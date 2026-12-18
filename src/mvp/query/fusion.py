from llama_index.core.schema import NodeWithScore, TextNode


def fuse(settings, candidates):
    from .guards import inspect

    nodes = {}
    seen = set()
    for row in candidates:
        node = NodeWithScore(
            node=TextNode(id_=row.evidence_id, text=row.span,
                          metadata={"document_id": row.doc_id, "locator": row.locator, "domain": row.domain.value,
                                    "version": row.corpus_version, "kind": row.kind}),
            score=row.score,
        )
        key = (row.doc_id, row.locator, node.node.text)
        if key in seen or not inspect(settings, node.node.text, input_query=False).allowed:
            continue
        seen.add(key)
        nodes[node.node.node_id] = row
    return list(nodes.values())
