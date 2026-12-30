"""Data access for the dashboard: DuckDB over the recorder's parquet parts and the box scores.

Paths come from the environment so the same code runs on a laptop or a server:
  SM_ROOT  repository root (default: three levels up from this file)
  SM_LIVE  local copy of the recorder output (default: $SM_ROOT/data/live)
Results of expensive reads are cached until the files under them change.
"""
from __future__ import annotations
import os, threading, time
from functools import wraps
from pathlib import Path
import duckdb
import pandas as pd

ROOT = Path(os.environ.get("SM_ROOT", Path(__file__).resolve().parents[3]))
DATA = ROOT / "data"
LIVE = Path(os.environ.get("SM_LIVE", DATA / "live"))
BOX = DATA / "box"
REPORTS = ROOT / "reports"

_local = threading.local()


def con() -> duckdb.DuckDBPyConnection:
    c = getattr(_local, "con", None)
    if c is None:
        c = _local.con = duckdb.connect()
        c.execute("SET TimeZone='UTC'")
        # DuckDB sizes itself from the host machine; a small hosted instance has far less
        if os.environ.get("SM_DUCKDB_THREADS"):
            c.execute(f"SET threads={int(os.environ['SM_DUCKDB_THREADS'])}")
        if os.environ.get("SM_DUCKDB_MEMORY"):
            c.execute(f"SET memory_limit='{os.environ['SM_DUCKDB_MEMORY']}'")
    return c


_bad: dict[str, tuple] = {}     # path -> (size, mtime) of files that failed to read
_ok: dict[str, tuple] = {}


def _readable(f: Path) -> bool:
    """True if f's parquet footer reads. Results are kept per (size, mtime), so each file is checked once."""
    st = f.stat()
    key = (st.st_size, st.st_mtime)
    if _ok.get(str(f)) == key:
        return True
    if _bad.get(str(f)) == key:
        return False
    try:
        import pyarrow.parquet as pq
        pq.read_metadata(f)
        _ok[str(f)] = key
        return True
    except Exception:
        _bad[str(f)] = key
        print("skipping unreadable file:", f, flush=True)
        return False


def parts(stream: str) -> list[str] | None:
    """The stream's parquet files, leaving out any that are truncated or corrupt
    (e.g. a file the recorder was writing when its machine restarted)."""
    d = LIVE / stream
    if not d.exists():
        return None
    fs = [str(f) for f in sorted(d.glob("*/*.parquet")) if _readable(f)]
    return fs or None


def sql(query: str, params: list | None = None) -> pd.DataFrame:
    return con().execute(query, params or []).df()


def stream(name: str, cols: str = "*", where: str = "", params: list | None = None) -> pd.DataFrame:
    p = parts(name)
    if p is None:
        return pd.DataFrame()
    files = "[" + ",".join("'" + f.replace("'", "''") + "'" for f in p) + "]"
    return sql(f"SELECT {cols} FROM read_parquet({files}, union_by_name=true) {where}", params)


def _stamp(paths) -> tuple:
    out = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            fs = list(p.glob("*/*.parquet")) or list(p.glob("*.parquet"))
            out.append((str(p), len(fs), max((f.stat().st_mtime for f in fs), default=0)))
        elif p.exists():
            out.append((str(p), 1, p.stat().st_mtime))
    return tuple(out)


def cached(*paths, ttl: float = 30):
    """Cache a function's result until any file under `paths` changes (checked at most every ttl s)."""
    def deco(fn):
        memo, lock = {}, threading.Lock()

        @wraps(fn)
        def inner(*a, **k):
            key = (a, tuple(sorted(k.items())))
            now = time.time()
            with lock:
                hit = memo.get(key)
            if hit and now - hit[0] < ttl:
                return hit[2]
            st = _stamp([LIVE / x if isinstance(x, str) and not x.startswith("/") else x for x in paths])
            if hit and hit[1] == st:
                with lock:
                    memo[key] = (now, st, hit[2])
                return hit[2]
            val = fn(*a, **k)
            with lock:
                memo[key] = (now, st, val)
            return val
        return inner
    return deco


def records(df: pd.DataFrame) -> list[dict]:
    """JSON-safe rows: NaN -> None, timestamps -> ISO strings."""
    if df is None or df.empty:
        return []
    df = df.copy()
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            df[c] = df[c].map(lambda x: x.isoformat() if pd.notna(x) else None)
    df = df.astype(object).where(pd.notna(df), None)
    return df.to_dict("records")


