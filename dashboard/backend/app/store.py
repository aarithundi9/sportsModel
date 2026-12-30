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


def start_bucket_sync(every: int = 300):
    """If SM_GCS_LIVE=gs://bucket/prefix is set (hosted mode), copy new or changed recorder files
    from the bucket into LIVE now and then every `every` seconds, in a background thread."""
    src = os.environ.get("SM_GCS_LIVE")
    if not src:
        return
    from google.cloud import storage
    bucket, _, prefix = src.removeprefix("gs://").partition("/")
    prefix = prefix.rstrip("/") + "/" if prefix else ""
    client = storage.Client()

    def fetch(b):
        dst = LIVE / b.name[len(prefix):]
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(dst.suffix + ".part")
        b.download_to_filename(tmp)
        tmp.replace(dst)

    def once():
        from concurrent.futures import ThreadPoolExecutor
        todo = [b for b in client.list_blobs(bucket, prefix=prefix) if not b.name.endswith("/")
                and not ((LIVE / b.name[len(prefix):]).exists()
                         and (LIVE / b.name[len(prefix):]).stat().st_size == b.size)]
        with ThreadPoolExecutor(32) as ex:
            list(ex.map(fetch, todo))
        return len(todo)

    def loop():
        while True:
            try:
                t0 = time.time()
                n = once()
                print(f"bucket sync: {n} files updated in {time.time() - t0:.0f}s", flush=True)
                for fn in AFTER_SYNC:
                    t0 = time.time()
                    fn()
                    print(f"pre-computed pages in {time.time() - t0:.0f}s", flush=True)
            except Exception as e:  # keep serving even if a sync fails
                print("bucket sync failed:", e, flush=True)
            time.sleep(every)

    LIVE.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=loop, daemon=True).start()   # serve at once; data fills in as it arrives
