"""Command-line entry point. Run via:  python benchmark/bench.py <command> ...

No command here starts a worker, contacts a cloud provider, or runs inference.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import config as cfgmod
from .events import read_events
from .inputs import check_audio, check_image
from .manifest import ManifestError, build_manifest, verify_manifest
from .summarize import compute_cost, render_text, summarize

BENCH_DIR = Path(__file__).resolve().parent.parent
RUNS_DIR = BENCH_DIR / "runs"   # git-ignored


def _print_result(res: cfgmod.ValidationResult) -> None:
    for e in res.errors:
        print(f"ERROR   {e}")
    for m in res.missing:
        print(f"MISSING {m}")
    for w in res.warnings:
        print(f"warning {w}")


def cmd_validate_config(args: argparse.Namespace) -> int:
    try:
        cfg = cfgmod.load_json(args.config)
    except cfgmod.ConfigError as exc:
        print(f"ERROR   {exc}")
        return 2
    corpus_ids = None
    if args.corpus:
        try:
            _, corpus_ids = cfgmod.validate_corpus(cfgmod.load_json(args.corpus))
        except cfgmod.ConfigError as exc:
            print(f"ERROR   {exc}")
            return 2
    res = cfgmod.validate_config(cfg, mode=args.mode, base_dir=args.base_dir or Path.cwd(),
                                 corpus_case_ids=corpus_ids)
    _print_result(res)
    if args.mode == "execute":
        print(cfgmod.READINESS_DISCLAIMER)
        print("READY (local checks only)" if res.ok else
              f"NOT READY: {len(res.errors)} error(s), {len(res.missing)} missing field(s)")
    else:
        print("VALID for preparation" if not res.errors else f"INVALID: {len(res.errors)} error(s)")
    return 0 if (res.ok if args.mode == "execute" else not res.errors) else 1


def cmd_validate_corpus(args: argparse.Namespace) -> int:
    try:
        res, ids = cfgmod.validate_corpus(cfgmod.load_json(args.corpus))
    except cfgmod.ConfigError as exc:
        print(f"ERROR   {exc}")
        return 2
    _print_result(res)
    print(f"{'VALID' if res.ok else 'INVALID'}: {len(ids)} case id(s)")
    return 0 if res.ok else 1


def _parse_entries(raw: list[str]) -> list[tuple[str, str]]:
    out = []
    for item in raw:
        if "=" not in item:
            raise ManifestError(f"--entry must be LABEL=PATH, got {item!r}")
        label, path = item.split("=", 1)
        out.append((label.strip(), path.strip()))
    return out


def cmd_manifest(args: argparse.Namespace) -> int:
    try:
        corpus_ids = None
        if args.kind == "audio" and args.corpus:
            _, corpus_ids = cfgmod.validate_corpus(cfgmod.load_json(args.corpus))
        manifest = build_manifest(args.kind, _parse_entries(args.entry), args.consent_ref,
                                  args.source_note, corpus_ids)
    except (ManifestError, cfgmod.ConfigError, OSError) as exc:
        print(f"ERROR   {exc}")
        return 1
    out = Path(args.out) if args.out else RUNS_DIR / "manifests" / f"{args.kind}_manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for f in manifest["files"]:
        extra = ""
        if "wav" in f:
            w = f["wav"]
            extra = f" {w['duration_s']}s {w['sample_rate_hz']}Hz ch={w['channels']}"
        print(f"{f['label']}: {f['sha256'][:16]}... {f['size_bytes']} B{extra}")
    print(f"consent: {manifest['consent_status']}")
    print(f"wrote {out}  (keep manifests with private file names out of Git)")
    return 0


def cmd_check_inputs(args: argparse.Namespace) -> int:
    if not args.audio and not args.image:
        print("ERROR   give --audio and/or --image")
        return 2
    n_err = 0
    for kind, path, fn in (("audio", args.audio, check_audio), ("image", args.image, check_image)):
        if not path:
            continue
        info, errors, warnings = fn(path)
        shown = ", ".join(f"{k}={v}" for k, v in info.items()) or "unreadable"
        print(f"{kind}: {Path(path).name}: {shown}")
        for e in errors:
            print(f"  ERROR   {e}")
        for w in warnings:
            print(f"  WARN    {w}")
        n_err += len(errors)
    print("INPUTS OK (format only; consent is not checked by software)" if not n_err
          else f"INPUTS NOT OK: {n_err} error(s)")
    return 0 if not n_err else 1


def cmd_verify_manifest(args: argparse.Namespace) -> int:
    try:
        manifest = cfgmod.load_json(args.manifest)
    except cfgmod.ConfigError as exc:
        print(f"ERROR   {exc}")
        return 2
    problems = verify_manifest(manifest, args.files_dir)
    for pr in problems:
        print(f"ERROR   {pr}")
    n = len(manifest.get("files", []))
    print(f"{'OK' if not problems else 'MISMATCH'}: {n - len(problems)}/{n} file(s) match the manifest")
    return 0 if not problems else 1


def cmd_validate_events(args: argparse.Namespace) -> int:
    events, errors = read_events(args.events)
    for e in errors:
        print(f"ERROR   {e}")
    print(f"{len(events)} valid event(s), {len(errors)} error(s)")
    return 0 if not errors else 1


def cmd_summarize(args: argparse.Namespace) -> int:
    events, errors = read_events(args.events)
    for e in errors:
        print(f"ERROR   {e}")
    if errors and not args.allow_invalid:
        print("refusing to summarise with invalid events (use --allow-invalid to skip bad lines)")
        return 1
    rate = args.rate
    if rate is None and args.config:
        try:
            rate = cfgmod.load_json(args.config).get("budget", {}).get("complete_worker_hourly_rate_usd")
        except cfgmod.ConfigError as exc:
            print(f"ERROR   {exc}")
            return 2
    try:
        cost = compute_cost(rate, args.billable_hours, args.storage_usd, args.provider_billed_usd)
    except ValueError as exc:
        print(f"ERROR   {exc}")
        return 1
    gpu_text = None
    if args.gpu_csv:
        try:
            gpu_text = Path(args.gpu_csv).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"ERROR   {exc}")
            return 2
    summary = summarize(events, cost, [Path(p).name for p in args.events], gpu_text, args.test_label)
    print(render_text(summary))
    run_name = summary["run_ids"][0] if len(summary["run_ids"]) == 1 else "multi_run"
    out = Path(args.out) if args.out else RUNS_DIR / run_name / "summary.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"\nwrote {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bench.py", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("validate-config", help="validate a run config (prepare or execute-readiness mode)")
    s.add_argument("config")
    s.add_argument("--mode", choices=("prepare", "execute"), default="prepare")
    s.add_argument("--corpus", help="corpus.json to check procedure.cases against")
    s.add_argument("--base-dir", help="directory that relative input paths are resolved from (default: cwd)")
    s.set_defaults(func=cmd_validate_config)

    s = sub.add_parser("validate-corpus", help="validate benchmark/corpus.json")
    s.add_argument("corpus")
    s.set_defaults(func=cmd_validate_corpus)

    s = sub.add_parser("manifest", help="hash explicitly listed local files into a manifest")
    s.add_argument("--kind", choices=("audio", "avatar_asset"), required=True)
    s.add_argument("--entry", action="append", required=True, metavar="LABEL=PATH",
                   help="case id (audio) or role (asset) and an explicit file path; repeatable")
    s.add_argument("--consent-ref", help="user-supplied consent record reference (left unknown if omitted)")
    s.add_argument("--source-note", help="e.g. 'human recording' or TTS engine + version")
    s.add_argument("--corpus", help="corpus.json; audio labels must be its case ids")
    s.add_argument("--out", help="output path (default: benchmark/runs/manifests/, git-ignored)")
    s.set_defaults(func=cmd_manifest)

    s = sub.add_parser("check-inputs", help="check smoke-test WAV/photo format (reads only the named files)")
    s.add_argument("--audio")
    s.add_argument("--image")
    s.set_defaults(func=cmd_check_inputs)

    s = sub.add_parser("verify-manifest", help="re-hash files against a manifest (e.g. on the worker)")
    s.add_argument("manifest")
    s.add_argument("--files-dir", required=True, help="directory containing the manifest's files")
    s.set_defaults(func=cmd_verify_manifest)

    s = sub.add_parser("validate-events", help="validate JSONL event files")
    s.add_argument("events", nargs="+")
    s.set_defaults(func=cmd_validate_events)

    s = sub.add_parser("summarize", help="summarise JSONL events into metrics")
    s.add_argument("events", nargs="+")
    s.add_argument("--config", help="run config to read the hourly rate from")
    s.add_argument("--rate", type=float, help="complete worker hourly rate in USD (overrides --config)")
    s.add_argument("--billable-hours", type=float,
                   help="billable worker hours from provider start/stop records (not inference time)")
    s.add_argument("--storage-usd", type=float, help="storage/non-compute charges in USD, if known")
    s.add_argument("--provider-billed-usd", type=float, help="cost reported by the provider, if available")
    s.add_argument("--test-label", help="what this run is (printed as the summary heading)")
    s.add_argument("--gpu-csv", help="nvidia-smi CSV samples (timestamp,name,memory.used,memory.total,utilization.gpu)")
    s.add_argument("--allow-invalid", action="store_true")
    s.add_argument("--out", help="output path (default: benchmark/runs/<run_id>/summary.json, git-ignored)")
    s.set_defaults(func=cmd_summarize)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