AFTER_SYNC: list = []   # callables run after each sync (e.g. to pre-compute the main pages)
READY = threading.Event()   # set once the first sync has finished (or when there is no bucket)

# Finished days are merged into one file per stream and day, kept in the bucket under COMPACT,
# so a fresh server downloads a few dozen files instead of thousands of small recorder parts.
COMPACT = "live_compact/"
QUIET_HOURS = 3             # a past day is merged into one file once no new part has arrived for it in this long
QUIET_MIN = 20              # meanwhile each hour is merged once it ended, and went quiet, this many minutes ago


def _day_key(name: str) -> tuple[str, str] | None:
    """('kalshi', 'date=2026-12-25') for '<stream>/date=2026-12-25/part-x.parquet', else None."""
    bits = name.split("/")
    if len(bits) == 3 and bits[1].startswith("date=") and bits[2].endswith(".parquet"):
        return bits[0], bits[1]
    return None


def compact_day(files: list[Path], out: Path) -> None:
    """Merge one day's parquet parts into one file (unreadable parts left out)."""
    good = [str(f) for f in files if _readable(f)]
    lst = "[" + ",".join("'" + f.replace("'", "''") + "'" for f in good) + "]"
    tmp = out.with_suffix(".tmp")
    con().execute(f"COPY (SELECT * FROM read_parquet({lst}, union_by_name=true)) "
                             f"TO '{tmp}' (FORMAT parquet, COMPRESSION zstd)")
    tmp.replace(out)


_share = None   # set in hosted mode: uploads a file the dashboard made, for the next fresh server


def share(path: Path) -> None:
    """Keep a small file the dashboard builds itself (e.g. resolved outcomes) in the bucket,
    so a fresh server starts with it instead of rebuilding it."""
    if _share is not None:
        try:
            _share(path)
        except Exception as e:
            print("share failed:", path.name, e, flush=True)


def _merge_json(local: Path, incoming: Path) -> None:
    import json
    a = json.loads(local.read_text()) if local.exists() else {}
    b = json.loads(incoming.read_text())
    for k, v in b.items():
        a.setdefault(k, v)
    tmp = local.with_suffix(".tmp")
    tmp.write_text(json.dumps(a))
    tmp.replace(local)


