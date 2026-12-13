"""Batch workflow using only isolated collections. Run with unittest discover."""

import json
import threading
from http.client import HTTPConnection
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "anki-refine/scripts"
sys.path.insert(0, str(SCRIPTS))
import note
import review
import cards
import publish
import local_server


A = "#### 提问 A\n\n^anki-12\n\n```text\n#### ignored\n^anki-12\n---\n```\n\n---\n\nAnswer"
B = "#### B\n\n^anki-123\n\nAnswer"
C = "#### C\n\nAnswer"
LEFT = "\ufeff# Left\n\n### Group\n\n" + A + "\n\n" + B + "\n\n## Next\n\nParagraph\n"
RIGHT = "# Right\n\n> ^anki-12\n\n" + C
ITEMS = [
    dict(file="left.md", title="提问 A"),
    dict(file="left.md", anchor="^anki-123"),
    dict(file="right.md", title="C"),
]


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="审阅 ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / "vault"
        self.root.mkdir()
        self.left, self.right = self.root / "left.md", self.root / "right.md"
        self.left.write_bytes(LEFT.replace("\n", "\r\n").encode())
        self.right.write_bytes(RIGHT.encode())
        self.before = self.files()
        self.start()

    def files(self):
        return {p.name: p.read_bytes() for p in self.root.iterdir()}

    def start(self):
        self.info = review.create(self.home, self.root, dict(name="测试", cards=ITEMS))
        self.directory = Path(self.info["directory"])
        self.batch = self.info["batch"]

    def read(self):
        with review.transaction(self.directory) as db:
            return review.load(db)

    def change(self, action, key="1", **p):
        s = self.read()
        p.setdefault("rev", s["commonRev"] if action == "common" else review.card(s, key)["rev"])
        return review.mutate(self.directory, dict(batch=self.batch, id=key, action=action, **p))

    def claim(self, **options):
        return review.mutate(
            self.directory, dict(batch=self.batch), lambda s, _: review.claim(s, **options)
        )["tasks"]

    def returned(self, task, suffix="!"):
        return review.mutate(self.directory, dict(task, text=task["text"] + suffix), review.submit)

    def request_all(self):
        self.change("common", text="改写全部")
        self.prepare(expand=True)

    def initial(self):
        self.request_all()
        for task in self.claim():
            self.returned(task)

    def prepare(self, expand=False):
        token = review.preview_round(self.read(), expand)["token"]
        self.change("prepare", token=token, expand=expand)

    def cli(self, cmd, *args, data=None, fail=False):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(SCRIPTS / "batch.py"),
                cmd,
                "--session",
                str(self.directory),
                *args,
            ],
            input=json.dumps(data).encode(),
            capture_output=True,
            cwd=self.home,
        )
        self.assertEqual(result.returncode, int(fail), result)
        return json.loads(result.stdout)


