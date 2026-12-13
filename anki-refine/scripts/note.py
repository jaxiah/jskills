"""Read or replace one anchored ATX H4 note in UTF-8 Markdown. Python 3.9+."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
from typing import NamedTuple


HEADING = re.compile(r"^ {0,3}(#{1,4})(?:[ \t]+|$)")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
ANCHOR = re.compile(r"\^anki-[0-9]+")
METADATA = re.compile(r"\^(?:anki-\S+|noanki)(?:\s.*)?", re.IGNORECASE)


class Note(NamedTuple):
    start: int
    end: int
    markdown: str

    @property
    def digest(self):
        return hashlib.sha256(self.markdown.encode("utf-8")).hexdigest()


def structural_lines(lines):
    """Yield top-level headings and Anki metadata outside literal code."""
    fence = None
    frontmatter = lines[0].strip() == "---"
    for index, raw in enumerate(lines):
        line = raw.rstrip("\r\n")
        if frontmatter:
            if index and line.strip() in ("---", "..."):
                frontmatter = False
            continue
        if fence:
            if fence.fullmatch(line):
                fence = None
            continue
        opening = FENCE.match(line)
        if opening:
            marker, info = opening.groups()
            if marker[0] == "`" and "`" in info:
                continue
            fence = re.compile(r" {0,3}" + marker[0] + "{%d,}[ \t]*" % len(marker))
            continue
        heading = HEADING.match(line)
        if heading:
            yield index, len(heading[1])
        elif not line.startswith(("    ", "\t")) and METADATA.fullmatch(line.strip()):
            yield index, 0
    if fence or frontmatter:
        raise ValueError("Unclosed code fence or front matter. Inspect the document.")


def locate(lines, anchor):
    if not lines or not ANCHOR.fullmatch(anchor):
        raise ValueError("Expected nonempty Markdown and an exact ^anki-<digits> ID.")
    markers = list(structural_lines(lines))
    matches = [i for i, level in markers if not level and lines[i].split()[0] == anchor]
    if len(matches) != 1:
        raise ValueError(f"Expected one standalone {anchor}, found {len(matches)}.")
    position = matches[0]
    if lines[position].strip() != anchor:
        raise ValueError("This ID has an extra directive. Inspect the note before editing.")
    start = position - 1
    while start >= 0 and not lines[start].strip():
        start -= 1
    if start < 0 or (start, 4) not in markers:
        raise ValueError("The ID must be the first nonblank line after an H4.")
    end = next((i for i, level in markers if level and i > position), len(lines))
    if any(position < i < end and not level for i, level in markers):
        raise ValueError("Unexpected Anki metadata in the note.")
    while not lines[end - 1].strip():
        end -= 1
    if end == position + 1:
        raise ValueError("Empty note body.")
    return Note(start, end, "".join(lines[start:end]).rstrip("\r\n"))


def replace_note(lines, note, anchor, draft):
    draft = draft.replace("\r\n", "\n").rstrip("\n")
    if "\r" in draft or "\x00" in draft:
        raise ValueError("Invalid newline or NUL in replacement.")
    proposed = locate(draft.splitlines(keepends=True), anchor)
    if not draft.startswith("#### ") or not draft.splitlines()[0][4:].strip():
        raise ValueError("Expected an H4 with a nonempty prompt.")
    if proposed.start != 0 or proposed.markdown != draft:
        raise ValueError("Supply exactly one complete H4 with its original ID.")
    newline = "\r\n" if lines[note.start].endswith("\r\n") else "\n"
    text = draft.replace("\n", newline)
    if lines[note.end - 1].endswith("\n"):
        text += newline
    updated = "".join(lines[:note.start]) + text + "".join(lines[note.end:])
    actual = locate(updated.splitlines(keepends=True), anchor)
    if actual.markdown != text.rstrip("\r\n"):
        raise ValueError("Replacement changes the note boundary.")
    return updated, actual


def commit(path, original, updated):
    if original == updated:
        return
    # An exclusive sibling prevents overlapping writers using this helper.
    stage = path.with_name("." + path.name + ".anki-refine.tmp")
    stream = stage.open("xb")
    try:
        with stream:
            stream.write(updated)
            stream.flush()
            os.fsync(stream.fileno())
        stage.chmod(stat.S_IMODE(path.stat().st_mode))
        if path.read_bytes() != original:
            raise ValueError("File changed during replacement. Read it again.")
        os.replace(stage, path)
    except BaseException:
        stage.unlink(missing_ok=True)
        raise
    if path.read_bytes() != updated:
        raise ValueError("File changed after replacement. Inspect it before retrying.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    read = modes.add_parser("read")
    replace = modes.add_parser("replace")
    for command in (read, replace):
        command.add_argument("file", type=Path)
        command.add_argument("anchor")
    replace.add_argument("--expect", required=True, help="SHA-256 from proposal-time read")
    replace.add_argument("--input", type=Path, help="Approved UTF-8 H4 (default: stdin)")
    args = parser.parse_args()
    path = args.file.resolve(strict=True)
    original = path.read_bytes()
    bom = b"\xef\xbb\xbf" if original.startswith(b"\xef\xbb\xbf") else b""
    lines = original.decode("utf-8-sig").splitlines(keepends=True)
    note = locate(lines, args.anchor)
    if args.action == "replace":
        if note.digest != args.expect:
            raise ValueError("Note changed since the proposal. Read it again before editing.")
        data = args.input.read_bytes() if args.input else sys.stdin.buffer.read()
        text, note = replace_note(lines, note, args.anchor, data.decode("utf-8-sig"))
        commit(path, original, bom + text.encode("utf-8"))
    result = dict(file=str(path), line=note.start + 1, sha256=note.digest, markdown=note.markdown)
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"anki-refine: {exc}")
