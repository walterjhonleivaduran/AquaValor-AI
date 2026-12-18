from collections import deque

import networkx as nx

from mvp.ids import folded
from mvp.schemas import EntityRecord, RelationRecord


def load_graph(db):
    graph = nx.MultiDiGraph()
    for row in db.execute("SELECT payload FROM entities ORDER BY id"):
        item = EntityRecord.model_validate_json(row[0])
        graph.add_node(item.entity_id, record=item, words={folded(item.original)})
    for row in db.execute("SELECT entity_id,original FROM entity_mentions ORDER BY entity_id"):
        graph.nodes[row[0]]["words"].add(folded(row[1]))
    for row in db.execute("SELECT payload FROM relations ORDER BY id"):
        relation = RelationRecord.model_validate_json(row[0])
        graph.add_edge(relation.source_entity_id, relation.target_entity_id, key=relation.relation_id, record=relation)
    return graph


def walk(graph, aliases, limit=5):
    words = {folded(alias) for alias in aliases}
    seeds = [node for node, data in graph.nodes(data=True) if words & data["words"]]
    queue = deque((node, 0) for node in sorted(seeds))
    visited_nodes = set(seeds)
    visited_edges = set()
    results = []
    while queue and len(results) < limit:
        node, depth = queue.popleft()
        if depth >= 3:
            continue
        edges = [*graph.out_edges(node, keys=True, data=True), *graph.in_edges(node, keys=True, data=True)]
        for left, right, edge, record in edges:
            if edge in visited_edges:
                continue
            visited_edges.add(edge)
            results.append(record["record"])
            other = right if node == left else left
            if other not in visited_nodes:
                queue.append((other, depth + 1))
                visited_nodes.add(other)
            if len(results) >= limit:
                break
    return results
