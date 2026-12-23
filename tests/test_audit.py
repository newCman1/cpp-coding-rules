"""Tests for skills/cpp-coding-rules/scripts/audit.sh."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AUDIT = REPO / "skills" / "cpp-coding-rules" / "scripts" / "audit.sh"

CLEAN_CPP = """using namespace app;

void apply(int limit)
{
    if (limit < 0)
        return;
    setLimit(limit);
}
"""

CHECK1_CPP = """class Forward;

void apply(int limit)
{
    if (limit < 0) return;
    const bool ok = a && b && c && d;
    setLimit(limit); return;
}

void take(const int& value);
"""

CHECK2_CPP = """#include "Item.h"
using app::Item;
static void helper() {}
namespace app {
class Hidden
{
};
"""


def run(args, cwd=None, engine=None):
    env = os.environ.copy()
    if engine is not None:
        env["AUDIT_ENGINE"] = engine
    return subprocess.run(
        ["bash", str(AUDIT)] + args,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
    )


def hits(output, label):
    for line in output.splitlines():
        if line.startswith(label + ":"):
            return int(line.split(":", 1)[1].strip())
    raise AssertionError("missing %s in output:\n%s" % (label, output))


def has_search_engine():
    if shutil.which("rg") or shutil.which("python3"):
        return True
    res = subprocess.run(["grep", "-P", "a", "/dev/null"], capture_output=True)
    return res.returncode in (0, 1)


@unittest.skipUnless(has_search_engine(), "ripgrep (rg), GNU grep -P, or python3 is required")
class AuditScriptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="audit-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write(self, relpath, text):
        path = self.tmp / relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_clean_tree_passes(self):
        self.write("clean.cpp", CLEAN_CPP)
        result = run([str(self.tmp)])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(hits(result.stdout, "CHECK1_HITS"), 0)
        self.assertEqual(hits(result.stdout, "CHECK2_HITS"), 0)
        self.assertIn("RESULT: PASS", result.stdout)

    def test_check1_violations_are_counted(self):
        self.write("bad.cpp", CHECK1_CPP)
        result = run([str(self.tmp)])
        self.assertEqual(result.returncode, 1)
        self.assertEqual(hits(result.stdout, "CHECK1_HITS"), 5)
        self.assertEqual(hits(result.stdout, "CHECK2_HITS"), 0)
        self.assertIn("RESULT: FAIL", result.stdout)
        self.assertIn("1a forward declaration: 1 hit(s)", result.stdout)
        self.assertIn("1b if", result.stdout)
        self.assertIn("1c statements before return: 1 hit(s)", result.stdout)
        self.assertIn("1d condition with 3+", result.stdout)
        self.assertIn("1e const scalar reference: 1 hit(s)", result.stdout)

    def test_check2_violations_are_counted(self):
        self.write("bad.cpp", CHECK2_CPP)
        result = run([str(self.tmp)])
        self.assertEqual(result.returncode, 1)
        self.assertEqual(hits(result.stdout, "CHECK1_HITS"), 0)
        self.assertEqual(hits(result.stdout, "CHECK2_HITS"), 4)
        self.assertIn("2a namespace block in .cpp: 1 hit(s)", result.stdout)
        self.assertIn("2b using X::Y: 1 hit(s)", result.stdout)
        self.assertIn("2c file-scope static", result.stdout)
        self.assertIn("2d class defined inside .cpp: 1 hit(s)", result.stdout)

    def test_check2_scans_cpp_only(self):
        self.write("types.h", "namespace app {\nint value;\n}\n")
        result = run([str(self.tmp)])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(hits(result.stdout, "CHECK2_HITS"), 0)

    def test_scope_block_reports_scanned_files(self):
        self.write("a.cpp", CLEAN_CPP)
        self.write("sub/b.h", "int value;\n")
        result = run([str(self.tmp)])
        self.assertIn("FILES_SCANNED: 2", result.stdout)
        self.assertIn("REV [", result.stdout)

    def test_exclude_glob_removes_files(self):
        self.write("clean.cpp", CLEAN_CPP)
        self.write("gen/bad.cpp", CHECK1_CPP)
        included = run([str(self.tmp)])
        self.assertEqual(included.returncode, 1)
        self.assertIn("FILES_SCANNED: 2", included.stdout)
        excluded = run(["-x", "**/gen/**", str(self.tmp)])
        self.assertEqual(excluded.returncode, 0, excluded.stdout)
        self.assertIn("FILES_SCANNED: 1", excluded.stdout)
        self.assertIn("**/gen/**", excluded.stdout)

    def test_extra_checks_do_not_set_exit_code(self):
        self.write("Types.h", "int value;\n")
        self.write("hooks.cpp", "void f() { try { g(); } catch (...) {} }\n")
        result = run([str(self.tmp)])
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(hits(result.stdout, "CHECK1_HITS"), 0)
        self.assertEqual(hits(result.stdout, "CHECK2_HITS"), 0)
        self.assertIn("E7 bucket header names: 1 hit(s)", result.stdout)
        self.assertIn("E8 broad/empty catch", result.stdout)

    def test_missing_target_exits_2(self):
        result = run([str(self.tmp / "nope")])
        self.assertEqual(result.returncode, 2)
        self.assertIn("MISSING TARGET", result.stderr)

    def test_no_target_exits_2(self):
        result = run([])
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage:", result.stderr)

    def test_python_fallback_engine_matches_violations(self):
        self.write("bad.cpp", CHECK1_CPP)
        result = run([str(self.tmp)], engine="python")
        self.assertEqual(result.returncode, 1)
        self.assertIn("ENGINE: python", result.stdout)
        self.assertEqual(hits(result.stdout, "CHECK1_HITS"), 5)
        self.assertEqual(hits(result.stdout, "CHECK2_HITS"), 0)


if __name__ == "__main__":
    unittest.main()
