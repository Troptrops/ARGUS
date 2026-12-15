"""Acquire a frozen inventory of one Paris 4 group. Python 3.12+."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import sqlite3
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SEG = "w00_20231016151002"
PREFIX = f"ink/phercparis4/{SEG}/"
TREE = "https://huggingface.co/api/buckets/scrollprize/datasets/tree/" + PREFIX
BASE = "https://huggingface.co/buckets/scrollprize/datasets/resolve/" + PREFIX
ROOT = Path("D:/Vesuvius_Research")
DEST = ROOT / "ink-dataset/phercparis4" / SEG
STATE = ROOT / "results" / SEG
FIXED = {"A": ["meta.json"], "B": ["x.tif", "y.tif", "z.tif"],
         "C": [SEG + s + ".tif" for s in ("_inklabels", "_supervision_mask")]}
STORES = {"D": [SEG + ".zarr"], "E": [SEG + s + ".zarr" for s in
                                      ("_inklabels", "_supervision_mask")]}


# Independent local SHA-256 observations keyed by the provider's Xet object ID.
PINS = {
    "45a4a84de339c2decb170baaa4b9438553345cbf655f2d8355bf40afff31cb94":
        "d4fedf76375dfc2af0d5a31dbdb385c4ce5834bee9c32a8b8360c2e373c6a8f1",
    "6e8cbe40f3fd8b7c657b2ed2a04c94dc2766213936de7e100de7c8b68bc58683":
        "31810cd7fd8948618a29232cd0839cf249f0f3906a8218d3408156f315c2d014",
    "ba785805d1f47004d103a327540c00aa8fd34fd78288c69f816919bcf870f194":
        "70d5f3d7c849fdc24c04e903791adf047ec95f590246b7472e33f411ebc19a1a",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def retry(action):
    for attempt in range(5):
        try:
            return action()
        except (URLError, TimeoutError, ConnectionError, http.client.HTTPException) as exc:
            if isinstance(exc, HTTPError) and exc.code not in (408, 429, 500, 502, 503, 504):
                raise
            if attempt == 4:
                raise
            print("Retrying", exc, file=sys.stderr)
            time.sleep(2 ** attempt)


def page(url):
    with urlopen(url, timeout=60) as response:
        require(response.status == 200, "Incomplete listing")
        items = json.load(response)
        link = response.headers.get("Link", "")
        if not link:
            return items, None
        match = re.fullmatch(r'<([^>]+)>; rel="next"', link)
        require(match and match[1].split("?")[0] == url.split("?")[0]
                and "cursor=" in match[1] and match[1] != url, "Unsafe pagination")
        return items, match[1]


def reserved(part):
    if hasattr(os.path, "isreserved"):
        return os.path.isreserved(part)
    return PureWindowsPath(part).is_reserved()


def inventory(group):
    for folder in STORES.get(group, [""]):
        prefix = folder + "/" if folder else ""
        url = TREE + folder + "?recursive=true"
        # Avoid the trailing slash on the segment directory.
        if not folder:
            url = TREE.rstrip("/") + "?recursive=false"
        seen = set()
        chunks = False
        while url:
            items, url = retry(lambda: page(url))
            for item in items:
                key = item["path"]
                require(key.startswith(PREFIX + prefix), f"Outside prefix: {key}")
                name = key[len(PREFIX):]
                require(folder or "/" not in name, "Unexpected recursive listing")
                if item["type"] == "directory":
                    continue
                require(item["type"] == "file", "Unknown entry")
                if not folder and name not in FIXED[group]:
                    continue
                parts = name.split("/")
                require(all(re.fullmatch(r"[a-zA-Z0-9_.-]+", p) and not p.endswith(".")
                            and not reserved(p) for p in parts),
                        f"Unsafe name: {name}")
                size, version = item["size"], item["xetHash"]
                require(isinstance(size, int) and size >= 0 and
                        re.fullmatch("[0-9a-f]{64}", version), f"Invalid metadata: {name}")
                if not folder or parts[-1].startswith(".") or parts[-1] == "zarr.json":
                    seen.add(name[len(prefix):])
                else:
                    chunks = True
                yield name, size, version
        if folder:
            require(chunks and (".zarray" in seen or "zarr.json" in seen or
                    (".zgroup" in seen and any(x.endswith("/.zarray") for x in seen))),
                    f"Missing array metadata or chunks: {folder}")
        else:
            missing = set(FIXED[group]) - seen
            require(not missing, f"Missing objects: {sorted(missing)}")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def length(path):
    try:
        return path.stat().st_size
    except FileNotFoundError:
        return -1


def guard(path):
    for p in [*reversed(path.parents), path]:
        require(not p.is_symlink() and not p.is_junction(), f"Redirected path: {p}")


def transfer(path, name, size, version):
    part = path.with_name(path.name + ".argus-part")
    guard(part)
    path.parent.mkdir(parents=True, exist_ok=True)

    checkpoint = hashlib.sha256()

    def attempt():
        nonlocal checkpoint
        offset = max(0, length(part))
        require(offset <= size, "Oversized partial")
        if offset and version not in PINS and digest(part) != checkpoint.hexdigest():
            offset = 0  # No trusted checkpoint after process restart.
        if offset == size:
            offset = 0
        headers = {"Range": f"bytes={offset}-"} if offset else {}
        with urlopen(Request(BASE + name, headers=headers), timeout=90) as response:
            require(response.headers.get("ETag") == f'"{version}"', "Source version changed")
            if response.status == 200:
                offset = 0
            else:
                require(response.status == 206 and response.headers.get("Content-Range")
                        == f"bytes {offset}-{size-1}/{size}", "Bad range")
            sha = hashlib.sha256()
            if offset:
                with part.open("rb") as old:
                    sha = hashlib.file_digest(old, "sha256")
            checkpoint = sha
            with part.open("ab" if offset else "wb") as out:
                while block := response.read(1024 * 1024):
                    offset += len(block)
                    require(offset <= size, "Response too large")
                    out.write(block)
                    sha.update(block)
                out.flush()
                os.fsync(out.fileno())
            if offset != size:
                raise ConnectionError("Short response")
            require(length(part) == size and digest(part) == sha.hexdigest(), "Disk mismatch")
            return sha.hexdigest()

    return part, retry(attempt)


def run(db, group, audit, report=None):
    require(db.execute("pragma quick_check").fetchone() == ("ok",), "Manifest damaged")
    if not audit:
        db.execute("""create table if not exists files
                   (name text primary key collate nocase, size integer, version text,
                    sha text, status text default 'pending')""")
        db.execute("create table if not exists snapshot (grp text, objects integer)")
        if not db.execute("select 1 from snapshot").fetchone():
            with db:
                for i, row in enumerate(inventory(group), 1):
                    db.execute("insert into files(name,size,version) values(?,?,?)", row)
                    if i % 10000 == 0:
                        print("Listed", i, flush=True)
                db.execute("insert into snapshot select ?,count(*) from files", (group,))
    count, total, need = db.execute("""select count(*),sum(size),
        sum(case when status='verified' then 0 else size end) from files""").fetchone()
    require(count and db.execute("select * from snapshot").fetchall() == [(group, count)],
            "Incomplete or mismatched manifest")
    print(group, count, "objects,", total, "bytes")
    if not audit:
        require(shutil.disk_usage(ROOT).free >= need + 1024**3, "Insufficient free space")
    failures = 0
    for i, (name, size, version, sha, status) in enumerate(
            db.execute("select * from files order by rowid"), 1):
        require(all(re.fullmatch(r"[a-zA-Z0-9_.-]+", p) and not p.endswith(".")
                    and not reserved(p) for p in name.split("/")), "Unsafe manifest")
        require(name in FIXED.get(group, []) or any(name.startswith(d + "/")
                for d in STORES.get(group, [])), "Wrong group")
        path = DEST / name
        guard(path)
        if i == 1 or i % 100 == 0 or count <= 10:
            print(f"{i}/{count} {name}", flush=True)
        try:
            actual = length(path)
            if audit:
                if status != "verified" or actual != size or digest(path) != sha:
                    print("Missing, changed or incomplete:", name, file=sys.stderr)
                    if report:
                        print("Missing, changed or incomplete:", name, file=report)
                    failures += 1
                continue
            if actual >= 0:
                require(sha and actual == size and digest(path) == sha,
                        "Existing file is unverified or changed; preserved")
                if status == "verified":
                    continue
            else:
                part, new_sha = transfer(path, name, size, version)
                require(PINS.get(version, new_sha) == new_sha, "Reference SHA mismatch")
                require(not sha or sha == new_sha, "Prior hash differs")
                with db:
                    db.execute("update files set sha=?,status='staged' where name=?",
                               (new_sha, name))
                part.rename(path)  # Windows fails if destination exists.
            with db:
                db.execute("update files set status='verified' where name=?", (name,))
        except Exception as exc:
            raise RuntimeError(f"{name}: {exc}") from exc
    require(not failures, f"{failures} failed audit")
    print("Verified listed objects:", count)
    if report:
        print("Verified listed objects:", count, "bytes:", total, file=report)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["plan", "fetch", "audit"])
    parser.add_argument("group", choices=list("ABCDE"))
    args = parser.parse_args()
    group = args.group
    if args.mode == "plan":
        total = 0
        for i, (name, size, version) in enumerate(inventory(group), 1):
            print(BASE + name, DEST / name, size, version)
            total += size
        print(i, "objects,", total, "bytes")
        return
    require(os.name == "nt" and sys.version_info >= (3, 12), "Requires Windows Python 3.12+")
    Path(ROOT.anchor).stat()
    manifest = STATE / f"{group}.sqlite"
    guard(manifest)
    guard(DEST)
    audit = args.mode == "audit"
    if audit:
        manifest.stat()
    else:
        STATE.mkdir(parents=True, exist_ok=True)
    log = STATE / f"{group}.log"
    guard(log)
    with log.open("a", encoding="utf8") as report:
        print(time.strftime("%Y-%m-%d %H:%M:%S"), args.mode, group, file=report, flush=True)
        try:
            execute(manifest, group, audit, report)
        except Exception as exc:
            print("STOP", exc, file=report)
            raise


def execute(manifest, group, audit, report):
    db = sqlite3.connect(manifest.as_uri() + ("?mode=ro" if audit else ""), uri=True)
    try:
        run(db, group, audit, report)
    finally:
        db.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        sys.exit(f"STOP: {error}")
