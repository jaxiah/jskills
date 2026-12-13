"""One SQLite transaction per user action or agent receipt, never per generation."""

from contextlib import contextmanager, closing
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3

from cards import check, normalize, parse, select


def uid():
    return secrets.token_hex(16)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def encode(obj):
    return json.dumps(obj, ensure_ascii=False)


def database(directory):
    return directory / "review.sqlite3"


def create(base, root, request):
    root = root.resolve(strict=True)
    base = base.resolve()
    check(root.is_dir(), "需要 vault 目录")
    check(
        not base.is_relative_to(root)
        and not base.is_relative_to(Path(__file__).resolve().parents[1]),
        "请把工作区设在 vault 和 skill 之外",
    )
    cards = select(root, request["cards"])
    batch = uid()
    directory = base / batch
    for c in cards:
        c.update(
            rev=0,
            draft=None,
            error="",
            comment="",
            commentRev=0,
            approved=None,
            keep=False,
            published=False,
            frozen=None,
            versions=[],
            candidates=[],
            history=[],
        )
    state = dict(
        batch=batch,
        name=request["name"],
        goal=request.get("goal", ""),
        vault=str(root),
        updated=now(),
        rev=0,
        common="",
        commonRev=0,
        cards=cards,
        rounds=[],
    )
    # Initial proposals are ready to claim immediately.
    prepare(state, cards, "", initial=True)
    directory.mkdir(parents=True, mode=0o700)
    with closing(sqlite3.connect(database(directory))) as db, db:
        db.executescript(
            """
            CREATE TABLE session (rev INTEGER, data TEXT);
            CREATE TABLE receipts (op TEXT PRIMARY KEY, fingerprint TEXT, result TEXT);
            CREATE TABLE manifests (id TEXT PRIMARY KEY, data TEXT);
            CREATE TABLE journal (manifest TEXT, file TEXT, before BLOB, after BLOB,
                                  checksum TEXT, done INTEGER DEFAULT 0, PRIMARY KEY(manifest,file));
        """
        )
        db.execute("INSERT INTO session VALUES (?,?)", (0, encode(state)))
    return summary(state, directory)


@contextmanager
def transaction(directory, write=False):
    path = database(directory)
    check(path.is_file(), f"找不到批次 {directory}")
    with closing(sqlite3.connect(path, timeout=3)) as db, db:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


def load(db):
    return json.loads(db.execute("SELECT data FROM session").fetchone()[0])


def store(db, state):
    state["rev"] += 1
    state["updated"] = now()
    db.execute("UPDATE session SET rev=?, data=?", (state["rev"], encode(state)))


def locate_session(base, name):
    if name:
        path = Path(name)
        return (path if path.is_absolute() else base / name).resolve()
    matches = list(base.glob("*/review.sqlite3"))
    check(len(matches) == 1, f"请用 list 确认批次, 当前有 {len(matches)} 个")
    return matches[0].parent


def card(s, key):
    return next((c for c in s["cards"] if c["id"] == key), None)


def current(c):
    if c["draft"] is not None:
        return c["draft"]
    return c["versions"][-1]["text"] if c["versions"] else normalize(c["original"])


def version(c, text, author, number=None):
    parse(text, c["anchor"], c["kind"])
    c["draft"], c["error"], c["approved"] = None, "", None
    if author != "user" or text != current(c):
        parent = len(c["versions"])
        c["versions"].append(
            dict(
                version=parent + 1,
                parent=parent,
                text=text,
                author=author,
                time=now(),
                round=number,
            )
        )


def finish(c):
    if c["draft"] is not None:
        version(c, c["draft"], "user")


def archive(c, reason):
    if c["comment"]:
        c["history"].append(dict(comment=c["comment"], time=now(), reason=reason))
        c["comment"] = ""
        c["commentRev"] += 1


def pending(s):
    return {
        item["id"]: item for item in s["rounds"][-1]["items"] if item["state"] in ("ready", "busy")
    }


