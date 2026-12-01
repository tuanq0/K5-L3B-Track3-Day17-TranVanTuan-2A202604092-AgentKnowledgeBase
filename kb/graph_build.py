"""Part 5 — Build a knowledge graph in three layers.

  (a) deterministic  free, exact, from crawl metadata (no LLM):
        Page -IN_SECTION-> Section        Page -NEXT-> Page        Page -LINKS_TO-> Page
        Page -MENTIONS-> Symbol           Symbol -MEMBER_OF-> Object (Chart.load -> Chart)
  (b) llm            ontology-constrained triple extraction, one call per page (strong model):
        only ENTITY_TYPES and RELATIONS below are accepted; every triple must carry an evidence
        quote that really occurs in the page (cheap anti-hallucination check)
  (c) derived        computed from (a)+(b): Entity -MENTIONED_IN-> Page, Page -RELATED-> Page
  (stretch) similar  Entity -SIMILAR_TO-> Entity of the same type that co-occur on the same pages

    python -m kb.graph_build --no-llm      # layer (a) only, instant
    python -m kb.graph_build               # all layers (~110 strong calls, cached)

Outputs: out/graph.json (node-link), out/graph.graphml (Gephi/yEd), out/triples.jsonl.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict

import networkx as nx

import itertools

_SYM_RE = re.compile(r"\b([A-Z][A-Za-z0-9]*\.[a-z][A-Za-z0-9]*)\b")
_NON_CONCEPT = {"Page", "Section", "Object"}



from . import config, llm
from .crawl import load_pages

ENTITY_TYPES = ["Feature", "Method", "Option", "Event", "Library", "Mode", "Component", "Value"]
RELATIONS = {
    "REQUIRES": "X needs Y to work (dependency, prerequisite, call order)",
    "CONFIGURED_BY": "X is controlled or enabled by option/method Y",
    "DEFAULT_IS": "the default value or behaviour of X is Y",
    "ALTERNATIVE_TO": "Y can be used instead of X",
    "REPLACED_BY": "X was removed or deprecated and Y replaces it",
    "INCOMPATIBLE_WITH": "X does not work together with Y, or is ignored while Y is active",
    "IGNORES": "X does not take Y into account",
    "PART_OF": "X is a sub-feature or component of Y",
}
TRIPLE_FILE = config.OUT / "triples.jsonl"

EXTRACT_SYSTEM = f"""You extract a knowledge graph from one page of the Graph Nexus JavaScript SDK docs.
Allowed entity types: {", ".join(ENTITY_TYPES)}.
Allowed relations (use ONLY these):
{chr(10).join(f"- {r}: {d}" for r, d in RELATIONS.items())}
Reply with a JSON array and nothing else. Each item:
{{"head": "...", "head_type": "...", "relation": "...", "tail": "...", "tail_type": "...",
  "evidence": "<verbatim quote from the page, at most 25 words>"}}
