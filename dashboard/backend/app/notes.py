"""Game notes: short, timestamped observations typed while watching a game ("star limping",
"bench emptied"). Later lined up against the recorded prices to see how fast the market
reacted. Hosted: one small JSON object per note in the bucket under notes/. Local:
data/notes/."""
from __future__ import annotations
import json, os, secrets, threading, time
from datetime import datetime, timezone
from . import store as S

_lock = threading.Lock()
_cache: tuple[float, list] = (0.0, [])


def _bucket():
    src = os.environ.get("SM_GCS_LIVE")
    if not src:
        return None
    from google.cloud import storage
    return storage.Client().bucket(src.removeprefix("gs://").partition("/")[0])


def add(game: str, text: str, tags: list[str]) -> dict:
    global _cache
    now = datetime.now(timezone.utc)
    note = dict(id=now.strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(3), ts=now.isoformat(),
                game=game.strip()[:80], text=text.strip()[:500], tags=[t[:20] for t in tags][:6])
    body = json.dumps(note)
    b = _bucket()
    if b is not None:
        b.blob(f"notes/{note['id']}.json").upload_from_string(body, content_type="application/json")
    else:
        d = S.DATA / "notes"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{note['id']}.json").write_text(body)
    with _lock:
        _cache = (0.0, [])
    return note


def all_notes() -> list[dict]:
    global _cache
    with _lock:
        if time.time() - _cache[0] < 30:
            return _cache[1]
    b = _bucket()
    out = []
    if b is not None:
        for blob in b.client.list_blobs(b.name, prefix="notes/"):
            if blob.name.endswith(".json"):
                out.append(json.loads(blob.download_as_text()))
    else:
        for f in sorted((S.DATA / "notes").glob("*.json")):
            out.append(json.loads(f.read_text()))
    out.sort(key=lambda n: n["ts"], reverse=True)
    with _lock:
        _cache = (time.time(), out)
    return out