def start_bucket_sync(every: int = 300):
    """If SM_GCS_LIVE=gs://bucket/prefix is set (hosted mode), copy new or changed recorder files
    from the bucket into LIVE now and then every `every` seconds, in a background thread.
    Days already merged in the bucket come down as one file; older raw days get merged and uploaded."""
    src = os.environ.get("SM_GCS_LIVE")
    if not src:
        READY.set()
        return
    from datetime import datetime, timedelta, timezone
    from google.cloud import storage
    bucket, _, prefix = src.removeprefix("gs://").partition("/")
    prefix = prefix.rstrip("/") + "/" if prefix else ""
    client = storage.Client()
    bkt = client.bucket(bucket)
    global _share
    _share = lambda path: bkt.blob(f"{COMPACT}shared/{path.name}").upload_from_filename(path)

    def get(b, dst: Path):
        if dst.exists() and dst.stat().st_size == b.size:
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(dst.suffix + ".part")
        b.download_to_filename(tmp)
        tmp.replace(dst)

    def merge(files: list[Path], out: Path, name: str, n: int) -> bool:
        try:
            compact_day(files, out)
            ob = bkt.blob(f"{COMPACT}{name}")
            ob.metadata = {"n": str(n)}
            ob.upload_from_filename(out)
            for f in files:
                if f != out:
                    f.unlink(missing_ok=True)
            return True
        except Exception as e:
            out.unlink(missing_ok=True)
            print("merge failed:", name, e, flush=True)
            return False

    def once():
        from concurrent.futures import ThreadPoolExecutor
        raw: dict[tuple, list] = {}     # (stream, day) -> raw part blobs
        other = []
        for b in client.list_blobs(bucket, prefix=prefix):
            if b.name.endswith("/"):
                continue
            k = _day_key(b.name[len(prefix):])
            (raw.setdefault(k, []) if k else other).append(b)
        hour = lambda b: b.name.rsplit("/", 1)[1][5:7]          # part-HHMMSS.parquet -> HH
        comp = {b.name[len(COMPACT):]: b for b in client.list_blobs(bucket, prefix=COMPACT)}

        def valid(name: str, n: int):   # a merged file is used only if it covers every raw part
            c = comp.get(name)
            return c if c is not None and (c.metadata or {}).get("n") == str(n) else None

        jobs = [(b, LIVE / b.name[len(prefix):]) for b in other]
        plan = {}       # (stream, day) -> ("day", blob) or ("hours", {hour: blob or None})
        for k, blobs in raw.items():
            d, base = LIVE / k[0] / k[1], f"{k[0]}/{k[1]}/"
            c = valid(base + "all.parquet", len(blobs))
            if c is not None:
                plan[k] = ("day", c)
                want = {d / "all.parquet"}
                jobs.append((c, d / "all.parquet"))
            else:
                byh: dict[str, list] = {}
                for x in blobs:
                    byh.setdefault(hour(x), []).append(x)
                hours, want = {}, set()
                for h, xs in byh.items():
                    c = valid(f"{base}h{h}.parquet", len(xs))
                    hours[h] = (c, xs)
                    if c is not None:
                        want.add(d / f"h{h}.parquet")
                        jobs.append((c, d / f"h{h}.parquet"))
                    else:
                        for x in xs:
                            want.add(LIVE / x.name[len(prefix):])
                            jobs.append((x, LIVE / x.name[len(prefix):]))
                plan[k] = ("hours", hours)
            if d.exists():      # anything else here is an older merge or a part now merged
                for f in d.glob("*.parquet"):
                    if f not in want:
                        f.unlink()
        for name, c in comp.items():      # files the dashboard shared: merged into the local copy
            if name.startswith("shared/") and name.endswith(".json"):
                tmp = LIVE / (name.rsplit("/", 1)[1] + ".in")
                c.download_to_filename(tmp)
                _merge_json(LIVE / name.rsplit("/", 1)[1], tmp)
                tmp.unlink()
        with ThreadPoolExecutor(32) as ex:
            list(ex.map(lambda j: get(*j), jobs))

        # merge what has gone quiet, and upload it for the next server
        now = datetime.now(timezone.utc)
        today = now.strftime("date=%Y-%m-%d")
        n_new = 0
        for k, (kind, info) in plan.items():
            if kind == "day":
                continue
            d, base, blobs = LIVE / k[0] / k[1], f"{k[0]}/{k[1]}/", raw[k]
            last = max(x.updated for x in blobs)
            if k[1] < today and last < now - timedelta(hours=QUIET_HOURS):
                files = sorted(d.glob("*.parquet"))
                n_new += merge(files, d / "all.parquet", base + "all.parquet", len(blobs))
                continue
            for h, (c, xs) in info.items():
                ended = datetime.strptime(f"{k[1][5:]} {h}", "%Y-%m-%d %H").replace(tzinfo=timezone.utc) + timedelta(hours=1)
                if c is None and now - ended > timedelta(minutes=QUIET_MIN) \
                        and max(x.updated for x in xs) < now - timedelta(minutes=QUIET_MIN):
                    files = [LIVE / x.name[len(prefix):] for x in xs]
                    if all(f.exists() for f in files):
                        n_new += merge(files, d / f"h{h}.parquet", f"{base}h{h}.parquet", len(xs))
        return len(jobs), n_new

    def loop():
        while True:
            try:
                t0 = time.time()
                n, m = once()
                print(f"bucket sync: {n} files checked, {m} merges made, in {time.time() - t0:.0f}s", flush=True)
                for fn in AFTER_SYNC:   # before READY on the first pass, so waiting requests hit the cache
                    t0 = time.time()
                    fn()
                    print(f"pre-computed pages in {time.time() - t0:.0f}s", flush=True)
                READY.set()
            except Exception as e:  # keep serving even if a sync fails
                print("bucket sync failed:", e, flush=True)
                READY.set()
            time.sleep(every)

    LIVE.mkdir(parents=True, exist_ok=True)
    print("cpus:", os.cpu_count(), "duckdb threads:", con().execute("SELECT current_setting('threads')").fetchone()[0],
          "memory:", con().execute("SELECT current_setting('memory_limit')").fetchone()[0], flush=True)
    threading.Thread(target=loop, daemon=True).start()