class Selection(Fixture):
    def test_standalone(self):
        script = self.home / "note.py"
        shutil.copy(SCRIPTS / "note.py", script)

        def run(mode, *args):
            return json.loads(
                subprocess.check_output(
                    [sys.executable, "-I", "-S", "-B", script, mode, self.left, "^anki-12", *args]
                )
            )

        # Single-card title lookup is the existing literal-heading workflow.
        heading = next(
            i
            for i, line in enumerate(self.left.read_text(encoding="utf-8-sig").splitlines())
            if line == "#### 提问 A"
        )
        info = run("read")
        self.assertEqual(heading + 1, info["line"])
        self.assertEqual(info["markdown"], A.replace("\n", "\r\n"))
        draft = self.home / "提案 最新.md"
        draft.write_bytes((A + " v1").encode())
        draft.write_bytes((A + " v2").encode())
        self.assertEqual(self.files(), self.before)
        run("replace", "--expect", info["sha256"], "--input", draft)
        self.assertEqual(
            self.left.read_bytes(), self.before["left.md"].replace(b"Answer", b"Answer v2", 1)
        )

    def test_metadata(self):
        self.assertEqual([c["anchor"] for c in self.info["cards"]], ["^anki-12", "^anki-123", None])
        self.assertEqual(self.info["cards"][0]["topics"], ["# Left", "### Group"])
        self.assertEqual(self.files(), self.before)
        for suffix in ("\n\n" + C, "\n\n" + A, "\n^noanki", "\n^anki-99 delete", "\n```"):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                self.right.write_bytes((RIGHT + suffix).encode())
                self.start()
        with self.assertRaises(ValueError):
            review.create(self.root / "bad", self.root, {})
        with self.assertRaises(ValueError):
            review.create(SCRIPTS / "bad", self.root, {})

    def test_parse(self):
        self.assertEqual(cards.parse(A, "^anki-12")["back"], "Answer")
        self.assertEqual(cards.parse(C, None)["front"], "")
        self.assertEqual(cards.parse(C + " `{{c1::text}}`", None)["groups"], [])
        self.assertEqual(
            cards.parse(C + " {{c1::`Get`::hint}} {{c1::more}} {{c2::x}}", None)["groups"], [1, 2]
        )
        for bad in (A + "\n\n---", A + "\n\n" + C, A.replace("提问", "{{c1::提问}}"), C):
            with self.assertRaises(ValueError):
                cards.parse(bad, "^anki-12", "Basic")


