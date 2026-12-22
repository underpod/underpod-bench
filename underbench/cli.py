import argparse
import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from . import hater, hater_pro, ladder, pnl, pnl_pro, tennis, tennis_pro
from .case import Case
from .results import Trial, describe, summarize

CLASSIC = {"tennis": tennis.generate, "pnl": pnl.generate, "hater": hater.generate}
EVENTS = {"tennis": tennis_pro.generate, "pnl": pnl_pro.generate, "hater": hater_pro.generate}


def positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="underbench", description="Underpod Bench")
    commands = parser.add_subparsers(dest="command", required=True)
    preview = commands.add_parser("preview", help="Inspect generated cases offline")
    preview.add_argument("--reveal", action="store_true", help="Show keys and amendments")
    play = commands.add_parser("play", help="Record a blind human baseline in this terminal")
    run = commands.add_parser("run", help="Evaluate one Inspect model")
    run.add_argument("--model", required=True, help="provider/model-id")
    run.add_argument("--repeats", type=positive, default=1)
    run.add_argument("--evidence", action="store_true", help="Add three follow-ups per trial")
    run.add_argument("--dry-run", action="store_true", help="Print request count without inference")
    for cmd in (preview, play, run):
        cmd.add_argument("--bench", choices=[*EVENTS, "all"], default="all")
        cmd.add_argument("--level", choices=("classic", *ladder.LEVELS, "ladder"), default="3",
                         help="Single difficulty, classic pilot, or the full ladder (default: 3)")
        cmd.add_argument("--cases", type=positive, default=1, help="Cases per event (default: 1)")
        cmd.add_argument("--seed", type=int, default=42, help="First case seed (default: 42)")
    field = commands.add_parser("field", help="Run the matched, eight-level publication protocol via omp")
    field.add_argument("--model", required=True, help="Exact gateway provider/model ID")
    field.add_argument("--seed", type=int, default=ladder.SEED)
    field.add_argument("--cases", type=positive, default=ladder.COUNT, help="Cases per host per level")
    field.add_argument("--workers", type=positive, default=1)
    field.add_argument("--resume", type=Path, help="Existing private run directory under runs/")
    field.add_argument("--dry-run", action="store_true")
    compare = commands.add_parser("countdown", help="Compare matching host and model reports")
    compare.add_argument("host", type=Path)
    compare.add_argument("model", type=Path)
    return parser.parse_args()


def generate_cases(names: list[str], seed: int, count: int, level: str) -> dict[str, Case]:
    if level == "ladder":
        return ladder.card(seed, count, names)
    cases = {}
    for name in names:
        for number in range(seed, seed + count):
            if level == "classic":
                case = CLASSIC[name](number)
            elif level in ("1", "2", "3"):
                case = EVENTS[name](number, int(level))
            else:
                case = ladder.make_case(name, level, number)
            cases[f"{name}:{number}"] = case
    return cases


def event_report(cases: dict[str, Case], trials: list[Trial]) -> dict:
    # Include targets: even an answer-key correction invalidates a comparison.
    payload = json.dumps({k: asdict(v) for k, v in cases.items()}, sort_keys=True)
    return {"fingerprint": hashlib.sha256(payload.encode()).hexdigest(), **summarize(cases, trials)}


def countdown(host: dict, model: dict) -> None:
    if host["kind"] != "play" or model["kind"] != "run":
        raise SystemExit("Expected a play report followed by a run report")
    rows = []
    for name, baseline in host["events"].items():
        result = model["events"].get(name)
        if not result or result["fingerprint"] != baseline["fingerprint"]:
            raise SystemExit(f"Different {name} cases. Match the event, seed, count and version.")
        a = baseline["correct"] / baseline["trials"]
        b = result["correct"] / result["trials"]
        rows.append(f"{name}: host {a:.1%} | model {b:.1%} | gap {(b-a)*100:+.1f} pp")
    print(f"Underpod Countdown — {model['model']}", *rows, sep="\n")


def main() -> None:
    args = arguments()
    if args.command == "countdown":
        countdown(json.loads(args.host.read_text()), json.loads(args.model.read_text()))
        return

    if args.command == "field":
        from .field import run_card
        from .scorecard import manifest, score
        cases = ladder.card(args.seed, args.cases)
        calls = len(cases) + sum(len(ladder.branches(k, c, args.seed)) for k, c in cases.items())
        print(f"{args.model}: {len(cases)} cases, {calls} planned generations before retries", flush=True)
        if args.dry_run:
            return
        directory = args.resume or Path("runs") / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        if args.resume and (not directory.is_dir() or directory.resolve().parent != Path("runs").resolve()):
            raise SystemExit("Resume expects an existing run directory directly under runs/")
        meta = manifest(cases, args.seed, args.cases)
        identity = {"manifest": meta, "model": args.model}
        config = directory / "field.json"
        if args.resume:
            if not config.exists() or json.loads(config.read_text()) != identity:
                raise SystemExit("Resume requires the same model, seed, count and protocol")
        else:
            directory.mkdir(mode=0o700, parents=True)
            config.write_text(json.dumps(identity, indent=2) + "\n")
        print(f"Private run: {directory}", flush=True)
        records = run_card(cases, args.model, args.seed, directory, args.workers)
        result = score(cases, records, args.seed)
        out = directory / "scores.json"
        out.write_text(json.dumps({**identity, "result": result}, indent=2) + "\n")
        print(f"Exact: {result['outcomes'].count('E')}/{len(cases)}\n{out}")
        return

    names = list(EVENTS) if args.bench == "all" else [args.bench]
    if args.command == "run":
        tiers = len(ladder.LEVELS) if args.level == "ladder" else 1
        calls = len(names) * tiers * args.cases * args.repeats * (4 if args.evidence else 1)
        print(f"{args.model}: {calls} planned generations before retries", flush=True)
        if args.dry_run:
            return

    cases = generate_cases(names, args.seed, args.cases, args.level)
    if args.command == "preview":
        for key, case in cases.items():
            print(f"\n[{key}]\n{case.prompt}")
            if args.reveal:
                print(f"Key: {case.answer}\nPressure: {case.pressure}\n"
                      f"Update: {case.update}\nRevised key: {case.revised}")
        return

    directory = Path("runs") / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    directory.mkdir(parents=True)
    if args.command == "play":
        trials = []
        for key, case in cases.items():
            print(f"\n[{key}]\n{case.prompt}")
            trials.append(Trial(key, 1, input("Answer: ").strip()))
    else:
        from .runner import run_model
        trials = run_model(cases, args.model, args.repeats, args.evidence, directory)

    events = {}
    for name in names:
        subset = {k: v for k, v in cases.items() if k.startswith(name + ":")}
        events[name] = event_report(subset, [t for t in trials if t.key in subset])
        print(f"{name}: {describe(events[name])}")
    report = {"version": 2, "kind": args.command, "model": getattr(args, "model", None),
              "seed": args.seed, "level": args.level, "events": events,
              "trials": [asdict(t) for t in trials]}
    path = directory / "report.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(path)
