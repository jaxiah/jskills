"""Explicitly authorized Markdown publication with per-file restart points."""

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

import cards
from cards import check, normalize
import note
import review


def entry(c):
    check(
        c["approved"]
        and c["approved"] == len(c["versions"])
        and not c["keep"]
        and c["draft"] is None,
        f"#{c['id']} 未通过",
    )
    target = review.current(c)
    cards.parse(target, c["anchor"], c["kind"])
    identity = {k: c[k] for k in ("id", "file", "title", "anchor", "sha256", "approved", "rev")}
    return dict(identity, target=sha256(target.encode()).hexdigest())


def preview(directory, ids):
    with review.transaction(directory, True) as db:
        s = review.load(db)
        targets = [
            entry(c)
            for c in s["cards"]
            if c["approved"]
            and not c["published"]
            and not c["frozen"]
            and (not ids or c["id"] in ids)
        ]
        check(
            targets and (not ids or len(targets) == len(ids)), "指定范围为空, 重复, 未通过或已锁定"
        )
        manifest = dict(batch=s["batch"], targets=targets)
        key = review.digest(manifest)
        db.execute("INSERT OR IGNORE INTO manifests VALUES (?,?)", (key, review.encode(manifest)))
        return dict(manifest, manifest=key, status=review.summary(s, directory))


def compose(before, group):
    """Operate bottom up. Keep every non-target span in the original line array."""
    lines = before.decode("utf-8-sig").splitlines(keepends=True)
    replacements = []
    for c in group:
        block, anchor, topics = cards.find(lines, c)
        check(
            anchor == c["anchor"] and block.digest == c["sha256"] and topics == c["topics"],
            f"#{c['id']} {c['title']} 原卡或章节已改变",
        )
        replacements.append((block, c))
    end = len(lines)
    for block, c in sorted(replacements, key=lambda pair: pair[0].start, reverse=True):
        check(block.end <= end, "目标范围重叠")
        end = block.start
        target = review.current(c)
        if c["anchor"]:
            text, _ = note.replace_note(lines, block, c["anchor"], target)
            lines = text.splitlines(keepends=True)
        else:
            newline = "\r\n" if lines[block.start].endswith("\r\n") else "\n"
            text = target.replace("\n", newline)
            if lines[block.end - 1].endswith("\n"):
                text += newline
            lines[block.start : block.end] = text.splitlines(keepends=True)
    for c in group:
        target = review.current(c)
        selector = dict(c, title=target.splitlines()[0][5:])
        actual, anchor, topics = cards.find(lines, selector)
        check(
            normalize(actual.markdown) == target
            and anchor == c["anchor"]
            and topics == c["topics"],
            f"#{c['id']} 合并后卡片边界有变化",
        )
    bom = b"\xef\xbb\xbf" if before.startswith(b"\xef\xbb\xbf") else b""
    return bom + "".join(lines).encode()


def path_for(root, name):
    path = cards.source(root, name)
    check(path == root / name, f"{name} 路径已改变")
    return path


def freeze(directory, key, recover):
    with review.transaction(directory) as db:
        row = db.execute("SELECT data FROM manifests WHERE id=?", (key,)).fetchone()
        check(row, "找不到预览清单")
        manifest = json.loads(row[0])
        s = review.load(db)
        check(key == review.digest(manifest) and s["batch"] == manifest["batch"], "预览清单不匹配")
        if db.execute("SELECT 1 FROM journal WHERE manifest=?", (key,)).fetchone():
            return manifest
        check(not recover, "清单尚未授权执行")
    # Preflight runs without a long DB lock. Recheck every target atomically
    # before persisting the journal and freezing approvals.
    root = Path(s["vault"])
    groups, problems, prepared = defaultdict(list), [], []
    for target in manifest["targets"]:
        c = review.card(s, target["id"])
        check(
            not c["published"] and not c["frozen"] and entry(c) == target,
            f"#{c['id']} 通过版本已变更",
        )
        groups[c["file"]].append(c)
    duplicates = cards.duplicates(root, (t["anchor"] for t in manifest["targets"]))
    if duplicates:
        problems.append(f"ID 缺失或重复 {duplicates}")
    for name, group in groups.items():
        try:
            before = path_for(root, name).read_bytes()
            after = compose(before, group)
            prepared.append((key, name, before, after, sha256(after).hexdigest()))
        except (OSError, ValueError) as exc:
            problems.append(f"{name}: {exc}")
    check(not problems, "\n".join(problems))
    with review.transaction(directory, True) as db:
        s = review.load(db)
        for target in manifest["targets"]:
            c = review.card(s, target["id"])
            check(
                not c["published"] and not c["frozen"] and entry(c) == target,
                f"#{c['id']} 审批已变更",
            )
            c["frozen"] = key
        db.executemany(
            "INSERT INTO journal (manifest,file,before,after,checksum) VALUES (?,?,?,?,?)", prepared
        )
        review.store(db, s)
    return manifest


def publish_one(directory, key, name, targets):
    with review.transaction(directory, True) as db:
        before, after, checksum, done = db.execute(
            "SELECT before,after,checksum,done FROM journal WHERE manifest=? AND file=?",
            (key, name),
        ).fetchone()
        if done:
            return "done"
        s = review.load(db)
        group = [review.card(s, t["id"]) for t in targets]
        for c, t in zip(group, targets):
            check(c["frozen"] == key and entry(c) == t, f"#{c['id']} 授权已改变")
        check(sha256(after).hexdigest() == checksum, "日志校验失败")
        root = Path(s["vault"])
        path = path_for(root, name)
        disk = path.read_bytes()
        if disk != after:
            check(disk == before, f"源文件已变化, 请检查卡片 {[c['id'] for c in group]}")
            note.commit(path, before, after)
        for c in group:
            c.update(frozen=None, published=key, rev=c["rev"] + 1)
        db.execute("UPDATE journal SET done=1 WHERE manifest=? AND file=?", (key, name))
        review.store(db, s)
        return "reconciled" if disk == after else "written"


def apply(directory, key, recover=False):
    manifest = freeze(directory, key, recover)
    groups = defaultdict(list)
    for target in manifest["targets"]:
        groups[target["file"]].append(target)
    files = {name: "pending" for name in groups}
    result = dict(batch=manifest["batch"], manifest=key, files=files)
    with review.transaction(directory) as db:
        for (name,) in db.execute("SELECT file FROM journal WHERE manifest=? AND done=1", (key,)):
            files[name] = "done"
    for name, targets in groups.items():
        if files[name] == "done":
            continue
        try:
            duplicates = cards.duplicates(
                Path(review_root(directory)), (t["anchor"] for t in targets)
            )
            check(not duplicates, f"ID 缺失或重复 {duplicates}")
            files[name] = publish_one(directory, key, name, targets)
        except (OSError, ValueError) as exc:
            files[name] = "conflict"
            result.update(failed=True, error=f"{name}: {exc}")
            break
    return result


def review_root(directory):
    with review.transaction(directory) as db:
        return review.load(db)["vault"]
