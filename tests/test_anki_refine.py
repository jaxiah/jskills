"""Exercise the installed helper interface in an isolated directory."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "anki-refine" / "scripts" / "note.py"
ANCHOR = "^anki-123"
CARD = f"#### 旧问题?\n\n{ANCHOR}\n\n![[wave.svg|750]]\n\n---\n\n原来的解释."
UPDATED = CARD.replace("旧问题", "新问题").replace("原来的解释", "修改后的解释")


class NoteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copyfile(SCRIPT, self.root / "note.py")
        self.file = self.root / "中文 note.md"
        self.file.write_bytes(CARD.encode())

    def run_helper(self, action, *options, draft=None, reject=False):
        before = self.file.read_bytes()
        result = subprocess.run(
            [sys.executable, "-I", "-S", "note.py", action, self.file.name, ANCHOR, *options],
            cwd=self.root,
            input=draft.encode() if draft else None,
            capture_output=True,
        )
        if reject:
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(before, self.file.read_bytes())
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_counter_at_section_boundary_preserves_bytes(self):
        prefix = "\ufeff---\r\nankideck: HDLBits\r\n---\r\n### 计数器\r\n\r\n"
        for level in range(1, 5):
            with self.subTest(level=level):
                suffix = "\r\n\r\n" + "#" * level + " 下一节\r\n\r\n正文\r\n"
                self.file.write_bytes((prefix + CARD.replace("\n", "\r\n") + suffix).encode())
                version = self.run_helper("read")
                self.assertEqual(version["markdown"], CARD.replace("\n", "\r\n"))
                self.run_helper("replace", "--expect", version["sha256"], draft=UPDATED)
                expected = prefix + UPDATED.replace("\n", "\r\n") + suffix
                self.assertEqual(self.file.read_bytes(), expected.encode())

    def test_literal_examples_and_deeper_headings(self):
        example = "\n\n##### Code\n\n````markdown\n#### Sample\n^anki-123\n```\n---\n````"
        example += "\n\n~~~text\n### Sample\n~~~\n\n    #### Indented code\n    ^anki-123"
        self.file.write_bytes((CARD + example).encode())
        version = self.run_helper("read")
        self.assertEqual(version["markdown"], CARD + example)
        approved = self.root / "approved.md"
        approved.write_bytes((UPDATED + example + "\n").encode())
        self.run_helper("replace", "--expect", version["sha256"], "--input", approved.name)
        self.assertEqual(self.file.read_bytes(), (UPDATED + example).encode())

    def test_preserve_new_neighbor_edits_and_reject_stale_target(self):
        digest = self.run_helper("read")["sha256"]
        neighbor = "\n\n#### Other\n\n^anki-1234\n\nUser edit."
        self.file.write_bytes((CARD + neighbor).encode())
        self.run_helper("replace", "--expect", digest, draft=UPDATED)
        self.assertEqual(self.file.read_bytes(), (UPDATED + neighbor).encode())
        self.run_helper("replace", "--expect", digest, draft=CARD, reject=True)

    def test_reject_changed_id_extra_note_and_unclosed_fence(self):
        digest = self.run_helper("read")["sha256"]
        for draft in (
            UPDATED.replace(ANCHOR, "^anki-1234"),
            UPDATED.replace("新问题?", ""),
            UPDATED + "\n### More",
            UPDATED + "\n#### Extra\nAnswer",
            UPDATED + "\n```verilog",
        ):
            with self.subTest(draft=draft):
                self.run_helper("replace", "--expect", digest, draft=draft, reject=True)

    def test_refuse_duplicate_ids_and_pending_deletion(self):
        for source in (CARD + "\n\n" + CARD, CARD.replace(ANCHOR, ANCHOR + " DEL")):
            self.file.write_bytes(source.encode())
            self.run_helper("read", reject=True)


if __name__ == "__main__":
    unittest.main()
