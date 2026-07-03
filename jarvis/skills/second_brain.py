"""
Second Brain Integration — query your local knowledge graph.

Provides tools that let JARVIS answer questions about ALL your projects:
what they do, what tech they use, how they're connected, and where
specific knowledge lives.

Data sources (tried in order):
  1. Live API:  http://localhost:8420/api/<endpoint>  (2-second timeout)
  2. Cached file: D:/Projects/second-brain/viz/graph-data.json  (offline fallback)

Both paths return the same JSON schema so tools work whether or not the
Second Brain server is running.
"""

import json
import os
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SECOND_BRAIN_ROOT = Path(__file__).resolve().parent.parent.parent.parent  # D:/Projects
GRAPH_JSON_PATH = SECOND_BRAIN_ROOT / "second-brain" / "viz" / "graph-data.json"
API_BASE = "http://localhost:8420"

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _fetch_api(endpoint: str) -> dict[str, Any] | None:
    """Fetch a single Second Brain API endpoint with a short timeout.

    Args:
        endpoint: API path, e.g. "/api/graph" or "/api/search?q=react"

    Returns:
        Parsed JSON dict, or None if the server is unreachable.
    """
    try:
        import httpx
        url = f"{API_BASE}{endpoint}"
        resp = httpx.get(url, timeout=2.0)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return None