Rules: at most 12 triples, most important first. Use canonical names: API calls as written in the
docs without parentheses (chart.layout, GraphNexus.mode), options by name (selfLinks), features by
their page name (map mode, 3D view, PDF export). Skip anything not stated on the page."""


# -------------------------------------------------------------------- helpers
def canon(name: str) -> str:
    """Normalise an entity name to a node id: 'Chart.layout()' -> 'chart.layout'."""
    name = re.sub(r"[`'\"]", "", name).strip()
    name = re.sub(r"\(.*?\)$", "", name).strip()
    return re.sub(r"\s+", " ", name).lower()


def evidence_ok(evidence: str, page_text: str, min_overlap: float = 0.7) -> bool:
    """True if the quote really comes from the page: exact substring (whitespace/case-insensitive)
    or at least `min_overlap` of its words appear in the page."""
    norm = lambda s: re.sub(r"\s+", " ", s.lower()).strip()
    ev, page = norm(evidence), norm(page_text)
    if len(ev) < 8:
        return False
    if ev in page:
        return True
    words = re.findall(r"[a-z0-9.]+", ev)
    page_words = set(re.findall(r"[a-z0-9.]+", page))
    return bool(words) and sum(w in page_words for w in words) / len(words) >= min_overlap


# ------------------------------------------------------------------ (a) layer
def _page_symbols(page: dict) -> list[str]:
    syms = page.get("symbols")
    if syms is None:
        syms = _SYM_RE.findall(page.get("markdown", ""))
    out = []
    for s in syms:
        if isinstance(s, str):
            s = re.sub(r"\(.*?\)$", "", s.strip()).strip()
            if s and s not in out:
                out.append(s)
    return out


def _page_links(page: dict, slugs: set[str]) -> list[str]:
    out = []
    for link in page.get("links") or []:
        if isinstance(link, dict):
            link = link.get("slug") or link.get("url") or ""
        if not isinstance(link, str):
            continue
        cand = link.split("#")[0].split("?")[0].rstrip("/")
        for slug in (cand, cand.rsplit("/", 1)[-1]):
            if slug in slugs and slug != page["slug"] and slug not in out:
                out.append(slug)
                break
    return out

def deterministic_layer(g: nx.MultiDiGraph, pages: list[dict]) -> None:
    """Add Page, Section, Symbol and Object nodes and the five deterministic edge types.

    Node ids: "page:<slug>", "section:<name>", "sym:<Chart.load>", "obj:<Chart>".
    Node attributes: type (Page/Section/Symbol/Object), label; pages also get title and section.
    Edge attributes: relation, layer="deterministic", source=<page slug or "api">.
    Only add NEXT / LINKS_TO edges to pages that exist in `pages`.
    """
    # Part 5 — TODO: nodes + IN_SECTION, NEXT, LINKS_TO, MENTIONS, MEMBER_OF
    slugs = {p["slug"] for p in pages}
    last_in_section: dict[str, str] = {}
    for p in pages:
        slug, section = p["slug"], p.get("section") or "root"
        pid, sid = f"page:{slug}", f"section:{section}"
        g.add_node(pid, type="Page", label=p["title"], title=p["title"], section=section)
        if sid not in g:
            g.add_node(sid, type="Section", label=section)
        g.add_edge(pid, sid, relation="IN_SECTION", layer="deterministic", source=slug)

        prev = last_in_section.get(section)          # reading order inside a section
        if prev:
            g.add_edge(f"page:{prev}", pid, relation="NEXT", layer="deterministic", source=slug)
        last_in_section[section] = slug

        for target in _page_links(p, slugs):
            g.add_edge(pid, f"page:{target}", relation="LINKS_TO", layer="deterministic", source=slug)

        for sym in _page_symbols(p):
            yid = f"sym:{sym}"
            if yid not in g:
                g.add_node(yid, type="Symbol", label=sym)
                if "." in sym:                       # Chart.load -> Chart
                    obj = sym.split(".")[0]
                    oid = f"obj:{obj}"
                    if oid not in g:
                        g.add_node(oid, type="Object", label=obj)
                    g.add_edge(yid, oid, relation="MEMBER_OF", layer="deterministic", source="api")
            g.add_edge(pid, yid, relation="MENTIONS", layer="deterministic", source=slug)


# ------------------------------------------------------------------ (b) layer
def _parse_json_array(raw: str) -> list:
    raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
    start, end = raw.find("["), raw.rfind("]")
    if start == -1 or end <= start:
        raise ValueError("no JSON array in reply")
    arr = json.loads(raw[start:end + 1])
    if not isinstance(arr, list):
        raise ValueError("expected a JSON array")
    return arr

def extract_triples(page: dict) -> list[dict]:
    """Call the strong model with EXTRACT_SYSTEM on one page and return only VALID triples:
    relation in RELATIONS, non-empty head/tail, evidence_ok(...) True. Unknown types become
    "Feature". Add "source": page slug to every triple."""
    # Part 5 — TODO: prompt, parse a JSON array, validate against the ontology + evidence
    text = page.get("markdown", "")
    prompt = (f"Title: {page['title']}\nslug: {page['slug']}\nsection: {page.get('section', '')}\n\n"
              f"Page markdown:\n{text[:12000]}")
    items: list = []
    for _ in range(2):                               # one retry on malformed output
        try:
            items = _parse_json_array(llm.chat(prompt, system=EXTRACT_SYSTEM, tier="strong"))
            break
        except ValueError:                           # JSONDecodeError is a ValueError
            continue
    valid = []
    for it in items:
        if not isinstance(it, dict):
            continue
        vals = {k: it.get(k) for k in ("head", "head_type", "relation", "tail", "tail_type", "evidence")}
        if not all(isinstance(v, str) for v in vals.values() if v is not None):
            continue
        rel = (vals["relation"] or "").strip().upper()
        head, tail = (vals["head"] or "").strip(), (vals["tail"] or "").strip()
        if rel not in RELATIONS or not canon(head) or not canon(tail):
            continue
        if not evidence_ok(vals["evidence"] or "", text):
            continue
        valid.append({"head": head, "head_type": vals["head_type"] if vals["head_type"] in ENTITY_TYPES else "Feature",
                      "relation": rel, "tail": tail,
                      "tail_type": vals["tail_type"] if vals["tail_type"] in ENTITY_TYPES else "Feature",
                      "evidence": vals["evidence"].strip(), "source": page["slug"]})
        if len(valid) == 12:
            break
    return valid

def llm_layer(g: nx.MultiDiGraph, pages: list[dict]) -> list[dict]:
    cached: dict[str, list] = {}
    if TRIPLE_FILE.exists():
        for line in TRIPLE_FILE.read_text().splitlines():
            row = json.loads(line)
            cached.setdefault(row["source"], []).append(row)
        done = set(json.loads((config.OUT / "triples_done.json").read_text())) \
            if (config.OUT / "triples_done.json").exists() else set(cached)
    else:
        done = set()
    todo = [p for p in pages if p["slug"] not in done]
    if todo:
        print(f"  extracting triples from {len(todo)} pages with {config.WORKERS} workers ...")
        with TRIPLE_FILE.open("a") as f:
            for page, triples in zip(todo, llm.imap(extract_triples, todo)):
                cached[page["slug"]] = triples
                done.add(page["slug"])
                for t in triples:
                    f.write(json.dumps(t, ensure_ascii=False) + "\n")
        (config.OUT / "triples_done.json").write_text(json.dumps(sorted(done)))
    symbols = {canon(d["label"]): n for n, d in g.nodes(data=True) if d.get("type") == "Symbol"}
    triples = [t for p in pages for t in cached.get(p["slug"], [])]
    for t in triples:
        ids = []
        for name, typ in ((t["head"], t["head_type"]), (t["tail"], t["tail_type"])):
            key = canon(name)
            node = symbols.get(key) or f"ent:{key}"     # reuse the API symbol node when names match
            if node not in g:
                g.add_node(node, type=typ, label=name)
            ids.append(node)
        g.add_edge(ids[0], ids[1], relation=t["relation"], layer="llm", source=t["source"], evidence=t["evidence"])
    return triples


# ------------------------------------------------------------------ (c) layer
def _page_concepts(g: nx.MultiDiGraph) -> dict[str, set[str]]:
    """concept node -> set of page nodes it appears on (MENTIONS in, MENTIONED_IN out)."""
    pages_of: dict[str, set[str]] = defaultdict(set)
    for u, v, d in g.edges(data=True):
        if d["relation"] == "MENTIONS":
            pages_of[v].add(u)
        elif d["relation"] == "MENTIONED_IN":
            pages_of[u].add(v)
    return pages_of

def derived_layer(g: nx.MultiDiGraph, min_shared: int = 2) -> None:
    """Add computed edges:
      * Entity -MENTIONED_IN-> Page for every llm-layer edge (both endpoints -> page:<source>),
        once per (entity, page) pair.
      * Page -RELATED-> Page (both directions) when two pages share >= min_shared Symbol/Entity
        neighbours; attribute weight = number shared.
    Use layer="derived".
    """
    # Part 5 — TODO: MENTIONED_IN from llm edges, RELATED from shared neighbours
    seen: set[tuple[str, str]] = set()
    for u, v, d in list(g.edges(data=True)):
        if d.get("layer") != "llm":
            continue
        pid = f"page:{d['source']}"
        if pid not in g:
            continue
        for ent in (u, v):
            if (ent, pid) not in seen:
                seen.add((ent, pid))
                g.add_edge(ent, pid, relation="MENTIONED_IN", layer="derived", source=d["source"])

    shared: Counter = Counter()
    for pgs in _page_concepts(g).values():
        for a, b in itertools.combinations(sorted(pgs), 2):
            shared[(a, b)] += 1
    for (a, b), n in shared.items():
        if n >= min_shared:
            for x, y in ((a, b), (b, a)):
                g.add_edge(x, y, relation="RELATED", layer="derived", source="derived", weight=n)


# --------------------------------------------------------- stretch: similar layer
def similar_layer(g: nx.MultiDiGraph, min_jaccard: float = 0.5, min_pages: int = 3) -> int:
    """Stretch goal (not graded by tests): Entity -SIMILAR_TO-> Entity, both directions.

    Two Symbol/Entity nodes of the SAME type are similar when they appear on overlapping sets of
    pages: Jaccard(pages(a), pages(b)) >= min_jaccard, and each appears on >= min_pages pages.
    pages(x) = sources of MENTIONS edges into x  ∪  targets of MENTIONED_IN edges out of x.
    Edge attributes: relation="SIMILAR_TO", layer="similar", weight=round(jaccard, 2), source="similar".
    Returns the number of similar pairs (each pair adds two edges).
    Only runs with `python -m kb.graph_build --similar`, so the default graph stays unchanged.
    """
    # Part 5 — TODO: (stretch) Jaccard of the page sets of same-type concepts
    pages_of = {n: p for n, p in _page_concepts(g).items()
                if len(p) >= min_pages and g.nodes[n].get("type") not in _NON_CONCEPT}
    pairs = 0
    for a, b in itertools.combinations(sorted(pages_of), 2):
        if g.nodes[a].get("type") != g.nodes[b].get("type"):
            continue
        j = len(pages_of[a] & pages_of[b]) / len(pages_of[a] | pages_of[b])
        if j >= min_jaccard:
            pairs += 1
            for x, y in ((a, b), (b, a)):
                g.add_edge(x, y, relation="SIMILAR_TO", layer="similar", source="similar", weight=round(j, 2))
    return pairs

# ------------------------------------------------------------------- build
def build(use_llm: bool = True, limit: int | None = None,
          similar: bool = False) -> tuple[nx.MultiDiGraph, dict]:
    pages = load_pages()[:limit] if limit else load_pages()
    g = nx.MultiDiGraph()
    llm.reset_usage()
    deterministic_layer(g, pages)
    if use_llm:
        llm_layer(g, pages)
    derived_layer(g)
    if similar:
        similar_layer(g)
    u = llm.reset_usage()
    save(g)
    stats = {"nodes": g.number_of_nodes(), "edges": g.number_of_edges(),
             "node_types": dict(Counter(d.get("type") for _, d in g.nodes(data=True)).most_common()),
             "relations": dict(Counter(d["relation"] for *_, d in g.edges(data=True)).most_common()),
             "calls": u.calls, "input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
             "llm_seconds": round(u.seconds, 1), "cost_usd": round(u.cost_usd(), 4)}
    if use_llm and not limit:
        from .compile_wiki import _save_index_cost
        if not u.calls:                     # every triple came from out/triples.jsonl: keep the cost that
            prev = _load_index_costs().get("graph", {})          # was paid when they were extracted
            stats.update({k: prev[k] for k in ("calls", "input_tokens", "output_tokens", "llm_seconds", "cost_usd")
                          if k in prev})
        _save_index_cost("graph", stats)
    if limit:
        print(f"  WARNING: out/graph.json now holds only {len(pages)} pages (smoke test, cost not recorded). "
              "Run `python -m kb.graph_build` without --limit before graph_rag or the benchmark.")
    return g, stats


def _load_index_costs() -> dict:
    path = config.OUT / "index_costs.json"
    return json.loads(path.read_text()) if path.exists() else {}


# node-link JSON names the edge endpoints "source"/"target" by default, which would overwrite the
# edge attribute source=<page slug> on save and drop it on load. Store the endpoints under other keys.
_ENDPOINTS = {"source": "from", "target": "to"}


def save(g: nx.MultiDiGraph) -> None:
    data = nx.node_link_data(g, edges="edges", **_ENDPOINTS)
    (config.OUT / "graph.json").write_text(json.dumps(data, ensure_ascii=False))
    flat = nx.MultiDiGraph()
    for n, d in g.nodes(data=True):
        flat.add_node(n, **{k: str(v) for k, v in d.items()})
    for u, v, d in g.edges(data=True):
        flat.add_edge(u, v, **{k: str(v_) for k, v_ in d.items()})
    nx.write_graphml(flat, config.OUT / "graph.graphml")


def load() -> nx.MultiDiGraph:
    path = config.OUT / "graph.json"
    if not path.exists():
        raise SystemExit("out/graph.json missing: run `python -m kb.graph_build` first")
    data = json.loads(path.read_text())
    if data["edges"] and "from" not in data["edges"][0]:
        raise SystemExit("out/graph.json uses the old format, which lost each edge's source page: rerun "
                         "`python -m kb.graph_build` (extracted triples are cached, so no new LLM calls)")
    return nx.node_link_graph(data, directed=True, multigraph=True, edges="edges", **_ENDPOINTS)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-llm", action="store_true", help="deterministic + derived layers only")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--similar", action="store_true", help="stretch: add SIMILAR_TO edges")
    args = ap.parse_args()
    _, stats = build(use_llm=not args.no_llm, limit=args.limit, similar=args.similar)
    print(json.dumps(stats, indent=2))