class Workflow(Fixture):
    def test_browse_before_requesting_any_round(self):
        self.assertEqual(self.info["round"], 0)
        self.assertEqual(self.cli("context")["rounds"], [])
        view = local_server.view(self.read())
        self.assertEqual((view["number"], view["pending"], view["cancel"]), (0, 0, False))
        for c in view["cards"]:
            self.assertIsNone(c["task"])
            self.assertEqual(c["versions"], [])
            self.assertIsNone(c["draft"])
            self.assertFalse(c["changed"])
        self.assertEqual(self.cli("claim", "--op", "early")["tasks"], [])
        with self.assertRaises(ValueError):
            self.change("cancel", rev=self.read()["rev"])
        with self.assertRaises(ValueError):
            self.prepare()
        self.change("common", text="保留代码")
        self.assertEqual(review.scope(self.read(), False), [])
        self.change("save", "2", draft=B + " edit", comment="简化")
        self.assertEqual(self.claim(reclaim=True), [])
        self.prepare()
        self.assertTrue(local_server.view(self.read())["cancel"])
        self.change("cancel", rev=self.read()["rev"])
        self.assertEqual(self.claim(), [])
        self.assertEqual(self.read()["common"], "保留代码")
        self.prepare()
        (task,) = self.claim()
        self.assertEqual((task["id"], task["text"], task["comment"]), ("2", B + " edit", "简化"))
        self.returned(task)
        self.assertEqual([len(c["versions"]) for c in self.read()["cards"]], [0, 2, 0])
        self.assertEqual(self.files(), self.before)

    def test_first_round_works_without_editing_or_deciding_other_cards(self):
        self.change("save", "1", comment="只改这一张")
        self.prepare()
        (task,) = self.claim()
        self.assertEqual((task["id"], task["round"], task["base"]), ("1", 1, 0))
        self.returned(task)
        self.change("approve")
        self.assertEqual([c["id"] for c in publish.preview(self.directory, None)["targets"]], ["1"])
        self.assertEqual(self.files(), self.before)

    def test_two_rounds(self):
        self.request_all()
        tasks = self.cli("claim", "--op", "first")["tasks"]
        self.assertEqual(tasks, self.cli("claim", "--op", "first")["tasks"])
        self.assertEqual(self.cli("claim")["tasks"], [])
        self.assertEqual(
            1, self.cli("submit", data=[dict(tasks[0], text=C), *tasks[1:]], fail=True)["failed"]
        )
        retry = self.cli("claim", "--reclaim")["tasks"][0]
        self.cli("submit", data=tasks[0], fail=True)
        self.cli("submit", data=retry)
        self.cli("submit", data=retry)
        self.cli("submit", data=dict(retry, text=A + "!"), fail=True)
        self.change("save", draft=A + "!")
        self.change("save", draft=A + "!!", comment="Back only")
        self.change("common", text="Short")
        self.change("approve", "2")
        self.change("keep", "3")
        self.prepare()
        ctx = self.cli("context", "--ids", "1")
        self.assertEqual(len(ctx["details"]), 2)
        self.assertIn("!!", ctx["details"][0]["manualDiff"])
        self.assertEqual(len(ctx["details"][0]["versions"]), 2)
        (task,) = self.claim()
        self.assertEqual((task["common"], task["comment"]), ("Short", "Back only"))
        self.returned(task)
        self.assertFalse(review.scope(self.read(), False))
        self.change("save", comment="Again")
        self.prepare()
        (task,) = self.claim()
        self.change("save", draft=A + "me", comment="Keep")
        self.change("approve")
        self.assertEqual(self.returned(task)["state"], "candidate")
        self.change("dismiss", round=3)
        self.assertTrue(self.returned(task)["replay"])
        c = self.read()["cards"][0]
        self.assertEqual(review.current(c), A + "me")
        self.assertEqual(c["approved"], 4)
        self.change("save", draft=A + "mine")
        self.assertFalse(self.read()["cards"][0]["approved"])
        self.assertEqual(self.files(), self.before)

    def test_recheck_and_no_crossover(self):
        self.initial()
        self.change("save", comment="a", op="once")
        self.change("save", comment="a", rev=2, op="once")
        with self.assertRaises(ValueError):
            self.change("save", comment="stale", rev=2)
        old = review.preview_round(self.read(), False)
        self.change("save", comment="b")
        with self.assertRaises(ValueError):
            self.change("prepare", token=old["token"])
        self.prepare()
        self.change("cancel", rev=self.read()["rev"])
        self.prepare()
        self.change("save", comment="c")
        self.assertFalse(self.claim())
        self.prepare()
        (task,) = self.claim()
        self.start()
        with self.assertRaises(ValueError):
            self.returned(task)
        with self.assertRaises(ValueError):
            review.locate_session(self.home, None)
        self.assertEqual(self.files(), self.before)

    def test_malformed_draft_and_candidate_adoption(self):
        self.initial()
        self.change("approve")
        self.change("save", draft=A.replace("^anki-12", "^anki-1234"), comment="check")
        c = self.read()["cards"][0]
        self.assertTrue(c["error"])
        self.assertIsNone(c["approved"])
        for action in ("approve", "finish"):
            with self.assertRaises(ValueError):
                self.change(action)
        with self.assertRaises(ValueError):
            self.prepare()
        self.change("save", draft=A + " repaired")
        self.prepare()
        (task,) = self.claim()
        self.change("save", draft=A + " mine")
        self.returned(task, " alternative")
        self.change("adopt", round=2)
        c = self.read()["cards"][0]
        self.assertEqual(c["versions"][-2]["text"], A + " mine")
        self.assertEqual(review.current(c), A + " repaired alternative")
        self.assertEqual(c["comment"], "check")
        self.assertFalse(c["approved"])
        self.assertEqual(self.files(), self.before)

    def test_30(self):
        self.right.write_bytes("\n\n".join(f"#### Card {i}\n\nAnswer" for i in range(30)).encode())
        self.info = review.create(
            self.home,
            self.root,
            dict(name="30", cards=[dict(file="right.md", title=f"Card {i}") for i in range(30)]),
        )
        self.directory, self.batch = Path(self.info["directory"]), self.info["batch"]
        self.initial()
        for i in range(1, 28):
            if i <= 17:
                self.change("approve", str(i))
            elif i <= 19:
                self.change("keep", str(i))
            else:
                self.change("save", str(i), comment="a")
        self.change("common", text="shared")
        for expand, size in ((False, 8), (True, 11)):
            self.assertEqual(len(review.scope(self.read(), expand)), size)
            self.prepare(expand)
            self.assertEqual(len(review.pending(self.read())), size)
            if not expand:
                self.change("cancel", rev=self.read()["rev"])
        self.assertEqual(len(self.claim()), 11)


