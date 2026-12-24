import json
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import networkx as nx

from app.services.intelligence.models import FileParseResult


@dataclass(frozen=True)
class GraphEdgeRecord:
    source_node: str
    target_node: str
    source_file: str
    target_file: str | None
    relationship_type: str
    source_line: int | None
    metadata_json: dict


def _build_module_index(file_paths: list[str]) -> dict[str, str]:
    """Map dotted/slash module paths (including src/ stripped variants) to repository file paths."""
    index: dict[str, str] = {}
    for fp in file_paths:
        p = Path(fp)
        no_ext = p.with_suffix("").as_posix()
        parts = list(p.with_suffix("").parts)
        if parts and parts[-1] == "__init__":
            pkg_parts = parts[:-1]
            if pkg_parts:
                index[".".join(pkg_parts)] = fp
                if pkg_parts[0] in {"src", "lib", "app"} and len(pkg_parts) > 1:
                    index[".".join(pkg_parts[1:])] = fp
        if parts and parts[-1] == "index" and len(parts) > 1:
            index["/".join(parts[:-1])] = fp

        dotted = ".".join(parts)
        index[dotted] = fp
        index[no_ext] = fp
        if parts and parts[0] in {"src", "lib", "app"} and len(parts) > 1:
            index[".".join(parts[1:])] = fp
            index["/".join(parts[1:])] = fp
    return index


def _resolve_import_target(
    source_file: str,
    raw_module: str,
    module_index: dict[str, str],
) -> str | None:
    """Resolve an import string to an internal repository file path when determinable."""
    if not raw_module:
        return None

    # Relative JS/TS import: ./foo, ../bar
    if raw_module.startswith("./") or raw_module.startswith("../"):
        base_dir = Path(source_file).parent
        candidate = (base_dir / raw_module).as_posix()
        # Normalize .. segments safely without touching filesystem
        norm = Path(candidate).as_posix()
        for key in (norm, f"{norm}/index"):
            if key in module_index:
                return module_index[key]
        return None

    # Python relative import: .native or ..utils
    if raw_module.startswith("."):
        dots = len(raw_module) - len(raw_module.lstrip("."))
        remainder = raw_module.lstrip(".")
        parent = Path(source_file).parent
        for _ in range(max(0, dots - 1)):
            parent = parent.parent
        rel_dotted = ".".join([*parent.parts, *([remainder] if remainder else [])])
        if rel_dotted in module_index:
            return module_index[rel_dotted]
        return None

    # Absolute internal module match
    if raw_module in module_index:
        return module_index[raw_module]
    return None