def status(c, active):
    if c["keep"]:
        return "keep"
    if c["approved"]:
        return "approved"
    if active.get(c["id"], {}).get("state") == "busy":
        return "busy"
    return "request" if c["comment"].strip() else "review"


def summary(s, directory):
    active = pending(s)
    cards = []
    for c in s["cards"]:
        row = {
            k: c[k]
            for k in (
                "id",
                "anchor",
                "file",
                "topics",
                "title",
                "line",
                "sha256",
                "kind",
                "rev",
                "approved",
                "frozen",
                "published",
                "error",
            )
        }
        row.update(
            state=status(c, active),
            version=len(c["versions"]),
            candidates=len(c["candidates"]),
            task=active.get(c["id"], {}).get("state"),
        )
        cards.append(row)
    counts = {
        k: sum(c["state"] == k for c in cards)
        for k in ("review", "request", "busy", "approved", "keep")
    }
    return dict(
        batch=s["batch"],
        directory=str(directory),
        name=s["name"],
        vault=s["vault"],
        updated=s["updated"],
        goal=s["goal"],
        total=len(cards),
        counts=counts,
        round=len(s["rounds"]),
        cards=cards,
    )


def changes(before, after):
    return "\n".join(difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm=""))


def context(s, directory, ids=None):
    data = summary(s, directory)
    data.update(common=s["common"], commonRev=s["commonRev"], rounds=s["rounds"], details=[])
    for c in s["cards"]:
        if not ids or c["id"] in ids or c["approved"]:
            last = next(
                (v["text"] for v in reversed(c["versions"]) if v["author"] == "agent"),
                normalize(c["original"]),
            )
            data["details"].append(
                dict(c, current=current(c), manualDiff=changes(last, current(c)))
            )
    return data


def scope(s, expand):
    check(not pending(s), "本轮尚未完成, 请先领取或取消准备")
    check(not expand or s["common"].strip(), "扩大范围需要公共意见")
    return [
        c
        for c in s["cards"]
        if not c["approved"] and not c["keep"] and (expand or c["comment"].strip())
    ]


def preview_round(s, expand):
    rows = [
        dict(id=c["id"], title=c["title"], rev=c["rev"], error=c["error"]) for c in scope(s, expand)
    ]
    return dict(cards=rows, token=digest([rows, s["commonRev"], len(s["rounds"]), expand]))


def prepare(s, cards, common, initial=False):
    check(cards, "没有可处理的卡")
    items = []
    for c in cards:
        finish(c)
        c["rev"] += 1
        items.append(
            dict(
                id=c["id"],
                base=len(c["versions"]),
                rev=c["rev"],
                comment=c["comment"],
                commentRev=c["commentRev"],
                state="ready",
            )
        )
    s["rounds"].append(
        dict(
            number=len(s["rounds"]) + 1,
            initial=initial,
            time=now(),
            common=common,
            commonRev=s["commonRev"],
            items=items,
        )
    )
    s["common"] = ""
    s["commonRev"] += 1