class Publishing(Fixture):
    def setUp(self):
        super().setUp()
        self.initial()
        for key in ("1", "2", "3"):
            self.change("approve", key)
        self.key = publish.preview(self.directory, None)["manifest"]

    def test_whitespace_outside_h4(self):
        for key, original in (("1", A), ("3", C)):
            with self.subTest(key=key):
                edited = original + " revised  "
                self.change("save", key, draft=edited + "\r\n\r\n  \r\n\t")
                self.change("approve", key)
                self.assertEqual(review.current(review.card(self.read(), key)), edited)
        manifest = publish.preview(self.directory, ["1", "3"])
        self.assertEqual(self.files(), self.before)
        result = publish.apply(self.directory, manifest["manifest"])
        self.assertNotIn("failed", result)
        self.assertEqual(
            self.left.read_bytes(),
            self.before["left.md"].replace(b"Answer", b"Answer revised  ", 1),
        )
        self.assertEqual(self.right.read_bytes(), self.before["right.md"] + b" revised  ")

    def test_preflight_and_partial(self):
        for bad in (RIGHT + "new", RIGHT.replace("#### C", "#### new"), RIGHT + "\n\n" + A, ""):
            self.right.write_bytes(bad.encode())
            with self.assertRaises(ValueError):
                publish.apply(self.directory, self.key)
            self.assertEqual(self.left.read_bytes(), self.before["left.md"])
        self.right.write_bytes(RIGHT.encode())
        self.change("undo", "3")
        with self.assertRaises(ValueError):
            publish.apply(self.directory, self.key)
        self.assertEqual(self.before, self.files())
        partial = publish.preview(self.directory, ["2"])["manifest"]
        self.change("approve", "3")
        publish.apply(self.directory, partial)
        self.assertEqual(
            self.left.read_bytes(),
            self.before["left.md"].replace(
                B.replace("\n", "\r\n").encode(), (B + "!").replace("\n", "\r\n").encode()
            ),
        )
        self.assertEqual(self.right.read_bytes(), RIGHT.encode())

    def test_freeze_and_interrupt(self):
        self.left.write_bytes(self.before["left.md"].replace(b"Paragraph", b"Neighbor"))
        real = publish.publish_one

        def pause(*args):
            result = real(*args)
            with self.assertRaisesRegex(ValueError, "锁定"):
                self.change("undo", "3")
            raise KeyboardInterrupt

        with patch.object(publish, "publish_one", pause), self.assertRaises(KeyboardInterrupt):
            publish.apply(self.directory, self.key)
        updated = (
            self.before["left.md"].replace(b"Paragraph", b"Neighbor").replace(b"Answer", b"Answer!")
        )
        self.assertEqual(self.left.read_bytes(), updated)
        self.left.write_bytes(updated + b"Later")
        self.assertEqual(self.right.read_bytes(), RIGHT.encode())
        with patch.object(note, "commit", wraps=note.commit) as commit:
            publish.apply(self.directory, self.key, True)
            publish.apply(self.directory, self.key, True)
            self.assertEqual(commit.call_count, 1)
        self.assertEqual(self.left.read_bytes(), updated + b"Later")
        self.assertEqual(self.right.read_bytes(), (RIGHT + "!").encode())

    def test_conflict_after_freeze(self):
        publish.freeze(self.directory, self.key, False)
        self.left.write_bytes(self.before["left.md"] + b"external")
        report = publish.apply(self.directory, self.key, True)
        self.assertTrue(report["failed"])
        self.assertEqual(report["files"], {"left.md": "conflict", "right.md": "pending"})
        self.assertEqual(self.right.read_bytes(), RIGHT.encode())

    def test_stop_after_replace(self):
        real = note.commit

        def interrupt(*args):
            real(*args)
            raise KeyboardInterrupt

        with patch.object(note, "commit", interrupt), self.assertRaises(KeyboardInterrupt):
            publish.apply(self.directory, self.key)
        with patch.object(note, "commit", wraps=real) as commit:
            result = publish.apply(self.directory, self.key, True)
            self.assertEqual(commit.call_count, 1)
        self.assertEqual(result["files"]["left.md"], "reconciled")

    def test_interrupted_stage(self):
        # Simulate a process death during staging by exiting inside os.replace.
        source = (
            "import os,sys,pathlib;sys.path.insert(0,sys.argv[1]);import publish;"
            "os.replace=lambda *_:os._exit(19);publish.apply(pathlib.Path(sys.argv[2]),sys.argv[3])"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", source, SCRIPTS, self.directory, self.key]
        )
        self.assertEqual(result.returncode, 19)
        stage = self.root / ".left.md.anki-refine.tmp"
        marker = stage.read_bytes()
        report = publish.apply(self.directory, self.key, True)
        self.assertTrue(report["failed"])
        self.assertEqual(marker, stage.read_bytes())
        self.assertEqual(self.left.read_bytes(), self.before["left.md"])
        stage.unlink()
        self.assertEqual(
            publish.apply(self.directory, self.key, True)["files"]["left.md"], "written"
        )