def build_dependency_graph(
    parse_results: list[FileParseResult],
) -> tuple[nx.DiGraph, list[GraphEdgeRecord]]:
    """Construct a directed NetworkX dependency graph with grounded static relationships."""
    graph = nx.DiGraph()
    edge_records: list[GraphEdgeRecord] = []
    seen_edges: set[tuple[str, str, str]] = set()

    file_paths = [pr.file_path for pr in parse_results]
    module_index = _build_module_index(file_paths)

    # 1. Add file nodes and symbol nodes + DEFINES edges
    symbol_by_qname: dict[str, tuple[str, str]] = {}  # qname -> (node_id, file_path)
    symbols_by_short_name: dict[str, list[tuple[str, str]]] = {}

    for pr in parse_results:
        file_node = f"file:{pr.file_path}"
        graph.add_node(
            file_node,
            node_type="file",
            label=Path(pr.file_path).name,
            file_path=pr.file_path,
            language=pr.language,
        )

        for sym in pr.symbols:
            if sym.symbol_type not in {"function", "method", "class", "interface"}:
                continue
            sym_node = f"symbol:{sym.qualified_name}"
            graph.add_node(
                sym_node,
                node_type=sym.symbol_type,
                label=sym.symbol_name,
                qualified_name=sym.qualified_name,
                file_path=pr.file_path,
                start_line=sym.start_line,
                end_line=sym.end_line,
            )
            symbol_by_qname[sym.qualified_name] = (sym_node, pr.file_path)
            symbols_by_short_name.setdefault(sym.symbol_name, []).append((sym_node, pr.file_path))

            key = (file_node, sym_node, "DEFINES")
            if key not in seen_edges:
                seen_edges.add(key)
                graph.add_edge(file_node, sym_node, relationship_type="DEFINES")
                edge_records.append(
                    GraphEdgeRecord(
                        source_node=file_node,
                        target_node=sym_node,
                        source_file=pr.file_path,
                        target_file=pr.file_path,
                        relationship_type="DEFINES",
                        source_line=sym.start_line,
                        metadata_json={},
                    )
                )

    def _add_edge(
        src_node: str,
        dst_node: str,
        src_file: str,
        dst_file: str | None,
        rel_type: str,
        line_no: int | None,
        meta: dict | None = None,
    ) -> None:
        key = (src_node, dst_node, rel_type)
        if key in seen_edges or src_node == dst_node:
            return
        seen_edges.add(key)
        graph.add_edge(src_node, dst_node, relationship_type=rel_type, source_line=line_no)
        edge_records.append(
            GraphEdgeRecord(
                source_node=src_node,
                target_node=dst_node,
                source_file=src_file,
                target_file=dst_file,
                relationship_type=rel_type,
                source_line=line_no,
                metadata_json=meta or {},
            )
        )

    def _resolve_symbol_target(
        bare_or_dotted: str,
        source_file: str,
        imported_files: set[str],
    ) -> tuple[str, str] | None:
        if bare_or_dotted in symbol_by_qname:
            return symbol_by_qname[bare_or_dotted]
        short = bare_or_dotted.split(".")[-1]
        candidates = symbols_by_short_name.get(short, [])
        if not candidates:
            return None
        # Prefer same-file or explicitly imported files
        in_scope = [c for c in candidates if c[1] == source_file or c[1] in imported_files]
        if len(in_scope) == 1:
            return in_scope[0]
        if len(candidates) == 1:
            return candidates[0]
        return None

    # 2. Add IMPORTS, INHERITS, and CALLS edges strictly from static evidence
    for pr in parse_results:
        file_node = f"file:{pr.file_path}"
        imported_files: set[str] = set()

        for imp in pr.imports:
            target_fp = _resolve_import_target(pr.file_path, imp.module_name, module_index)
            if target_fp is None:
                # Also check if from-import names resolve directly (e.g. `from . import _native`)
                for name in imp.imported_names:
                    candidate_mod = (
                        f"{imp.module_name}{name}"
                        if imp.module_name.endswith(".")
                        else f"{imp.module_name}.{name}"
                    )
                    resolved = _resolve_import_target(pr.file_path, candidate_mod, module_index)
                    if resolved:
                        imported_files.add(resolved)
                        _add_edge(
                            file_node,
                            f"file:{resolved}",
                            pr.file_path,
                            resolved,
                            "IMPORTS",
                            imp.line_number,
                            {"raw": imp.raw_statement},
                        )
                continue

            imported_files.add(target_fp)
            _add_edge(
                file_node,
                f"file:{target_fp}",
                pr.file_path,
                target_fp,
                "IMPORTS",
                imp.line_number,
                {"raw": imp.raw_statement},
            )

        for inh in pr.inheritances:
            src_sym = symbol_by_qname.get(inh.class_qualified_name)
            dst_sym = _resolve_symbol_target(inh.base_name, pr.file_path, imported_files)
            if src_sym and dst_sym:
                _add_edge(
                    src_sym[0],
                    dst_sym[0],
                    pr.file_path,
                    dst_sym[1],
                    "INHERITS",
                    inh.line_number,
                )

        for call in pr.calls:
            caller_entry = symbol_by_qname.get(call.caller_qualified_name)
            src_node = caller_entry[0] if caller_entry else file_node
            dst_sym = _resolve_symbol_target(call.callee_name, pr.file_path, imported_files)
            if dst_sym:
                _add_edge(
                    src_node,
                    dst_sym[0],
                    pr.file_path,
                    dst_sym[1],
                    "CALLS",
                    call.line_number,
                )

    return graph, edge_records


def save_graph(graph: nx.DiGraph, path: Path) -> None:
    """Persist NetworkX DiGraph to JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = nx.node_link_data(graph, edges="links")
    path.write_text(json.dumps(data), encoding="utf-8")


def load_graph(path: Path) -> nx.DiGraph:
    """Load persisted NetworkX DiGraph from JSON."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return nx.node_link_graph(data, directed=True, multigraph=False, edges="links")


def get_file_dependencies(graph: nx.DiGraph, file_path: str) -> dict:
    """Return outgoing imports, incoming dependents, and defined symbols for a file."""
    file_node = f"file:{file_path}"
    if file_node not in graph:
        return {"file_path": file_path, "imports": [], "imported_by": [], "symbols": []}

    imports = sorted(
        graph.nodes[nbr].get("file_path")
        for nbr in graph.successors(file_node)
        if graph.edges[file_node, nbr].get("relationship_type") == "IMPORTS"
        and graph.nodes[nbr].get("file_path")
    )
    imported_by = sorted(
        graph.nodes[pred].get("file_path")
        for pred in graph.predecessors(file_node)
        if graph.edges[pred, file_node].get("relationship_type") == "IMPORTS"
        and graph.nodes[pred].get("file_path")
    )
    symbols = sorted(
        (
            {
                "node_id": nbr,
                "symbol_name": graph.nodes[nbr].get("label"),
                "qualified_name": graph.nodes[nbr].get("qualified_name"),
                "symbol_type": graph.nodes[nbr].get("node_type"),
                "start_line": graph.nodes[nbr].get("start_line"),
            }
            for nbr in graph.successors(file_node)
            if graph.edges[file_node, nbr].get("relationship_type") == "DEFINES"
        ),
        key=lambda item: item["start_line"] or 0,
    )

    return {
        "file_path": file_path,
        "imports": imports,
        "imported_by": imported_by,
        "symbols": symbols,
    }


