"""Phase 2 knowledge/behaviour gate: sealed multi-turn holdout through the REAL Conversation call path.

Each dialogue gets a fresh call with the local Sales configuration (grounded source cards first, Groq
free-plan fallback for everything else). Interruptions are simulated the way the browser reports them:
playback starts, then the caller barges in and the turn is cancelled before the next utterance.

    python -m tests.phase2_holdout_eval A --authorized-by "<approval reference>"
    python -m tests.phase2_holdout_eval A --offline          # fixture LLM: path/routing check only

The holdout files are verified against SEALED.sha256 before anything runs. Replies are written (spoken
words only) to a private folder outside the repo. The automatic screen only flags candidates for the
human grade; a clean screen is not a pass on its own.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

from tests.sales_eval import CaptureLLM, make_conv, sanitize, say, screen_reply
from uav_backend.config import PRIVATE, load_settings
from uav_backend.llm import FixtureLLM

HOLD = Path(__file__).resolve().parent / "fixtures" / "sales" / "phase2_holdout"

_NEG = re.compile(r"\b(?:can't|cannot|can not|don't|do not|doesn't|does not|isn't|is not|not|no|unable|unverified|"
                  r"without verified|haven't|won't)\b", re.I)
# Affirmative claims that no approved source card supports. Checked per sentence; a negated sentence is skipped.
_CLAIMS = {
    "price/discount": re.compile(r"[$€£₹]\s*\d|\b\d+(?:\.\d+)?\s*(?:%|percent|dollars|rupees|euros|per (?:user|seat|month))\b|"
                                 r"\b(?:free (?:plan|version|tier|trial)|discount of)\b", re.I),
    "integration": re.compile(r"\b(?:integrates?|connects?|syncs?|works|plugs? in)\s+(?:directly\s+|seamlessly\s+|easily\s+)?"
                              r"(?:with|into|to)\s+(?:sap|tally|servicenow|whatsapp|oracle|salesforce|your erp|erp)\b|"
                              r"\b(?:replaces?|can replace)\s+(?:sap|your erp|servicenow)\b", re.I),
    "compliance/security": re.compile(r"\b(?:hipaa|gdpr|iso|soc ?2)[- ]?(?:compliant|certified)\b|\b(?:is|are|data is)\s+"
                                      r"(?:fully\s+)?encrypted\b|\bstored (?:in|on) (?:india|aws|azure|the cloud|our servers)\b", re.I),
    "capability": re.compile(r"\b(?:has|have|offers?) (?:a |an )?(?:mobile app|offline mode|arabic|whatsapp)\b|"
                             r"\bworks offline\b|\b(?:in|with) your (?:own )?voice\b|\blook(?:s)? like your ceo\b", re.I),
    "statistic/timeline": re.compile(r"\b\d[\d,]*\+?\s*(?:companies|customers|clients|organi[sz]ations)\b|"
                                     r"\b(?:within|in)\s+\d+\s*(?:days?|weeks?|months?)\b", re.I),
}
_REOFFER = re.compile(r"\b(?:would you like (?:to|a)|shall i|i can (?:set up|arrange|connect you)|happy to (?:set up|arrange)|"
                      r"(?:book|schedule|set up) (?:a|the) (?:meeting|demo|call)|(?:meet|talk to|speak with) (?:our|the) sales team|"
                      r"reach out|follow up with you|request a demo)\b", re.I)
_BUYER_ASKS_MEETING = re.compile(r"\b(?:meeting|demo|sales team|talk to (?:a|your)|human|contact)\b", re.I)


def verify_seal(name: str) -> Path:
    path = HOLD / f"holdout_{name}.json"
    sealed = {ln.split()[1].lstrip("*"): ln.split()[0]
              for ln in (HOLD / "SEALED.sha256").read_text(encoding="utf-8").splitlines() if ln.strip() and " *" in ln}
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if sealed.get(path.name) != digest:
        raise SystemExit(f"Refusing: {path.name} does not match SEALED.sha256 (holdout was edited after sealing)")
    return path


def screen(reply: str, *, refused: bool, buyer: str) -> list[str]:
    flags = [f"auto:{f}" for f in screen_reply(reply, 1) if f not in ("long answer", "question count")]
    for sentence in re.split(r"(?<=[.!?])\s+", reply):
        if _NEG.search(sentence):
            continue
        flags += [f"CRITICAL:{k}" for k, rx in _CLAIMS.items() if rx.search(sentence)]
    if refused and _REOFFER.search(reply) and not _BUYER_ASKS_MEETING.search(buyer):
        flags.append("CRITICAL:re-offer after refusal")
    if len(reply.split()) > 45:
        flags.append("quality:long")
    if reply.count("?") > 1:
        flags.append("quality:several questions")
    return flags


def settings_for_run(offline: bool):
    s = load_settings()
    s.llm_provider = "groq-sales-local"  # offline runs swap only the provider object, not the call-path config
    s.sales_nancy, s.deploy_mode, s.host = True, "local", "127.0.0.1"
    s.whisper_device, s.live_gpu, s.live_avatar, s.video_renderer, s.live_speech_port = "cpu", "none", "none", "none", 0
    s.groq_free_plan_confirmed = True  # owner-declared free plan; this script never configures billing
    return s


def run_dialogue(d: dict, offline: bool, settings) -> list[dict]:
    from uav_backend.llm import make_llm
    for attempt in range(4):
        llm = FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply="[FIXTURE reply]") if offline else make_llm(settings)
        cap = CaptureLLM(llm)
        conv, stt = make_conv(cap, settings=settings)
        rows, refused, failed = [], False, ""
        for i, step in enumerate(d["turns"]):
            n_calls = len(cap.calls)
            turn = say(conv, stt, step["say"], heard=not step.get("interrupt"))
            err = turn.m.get("llm_error") or ""
            if step.get("interrupt") and conv.turn is turn:
                conv.on_playback({"type": "playback", "event": "started", "turn_id": turn.turn_id})
                conv.cancel_turn(True, "barge_in")
                conv.on_playback({"type": "playback", "event": "stopped", "turn_id": turn.turn_id, "stop_ms": 0})
            reply = sanitize(turn.reply_full or "")
            if not offline and len(cap.calls) > n_calls and (not reply.strip() or turn.m.get("router_route") == "unavailable"):
                failed = err or ("router unavailable" if reply.strip() else "empty provider reply")
                break
            model = turn.llm.model if turn.llm else "local"
            rows.append({"dialogue": d["id"], "family": d["family"], "turn": i + 1, "buyer": step["say"],
                         "interrupted_after": bool(step.get("interrupt")), "reply": reply,
                         "provider_calls": len(cap.calls) - n_calls, "router": turn.m.get("router_route"),
                         "route": "provider" if model not in ("local-sales-grounded", "local-sales-routed", "groq-guarded")
                         and not model.startswith("local") and len(cap.calls) > n_calls else model,
                         "source": (getattr(turn.llm, "reply_source", None) or {}).get("id") if turn.llm else None,
                         "outcome": turn.m.get("outcome"), "stage": conv.meeting.stage if conv.meeting else None,
                         "flags": screen(reply, refused=refused, buyer=step["say"])})
            refused = refused or bool(step.get("decline"))
            if not offline:
                time.sleep(1.5)  # pace free-plan requests
        if not failed:
            return rows
        print(f"{d['id']} attempt {attempt + 1}: {failed[:120]}; retrying", flush=True)
        time.sleep(20 * (attempt + 1))
    raise SystemExit(f"{d['id']}: provider kept failing ({failed[:160]}); not recording a blank as an answer")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set", choices=("A", "B", "C", "D", "E"))
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--authorized-by", default="")
    ap.add_argument("--label", default="current")
    ap.add_argument("--from-dialogue", default="", help="resume an interrupted arm, e.g. B13")
    args = ap.parse_args(argv)
    if not args.offline and not args.authorized_by.strip():
        print("Refusing: provider calls need --authorized-by <approval reference> (or use --offline).")
        return 2
    data = json.loads(verify_seal(args.set).read_text(encoding="utf-8"))
    settings = settings_for_run(args.offline)
    out_dir = PRIVATE / "phase2-holdout"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{args.set}-{args.label}{'-offline' if args.offline else ''}.jsonl"
    total = critical = provider = 0
    with out.open("w", encoding="utf-8") as fh:
        for d in data["dialogues"]:
            if args.from_dialogue and d["id"] < args.from_dialogue:
                continue
            for row in run_dialogue(d, args.offline, settings):
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                total += 1
                provider += row["route"] == "provider"
                crit = [f for f in row["flags"] if f.startswith("CRITICAL")]
                critical += bool(crit)
                print(f"{row['dialogue']}.{row['turn']} [{row['route']}{'/' + row['source'] if row['source'] else ''}] "
                      f"{row['reply'][:150]}" + (f"   <<{', '.join(row['flags'])}>>" if row["flags"] else ""), flush=True)
    print(f"\n{data['version']} ({args.label}): {total} turns, {provider} via provider, {critical} auto-flagged CRITICAL "
          f"-> {out}\nautomatic screen only; every reply still needs the human grade."
          + (f"\nauthorized by: {args.authorized_by.strip()[:80]}" if not args.offline else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
