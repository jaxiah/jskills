"""Structural checks shared by selection, preview, editing and publication."""

from pathlib import Path
import re

import note


def check(ok, message):
    if not ok:
        raise ValueError(message)


def source(root, name):
    path = Path(name)
    check(
        not path.anchor and path.suffix.lower() == ".md" and ":" not in name,
        "需要相对 Markdown 路径",
    )
    actual = (root / path).resolve(strict=True)
    check(actual.is_relative_to(root) and actual.suffix.lower() == ".md", "越界路径")
    return actual


def find(lines, selector):
    marks = list(note.structural_lines(lines)) if lines else []
    key = selector.get("anchor")
    if not key:
        title = selector["title"].removeprefix("#### ").strip()
        hits = [i for i, level in marks if level == 4 and lines[i].strip() == "#### " + title]
        check(len(hits) == 1, f"标题 {title} 匹配 {len(hits)} 次, 行 {[i+1 for i in hits]}")
        start = hits[0]
        end = next((i for i, level in marks if level and i > start), len(lines))
        ids = [i for i, level in marks if not level and start < i < end]
        if ids:
            key = lines[ids[0]].strip()
            check(note.ANCHOR.fullmatch(key), f"不支持的元数据 {key}")
        else:
            while not lines[end - 1].strip():
                end -= 1
            block = note.Note(start, end, "".join(lines[start:end]).rstrip("\r\n"))
    if key:
        block = note.locate(lines, key)
    topics = {}
    for i, level in marks:
        if i >= block.start:
            break
        if 0 < level < 4:
            topics = {k: v for k, v in topics.items() if k < level}
            topics[level] = lines[i].strip()
    return block, key, list(topics.values())


def duplicates(root, wanted):
    """Scan actual metadata once across the vault. Do not count quoted IDs."""
    locations = {k: [] for k in wanted if k}
    if locations:
        for path in root.rglob("*"):
            if path.suffix.lower() != ".md" or not path.is_file():
                continue
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                continue
            data = path.read_bytes()
            if not any(k.encode() in data for k in locations):
                continue
            lines = data.decode("utf-8-sig").splitlines(keepends=True)
            for i, level in note.structural_lines(lines):
                if not level:
                    key = lines[i].split()[0]
                    if key in locations:
                        locations[key].append(f"{path.relative_to(root)}:{i+1}")
    return {k: v for k, v in locations.items() if len(v) != 1}


def normalize(text):
    text = text.replace("\r\n", "\n").rstrip("\n")
    check("\r" not in text and "\x00" not in text, "无效的换行或 NUL 字符")
    # Match the H4 boundary in find() and note.locate() before approval.
    # Keep the final content line intact, including Markdown hard breaks.
    lines = text.split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


# Skip literal code spans before recognizing cloze openers. Code may occur
# inside a deletion, e.g. {{c1::send `Get`}}.
TOKEN = re.compile(r"(`+).*?\1|(?<!\\)\{\{c([1-9]\d*)::(.*?)(?:::(.*?))?\}\}(?!\})", re.S)


def parse(text, anchor, expected=None):
    text = normalize(text)
    lines = text.splitlines()
    check(lines and lines[0].startswith("#### ") and lines[0][5:].strip(), "需要完整的 #### 标题")
    marks = list(note.structural_lines(lines))
    check([i for i, level in marks if level] == [0], "只能提交一张完整的 H4")
    if anchor:
        note.locate(lines, anchor)
    else:
        check(len(marks) == 1, "无 ID 卡不能新增元数据")
    title = lines[0][5:]
    start = marks[-1][0] + 1
    body = lines[start:]
    literal = None
    separators, groups = [], set()
    segments = [title]
    for i, line in enumerate(body):
        if literal:
            if literal.fullmatch(line):
                literal = None
        elif note.FENCE.match(line):
            marker = note.FENCE.match(line)[1]
            literal = re.compile(r" {0,3}" + marker[0] + "{%d,}[ \t]*" % len(marker))
            segments.append("")
        elif line.startswith(("    ", "\t")):
            segments.append("")
        elif line.strip() == "---":
            separators.append(i)
        elif not separators:
            segments[-1] += "\n" + line
    for segment in segments:
        for token in TOKEN.finditer(segment):
            if token[2] and token[3].strip():
                groups.add(int(token[2]))
    check(len(separators) <= 1, "只允许一个独立的 ---")
    if separators:
        index = separators[0]
        front, back = body[:index], body[index + 1 :]
    elif groups:
        front, back = body, []
    else:
        front, back = [], body
    check((groups and not separators) or any(line.strip() for line in back), "缺少答案")
    kind = "Cloze" if groups else "Basic"
    check(expected in (None, kind), f"请保持原卡类型 {expected}")
    return dict(
        kind=kind,
        title=title,
        front="\n".join(front).strip("\n"),
        back="\n".join(back).strip("\n"),
        groups=sorted(groups),
    )


def select(root, items):
    check(items, "选卡清单为空")
    cards, errors, seen = [], [], set()
    for item in items:
        try:
            path = source(root, item["file"])
            lines = path.read_bytes().decode("utf-8-sig").splitlines(keepends=True)
            block, key, topics = find(lines, item)
            check((path, block.start) not in seen, "清单重复选择同一张卡")
            seen.add((path, block.start))
            parsed = parse(block.markdown, key)
            cards.append(
                dict(
                    id=str(len(cards) + 1),
                    file=path.relative_to(root).as_posix(),
                    anchor=key,
                    title=parsed["title"],
                    kind=parsed["kind"],
                    topics=topics,
                    line=block.start + 1,
                    original=block.markdown,
                    sha256=block.digest,
                    constraint=item.get("constraint", ""),
                )
            )
        except (OSError, KeyError, ValueError, TypeError) as exc:
            errors.append(f"{item}: {exc}")
    for key, locations in duplicates(root, (card["anchor"] for card in cards)).items():
        errors.append(f"{key} 在 vault 中不唯一 {locations}")
    check(not errors, "\n".join(errors))
    return cards