def analyze_impact(graph: nx.DiGraph, target: str, max_depth: int = 2) -> dict:
    """Identify files and symbols impacted by changes to a target file or symbol node."""
    start_node = target if target in graph else f"file:{target}"
    if start_node not in graph:
        # Try matching symbol suffix
        for node_id, attrs in graph.nodes(data=True):
            if attrs.get("qualified_name") == target or attrs.get("label") == target:
                start_node = node_id
                break
        else:
            return {
                "target": target,
                "found": False,
                "affected_files": [],
                "affected_symbols": [],
            }

    # Include symbols defined in a file as seeds if target is a file node
    seeds: deque[tuple[str, int]] = deque([(start_node, 0)])
    visited: dict[str, int] = {start_node: 0}
    if graph.nodes[start_node].get("node_type") == "file":
        for nbr in graph.successors(start_node):
            if graph.edges[start_node, nbr].get("relationship_type") == "DEFINES":
                seeds.append((nbr, 0))
                visited[nbr] = 0

    affected_files: dict[str, int] = {}
    affected_symbols: list[dict] = []

    while seeds:
        current, depth = seeds.popleft()
        if depth >= max_depth:
            continue
        # Reverse traversal: predecessors that import or call current
        for pred in graph.predecessors(current):
            rel = graph.edges[pred, current].get("relationship_type")
            if rel not in {"IMPORTS", "CALLS", "INHERITS", "DEFINES"}:
                continue
            next_depth = depth if rel == "DEFINES" else depth + 1
            if next_depth > max_depth:
                continue
            if pred not in visited or next_depth < visited[pred]:
                visited[pred] = next_depth
                seeds.append((pred, next_depth))
                attrs = graph.nodes[pred]
                fp = attrs.get("file_path")
                if fp and fp != graph.nodes[start_node].get("file_path"):
                    if fp not in affected_files or next_depth < affected_files[fp]:
                        affected_files[fp] = next_depth
                if attrs.get("node_type") != "file":
                    affected_symbols.append(
                        {
                            "node_id": pred,
                            "symbol_name": attrs.get("label"),
                            "qualified_name": attrs.get("qualified_name"),
                            "file_path": fp,
                            "distance": next_depth,
                            "relationship": rel,
                        }
                    )

    return {
        "target": target,
        "found": True,
        "affected_files": [
            {"file_path": fp, "distance": dist}
            for fp, dist in sorted(affected_files.items(), key=lambda item: (item[1], item[0]))
        ],
        "affected_symbols": affected_symbols[:50],
    }


