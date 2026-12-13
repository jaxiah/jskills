"""Local Anki Markdown review. No Anki connection, sync or model calls."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

import review


def emit(data):
    sys.stdout.buffer.write((review.encode(data) + "\n").encode())
    sys.stdout.buffer.flush()


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for name in "create list status serve context claim submit preview apply recover".split():
        cmd = modes.add_parser(name)
        cmd.add_argument("--home", type=Path, default=Path.home() / ".anki-refine" / "sessions")
        if name not in ("create", "list"):
            cmd.add_argument("--session", help="Batch ID or absolute workspace path")
        if name == "create":
            cmd.add_argument("--vault", required=True, type=Path)
        if name == "serve":
            cmd.add_argument("--port", type=int, default=0)
        if name in ("create", "submit"):
            cmd.add_argument("--input", type=Path, help="UTF-8 JSON file (default: stdin)")
        if name in ("context", "claim", "preview"):
            cmd.add_argument("--ids", nargs="+", help="Batch-local card numbers")
        if name == "claim":
            cmd.add_argument("--reclaim", action="store_true")
            cmd.add_argument("--op", help="Idempotency key for this exact claim")
        if name in ("apply", "recover"):
            cmd.add_argument("--manifest", required=True)
            cmd.add_argument("--authorized", action="store_true", required=True)
    return parser.parse_args()


def main(args):
    mode = args.mode
    if mode in ("create", "submit"):
        data = json.loads(
            (args.input.read_bytes() if args.input else sys.stdin.buffer.read()).decode("utf-8-sig")
        )
    if mode == "create":
        return review.create(args.home, args.vault, data)
    if mode == "list":
        result = []
        for path in args.home.glob("*/review.sqlite3"):
            with review.transaction(path.parent) as db:
                result.append(review.summary(review.load(db), path.parent))
        return sorted(result, key=lambda row: row["updated"], reverse=True)
    directory = review.locate_session(args.home, args.session)
    with review.transaction(directory) as db:
        state = review.load(db)
    if getattr(args, "ids", None):
        for key in args.ids:
            review.check(review.card(state, key), f"未知卡片 {key}")
    if mode == "status":
        return review.summary(state, directory)
    if mode == "context":
        return review.context(state, directory, args.ids)
    if mode == "claim":
        request = dict(batch=state["batch"], op=args.op, ids=args.ids, reclaim=args.reclaim)
        return review.mutate(
            directory, request, lambda s, p: review.claim(s, p["ids"], p["reclaim"])
        )
    if mode == "submit":
        results = []
        for item in data if isinstance(data, list) else [data]:
            try:
                results.append(review.mutate(directory, item, review.submit))
            except (ValueError, KeyError, TypeError, sqlite3.Error, AttributeError) as exc:
                results.append(dict(error=str(exc), index=len(results)))
        review.check(results, "缺少提案")
        return dict(
            batch=state["batch"], results=results, failed=sum("error" in r for r in results)
        )
    if mode == "serve":
        from local_server import serve

        return serve(directory, args.port, emit)
    import publish

    if mode == "preview":
        return publish.preview(directory, args.ids)
    return publish.apply(directory, args.manifest, mode == "recover")


if __name__ == "__main__":
    try:
        result = main(arguments())
        if result is not None:
            emit(result)
            if isinstance(result, dict) and result.get("failed"):
                sys.exit(1)
    except (ValueError, OSError, KeyError, TypeError, sqlite3.Error, AttributeError) as exc:
        emit(dict(error=str(exc)))
        sys.exit(1)