def _fetch_graph() -> dict[str, Any] | None:
    """Return the full knowledge graph, trying the live API first then the cached file.

    Returns:
        The complete graph dict (nodes, edges, adjacency, communities, hubs, stats, ...)
        or None if both sources are unavailable.
    """
    # Path A: live API
    data = _fetch_api("/api/graph")
    if data:
        return data

    # Path B: cached JSON file
    if GRAPH_JSON_PATH.exists():
        try:
            return json.loads(GRAPH_JSON_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass

    return None


def _search_nodes(graph: dict, query: str, max_results: int = 10) -> list[dict]:
    """Score and rank graph nodes against a query string.

    Scoring: +10 label match, +5 per tag match, +3 summary/description match.
    """
    ql = query.lower()
    scored = []

    for node in graph.get("nodes", []):
        score = 0
        if ql in node.get("label", "").lower():
            score += 10
        for tag in node.get("tags", []):
            if ql in tag.lower():
                score += 5
        haystack = " ".join([
            node.get("summary", ""),
            node.get("description", ""),
            node.get("project", ""),
        ]).lower()
        score += haystack.count(ql) * 3

        if score > 0:
            scored.append({
                "id": node["id"],
                "label": node["label"],
                "type": node.get("type", "?"),
                "project": node.get("project", ""),
                "path": node.get("path", ""),
                "tags": node.get("tags", []),
                "degree": node.get("degree", 0),
                "snippet": (node.get("summary") or node.get("description") or "")[:250],
                "score": score,
            })

    scored.sort(key=lambda r: r["score"], reverse=True)
    return scored[:max_results]


# ---------------------------------------------------------------------------
# Public tools (each returns a string — required by JARVIS tool convention)
# ---------------------------------------------------------------------------

# Natural-language alias map for common ways users refer to projects
_PROJECT_ALIASES = {
    "image gen": ["comfyui", "stable diffusion", "image generation"],
    "image generation": ["comfyui", "stable diffusion"],
    "stable diffusion": ["comfyui"],
    "comfy": ["comfyui"],
    "second brain": ["second-brain"],
    "knowledge graph": ["second-brain"],
    "asl": ["signbridge", "wlasl"],
    "sign language": ["signbridge", "wlasl"],
    "ai assistant": ["jarvis"],
    "pentest": ["pentestai", "third-eye", "third-eye-browser"],
    "security": ["pentestai", "third-eye", "third-eye-browser"],
    "portfolio": ["portfolio", "_github-profile"],
    "github profile": ["_github-profile"],
    "linkedin": ["linkedinscraper", "_linkedin-assets"],
    "automation": ["n8n automations"],
    "n8n": ["n8n automations"],
    "website": ["websites", "portfolio"],
    "game": ["popoutmenu"],
    "3d": ["popoutmenu", "second-brain"],
    "instagram": ["insta"],
}


def resolve_project(query: str) -> str:
    """Resolve a natural-language description to a specific project.

    Use this when the user says things like "image gen setup", "the API project",
    "my game engine thing", etc. Returns the best-matching project with path, tags,
    and description.

    Args:
        query: Natural language description of the project (e.g., "image gen setup")

    Returns:
        Formatted project info with path, tags, description, and match confidence.
    """
    if not query or not query.strip():
        return "Error: No query provided."

    query_raw = query.strip()
    query = query_raw.lower()

    graph = _fetch_graph()
    if not graph:
        return "Error: Could not access knowledge graph. Start the Second Brain server or ensure graph-data.json exists."

    projects = [n for n in graph.get("nodes", []) if n.get("type") == "project"]
    if not projects:
        return "No projects found in knowledge graph. Index your projects first."

    # Expand query with known aliases
    expanded_terms = [query]
    for alias, targets in _PROJECT_ALIASES.items():
        if alias in query:
            for t in targets:
                expanded_terms.append(t.lower())

    scored = []
    for project in projects:
        score = 0
        label = project.get("label", "").lower()
        proj_path = (project.get("path") or "").lower()
        tags = [t.lower() for t in project.get("tags", [])]
        desc = (project.get("description") or "").lower()
        summary = (project.get("summary") or "").lower()
        searchable = f"{label} {proj_path} {' '.join(tags)} {desc} {summary}"

        for term in expanded_terms:
            # Exact label match (strongest signal)
            if term == label:
                score += 50
            # Label contains term
            if term in label:
                score += 30
            # Term in tags
            for tag in tags:
                if term in tag:
                    score += 20
            # Term in path
            if term in proj_path:
                score += 15
            # Term in description or summary
            if term in desc or term in summary:
                score += 10
            # Word-level matching for multi-word queries
            for word in term.split():
                if len(word) < 3:
                    continue
                if word in label:
                    score += 8
                for tag in tags:
                    if word in tag:
                        score += 5
                if word in desc or word in summary:
                    score += 3

        if score > 0:
            scored.append({
                "label": project["label"],
                "path": project.get("path", ""),
                "tags": project.get("tags", []),
                "description": (project.get("description") or "")[:200],
                "degree": project.get("degree", 0),
                "score": score,
            })

    scored.sort(key=lambda r: r["score"], reverse=True)

    if not scored:
        return (
            f"No project matched '{query_raw}'.\n\n"
            f"Try a different description or list all projects with list_all_projects.\n"
            f"Tip: your projects are indexed by their folder names. For example, 'ComfyUI' "
            f"is the image generation tool."
        )

    best = scored[0]
    lines = [
        f"Best match for '{query_raw}': {best['label']} (score: {best['score']})",
        f"  Path: {best['path']}",
    ]
    if best["tags"]:
        lines.append(f"  Tags: {', '.join(best['tags'][:8])}")
    if best["description"]:
        lines.append(f"  {best['description'][:200]}")

    # Show alternatives if close
    if len(scored) > 1 and scored[1]["score"] > best["score"] * 0.6:
        lines.append(f"\nOther possible matches:")
        for alt in scored[1:4]:
            lines.append(f"  - {alt['label']} (score: {alt['score']})")

    return "\n".join(lines)


def search_all_projects(query: str, max_results: int = 10) -> str:
    """Search across ALL your projects for a keyword, technology, or concept.
    Use this to find which projects mention a topic, use a technology, or contain specific knowledge.

    Args:
        query: Search term — project name, technology, tag, or any keyword
        max_results: Maximum results to return (default 10)

    Returns:
        Ranked list of matching projects and notes with snippets and scores.
    """
    if not query or not query.strip():
        return "Error: No search query provided."

    query = query.strip()

    # Try live API first (server-side search is faster for large graphs)
    live = _fetch_api(f"/api/search?q={query}")
    if live:
        results = live[:max_results]
        if not results:
            return f"No results found for '{query}' across any project."

        lines = [f"Search results for '{query}' ({len(results)} hits):", ""]
        for i, r in enumerate(results, 1):
            pj = f" @ {r.get('project', '')}" if r.get('project') else ""
            lines.append(
                f"{i}. [{r.get('type', '?')}] {r['title']}{pj}  (score: {r.get('score', '?')})\n"
                f"   Path: {r.get('path', '?')}\n"
                f"   {r.get('snippet', '')[:200]}"
            )
        return "\n\n".join(lines)

    # Fall back to offline search
    graph = _fetch_graph()
    if not graph:
        return "Error: Could not access knowledge graph. Start Second Brain server or ensure graph-data.json exists."

    results = _search_nodes(graph, query, max_results)
    if not results:
        return f"No results found for '{query}' across any project."

    lines = [f"Search results for '{query}' ({len(results)} hits, offline mode):", ""]
    for i, r in enumerate(results, 1):
        pj = f" @ {r['project']}" if r.get('project') else ""
        tag_str = ", ".join(r.get("tags", [])[:5]) if r.get("tags") else ""
        lines.append(
            f"{i}. [{r['type']}] {r['label']}{pj}  (score: {r['score']})\n"
            f"   Tags: {tag_str or 'none'}\n"
            f"   {r['snippet'][:200]}"
        )
    return "\n\n".join(lines)


def get_project_info(project_name: str) -> str:
    """Get detailed information about a specific project: what it does, its tech stack,
    tags, key files, and how it connects to other projects.
    Use this when asked "what is ProjectX?" or "tell me about ProjectY".

    Args:
        project_name: Name of the project (case-insensitive, partial match ok)

    Returns:
        Formatted project overview with tech stack, tags, connections, and key notes.
    """
    if not project_name or not project_name.strip():
        return "Error: No project name provided."

    name = project_name.strip().lower()

    graph = _fetch_graph()
    if not graph:
        return "Error: Could not access knowledge graph. Start Second Brain server or ensure graph-data.json exists."

    nodes = graph.get("nodes", [])

    # Find the project node (try exact first, then partial)
    project = None
    for node in nodes:
        if node.get("type") == "project" and node.get("label", "").lower() == name:
            project = node
            break
    if not project:
        for node in nodes:
            if node.get("type") == "project" and name in node.get("label", "").lower():
                project = node
                break

    if not project:
        # Maybe it's a note/section, not a project
        for node in nodes:
            if name in node.get("label", "").lower():
                return (
                    f"Found a note (not a project): [{node.get('type', '?')}] {node['label']}\n"
                    f"  Project: {node.get('project', '?')}\n"
                    f"  Path: {node.get('path', '?')}\n"
                    f"  Tags: {', '.join(node.get('tags', [])) or 'none'}\n"
                    f"  Summary: {(node.get('summary') or node.get('description', ''))[:300]}"
                )
        return f"Project '{project_name}' not found in knowledge graph."

    # Gather connected notes
    adjacency = graph.get("adjacency", {})
    neighbor_ids = adjacency.get(project["id"], [])
    connected_notes = []
    connected_projects = []
    for nid in neighbor_ids:
        nb = next((n for n in nodes if n["id"] == nid), None)
        if nb:
            if nb.get("type") == "note":
                connected_notes.append(nb)
            elif nb.get("type") == "project":
                connected_projects.append(nb)

    # Tech stack from tags (tags array contains both tags and tech_stack for projects)
    tags = project.get("tags", [])
    tech_tags = [t for t in tags if t[0].isupper() or t in (
        "typescript", "dockerized", "docker-compose", "ci-cd",
        "nextjs", "tailwind", "has-claude-config", "ai-agent",
    )]
    other_tags = [t for t in tags if t not in tech_tags]

    lines = [
        f"Project: {project['label']}",
        "=" * 50,
    ]
    if project.get("description"):
        lines.append(f"Description: {project['description']}")

    if tech_tags:
        lines.append(f"Tech Stack: {', '.join(tech_tags)}")
    if other_tags:
        lines.append(f"Tags: {', '.join(other_tags)}")

    lines.append(f"Degree: {project.get('degree', 0)} connections")

    if connected_projects:
        lines.append(f"\nConnected Projects ({len(connected_projects)}):")
        for cp in connected_projects[:10]:
            lines.append(f"  - {cp['label']}")

    if connected_notes:
        lines.append(f"\nLinked Notes ({len(connected_notes)}):")
        for cn in sorted(connected_notes, key=lambda n: n.get("degree", 0), reverse=True)[:15]:
            deg = cn.get("degree", 0)
            note_tags = ", ".join(cn.get("tags", [])[:5]) if cn.get("tags") else ""
            lines.append(f"  [{deg}] {cn['label']}" + (f"  ({note_tags})" if note_tags else ""))

    # Cross-project shared-tech edges
    shared_edges = [
        e for e in graph.get("edges", [])
        if e.get("type") == "shared_tech"
        and (e["source"] == project["id"] or e["target"] == project["id"])
    ]
    if shared_edges:
        lines.append(f"\nShared Technology With:")
        for e in shared_edges[:10]:
            other_id = e["target"] if e["source"] == project["id"] else e["source"]
            other = next((n for n in nodes if n["id"] == other_id), None)
            if other:
                lines.append(f"  - {other['label']}  ({e.get('label', 'shared tech')})")

    return "\n".join(lines)


def list_all_projects() -> str:
    """List ALL projects in your knowledge graph with their tech stack and description.
    Use this when asked "what projects do I have?" or "list my projects".

    Returns:
        Alphabetical list of every project with tech stack, tags, and a brief description.
    """
    graph = _fetch_graph()
    if not graph:
        return "Error: Could not access knowledge graph. Start Second Brain server or ensure graph-data.json exists."

    projects = [n for n in graph.get("nodes", []) if n.get("type") == "project"]

    if not projects:
        return "No projects found in knowledge graph."

    lines = [f"Your Projects ({len(projects)}):", "=" * 55]

    for p in sorted(projects, key=lambda x: x.get("label", "").lower()):
        tags = p.get("tags", [])
        tech = [t for t in tags if t[0].isupper() or t in (
            "typescript", "dockerized", "docker-compose", "ci-cd",
            "nextjs", "tailwind", "has-claude-config", "ai-agent",
        )]
        desc = (p.get("description") or "")[:80]
        deg = p.get("degree", 0)

        lines.append(
            f"\n  {p['label']}  (degree: {deg})"
        )
        if tech:
            lines.append(f"    Tech: {', '.join(tech[:8])}")
        if desc:
            lines.append(f"    {desc}")

    return "\n".join(lines)


def find_project_connections(project_name: str) -> str:
    """Find ALL connections for a project: shared technology with other projects,
    linked notes, wikilinks, and cross-references.
    Use this when asked "how are X and Y connected?" or "what depends on ProjectX?".

    Args:
        project_name: Name of the project (case-insensitive, partial match ok)

    Returns:
        Sections listing shared-tech connections, linked notes, and wikilinks.
    """
    if not project_name or not project_name.strip():
        return "Error: No project name provided."

    name = project_name.strip().lower()

    graph = _fetch_graph()
    if not graph:
        return "Error: Could not access knowledge graph. Start Second Brain server or ensure graph-data.json exists."

    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])
    adjacency = graph.get("adjacency", {})

    # Find project node
    project = None
    for node in nodes:
        if node.get("type") == "project" and node.get("label", "").lower() == name:
            project = node
            break
    if not project:
        for node in nodes:
            if node.get("type") == "project" and name in node.get("label", "").lower():
                project = node
                break

    if not project:
        return f"Project '{project_name}' not found in knowledge graph."

    pid = project["id"]
    lines = [f"Connections for: {project['label']}", "=" * 50]

    # 1. Shared technology edges
    shared = [
        e for e in edges
        if e.get("type") == "shared_tech"
        and (e["source"] == pid or e["target"] == pid)
    ]
    if shared:
        lines.append(f"\n--- Shared Technology ({len(shared)} connections) ---")
        for e in shared[:15]:
            other_id = e["target"] if e["source"] == pid else e["source"]
            other = next((n for n in nodes if n["id"] == other_id), None)
            if other:
                lines.append(f"  ↔ {other['label']}  [{e.get('label', 'shared')}]")

    # 2. Containment edges (notes belonging to this project)
    contained = [
        e for e in edges
        if e.get("type") == "containment"
        and e["target"] == pid
    ]
    if contained:
        lines.append(f"\n--- Project Notes ({len(contained)} files) ---")
        for e in contained[:20]:
            note = next((n for n in nodes if n["id"] == e["source"]), None)
            if note:
                note_tags = ", ".join(note.get("tags", [])[:3]) if note.get("tags") else ""
                lines.append(f"  📄 {note['label']}" + (f"  [{note_tags}]" if note_tags else ""))

    # 3. Wikilinks from this project's notes
    note_ids = {e["source"] for e in contained}
    wikilinks = [
        e for e in edges
        if e.get("type") == "wikilink"
        and (e["source"] in note_ids or e["target"] in note_ids)
    ]
    if wikilinks:
        lines.append(f"\n--- Wikilinks ({len(wikilinks)} links) ---")
        for e in wikilinks[:15]:
            src = next((n for n in nodes if n["id"] == e["source"]), None)
            tgt = next((n for n in nodes if n["id"] == e["target"]), None)
            if src and tgt:
                lines.append(f"  {src['label']}  →  {tgt['label']}")

    # 4. Hub status
    hubs = graph.get("hubs", [])
    hub_match = next((h for h in hubs if h["id"] == pid), None)
    if hub_match:
        lines.append(f"\n*** Hub Node — degree {hub_match['degree']} (top {len(hubs)} in graph) ***")

    if not (shared or contained or wikilinks):
        lines.append("\n(No connections found — this project may be an orphan)")

    return "\n".join(lines)


