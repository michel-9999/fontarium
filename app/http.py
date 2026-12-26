"""Authenticated API and minimal public owner setup."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fontTools.unicodedata import Blocks

from .catalog import RIGHTS, blob, summaries
from .core import (
    OK,
    SECURE,
    TOKEN,
    check,
    clean,
    db,
    dumps,
    ids,
    norm,
    now,
    one,
    setting,
)
from .filters import BASE, CATEGORY, compile_query, reindex, search_ids

public = APIRouter()
private = APIRouter()
hasher = PasswordHasher()
gate = threading.Lock()
failures: dict[str, list[float]] = {}
COOKIE = "fontarium_session"


def digest(v: str) -> str:
    return hashlib.sha256(v.encode()).hexdigest()


def login_cookie(r: Response, c: sqlite3.Connection) -> None:
    key = secrets.token_urlsafe(36)
    c.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
    c.execute(
        "INSERT INTO sessions VALUES(?,1,?)",
        (digest(key), int(time.time()) + 7 * 86400),
    )
    r.set_cookie(COOKIE, key, max_age=7 * 86400, httponly=True, samesite="strict", secure=SECURE)


def require_user(request: Request) -> str:
    token = request.cookies.get(COOKIE)
    if token:
        with db() as c:
            r = c.execute(
                "SELECT username FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token=? AND s.expires>?",
                (digest(token), time.time()),
            ).fetchone()
            if r:
                return str(r[0])
    raise HTTPException(401, "Please sign in")


@public.get("/setup/status")
def setup_status() -> dict:
    with db() as c:
        return {"initialized": bool(c.execute("SELECT id FROM users").fetchone())}


def guard(req: Request) -> str:
    ip = req.client.host if req.client else "local"
    now_ts = time.monotonic()
    failures[ip] = [t for t in failures.get(ip, []) if t > now_ts - 300]
    check(len(failures[ip]) < 10, "Too many attempts. Try again in five minutes.", 429)
    failures[ip].append(now_ts)
    return ip


@public.post("/setup")
def setup(data: dict, request: Request, response: Response) -> dict:
    user = clean(data.get("username"), 64)
    pw = data.get("password")
    check(
        isinstance(pw, str) and 12 <= len(pw) <= 512,
        "Choose a password with at least 12 characters.",
    )
    assert isinstance(pw, str)
    with gate, db(True) as c:
        check(not c.execute("SELECT id FROM users").fetchone(), "Already set up", 409)
        ip = guard(request)
        secret = TOKEN.read_bytes().strip()
        check(
            len(secret) == 36
            and secrets.compare_digest(secret, str(data.get("token", "")).strip().encode()),
            "Invalid setup token",
            403,
        )
        c.execute("INSERT INTO users VALUES (1,?,?,?)", (user, hasher.hash(pw), now()))
        login_cookie(response, c)
        failures.pop(ip, None)
    TOKEN.unlink(missing_ok=True)
    return {"username": user}


@public.post("/auth/login")
def login(data: dict, request: Request, response: Response) -> dict:
    user = clean(data.get("username"), 64)
    pw = data.get("password")
    check(isinstance(pw, str) and 0 < len(pw) <= 512)
    assert isinstance(pw, str)
    with gate:
        ip = guard(request)
        with db() as c:
            r = c.execute("SELECT * FROM users").fetchone()
        valid = False
        if r:
            try:
                valid = hasher.verify(r["password"], pw) and user == r["username"]
            except VerificationError:
                pass
        check(valid, "Invalid username or password", 401)
        with db(True) as c:
            c.execute(
                "DELETE FROM sessions WHERE token=?",
                (digest(request.cookies.get(COOKIE, "")),),
            )
            login_cookie(response, c)
        failures.pop(ip, None)
    return {"username": user}


@private.post("/auth/logout")
def logout(request: Request, response: Response) -> dict:
    with db(True) as c:
        c.execute(
            "DELETE FROM sessions WHERE token=?",
            (digest(request.cookies.get(COOKIE, "")),),
        )
    response.delete_cookie(COOKIE, secure=SECURE, httponly=True, samesite="strict")
    return OK


@private.get("/auth/me")
def me(user: str = Depends(require_user)) -> dict:
    return {"username": user}


def objects(c: sqlite3.Connection, table: str) -> list[dict]:
    if table == "tags":
        return [
            dict(x)
            for x in c.execute(
                "SELECT t.id,t.name,t.color,t.description,count(m.family_id) FILTER(WHERE m.family_id NOT IN (SELECT family_id FROM personal WHERE archived)) AS count FROM tags t LEFT JOIN font_tags m ON m.tag_id=t.id GROUP BY t.id ORDER BY t.normalized"
            )
        ]
    if table == "collections":
        return [
            dict(x)
            for x in c.execute(
                "SELECT t.id,t.name,t.color,t.parent_id,t.position,count(m.family_id) FILTER(WHERE m.family_id NOT IN (SELECT family_id FROM personal WHERE archived)) AS count FROM collections t LEFT JOIN collection_fonts m ON m.collection_id=t.id GROUP BY t.id ORDER BY t.position,t.name COLLATE NOCASE,t.id"
            )
        ]
    key = "rules" if table == "smart" else "data"
    return [
        {"id": r["id"], "name": r["name"], key: json.loads(r[key])}
        for r in c.execute(f"SELECT * FROM {table} ORDER BY id")
    ]


@private.get("/library")
@private.get("/fonts/facets")
def library() -> dict:
    with db() as c:
        counts = one(
            c,
            """SELECT count(*) FILTER(WHERE p.archived=0) AS 'all',count(*) FILTER(WHERE f.source='local' AND p.archived=0) local, count(*) FILTER(WHERE p.archived=1) archived,
        count(*) FILTER(WHERE f.source='google' AND p.archived=0) google,count(*) FILTER(WHERE p.favorite AND p.archived=0) favorites,
        count(*) FILTER(WHERE p.archived=0 AND datetime(f.added)>=datetime('now','-30 days')) recent FROM families f JOIN personal p ON p.family_id=f.id""",
        )
        out = {
            "counts": dict(counts),
            "last_sync": setting(c, "last_sync"),
            "rankings": bool(setting(c, "rankings")),
            "categories": [
                x[0] for x in c.execute("SELECT DISTINCT " + CATEGORY + BASE + " ORDER BY 1")
            ],
        }
        for k in ("scripts", "features"):
            out[k] = [
                x[0]
                for x in c.execute(
                    f"SELECT DISTINCT v.value FROM families f JOIN faces x ON x.release_id=f.active JOIN json_each(x.{k}) v ORDER BY 1"
                )
            ]
        for k in ("tags", "collections", "smart"):
            out[k] = objects(c, k)
        return out


@private.post("/fonts/search")
def search(data: dict) -> dict:
    with db() as c:
        results, total = search_ids(c, data)
        return {"total": total, "items": summaries(c, results)}


@private.get("/fonts")
def fonts(q: str = "", limit: int = 36, offset: int = 0, sort: str = "recent") -> dict:
    return search(dict(q=q, limit=limit, offset=offset, sort=sort))


@private.get("/fonts/{fid}")
def detail(fid: int, release_id: int | None = None) -> dict:
    with db() as c:
        rows = summaries(c, [fid], True, release_id)
        check(rows, "Family or release not found", 404)
        return rows[0]


def edit_members(c: sqlite3.Connection, fids: list[int], action: str, target: int | None) -> None:
    if action in ("favorite", "unfavorite"):
        c.executemany(
            "UPDATE personal SET favorite=? WHERE family_id=?",
            ((action == "favorite", i) for i in fids),
        )
        return
    check(
        action in ("add_tag", "remove_tag", "add_collection", "remove_collection")
        and type(target) is int
    )
    tag = action.endswith("_tag")
    table = "font_tags" if tag else "collection_fonts"
    column = "tag_id" if tag else "collection_id"
    one(
        c,
        "SELECT id FROM " + ("tags" if tag else "collections") + " WHERE id=?",
        (target,),
    )
    sql = (
        f"INSERT OR IGNORE INTO {table} VALUES (?,?)"
        if action.startswith("add_")
        else f"DELETE FROM {table} WHERE family_id=? AND {column}=?"
    )
    c.executemany(sql, ((i, target) for i in fids))
    if tag:
        for i in fids:
            reindex(c, i)


@private.post("/bulk")
def bulk(data: dict) -> dict:
    with db(True) as c:
        fids = (
            search_ids(c, data["search"], page=False)[0]
            if "search" in data
            else ids(data.get("ids"))
        )
        found = one(
            c,
            "SELECT count(*) FROM families WHERE id IN (SELECT value FROM json_each(?))",
            (dumps(fids),),
        )[0]
        check(found == len(fids), "Some families no longer exist", 409)
        edit_members(c, fids, data.get("action", ""), data.get("target_id"))
        return {"count": len(fids)}


@private.patch("/fonts/{fid}/personal")
def personal(fid: int, data: dict) -> dict:
    with db(True) as c:
        rid = one(c, "SELECT active FROM families WHERE id=?", (fid,))[0]
        for k, v in data.items():
            if k in ("tags", "collections"):
                name = "font_tags" if k == "tags" else "collection_fonts"
                c.execute(f"DELETE FROM {name} WHERE family_id=?", (fid,))
                for item in ids(v):
                    edit_members(c, [fid], "add_" + k[:-1], item)
                continue
            if k == "rating":
                check(v is None or (type(v) is int and 1 <= v <= 5))
            elif k in ("favorite", "archived"):
                check(type(v) is bool)
            elif k == "preferred_face":
                if v is not None:
                    one(c, "SELECT id FROM faces WHERE id=? AND release_id=?", (v, rid))
            elif k in ("display_name", "category", "notes"):
                v = clean(v, 32000 if k == "notes" else 180, True)
            else:
                raise ValueError("Invalid personal field")
            c.execute(f"UPDATE personal SET {k}=? WHERE family_id=?", (v, fid))
        reindex(c, fid)
    return OK


@private.patch("/fonts/{fid}/preferred-release")
def prefer(fid: int, data: dict) -> dict:
    with db(True) as c:
        rid = one(
            c,
            "SELECT id FROM releases WHERE id=? AND family_id=?",
            (data.get("release_id"), fid),
        )[0]
        c.execute(
            "UPDATE families SET active=?,pinned=(latest!=?) WHERE id=?",
            (rid, rid, fid),
        )
        reindex(c, fid)
    return OK


@private.patch("/releases/{rid}/permissions")
def permission(rid: int, data: dict) -> dict:
    with db(True) as c:
        p = json.loads(one(c, "SELECT permissions FROM releases WHERE id=?", (rid,))[0])
        basis = clean(data.get("basis"), 1000)
        for k in RIGHTS:
            if k in data:
                check(type(data[k]) is bool)
                p[k] = data[k]
        c.execute(
            "UPDATE releases SET permissions=?,basis=? WHERE id=?",
            (dumps(p), basis, rid),
        )
    return OK


@private.get("/faces/{face_id}/glyphs")
def glyphs(
    face_id: int, start: int = 0, end: int = 0x10FFFF, offset: int = 0, limit: int = 100
) -> dict:
    check(0 <= start <= end <= 0x10FFFF and 0 <= offset <= 0x110000 and 1 <= limit <= 2048)
    with db() as c:
        ranges = json.loads(one(c, "SELECT coverage FROM faces WHERE id=?", (face_id,))[0])
    blocks = []
    j = 0
    items: list[dict] = []
    total = 0
    for a, b, n in zip(Blocks.RANGES, Blocks.RANGES[1:] + [0x110000], Blocks.VALUES):
        while j < len(ranges) and ranges[j][1] < a:
            j += 1
        if j >= len(ranges):
            break
        if ranges[j][0] < b:
            blocks.append({"name": n, "start": a, "end": b - 1})
    for a, b in ranges:
        lo = max(start, a)
        hi = min(end, b)
        if lo > hi:
            continue
        count = hi - lo + 1
        if total + count > offset and len(items) < limit:
            first = lo + max(0, offset - total)
            for cp in range(first, min(hi + 1, first + limit - len(items))):
                items.append({"codepoint": cp, "name": unicodedata.name(chr(cp), "Unassigned")})
        total += count
    return {"items": items, "total": total, "blocks": blocks}


@private.get("/faces/{face_id}/preview")
def preview(face_id: int) -> FileResponse:
    from .ingest import preview as get_preview

    with db() as c:
        r = one(
            c,
            "SELECT b.hash,x.idx,b.format,r.permissions FROM faces x JOIN releases r ON r.id=x.release_id JOIN files b ON b.id=x.file_id WHERE x.id=?",
            (face_id,),
        )
    perms = json.loads(r["permissions"])
    check(
        perms["preview"] and (r["format"] not in ("TTC", "OTC") or perms["convert"]),
        "Review preview and conversion rights first",
        403,
    )
    try:
        path, mime = get_preview(r["hash"], r["idx"], r["format"], perms["convert"])
    except Exception as ex:
        raise HTTPException(422, "Unable to generate a preview for this face") from ex
    check(path.is_file(), "Font missing from storage", 404)
    return FileResponse(path, media_type=mime, headers={"Cache-Control": "private, no-store"})


@private.get("/files/{file_id}/download")
def download(file_id: int) -> FileResponse:
    with db() as c:
        r = one(
            c,
            "SELECT b.hash,rf.name FROM files b JOIN release_files rf ON rf.file_id=b.id WHERE b.id=?",
            (file_id,),
        )
    path = blob(r["hash"])
    check(path.is_file() and not path.is_symlink(), "Original missing", 404)
    return FileResponse(path, media_type="application/octet-stream", filename=Path(r["name"]).name)


KINDS = {
    "tags": "tags",
    "collections": "collections",
    "smart-collections": "smart",
    "presets": "presets",
}


# Register concrete paths, never a catch-all covering other API resources.
def resource(kind: str, table: str) -> None:
    path = "/" + kind

    @private.get(path, name="list_" + table)
    def listing() -> list:
        with db() as c:
            return objects(c, table)

    def save(data: dict, oid: int | None) -> dict:
        with db(True) as c:
            old = (
                dict(one(c, f"SELECT * FROM {table} WHERE id=?", (oid,))) if oid is not None else {}
            )
            name = clean(data.get("name", old.get("name")), 90)
            fields: dict[str, Any] = {"name": name}
            if table in ("tags", "collections"):
                color = data.get("color", old.get("color", "#c15374"))
                check(
                    isinstance(color, str) and re.fullmatch("#[0-9a-fA-F]{6}", color),
                    "Expected a hex color",
                )
                fields["color"] = color
                if table == "tags":
                    fields.update(
                        normalized=norm(name),
                        description=clean(
                            data.get("description", old.get("description", "")),
                            1000,
                            True,
                        ),
                    )
                else:
                    par = data.get("parent_id", old.get("parent_id"))
                    ancestor = par
                    seen = {oid}
                    while ancestor is not None:
                        check(
                            type(ancestor) is int and ancestor not in seen,
                            "Collection nesting would create a cycle",
                        )
                        seen.add(ancestor)
                        ancestor = one(
                            c,
                            "SELECT parent_id FROM collections WHERE id=?",
                            (ancestor,),
                        )[0]
                    fields["parent_id"] = par
                    position = data.get("position", old.get("position"))
                    if position is None:
                        position = 0
                    check(type(position) is int and 0 <= position <= 999999)
                    fields["position"] = position
            else:
                key = "rules" if table == "smart" else "data"
                value = data.get(key, json.loads(old.get(key, "{}")))
                if key == "rules":
                    compile_query({"rules": value})
                encoded = dumps(value)
                check(len(encoded.encode()) <= 8388608, "Preset exceeds 8 MiB", 413)
                fields[key] = encoded
            if oid is None:
                oid = c.execute(
                    f"INSERT INTO {table}({','.join(fields)}) VALUES({','.join('?' * len(fields))})",
                    tuple(fields.values()),
                ).lastrowid
            else:
                c.execute(
                    f"UPDATE {table} SET " + ",".join(k + "=?" for k in fields) + " WHERE id=?",
                    (*fields.values(), oid),
                )
                if table == "tags":
                    for r in c.execute("SELECT family_id FROM font_tags WHERE tag_id=?", (oid,)):
                        reindex(c, r[0])
            return next(i for i in objects(c, table) if i["id"] == oid)

    @private.post(path, name="create_" + table)
    def new(data: dict) -> dict:
        return save(data, None)

    @private.patch(path + "/{oid}", name="patch_" + table)
    def edit(oid: int, data: dict) -> dict:
        return save(data, oid)

    @private.delete(path + "/{oid}", name="delete_" + table)
    def delete(oid: int) -> dict:
        with db(True) as c:
            affected = (
                c.execute("SELECT family_id FROM font_tags WHERE tag_id=?", (oid,)).fetchall()
                if table == "tags"
                else []
            )
            if table == "collections":
                check(
                    not c.execute("SELECT 1 FROM collections WHERE parent_id=?", (oid,)).fetchone(),
                    "Move child collections before deleting this collection.",
                    409,
                )
            check(
                c.execute(f"DELETE FROM {table} WHERE id=?", (oid,)).rowcount,
                "Not found",
                404,
            )
            for r in affected:
                reindex(c, r[0])
        return OK


for route, key in KINDS.items():
    resource(route, key)


@private.post("/tags/{tid}/merge")
def merge(tid: int, data: dict) -> dict:
    target = data.get("target_id")
    check(type(target) is int and target != tid)
    with db(True) as c:
        one(c, "SELECT id FROM tags WHERE id=?", (target,))
        one(c, "SELECT id FROM tags WHERE id=?", (tid,))
        fids = [r[0] for r in c.execute("SELECT family_id FROM font_tags WHERE tag_id=?", (tid,))]
        c.execute("DELETE FROM tags WHERE id=?", (tid,))
        edit_members(c, fids, "add_tag", target)
        for r in c.execute("SELECT id,rules FROM smart").fetchall():

            def fix(node: dict) -> None:
                if node.get("field") == "tag" and node.get("value") == tid:
                    node["value"] = target
                for child in node.get("any", []) + node.get("all", []):
                    fix(child)
                if "not" in node:
                    fix(node["not"])

            rules = json.loads(r[1])
            fix(rules)
            c.execute("UPDATE smart SET rules=? WHERE id=?", (dumps(rules), r[0]))
    return OK


@private.api_route("/fonts/{fid}/tags/{tid}", methods=["PUT", "DELETE"])
def membership_tag(request: Request, fid: int, tid: int) -> dict:
    return bulk(
        {
            "action": "add_tag" if request.method == "PUT" else "remove_tag",
            "ids": [fid],
            "target_id": tid,
        }
    )


@private.api_route("/collections/{cid}/fonts/{fid}", methods=["PUT", "DELETE"])
def membership_collection(request: Request, cid: int, fid: int) -> dict:
    return bulk(
        {
            "action": "add_collection" if request.method == "PUT" else "remove_collection",
            "ids": [fid],
            "target_id": cid,
        }
    )