class Server(Fixture):
    def test_limits(self):
        with local_server.build_server(self.directory, 0) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def call(method="POST", path="/api", action="view", **headers):
                conn = HTTPConnection(server.host, timeout=5)
                base = {
                    "X-Review": server.token,
                    "Content-Type": "application/json",
                    "Origin": "http://" + server.host,
                }
                body = json.dumps(dict(batch=self.batch, action=action, op="test"))
                conn.request(
                    method, path, None if "Content-Length" in headers else body, base | headers
                )
                reply = conn.getresponse()
                reply.read()
                conn.close()
                return reply.status

            try:
                self.assertEqual(call(), 200)
                self.assertEqual(call(Origin="https://other.invalid"), 403)
                self.assertEqual(call(Host="other.invalid"), 403)
                self.assertEqual(call(**{"X-Review": "invalid"}), 403)
                self.assertEqual(call(**{"Content-Length": "99999999"}), 413)
                self.assertEqual(call("GET", "/image/unknown"), 404)
                self.assertEqual(call("GET", "/../scripts/batch.py"), 404)
                for action in ("apply", "claim", "submit", "recover"):
                    self.assertEqual(call(action=action), 409)
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(self.files(), self.before)

    def test_explicit_image_paths(self):
        asset = local_server.Resources(self.root)
        (self.root / "photo.png").write_bytes(b"vault")
        (self.root / "notes").mkdir()
        file = "notes/card.md"
        image = "#### Question\n\n![x](./photo.png)"
        missing = asset.render(file, None, "Basic", image)
        self.assertIn("error", missing["images"]["./photo.png"])
        (self.root / "notes/photo.png").write_bytes(b"note")
        for path, expected in (
            ("./photo.png", b"note"),
            ("../photo.png", b"vault"),
            ("/photo.png", b"vault"),
        ):
            with self.subTest(path=path):
                self.assertEqual(asset.read(asset.resolve(file, path))[1], expected)
        with self.assertRaisesRegex(ValueError, "不唯一"):
            asset.resolve(file, "photo.png")

    def test_asset_bounds(self):
        assets = local_server.Resources(self.root)
        (self.home / "outside.png").write_bytes(b"outside")
        (self.root / "ok.png").write_bytes(b"ok")
        for path in ("../outside.png", "https://example.invalid/test.png", "left.md"):
            with self.assertRaises(ValueError):
                assets.resolve("left.md", path)
        self.assertEqual(assets.read(assets.resolve("left.md", "./ok.png"))[1], b"ok")
