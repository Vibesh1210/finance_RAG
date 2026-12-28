"""Bring stored links in line with today's rules in names.py, without an LLM.

    every link   -> its quote names the company only as an owner? -> remove
    every node   -> same key as another one (Google, Alphabet)?   -> one node, links moved
    left over    -> a repeated link, a company without a link     -> remove

    uv run --no-sync python -m us_rag.graph.renormalize           prints what would change
    uv run --no-sync python -m us_rag.graph.renormalize --apply   changes it, in one transaction

The dry run uses the read-only database role. A second run after --apply finds nothing to do.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field

import psycopg

from us_rag.db import connect, connect_ro
from us_rag.graph.names import node_key, only_as_owner, our_companies, spellings


@dataclass
class Plan:
    remove_links: dict[int, str] = field(default_factory=dict)  # link ID -> what it is, and why
    move_links: dict[int, int] = field(default_factory=dict)    # link ID -> its new source node
    merge_nodes: dict[int, int] = field(default_factory=dict)   # node ID -> the node that stays
    remove_nodes: list[int] = field(default_factory=list)       # merged, or without any link left
    new_keys: dict[int, str] = field(default_factory=dict)
    names: dict[int, str] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return bool(self.remove_links or self.move_links or self.remove_nodes or self.new_keys)

    def lines(self) -> list[str]:
        name, merged = self.names, self.merge_nodes
        orphans = [n for n in self.remove_nodes if n not in merged]
        return [*(f"merge   {name[a]} -> {name[b]}" for a, b in merged.items()),
                *(f"remove  link {i}: {why}" for i, why in self.remove_links.items()),
                *(f"move    link {i} to {name[n]}" for i, n in self.move_links.items()),
                *(f"re-key  {name[n]}: {key}" for n, key in self.new_keys.items()),
                *(f"drop    {name[n]}: no link left" for n in orphans),
                f"{len(self.remove_links)} links removed, {len(self.move_links)} moved, "
                f"{len(merged)} companies merged, {len(orphans)} dropped"]


def make_plan(conn: psycopg.Connection) -> Plan:
    """No as-of filter: this corrects the store, like extraction. Links keep their filing's time."""
    nodes = {row[0]: row[1:] for row in conn.execute(
        "SELECT node_id, name, normalized_name, company_id FROM graph_nodes ORDER BY node_id")}
    links = conn.execute("SELECT link_id, source_node, relation, target_node, accession, section,"
                         " quote FROM graph_links ORDER BY link_id").fetchall()
    ours = our_companies(conn)
    plan = Plan(names={n: row[0] for n, row in nodes.items()})

    groups: dict[str, list[int]] = {}
    for node, (name, _, _) in nodes.items():
        groups.setdefault(node_key(name), []).append(node)
    stays: dict[int, int] = {}
    for key, group in groups.items():
        # one of our ten companies first, then the node that has the key already, then the oldest
        keep = min(group, key=lambda n: (nodes[n][2] is None, nodes[n][1] != key, n))
        stays |= dict.fromkeys(group, keep)
        plan.merge_nodes |= {n: keep for n in group if n != keep}
        if nodes[keep][1] != key:
            plan.new_keys[keep] = key

    # links that keep their node come first, so that of two equal links the moved one is removed
    seen, linked = set(), set()
    for link_id, source, relation, target, accession, section, quote in sorted(
            links, key=lambda row: (row[1] in plan.merge_nodes, row[0])):
        name, _, company_id = nodes[source]
        what = f"{name} {relation} {nodes[target][0]}"
        known_as = ours[company_id][1] if company_id is not None else spellings(name)
        new_source, new_target = stays[source], stays[target]
        statement = (new_source, relation, new_target, accession, section)
        if only_as_owner(known_as, quote):
            plan.remove_links[link_id] = f"{what}: the quote names it only as an owner"
        elif new_source == new_target:
            plan.remove_links[link_id] = f"{what}: one company"
        elif statement in seen:
            plan.remove_links[link_id] = f"{what}: the same as {nodes[new_source][0]}, in the same filing"
        else:
            if target != new_target:
                raise ValueError(f"link {link_id}: its target {nodes[target][0]} is not one of our nodes")
            seen.add(statement)
            linked |= {new_source, new_target}
            if new_source != source:
                plan.move_links[link_id] = new_source
    plan.remove_nodes = [n for n in nodes if n in plan.merge_nodes or n not in linked]
    plan.new_keys = {n: key for n, key in plan.new_keys.items() if n in linked}
    return plan


def apply_plan(conn: psycopg.Connection, plan: Plan) -> None:
    with conn.transaction():
        conn.execute("DELETE FROM graph_links WHERE link_id = ANY(%s)", (list(plan.remove_links),))
        for link_id, node in plan.move_links.items():
            conn.execute("UPDATE graph_links SET source_node = %s WHERE link_id = %s", (node, link_id))
        conn.execute("DELETE FROM graph_nodes WHERE node_id = ANY(%s)", (plan.remove_nodes,))
        for node, key in plan.new_keys.items():
            conn.execute("UPDATE graph_nodes SET normalized_name = %s WHERE node_id = %s", (key, node))


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply today's naming rules to the stored graph.")
    parser.add_argument("--apply", action="store_true", help="write the changes; default: only print")
    args = parser.parse_args()
    with (connect() if args.apply else connect_ro()) as conn:
        plan = make_plan(conn)
        print("\n".join(plan.lines()))
        if args.apply:
            apply_plan(conn, plan)
        print("applied" if args.apply else "dry run: nothing was changed; add --apply to change it")


if __name__ == "__main__":
    main()
