"""VENDORED for UAvatar-Live from Avtar scripts/cloud/pod/fetch_weights.py (read-only copy). Changes: root
/root/uav-it, manifest next to this file, licence check from the manifest's card_license only (Avtar's
licence_gate.json has every InfiniteTalk entry cleared; the gate file is not copied).

Download + verify pinned model weights onto the pod's own container disk (Prompt 03, option B).

    python scripts/cloud/pod/fetch_weights.py <group>        # group: liveavatar | infinitetalk

* Every entry in configs/weights_manifest.json is downloaded at its pinned commit (never a moving branch).
* Refuses any entry whose licence-gate key is not 'cleared' in configs/licence_gate.json or whose model-card licence
  is not Apache-2.0/MIT.
* Verifies EVERY file: LFS files by SHA-256, small git files by git-blob SHA-1, plus size. Any mismatch -> exit 1.
* No network volume is involved: targets are /root/avtar/ckpt/<target> or the HF cache on the container disk.
Writes logs/weights_<group>.json (per-file result, timings).
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

A = Path("/root/uav-it")
CKPT = A / "ckpt"
OK_LICENCES = {"apache-2.0", "mit"}


def file_hash(args):
    path, kind, size = args
    p = Path(path)
    if not p.is_file():
        return path, "missing", None
    if p.stat().st_size != size:
        return path, "size_mismatch", p.stat().st_size
    if kind == "sha256":
        h = hashlib.sha256()
    else:  # git blob sha1
        h = hashlib.sha1()
        h.update(f"blob {size}\0".encode())
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            h.update(b)
    return path, "ok", h.hexdigest()


def main(group: str) -> int:
    from huggingface_hub import snapshot_download
    man = json.loads((Path(__file__).resolve().parent / "weights_manifest.json").read_text())
    entries = [e for e in man["entries"] if e["group"] == group]
    if not entries:
        print(f"no entries for group {group}")
        return 2
    report = {"group": group, "entries": [], "ok": True}
    for e in entries:
        if str(e.get("card_license", "")).lower() not in OK_LICENCES:
            print(f"LICENCE_REFUSED {e['repo']}: card={e.get('card_license')}")
            return 3
        t0 = time.time()
        pats = [f["path"] for f in e["files"]]
        kw = dict(repo_id=e["repo"], revision=e["revision"], allow_patterns=pats, max_workers=16)
        if e["target"] == "hf_cache":
            root = Path(snapshot_download(**kw))
            # adapters resolve the repo by name at 'main' offline: point refs/main at the pinned commit
            ref = root.parents[1] / "refs" / "main"
            ref.parent.mkdir(parents=True, exist_ok=True)
            ref.write_text(e["revision"])
        else:
            root = CKPT / e["target"]
            snapshot_download(local_dir=str(root), **kw)
        dl_s = time.time() - t0
        jobs = [(str(root / f["path"]), "sha256" if "sha256" in f else "sha1", f["size"]) for f in e["files"]]
        want = {str(root / f["path"]): f.get("sha256") or f.get("blob_sha1") for f in e["files"]}
        t0 = time.time()
        with ProcessPoolExecutor(max_workers=min(16, os.cpu_count() or 4)) as ex:
            res = list(ex.map(file_hash, jobs))
        bad = [(p, s, h) for p, s, h in res if s != "ok" or h != want[p]]
        rec = {"repo": e["repo"], "revision": e["revision"], "ref": e["requested_ref"], "files": len(res),
               "bytes": sum(f["size"] for f in e["files"]), "download_s": round(dl_s, 1),
               "verify_s": round(time.time() - t0, 1), "licence": e["card_license"], "mismatches": bad}
        report["entries"].append(rec)
        print(f"{'VERIFIED' if not bad else 'CHECKSUM_FAIL'} {e['repo']}@{e['revision'][:10]} ({e['requested_ref']}) "
              f"{len(res)} files {rec['bytes'] / 1e9:.2f} GB dl {dl_s:.0f}s verify {rec['verify_s']:.0f}s")
        if bad:
            report["ok"] = False
            for b in bad[:10]:
                print("  ", b)
    (A / "logs").mkdir(exist_ok=True)
    (A / f"logs/weights_{group}.json").write_text(json.dumps(report, indent=1))
    print("WEIGHTS_OK" if report["ok"] else "WEIGHTS_FAIL")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
