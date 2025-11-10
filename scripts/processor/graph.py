from typing import Dict, List, Any


def compute_edges(topics: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    edges: Dict[str, List[str]] = {}
    for i in range(len(topics)):
        a = topics[i]
        a_id = a["topic_id"]
        set_a = set(a.get("entities", []))
        for j in range(i + 1, len(topics)):
            b = topics[j]
            b_id = b["topic_id"]
            set_b = set(b.get("entities", []))
            inter = set_a & set_b
            if len(inter) >= 1:
                edges.setdefault(a_id, []).append(b_id)
                edges.setdefault(b_id, []).append(a_id)
    return edges


def build_related_links_map(topics: List[Dict[str, Any]], edges: Dict[str, List[str]]) -> Dict[str, List[str]]:
    topic_index: Dict[str, Dict[str, Any]] = {t["topic_id"]: t for t in topics}
    related_links_map: Dict[str, List[str]] = {}
    for tid, neigh in edges.items():
        links: List[str] = []
        for nb in sorted(neigh):
            links.append(f"[[{nb}]]")
        related_links_map[tid] = links
    return related_links_map