def get_project_tags() -> str:
    """Get all tags and technologies found across your projects, grouped by frequency.
    Use this to discover what technologies, frameworks, and concepts appear most often.

    Returns:
        Tags grouped by frequency with counts, showing the most common tech first.
    """
    graph = _fetch_graph()
    if not graph:
        return "Error: Could not access knowledge graph. Start Second Brain server or ensure graph-data.json exists."

    # Aggregate tags from all nodes
    tag_counts: dict[str, int] = {}
    for node in graph.get("nodes", []):
        for tag in node.get("tags", []):
            tag_counts[tag] = tag_counts.get(tag, 0) + 1

    if not tag_counts:
        return "No tags found in knowledge graph."

    sorted_tags = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)

    lines = [f"Project Tags & Technologies ({len(sorted_tags)} unique):", "=" * 55]

    # Group: high-frequency first
    for tag, count in sorted_tags[:40]:
        bar = "█" * min(count, 25)
        lines.append(f"  {tag:<30} {bar} {count}")

    if len(sorted_tags) > 40:
        lines.append(f"\n  ... and {len(sorted_tags) - 40} more tags")

    return "\n".join(lines)


def get_second_brain_stats() -> str:
    """Get statistics about your knowledge graph: how many projects, notes, edges,
    tags, orphan nodes, and which are the most-connected hub nodes.
    Use this for a high-level overview of your entire knowledge base.

    Returns:
        Graph statistics including project count, node count, hubs, and orphans.
    """
    graph = _fetch_graph()
    if not graph:
        return "Error: Could not access knowledge graph. Start Second Brain server or ensure graph-data.json exists."

    stats = graph.get("stats", {})
    hubs = graph.get("hubs", [])
    orphans = graph.get("orphans", [])

    # Find orphan labels
    orphan_labels = []
    for oid in orphans[:10]:
        node = next((n for n in graph.get("nodes", []) if n["id"] == oid), None)
        if node:
            orphan_labels.append(f"{node['label']} ({node.get('type', '?')})")

    lines = [
        "Second Brain — Knowledge Graph Stats",
        "=" * 45,
        f"  Projects indexed:  {stats.get('total_projects', '?')}",
        f"  Total nodes:       {stats.get('total_notes', '?')}",
        f"  Markdown files:    {stats.get('total_markdown_files', '?')}",
        f"  Total edges:       {stats.get('total_edges', '?')}",
        f"  Unique tags:       {stats.get('total_tags', '?')}",
        f"  Orphan nodes:      {stats.get('orphan_count', '?')}",
        f"  Communities:       {len(graph.get('communities', {}))}",
        f"  Generated:         {stats.get('generated', '?')}",
    ]

    if hubs:
        lines.append(f"\n  --- Top Hubs ---")
        for h in hubs[:10]:
            lines.append(f"  [{h.get('degree', 0)}] {h['label']} ({h.get('type', '?')})")

    if orphan_labels:
        lines.append(f"\n  --- Sample Orphans ---")
        for ol in orphan_labels:
            lines.append(f"  {ol}")

    return "\n".join(lines)
