# Audit Run Protocol (module-wide scan or any audit-mode report)

§8 in `SKILL.md` is written per-file; a module-wide audit runs the same two commands over the whole target, and the
same ways of fooling yourself apply. Use the shipped script instead of retyping the patterns:

Run these from the skill directory (or prefix both paths with the absolute skill path):

```bash
scripts/audit.sh <dir|file>...               # §8 checks + labelled EXTRA checks
scripts/audit.sh -x 'gen/**' -n 40 myapp     # every extra exclude is echoed
python3 scripts/audit_functions.py <dir>...  # heuristic >100 / >150 bodies
```

`audit.sh` uses `rg` when available and falls back automatically to GNU `grep -P` or Python 3 (`AUDIT_ENGINE=rg|grep|python` to force one). It prints the scope block (`ENGINE`, targets, excludes, `FILES_SCANNED`, git rev + uncommitted count), each canonical command verbatim with its hit count, per-file counts, `EXTRA` checks that never merge into the canonical command, a `NOT VERIFIABLE MECHANICALLY` list, and `EXIT: 0|1`.

Hard rules for the report:
- **Scope first.** The first line of the report is the script's scope block. Every C++ directory of the
  repo left out of scope (`tests/`, `tools/`, `bindings/`, vendored trees) is named with the reason —
  silently narrowing the scope is the single most common way an audit comes back falsely clean.
- **Never edit the §8 patterns.** A pattern that needs extending (Qt `quint32`, project typedefs) is an
  `EXTRA` check reported on its own. Editing the canonical regex to "make it more correct" has already
  hidden 67 `static const` declarations once — that moved the canonical count from 61 to 134.
- **Every zero needs evidence.** "0 matches" is reportable only next to the exact command and
  `FILES_SCANNED`. A 0 produced by a hand-written glob is a false PASS, not a clean file.
- **Unknown is not clean.** Items that cannot be grepped — `// borrowed`, the single-caller helper gate,
  magic literals, output-parameter misuse — go into a `NOT VERIFIED` list naming the files a human must
  read. A "done" or "clean" claim requires that list to be empty.
- **A broken proxy is not a result.** When a scripted check throws false positives, the only allowed
  repair is reading the named files by hand; never downgrade the item to "needs judgment" and never let
  it drop out of the report.
- **Two gates before sending.** G1: every number in the report is greppable in this turn's tool output.
  G2: for hand-verified items, name the files actually read line by line.

Regression case (a ~700-file Qt/C++ application, target dir `myapp`): `audit.sh myapp` →
`FILES_SCANNED: 693`, `CHECK1_HITS: 77`, `CHECK2_HITS: 347`, top file
`tests/core/test_parser.cpp:23`; `audit.sh myapp/src` → 631 / 31 / 134;
`audit_functions.py myapp/src` → 15 bodies >100, 6 >150. The scope block is also the self-check:
`FILES_SCANNED` must match `rg --files myapp -g '*.cpp' -g '*.h' -g '*.hpp' | wc -l` for the echoed
excludes. If the script disagrees with your memory the script wins; if it disagrees with the previous run,
the rev and uncommitted-count lines explain why.
