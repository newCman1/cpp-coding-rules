"""Tests for skills/cpp-coding-rules/scripts/audit_functions.py."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "skills" / "cpp-coding-rules" / "scripts" / "audit_functions.py"


def body_lines(count, prefix="    value += 1;"):
    return "\n".join([prefix] * count)


def function(name, lines, comment=None):
    head = (comment + "\n") if comment else ""
    return "%svoid %s()\n{\n%s\n}\n" % (head, name, body_lines(lines))


def run(args):
    return subprocess.run(
        [sys.executable, str(SCRIPT)] + args,
        capture_output=True,
        text=True,
    )


class AuditFunctionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="audit-fn-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write(self, relpath, text):
        path = self.tmp / relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_short_functions_pass(self):
        self.write("ok.cpp", function("shortOne", 3))
        result = run([str(self.tmp)])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("FILES_PARSED: 1", result.stdout)
        self.assertIn("FUNCTIONS_PARSED: 1", result.stdout)
        self.assertIn("RESULT: PASS", result.stdout)

    def test_body_over_limit_fails(self):
        self.write("long.cpp", function("tooLong", 101))
        result = run([str(self.tmp)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("RESULT: FAIL", result.stdout)
        self.assertIn("tooLong", result.stdout)
        self.assertIn(" 101 body", result.stdout)

    def test_limit_option_raises_threshold(self):
        self.write("long.cpp", function("tooLong", 101))
        result = run([str(self.tmp / "long.cpp"), "--limit", "200"])
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("RESULT: PASS", result.stdout)

    def test_body_over_hard_cap_listed_twice(self):
        self.write("huge.cpp", function("hugeOne", 151))
        result = run([str(self.tmp)])
        self.assertEqual(result.returncode, 1)
        self.assertIn("body > 100 lines", result.stdout)
        self.assertIn("body > 150 lines", result.stdout)
        self.assertEqual(result.stdout.count(" 151 body"), 2)

    def test_braces_in_strings_and_comments_do_not_break_body(self):
        source = (
            "void tricky()\n"
            "{\n"
            '    const char* text = "}";\n'
            "    // }\n"
            "    /* } */\n"
            "    run();\n"
            "}\n"
            "void nextOne()\n"
            "{\n"
            "    run();\n"
            "}\n"
        )
        self.write("braces.cpp", source)
        result = run([str(self.tmp)])
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("FUNCTIONS_PARSED: 2", result.stdout)

    def test_comment_above_is_reported(self):
        self.write("long.cpp", function("tooLong", 101, comment="// keeps the pipeline linear"))
        commented = run([str(self.tmp)])
        self.assertIn("[comment above: yes]", commented.stdout)
        (self.tmp / "long.cpp").write_text(function("tooLong", 101), encoding="utf-8")
        plain = run([str(self.tmp)])
        self.assertIn("[comment above: NO]", plain.stdout)

    def test_exclude_option_skips_path(self):
        self.write("gen/long.cpp", function("tooLong", 101))
        self.write("src/ok.cpp", function("shortOne", 2))
        result = run([str(self.tmp), "--exclude", "/gen/"])
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("FILES_PARSED: 1", result.stdout)

    def test_missing_path_exits_2(self):
        result = run([str(self.tmp / "nope")])
        self.assertEqual(result.returncode, 2)
        self.assertIn("missing path", result.stderr)
        self.assertNotIn("RESULT: PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
