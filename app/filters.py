"""Small, bounded query language. All face-level predicates bind to one actual face."""

from __future__ import annotations

import json
import re
import sqlite3
from functools import lru_cache
from typing import Any

from .core import check, clean, one


def covers(ranges: str, text: str) -> int:
    if len(ranges) > 8192:
        return check_ranges(ranges, text)
    return cached_coverage(ranges, text)


def check_ranges(ranges: str, text: str) -> int:
    points = sorted(set(map(ord, text)))
    i = 0
    for a, b in json.loads(ranges):
        if points[i] < a:
            return 0
        while points[i] <= b:
            i += 1
            if i >= len(points):
                return 1
    return 0


cached_coverage = lru_cache(maxsize=4096)(check_ranges)

SORT = {
    "recent": "f.added DESC,f.id DESC",
    "name": "fold(name) ASC",
    "name_desc": "fold(name) DESC",
    "updated": "f.updated DESC",
    "rating": "p.rating DESC",
    "styles": "styles DESC",
    "popularity": "coalesce(json_extract(f.ranking,'$.popularity'),999999)",
    "trending": "coalesce(json_extract(f.ranking,'$.trending'),999999)",
}
BASE = """ FROM families f JOIN personal p ON p.family_id=f.id JOIN releases r ON r.id=f.active """
NAME = "coalesce(nullif(p.display_name,''),f.name)"
CATEGORY = "coalesce(nullif(p.category,''),r.category)"
STYLES = "(SELECT count(*) FROM faces st WHERE st.release_id=r.id)"
FSEL = " JOIN faces x ON x.release_id=r.id JOIN files b ON b.id=x.file_id "


def compile_query(req: dict[str, Any]) -> tuple[str, list[Any]]:
    check(isinstance(req, dict))
    q = clean(req.get("q", ""), 180, True)
    values: list[Any] = []
    with_archived = False
    count = 0
    face = False

    def param(value: Any) -> str:
        values.append(value)
        return "?"

    def visit(r: dict, depth: int) -> str:
        nonlocal count, face, with_archived
        count += 1
        check(
            depth <= 8 and count <= 60 and isinstance(r, dict),
            "Invalid filter or too many rules",
        )
        for typ, op in [("all", " AND "), ("any", " OR ")]:
            if typ in r:
                check(len(r) == 1 and isinstance(r[typ], list))
                return (
                    "("
                    + (
                        op.join(visit(i, depth + 1) for i in r[typ])
                        or ("1" if typ == "all" else "0")
                    )
                    + ")"
                )
        if "not" in r:
            outer = face
            face = False
            negative = visit(r["not"], depth + 1)
            if face:
                negative = (
                    "EXISTS(SELECT 1 FROM faces x JOIN files b ON b.id=x.file_id WHERE x.release_id=r.id AND ("
                    + negative
                    + "))"
                )
            face = outer
            return "NOT (" + negative + ")"
        k = r.get("field")
        v = r.get("value")
        comp = r.get("op", "eq")
        check(isinstance(k, str) and comp in ("eq", "gte", "lte"), "Invalid predicate")
        op = {"eq": "=", "gte": ">=", "lte": "<="}[comp]
        if k == "archived":
            check(type(v) is bool)
            with_archived = True
            return "p.archived=" + param(v)
        if k == "query":
            tokens = re.findall(r"[^\W_]+", clean(v, 180), re.UNICODE)
            if not tokens:
                return "0"
            return (
                "f.id IN (SELECT rowid FROM search WHERE search MATCH "
                + param(" AND ".join('"' + tok + '"*' for tok in tokens))
                + ")"
            )
        if k in ("category", "license", "source", "added"):
            col = {
                "category": CATEGORY,
                "license": "r.license",
                "source": "f.source",
                "added": "date(f.added)",
            }[k]
            return f"{col} {op} {param(clean(v))} COLLATE NOCASE"
        if k in ("tag", "collection"):
            check(type(v) is int and 0 < v < 2**63)
            field = "font_tags" if k == "tag" else "collection_fonts"
            return f"EXISTS(SELECT 1 FROM {field} t WHERE t.family_id=f.id AND t.{k}_id={param(v)})"
        if k in ("styles", "rating", "width", "weight"):
            check(type(v) is int and 0 <= v <= 100000)
            if k in ("width", "weight"):
                face = True
            if k == "weight" and comp in ("gte", "lte"):
                edge = "max" if comp == "gte" else "min"
                return (
                    "(x.weight"
                    + op
                    + param(v)
                    + " OR EXISTS(SELECT 1 FROM json_each(x.axes) ax WHERE ax.value->>'tag'='wght' AND ax.value->>'"
                    + edge
                    + "'"
                    + op
                    + param(v)
                    + "))"
                )
            if k == "weight" and comp == "eq":
                return (
                    "(x.weight="
                    + param(v)
                    + " OR EXISTS(SELECT 1 FROM json_each(x.axes) ax WHERE ax.value->>'tag'='wght' AND "
                    + param(v)
                    + " BETWEEN ax.value->>'min' AND ax.value->>'max'))"
                )
            return (
                {
                    "rating": "coalesce(p.rating,0)",
                    "styles": STYLES,
                    "width": "x.width",
                    "weight": "x.weight",
                }[k]
                + op
                + param(v)
            )
        if k in (
            "favorite",
            "variable",
            "italic",
            "color",
            "untagged",
            "recent",
            "commercial",
        ):
            check(type(v) is bool)
            if k in ("variable", "italic", "color"):
                if not v:
                    prop = {
                        "variable": "test.axes!='[]'",
                        "italic": "(test.italic OR EXISTS(SELECT 1 FROM json_each(test.axes) a WHERE a.value->>'tag'='ital' AND a.value->>'max'>=1))",
                        "color": "test.color",
                    }[k]
                    return (
                        "NOT EXISTS(SELECT 1 FROM faces test WHERE test.release_id=r.id AND "
                        + prop
                        + ")"
                    )
                face = True
            expr = {
                "favorite": "p.favorite",
                "variable": "x.axes!='[]'",
                "italic": "(x.italic OR EXISTS(SELECT 1 FROM json_each(x.axes) a WHERE a.value->>'tag'='ital' AND a.value->>'max'>=1))",
                "color": "x.color",
                "untagged": "NOT EXISTS(SELECT 1 FROM font_tags ft WHERE ft.family_id=f.id)",
                "recent": "datetime(f.added)>=datetime('now','-30 days')",
                "commercial": "json_extract(r.permissions,'$.commercial')",
            }[k]
            return "(" + expr + ")=" + param(v)
        face = True
        if k == "format":
            return "b.format=" + param(clean(v, 10).upper())
        if k in ("script", "feature"):
            return (
                f"EXISTS(SELECT 1 FROM json_each(x.{k}s) WHERE value="
                + param(clean(v, 80))
                + " COLLATE NOCASE)"
            )
        if k == "characters":
            chars = "".join(dict.fromkeys(i for i in clean(v, 200) if i not in "\n\r\t"))
            check(chars)
            return "covers(x.coverage," + param(chars) + ")"
        raise ValueError("Unknown search field")

    expr = visit(req.get("rules", {"all": []}), 0)
    if face:
        expr = (
            "EXISTS(SELECT 1 FROM faces x JOIN files b ON b.id=x.file_id WHERE x.release_id=r.id AND ("
            + expr
            + "))"
        )
    if q:
        tokens = re.findall(r"[^\W_]+", q, re.UNICODE)
        if not tokens:
            return "0", []
        expr += (
            " AND f.id IN (SELECT rowid FROM search WHERE search MATCH "
            + param(" AND ".join('"' + tok + '"*' for tok in tokens))
            + ")"
        )
    if not with_archived:
        expr = "p.archived=0 AND (" + expr + ")"
    return expr, values