def decide(s, p):
    action = p["action"]
    if action == "common":
        check(p["rev"] == s["commonRev"], "公共意见已变化")
        s["common"] = p["text"]
        s["commonRev"] += 1
        return
    if action == "prepare":
        expand = p.get("expand", False)
        check(p["token"] == preview_round(s, expand)["token"], "清单已变化, 请重新核对")
        prepare(s, scope(s, expand), s["common"])
        return
    if action == "cancel":
        r = s["rounds"][-1]
        check(
            p["rev"] == s["rev"]
            and pending(s)
            and not r["initial"]
            and all(i["state"] == "ready" for i in r["items"]),
            "已领取或清单已变更",
        )
        for item in r["items"]:
            item["state"] = "cancelled"
        s["common"] = "\n".join(filter(None, (r["common"], s["common"])))
        s["commonRev"] += 1
        return
    c = card(s, p["id"])
    check(c, "卡片不在此批次")
    check(not c["published"] and not c["frozen"], "写回已锁定, 无法撤销或编辑")
    check(c["rev"] == p["rev"], "另一处已更新这张卡")
    check(not c["keep"] or action in ("undo", "dismiss"), "请先撤销保留原卡")
    if action == "save":
        if "draft" in p:
            text = normalize(p["draft"])
            if current(c) != text:
                c["approved"] = None
                c["draft"] = text
                try:
                    parse(text, c["anchor"], c["kind"])
                    c["error"] = ""
                except ValueError as exc:
                    c["error"] = str(exc)
        if "comment" in p and p["comment"] != c["comment"]:
            c["comment"] = p["comment"]
            c["commentRev"] += 1
            if c["comment"].strip():
                c["approved"] = None
    elif action in ("approve", "finish"):
        finish(c)
        if action == "approve":
            check(c["versions"], "尚无提案")
            c["approved"] = len(c["versions"])
            archive(c, action)
    elif action in ("keep", "undo"):
        c["keep"], c["approved"] = action == "keep", None
        if c["keep"]:
            archive(c, action)
    elif action in ("adopt", "dismiss"):
        candidate = next((v for v in c["candidates"] if v["round"] == p["round"]), None)
        check(candidate, "候选稿已处理")
        if action == "adopt":
            finish(c)
            version(c, candidate["text"], "agent", candidate["round"])
        c["candidates"].remove(candidate)
        c["history"].append(dict(candidate, reason=action))
    else:
        raise ValueError("不支持此操作")
    c["rev"] += 1


def claim(s, ids=None, reclaim=False):
    r = s["rounds"][-1]
    tasks, skipped = [], []
    for key, item in pending(s).items():
        if ids and key not in ids:
            continue
        if item["state"] == "busy" and not reclaim:
            continue
        c = card(s, key)
        if c["rev"] != item["rev"] or c["approved"] or c["keep"]:
            item["state"] = "stale"
            skipped.append(key)
            continue
        item.update(state="busy", ticket=uid())
        tasks.append(
            dict(
                item,
                batch=s["batch"],
                round=r["number"],
                common=r["common"],
                constraint=c["constraint"],
                text=current(c),
            )
        )
    return dict(batch=s["batch"], tasks=tasks, skipped=skipped)


def submit(s, p):
    number = p["round"]
    check(isinstance(number, int) and 1 <= number <= len(s["rounds"]), "轮次错误")
    item = next((i for i in s["rounds"][number - 1]["items"] if i["id"] == p["id"]), None)
    check(
        item and item.get("ticket") and item["ticket"] == p["ticket"] and item["base"] == p["base"],
        "凭据或基线版本无效",
    )
    text = normalize(p["text"])
    if item["state"] != "busy":
        check(item.get("digest") == digest(text), "该凭据已提交其他结果")
        return dict(id=p["id"], state=item["state"], replay=True)
    c = card(s, p["id"])
    check(not c["frozen"], "正在写回, 请稍后重试")
    parse(text, c["anchor"], c["kind"])
    if c["rev"] != item["rev"] or c["approved"] or c["keep"]:
        c["candidates"].append(dict(round=number, text=text, base=item["base"], time=now()))
        item["state"] = "candidate"
    else:
        version(c, text, "agent", number)
        archive(c, number)
        item.update(state="returned", version=len(c["versions"]))
    item.update(
        digest=digest(text),
        changed=text
        != (c["versions"][item["base"] - 1]["text"] if item["base"] else normalize(c["original"])),
    )
    c["rev"] += 1
    return dict(id=c["id"], state=item["state"])


def mutate(directory, p, operation=decide):
    with transaction(directory, True) as db:
        s = load(db)
        check(p["batch"] == s["batch"], "批次不匹配")
        key = p.get("op")
        if key:
            row = db.execute(
                "SELECT fingerprint,result FROM receipts WHERE op=?", (key,)
            ).fetchone()
            if row:
                check(row[0] == digest(p), "重复操作 ID")
                return json.loads(row[1])
        result = operation(s, p) or {}
        if not result.get("replay"):
            store(db, s)
        result.update(batch=s["batch"], rev=s["rev"])
        if key:
            db.execute("INSERT INTO receipts VALUES (?,?,?)", (key, digest(p), encode(result)))
        return result