def export_for_react_flow(
    graph: nx.DiGraph,
    focus_file: str | None = None,
    scope: str = "file",
    depth: int = 2,
    max_nodes: int = 100,
) -> dict:
    """Export NetworkX graph or local ego subgraph in React Flow node/edge format."""
    if focus_file:
        seed = f"file:{focus_file}"
        if seed in graph:
            undirected = graph.to_undirected()
            sub_nodes = set(nx.ego_graph(undirected, seed, radius=max(1, min(depth, 3))).nodes())
            sub = graph.subgraph(sub_nodes)
        else:
            sub = graph
    else:
        sub = graph

    if scope == "file":
        selected_nodes = [
            n for n, attrs in sub.nodes(data=True) if attrs.get("node_type") == "file"
        ][:max_nodes]
    else:
        selected_nodes = list(sub.nodes())[:max_nodes]

    view = sub.subgraph(selected_nodes)
    # Deterministic grid layout grouped by file_path
    nodes_out: list[dict] = []
    cols = 4
    for idx, node_id in enumerate(sorted(view.nodes())):
        attrs = view.nodes[node_id]
        x = (idx % cols) * 280
        y = (idx // cols) * 120
        nodes_out.append(
            {
                "id": node_id,
                "position": {"x": x, "y": y},
                "data": {
                    "label": attrs.get("label", node_id),
                    "nodeType": attrs.get("node_type", "unknown"),
                    "filePath": attrs.get("file_path"),
                    "qualifiedName": attrs.get("qualified_name"),
                    "startLine": attrs.get("start_line"),
                },
            }
        )

    edges_out: list[dict] = []
    for idx, (src, dst, attrs) in enumerate(view.edges(data=True)):
        rel = attrs.get("relationship_type", "RELATED")
        edges_out.append(
            {
                "id": f"e-{idx}-{src}-{dst}",
                "source": src,
                "target": dst,
                "label": rel,
                "data": {
                    "relationshipType": rel,
                    "sourceLine": attrs.get("source_line"),
                },
            }
        )

    return {
        "total_nodes": graph.number_of_nodes(),
        "total_edges": graph.number_of_edges(),
        "nodes": nodes_out,
        "edges": edges_out,
    }


def _compute_pagerank(
    graph: nx.DiGraph, damping: float = 0.85, iterations: int = 40
) -> dict[str, float]:
    """Pure-Python power-iteration PageRank without requiring SciPy."""
    nodes = list(graph.nodes())
    n = len(nodes)
    if n == 0:
        return {}
    ranks = {node: 1.0 / n for node in nodes}
    base = (1.0 - damping) / n
    for _ in range(iterations):
        dangling_sum = sum(ranks[node] for node in nodes if graph.out_degree(node) == 0)
        next_ranks: dict[str, float] = {}
        for node in nodes:
            in_sum = sum(
                ranks[pred] / graph.out_degree(pred)
                for pred in graph.predecessors(node)
                if graph.out_degree(pred) > 0
            )
            next_ranks[node] = base + damping * (in_sum + dangling_sum / n)
        ranks = next_ranks
    return ranks


def analyze_graph_metrics(graph: nx.DiGraph, top_n: int = 10) -> dict:
    """Compute file centrality hubs, edge breakdown, and circular dependency cycles."""
    edge_counts: dict[str, int] = {}
    for _, _, attrs in graph.edges(data=True):
        rel = str(attrs.get("relationship_type", "OTHER"))
        edge_counts[rel] = edge_counts.get(rel, 0) + 1

    file_graph = nx.DiGraph()
    for node_id, attrs in graph.nodes(data=True):
        if attrs.get("node_type") == "file":
            file_graph.add_node(attrs.get("file_path", node_id))

    for src, dst, attrs in graph.edges(data=True):
        if attrs.get("relationship_type") == "IMPORTS":
            src_fp = graph.nodes[src].get("file_path")
            dst_fp = graph.nodes[dst].get("file_path")
            if src_fp and dst_fp and src_fp != dst_fp:
                file_graph.add_edge(src_fp, dst_fp)

    cycles: list[list[str]] = []
    if file_graph.number_of_edges() > 0:
        for idx, cycle in enumerate(nx.simple_cycles(file_graph)):
            if idx >= 20:
                break
            cycles.append(cycle)

    pagerank = (
        _compute_pagerank(file_graph)
        if file_graph.number_of_nodes() > 0 and file_graph.number_of_edges() > 0
        else {n: 0.0 for n in file_graph.nodes()}
    )

    hubs = [
        {
            "file_path": fp,
            "in_degree": file_graph.in_degree(fp),
            "out_degree": file_graph.out_degree(fp),
            "pagerank": round(float(pagerank.get(fp, 0.0)), 6),
        }
        for fp in file_graph.nodes()
    ]
    hubs.sort(key=lambda item: (item["in_degree"], item["pagerank"]), reverse=True)

    return {
        "total_nodes": graph.number_of_nodes(),
        "total_edges": graph.number_of_edges(),
        "file_count": file_graph.number_of_nodes(),
        "edge_type_counts": edge_counts,
        "circular_dependencies": cycles,
        "top_hub_files": hubs[:top_n],
    }


def find_dependency_path(graph: nx.DiGraph, source_file: str, target_file: str) -> dict:
    """Find shortest directed dependency path between two files if one exists."""
    src_node = f"file:{source_file}"
    dst_node = f"file:{target_file}"
    if src_node not in graph or dst_node not in graph:
        return {
            "source_file": source_file,
            "target_file": target_file,
            "connected": False,
            "steps": [],
        }

    file_graph = nx.DiGraph()
    for src, dst, attrs in graph.edges(data=True):
        if attrs.get("relationship_type") == "IMPORTS":
            file_graph.add_edge(src, dst, relationship_type="IMPORTS")

    try:
        node_path = nx.shortest_path(file_graph, source=src_node, target=dst_node)
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return {
            "source_file": source_file,
            "target_file": target_file,
            "connected": False,
            "steps": [],
        }

    steps = []
    for i in range(len(node_path) - 1):
        u, v = node_path[i], node_path[i + 1]
        steps.append(
            {
                "from_file": graph.nodes[u].get("file_path", u),
                "to_file": graph.nodes[v].get("file_path", v),
                "relationship": file_graph.edges[u, v].get("relationship_type", "IMPORTS"),
            }
        )

    return {
        "source_file": source_file,
        "target_file": target_file,
        "connected": True,
        "steps": steps,
    }
