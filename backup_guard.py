"""Issue and verify a same-attempt Buyer Math receipt, without network writes."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys


def require(ok):
    if not ok:
        raise ValueError("backup receipt check failed")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path, maximum):
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= maximum)
    return path.read_bytes()


def write_once(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, sort_keys=True)


def tool(mode):
    scope = {k: os.environ[k] for k in ("GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "GITHUB_JOB", "GITHUB_SHA")}
    require(scope["GITHUB_REPOSITORY"] == "healthworldweb-editorial/yt-auto-video-buyer-math"
            and scope["GITHUB_JOB"] == "build"
            and all(re.fullmatch(r"[1-9][0-9]*", scope[k]) for k in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT"))
            and re.fullmatch(r"[0-9a-f]{40}", scope["GITHUB_SHA"]))
    stem = "buyer-math-backup-" + scope["GITHUB_RUN_ID"] + "-" + scope["GITHUB_RUN_ATTEMPT"]
    tmp = Path(os.environ["RUNNER_TEMP"])
    baseline, receipt = tmp / (stem + "-before.json"), tmp / (stem + "-verified.json")
    st = read("content/state.json", 1_000_000)
    last = json.loads(st)["last"]
    used = read("content/used.log", 2_000_000).splitlines()
    old_id = re.fullmatch(r"https://youtu\.be/([A-Za-z0-9_-]{11})", last["video"])
    require(old_id is not None)
    media = Path("out/video.mp4")
    if mode == "before":
        require(not receipt.exists() and not receipt.is_symlink())
        previous_media = digest(read(media, 300_000_000)) if media.exists() or media.is_symlink() else None
        write_once(baseline, {"scope": scope, "state": digest(st), "id": old_id.group(1),
                              "used": digest(b"\n".join(used)), "lines": len(used), "prior_media": previous_media})
        return
    require(mode in ("issue", "verify") and os.environ.get("PRODUCER_OUTCOME") == "success")
    b = json.loads(read(baseline, 10_000))
    require(b["scope"] == scope and b["state"] != digest(st) and b["id"] != old_id.group(1)
            and type(b["lines"]) is int and b["lines"] >= 0 and len(used) == b["lines"] + 1
            and b["used"] == digest(b"\n".join(used[:-1])))
    entry = re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ run ([0-9]+) -> topic ([0-9]+) (.+)", used[-1].decode("utf-8"))
    require(entry is not None and last["run"] == b["lines"] == int(entry[1])
            and last["topic_id"] == int(entry[2]) and last["product"] == entry[3]
            and last["niche"] == "buyer-math" and last["privacy"] in ("public", "private", "unlisted"))
    vid_sha = digest(read(media, 300_000_000))
    require(vid_sha != b["prior_media"])
    metadata = read("out/meta.json", 1_000_000)
    require(isinstance(json.loads(metadata).get("title"), str) and bool(json.loads(metadata)["title"].strip()))
    expected = {"scope": scope, "state": digest(st), "id": old_id.group(1), "used_record": digest(used[-1]),
                "video_sha256": vid_sha, "metadata_sha256": digest(metadata)}
    if mode == "issue":
        write_once(receipt, expected)
    else:
        require(json.loads(read(receipt, 10_000)) == expected)
        print(expected["id"])


if __name__ == "__main__":
    try:
        tool(sys.argv[1])
    except (ValueError, KeyError, IndexError, AttributeError, TypeError, OSError):
        print("Buyer Math backup held: fresh successful producer receipt did not match.", file=sys.stderr)
        sys.exit(1)