def search_ids(c: sqlite3.Connection, req: dict, *, page: bool = True) -> tuple[list[int], int]:
    expr, args = compile_query(req)
    key = req.get("sort", "recent")
    check(isinstance(key, str) and key in SORT, "Invalid sort field")
    sql = (
        f"SELECT f.id,{NAME} AS name,{STYLES} AS styles"
        + BASE
        + " WHERE "
        + expr
        + " ORDER BY "
        + SORT[key]
        + ",f.id"
    )
    # SQLite cannot refer to an alias inside an ORDER BY function unambiguously.
    sql = sql.replace("fold(name)", f"fold({NAME})")
    total = one(c, "SELECT count(*)" + BASE + " WHERE " + expr, tuple(args))[0]
    if page:
        limit = req.get("limit", 36)
        off = req.get("offset", 0)
        check(
            type(limit) is int and 1 <= limit <= 200 and type(off) is int and 0 <= off <= 10000000,
            "Invalid page",
        )
        sql += " LIMIT ? OFFSET ?"
        args.extend([limit, off])
    return [r[0] for r in c.execute(sql, args)], total


def reindex(c: sqlite3.Connection, fid: int) -> None:
    c.execute("DELETE FROM search WHERE rowid=?", (fid,))
    c.execute(
        """INSERT INTO search(rowid,text) SELECT f.id,
    f.name||' '||p.display_name||' '||r.designer||' '||r.foundry||' '||r.description||' '||r.category||' '||p.category||' '||p.notes||' '||
    coalesce((SELECT group_concat(style,' ') FROM faces WHERE release_id=r.id),'')||' '||
    coalesce((SELECT group_concat(t.name,' ') FROM tags t JOIN font_tags ft ON ft.tag_id=t.id WHERE ft.family_id=f.id),'')"""
        + BASE
        + " WHERE f.id=?",
        (fid,),
    )
