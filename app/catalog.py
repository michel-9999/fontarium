"""Release installation and projection. Immutable binaries live outside of SQLite."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from pathlib import Path

from .core import LIB, check, dumps, norm, now, one
from .filters import CATEGORY, NAME, reindex

RIGHTS = ("preview", "convert", "export", "commercial")


def blob(h: str) -> Path:
    if not re.fullmatch("[0-9a-f]{64}", h):
        raise ValueError("Invalid original digest")
    return LIB / "blobs" / "sha256" / h[:2] / h


def store_item(
    c: sqlite3.Connection,
    item: dict,
    job: int,
    rights: dict,
    resolve: int | None = -1,
    observed: set[str] | None = None,
) -> str:
    name = item["name"]
    key = item.get("key")
    source = item["source"]
    google = source == "google"
    check(bool(item["faces"]), "No faces found")
    known = c.execute(
        "SELECT f.*,r.foundry,r.version,r.permissions,r.license_text FROM families f JOIN releases r ON r.id=f.latest WHERE "
        + ("f.provider_key=?" if google else "f.source='local' AND f.normalized=?"),
        (key if google else norm(name),),
    ).fetchall()
    family = None
    hset = {(x["hash"], x["index"]) for x in item["faces"]}
    if google:
        if known:
            family = known[0]
        elif observed is not None:
            # Follow an upstream directory move only when the old path disappeared and all source binaries agree.
            candidates = c.execute(
                "SELECT * FROM families WHERE normalized=? AND source='google'",
                (norm(name),),
            ).fetchall()
            matches = [
                r
                for r in candidates
                if r["provider_key"] not in observed
                and {
                    (x[0], x[1])
                    for x in c.execute(
                        "SELECT b.hash,x.idx FROM faces x JOIN files b ON x.file_id=b.id WHERE x.release_id=?",
                        (r["latest"],),
                    )
                }
                == hset
            ]
            if len(matches) == 1:
                family = matches[0]
                c.execute("UPDATE families SET provider_key=? WHERE id=?", (key, family["id"]))
    else:
        if resolve != -1:
            if resolve is not None:
                family = one(
                    c,
                    "SELECT f.*,r.permissions,r.version,r.license_text FROM families f JOIN releases r ON r.id=f.latest WHERE f.id=? AND f.source='local'",
                    (resolve,),
                )
        elif known:

            def compatible(candidate: sqlite3.Row) -> bool:
                if item["foundry"] or candidate["foundry"]:
                    return bool(item["foundry"]) and norm(candidate["foundry"]) == norm(
                        item["foundry"]
                    )
                prior = c.execute(
                    "SELECT metadata FROM faces WHERE release_id=? LIMIT 1",
                    (candidate["latest"],),
                ).fetchone()
                if not prior:
                    return False
                left = json.loads(prior[0])
                right = item["faces"][0]["metadata"]
                # Font producers sometimes omit name ID 8. Require corroborating origin evidence.
                return (
                    bool(right.get("copyright"))
                    and norm(left.get("copyright", "")) == norm(right["copyright"])
                    and any(
                        right.get(k) and right[k] == left.get(k)
                        for k in ("vendor_id", "designer", "vendor_url", "postscript")
                    )
                )

            candidates = [r for r in known if compatible(r)]
            if len(candidates) == 1:
                family = candidates[0]
            else:
                for r in known:
                    if hset.issubset(
                        {
                            (x[0], x[1])
                            for x in c.execute(
                                "SELECT b.hash,x.idx FROM faces x JOIN files b ON x.file_id=b.id WHERE x.release_id=?",
                                (r["latest"],),
                            )
                        }
                    ):
                        family = r
                        break
                if family is None:
                    if not any(
                        json.loads(x[0])["manifest"] == item["manifest"]
                        for x in c.execute("SELECT item FROM reviews WHERE job_id=?", (job,))
                    ):
                        c.execute(
                            "INSERT INTO reviews(job_id,item,candidates) VALUES (?,?,?)",
                            (
                                job,
                                dumps(item),
                                dumps(
                                    [
                                        {
                                            "id": r["id"],
                                            "name": r["name"]
                                            + " · "
                                            + (r["foundry"] or "Unknown foundry")
                                            + " · "
                                            + r["version"],
                                        }
                                        for r in known
                                    ]
                                ),
                            ),
                        )
                    return "review"
        key = key or "local:" + uuid.uuid4().hex
    when = now()
    if family:
        fid = family["id"]
        prev = family["latest"]
        prior = c.execute(
            "SELECT id FROM releases WHERE family_id=? AND manifest=?",
            (fid, item["manifest"]),
        ).fetchone()
        if prior and google:
            c.execute(
                "UPDATE families SET latest=?,active=CASE WHEN pinned THEN active ELSE ? END,missing=0 WHERE id=?",
                (prior[0], prior[0], fid),
            )
            reindex(c, fid)
            return "unchanged"
    else:
        fid = c.execute(
            "INSERT INTO families(name,normalized,source,provider_key,added,updated) VALUES (?,?,?,?,?,?)",
            (name, norm(name), source, key, when, when),
        ).lastrowid
        c.execute("INSERT INTO personal(family_id) VALUES (?)", (fid,))
        prev = None
    merge = False
    manifest = item["manifest"]
    notice = item.get("license_text", "")
    automatic = (
        google and item.get("license") in {"OFL-1.1", "Apache-2.0", "UFL-1.0"} and bool(notice)
    )
    perms = {k: bool(automatic if google else rights.get(k, False)) for k in RIGHTS}
    if automatic and item["license"] == "UFL-1.0":
        perms["convert"] = False
    if not google and family:
        existing = list(
            c.execute(
                "SELECT x.style,x.idx,b.hash FROM faces x JOIN files b ON b.id=x.file_id WHERE release_id=?",
                (prev,),
            )
        )
        current = {(r["hash"], r["idx"]) for r in existing}
        old_notices = {
            rec[0]
            for rec in c.execute(
                "SELECT b.hash FROM release_files rf JOIN files b ON b.id=rf.file_id WHERE rf.release_id=? AND rf.role!='font'",
                (prev,),
            )
        }
        new_notices = {rec["hash"] for rec in item["files"] if rec["role"] != "font"}
        same = hset.issubset(current)
        if same and new_notices.issubset(old_notices):
            return "duplicate"
        # Another cut joins the active family, a new binary for an existing style starts a fresh version.
        merge = same or not {norm(x["style"]) for x in item["faces"]}.intersection(
            norm(x["style"]) for x in existing
        )
        if merge:
            manifest = hashlib.sha256(
                dumps([sorted(hset | current), sorted(new_notices | old_notices)]).encode()
            ).hexdigest()
            old = json.loads(family["permissions"])
            perms = old if same else {k: perms[k] and old[k] for k in RIGHTS}
            if family["license_text"] and family["license_text"] != notice:
                notice = (family["license_text"] + "\n" + notice).strip()
    if not google:
        prior = c.execute(
            "SELECT id FROM releases WHERE family_id=? AND manifest=?", (fid, manifest)
        ).fetchone()
        if prior:
            return "duplicate"
    rid = c.execute(
        """INSERT INTO releases(family_id,manifest,revision,version,category,designer,foundry,description,metadata,license,
        license_text,license_url,permissions,basis,created) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            fid,
            manifest,
            item.get("revision", ""),
            item["version"],
            item["category"],
            item["designer"],
            item["foundry"],
            item["description"],
            dumps(item.get("metadata", {})),
            item["license"],
            notice,
            item.get("license_url", ""),
            dumps(perms),
            "Upstream license" if automatic else ("Owner at import" if any(perms.values()) else ""),
            when,
        ),
    ).lastrowid
    if merge:
        c.execute(
            "INSERT INTO release_files SELECT ?,file_id,name,role FROM release_files WHERE release_id=?",
            (rid, prev),
        )
        c.execute(
            """INSERT INTO faces(release_id,file_id,idx,style,weight,width,italic,color,axes,instances,features,scripts,coverage,fsType,metadata)
          SELECT ?,file_id,idx,style,weight,width,italic,color,axes,instances,features,scripts,coverage,fsType,metadata FROM faces WHERE release_id=?""",
            (rid, prev),
        )
    filemap = {}
    for f in item["files"]:
        h = f["hash"]
        if blob(h).is_symlink() or not blob(h).is_file() or blob(h).stat().st_size != f["size"]:
            raise ValueError("Original missing or incomplete")
        c.execute(
            "INSERT OR IGNORE INTO files(hash,size,format) VALUES(?,?,?)",
            (h, f["size"], f["format"]),
        )
        filemap[h] = one(c, "SELECT id FROM files WHERE hash=?", (h,))[0]
        # A reupload under a different filename can add license documents. Keep
        # the initial font name in this release, with the new name in provenance.
        if (
            merge
            and c.execute(
                "SELECT 1 FROM release_files WHERE release_id=? AND file_id=?", (rid, filemap[h])
            ).fetchone()
        ):
            continue
        c.execute(
            "INSERT OR IGNORE INTO release_files VALUES(?,?,?,?)",
            (rid, filemap[h], f["name"], f["role"]),
        )
    for x in item["faces"]:
        c.execute(
            """INSERT OR IGNORE INTO faces(release_id,file_id,idx,style,weight,width,italic,color,axes,instances,features,scripts,coverage,fsType,metadata)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                rid,
                filemap[x["hash"]],
                x["index"],
                x["style"],
                x["weight"],
                x["width"],
                x["italic"],
                x["color"],
                *[dumps(x[k]) for k in ("axes", "instances", "features", "scripts", "coverage")],
                x["fsType"],
                dumps(x.get("metadata", {})),
            ),
        )
    c.execute(
        "UPDATE families SET active=CASE WHEN pinned THEN active ELSE ? END,latest=?,missing=0,updated=?,name=?,normalized=? WHERE id=?",
        (rid, rid, when, name, norm(name), fid),
    )
    reindex(c, fid)
    return "updated" if family else "added"


def summaries(
    c: sqlite3.Connection,
    fids: list[int],
    detail: bool = False,
    release: int | None = None,
) -> list[dict]:
    if not fids:
        return []
    join = "r.id=f.active" if release is None else "r.id=? AND r.family_id=f.id"
    full = (
        ",r.description,r.version,r.metadata,r.license_text,r.license_url,r.revision,r.basis"
        if detail
        else ""
    )
    result = {}
    for row in c.execute(
        f"""SELECT f.id,{NAME} name,f.name original_name,f.source,r.designer,r.foundry,{CATEGORY} category,
    r.license,p.archived,p.favorite,p.rating,p.notes,f.added,f.updated,f.missing,r.id release_id,p.preferred_face,r.permissions,f.ranking {full}
    FROM families f JOIN personal p ON p.family_id=f.id JOIN releases r ON {join}
    WHERE f.id IN(SELECT value FROM json_each(?))""",
        ((release,) if release is not None else ()) + (dumps(fids),),
    ):
        v = dict(row)
        result[v["id"]] = v
        for k in ("missing", "favorite", "archived"):
            v[k] = bool(v[k])
        for k in ("permissions", "ranking"):
            v[k] = json.loads(v[k])
        v.update(faces=[], tags=[], collections=[])
    if not result:
        return []
    for k, table, col in [
        ("tags", "font_tags", "tag_id"),
        ("collections", "collection_fonts", "collection_id"),
    ]:
        for fid, tid in c.execute(
            f"SELECT family_id,{col} FROM {table} WHERE family_id IN (SELECT value FROM json_each(?))",
            (dumps(fids),),
        ):
            result[fid][k].append(tid)
    full = (
        ',x.instances,x.coverage,x.metadata,x.fsType,x.idx AS "index",x.file_id' if detail else ""
    )
    for row in c.execute(
        f"""SELECT r.family_id,x.id,x.style,x.weight,x.width,x.italic,x.color,b.format,x.axes,x.features,x.scripts,b.hash {full}
        FROM faces x JOIN releases r ON r.id=x.release_id JOIN files b ON b.id=x.file_id
        WHERE x.release_id IN (SELECT value FROM json_each(?)) ORDER BY x.italic,abs(x.weight-400),x.id""",
        (dumps([v["release_id"] for v in result.values()]),),
    ):
        face = dict(row)
        u = result[face.pop("family_id")]
        for k in ("axes", "features", "scripts", "metadata", "instances", "coverage"):
            if k in face:
                face[k] = json.loads(face[k])
        for k in ("italic", "color"):
            face[k] = bool(face[k])
        can = u["permissions"]["preview"] and (
            face["format"] not in ("TTC", "OTC") or u["permissions"]["convert"]
        )
        digest = face.pop("hash")
        face["preview"] = f"/api/v1/faces/{face['id']}/preview?v={digest[:16]}" if can else None
        u["faces"].append(face)
    for v in result.values():
        v["faces"].sort(key=lambda x: (not x["preview"], v["preferred_face"] != x["id"]))
        v["preview_id"] = next((x["id"] for x in v["faces"] if x["preview"]), None)
        v["styles"] = len(v["faces"])
        v["variable"] = any(x["axes"] for x in v["faces"])
        if detail:
            v["metadata"] = json.loads(v["metadata"])
            v["files"] = [
                dict(r)
                for r in c.execute(
                    "SELECT b.*,rf.name,rf.role FROM files b JOIN release_files rf ON rf.file_id=b.id WHERE rf.release_id=?",
                    (v["release_id"],),
                )
            ]
            v["releases"] = [
                dict(r, active=bool(r["active"]))
                for r in c.execute(
                    "SELECT r.id,r.version,r.revision,r.created,r.id=f.active AS active FROM releases r JOIN families f ON f.id=r.family_id WHERE f.id=? ORDER BY r.id DESC",
                    (v["id"],),
                )
            ]
    return [result[i] for i in fids if i in result]
