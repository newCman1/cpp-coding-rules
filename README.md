# cpp-coding-rules

**English** | [简体中文](README.zh-CN.md)

An [Agent Skill](https://agentskills.io/specification) that stops AI coding agents from writing **"compiles-but-drifts" C++** — enforcing strict coding rules before edits and a mechanical check before claiming a task is done.

## Why This Exists: Agent Coding Problems Solved

Without explicit constraints, AI coding agents repeatedly fall into four predictable failure modes when editing C++ / Qt codebases:

| Agent Failure Mode | What Goes Wrong in Practice | How `cpp-coding-rules` Fixes It |
|---|---|---|
| **Style & structure drift** | Code compiles, then silently mixes in forward decls, `namespace {}` in `.cpp`, file-scope `static` helpers, 1-line `if (bad) return;`, and single-use wrapper functions | Locks in one unambiguous file/class layout (§1) and naming scheme (§2) before editing |
| **Silent error swallowing** | Wraps `std::stoi`/`stoul` in `catch (...) { return 0; }`, papers over bugs with speculative guards, or stacks 4+ `&&`/`||` checks into one expression | Enforces fail-fast non-throwing parsers (`std::from_chars` / `QString::toUInt(&ok)`), ≤3 judgments per expression (§4) |
| **Bloat, ownership & test leaks** | Functions grow past 100–150 lines; parent-owned Qt widgets get wrapped in `unique_ptr` (double-free); `isTest` flags leak into `src/` | Caps body length at 100/150 lines (§1), separates C++ vs Qt ownership (§5), isolates test seams under `ForTests` (§6) |
| **False "Done" claims** | Agent eyeballs the diff, skips directories, or narrows globs and reports *"Done — looks clean"* | Requires a deterministic `rg -P` / `audit.sh` + `audit_functions.py` pass before finishing (§8–§9) |

---

## General C++ vs Qt Rules

Most rules apply to **all C++**. A few rules specifically protect Qt's parent-child ownership and event model:

| Area | General C++ (Always applies) | Qt Projects (Additional rules) |
|---|---|---|
| **Ownership (§5)** | `std::unique_ptr` / `std::shared_ptr` for heap objects; raw `// borrowed` for back-pointers; `std::weak_ptr` for async observers | Parent-owned `QObject`/`QWidget` children stay **raw pointers** (`qobject_cast`, `QPointer`) — never wrap in smart pointers (avoids double-free) |
| **Parsing & Errors (§4)** | Non-throwing `std::from_chars` / `strtol`; `catch (...)` only at `main`/ABI/thread/`noexcept` boundaries | Use `QString::toInt(&ok)` / `toUInt(&ok)`; Qt top-level event boundary is allowed for boundary `catch (...)` |
| **Classes & Text (§1, §7)** | Every `class` in `.h`, no forward decls, no `namespace {}` in `.cpp`, `ForTests` seams | Applies to `QObject`/`QWidget`/`QDialog` subclasses too; user-facing UI strings use `tr()`, logs stay English |

---

## How the Agent Uses It

```mermaid
flowchart TD
    A["Task touches .h / .hpp / .cpp"] --> B{"Which mode?"}
    B -- "Normal feature / bugfix" --> C["Surgical scope: rules apply to touched lines & functions only"]
    B -- "Explicit /skill:cpp-coding-rules audit" --> D["Full target scope: fix all violations in target"]
    C --> E["Write / refactor code following §1-§7"]
    D --> E
    E --> F["Run §8 rg checks or audit.sh + audit_functions.py"]
    F --> G{"0 hits & <=100 lines?"}
    G -- "No (FAIL)" --> H["Fix flagged violations"]
    H --> F
    G -- "Yes (PASS)" --> I["Report Done with check output"]
```

---

## Before / After Examples

### 1. General C++: Layout, Helpers & Parameters (§1, §2, §5)
No forward declarations, no `namespace { }` or `namespace X { }` in `.cpp`, no file-scope `static` helpers, no 1-line `if (...) return;`.

```cpp
// ❌ Before (TaskRunner.h)
class RetryPolicy;                              // forward declaration
class TaskRunner {
public:
    void schedule(const int& limit);            // scalar passed by const ref
    void estimate(const int& limit);

private:
    std::unique_ptr<RetryPolicy> mRetryPolicy;
};

// ❌ Before (TaskRunner.cpp)
namespace {                                     // anonymous namespace in .cpp
static int clamp(int v) { return v < 0 ? 0 : v; } // free static fn + 1-char name 'v'
}
namespace acme::jobs {                          // namespace block wrapping .cpp
void TaskRunner::schedule(const int& limit) { if (limit < 0) return; enqueueBatch(clamp(limit)); }
void TaskRunner::estimate(const int& limit) { estimateBatch(clamp(limit)); }
}

// ✅ After (TaskRunner.h)
#include <memory>
#include "RetryPolicy.h"                        // direct include, no forward decl

class TaskRunner final {
public:
    void schedule(int maxItems);                // scalars passed by value
    void estimate(int maxItems);

private:
    static int clampLimit(int maxItems);        // shared helper lives on the class
    std::unique_ptr<RetryPolicy> mRetryPolicy;  // code-owned heap object -> unique_ptr
};

// ✅ After (TaskRunner.cpp)
using namespace acme::jobs;                     // no namespace block in .cpp

void TaskRunner::schedule(int maxItems)
{
    if (maxItems < 0)                           // guard and body on separate lines
        return;
    enqueueBatch(clampLimit(maxItems));
}

void TaskRunner::estimate(int maxItems)
{
    estimateBatch(clampLimit(maxItems));
}
```

### 2. General C++: Fail-Fast Parsing & Condition Shape (§4)
Max 3 judgments (`≤2` `&&`/`||`) per expression; never swallow parse failures into magic defaults like `0`.

```cpp
// ❌ Before: 5 judgments in one condition + broad catch turning bad input into ID 0
uint32_t parseRecordId(Mode mode, int offset, int limit, std::string_view text)
{
    if (!((mode == Mode::A || mode == Mode::B) && offset >= 0 && offset <= kMax && limit >= 0))
        return 0;
    try {
        return std::stoul(std::string(text));
    } catch (...) {
        return 0;                               // corrupt input masquerades as id 0
    }
}

// ✅ After: independent early-return guards (<=3 judgments each) + non-throwing parse
std::optional<uint32_t> parseRecordId(Mode mode, int offset, int limit, std::string_view text)
{
    if (mode != Mode::A && mode != Mode::B)
        return std::nullopt;
    if (offset < 0 || offset > kMax || limit < 0)
        return std::nullopt;

    uint32_t parsedId = 0;
    const auto* end = text.data() + text.size();
    const auto result = std::from_chars(text.data(), end, parsedId);
    if (result.ec != std::errc{} || result.ptr != end)
        return std::nullopt;                    // caller must handle failure explicitly
    return parsedId;
}
```

*(In Qt code, replace `std::from_chars` with `QString::toUInt(&ok)` and check `!ok`.)*

### 3. Ownership & Test Isolation: General C++ vs Qt (§5, §6)
Standard C++ heap objects use smart pointers; **Qt parent-owned objects stay raw** to prevent double-free.

```cpp
// ❌ Before
class Panel : public QWidget {
    std::unique_ptr<QLabel> mLabel;             // Qt bug: double-free when QWidget deletes children
    Controller* mOwner = nullptr;               // unclear if owned or borrowed
    void sync(bool isTest = false);             // test branch leaked into production API
};

// ✅ After
class Panel final : public QWidget {
public:
    void sync();

private:
    std::unique_ptr<DataStore> mStore;          // General C++: owned heap object -> smart pointer
    Controller* mOwner = nullptr;               // General C++: borrowed (non-owning back-pointer)
    QLabel* mLabel = nullptr;                   // Qt-specific: parent-owned child stays raw

public:  // Test-only access (ForTests)
    void setClockForTests(Clock* clock);
};
```

### 4. "Done" Gate: Opinion vs Mechanical Output (§8, §9)

```text
❌ Before: "Done — code reviewed and follows style."

✅ After:
$ skills/cpp-coding-rules/scripts/audit.sh src
FILES_SCANNED: 42
CHECK1_HITS: 0
CHECK2_HITS: 0
RESULT: PASS (canonical §8 checks clean; EXTRA and NOT VERIFIED still need judgment)

$ python3 skills/cpp-coding-rules/scripts/audit_functions.py src
   184 body  210 span  src/Parser.cpp:88  void Parser::parseFile()  [comment above: NO]
RESULT: FAIL
```

---

## Core Rules Summary

| Section | Enforces |
|---|---|
| **§1 Structure** | Functions ≤100 body lines (hard cap 150 with reason); no single-call wrappers; `class` in `.h`; no forward decls; `using namespace` in `.cpp`; 1 statement/line. |
| **§2 Naming** | No 1-letter vars (`v`, `r`, `t`) or vague names (`tmp`, `val`, `cb`); role-based callbacks (`...Handler`, `...Observer`). |
| **§3 Constants & Tables** | `static constexpr k...` for repeated/non-obvious literals; POD tables in `.cpp` unless cross-TU; no bucket headers (`Utils.h`, `Common.h`, `Defs.h`). |
| **§4 Conditions & Errors** | ≤3 judgments per condition; exhaustive enum `switch` (no `default:`); no silent `catch (...)` or `std::sto*` wrappers. |
| **§5 Ownership** | `unique_ptr`/`shared_ptr` for C++ heap objects; raw `// borrowed` back-pointers; **Qt:** raw pointers for parented `QObject`/`QWidget` children. |
| **§6 Test Isolation** | Zero `isTest`/`#ifdef UNIT_TEST` in `src/`; unavoidable seams go at the bottom under `public: // Test-only access (ForTests)`. |
| **§7 Comments & Dead Code** | ≤2-line comments explaining *why* (not *what*); delete orphaned code and unused `#include`s; **Qt:** `tr()` for user-facing UI only. |

---

## Contents

- `skills/cpp-coding-rules/SKILL.md` — full specification (§0–§9) and canonical §8 `rg -P` audit commands.
- `skills/cpp-coding-rules/references/audit-protocol.md` — module-wide audit & reporting workflow.
- `skills/cpp-coding-rules/scripts/audit.sh` — automated §8 + extra checks across files/directories (`rg` primary, automatic GNU `grep -P` / Python 3 fallback; exits `1` on hits).
- `skills/cpp-coding-rules/scripts/audit_functions.py` — flags function bodies exceeding 100 / 150 lines.
- `tests/` — unit tests for both scripts.

## Install

```bash
git clone https://github.com/newCman1/cpp-coding-rules.git
ln -s "$PWD/cpp-coding-rules/skills/cpp-coding-rules" ~/.pi/agent/skills/cpp-coding-rules
```

- **Pi package:** `pi install git:github.com/newCman1/cpp-coding-rules`
- **Claude Code:** symlink to `~/.claude/skills/cpp-coding-rules`
- **Per-project:** symlink to `.agents/skills/cpp-coding-rules`

*(Keep the directory name `cpp-coding-rules` so it matches `name` in `SKILL.md`.)*

## Use

The skill activates automatically when editing C++ files, or can be triggered explicitly for a full audit:

```text
/skill:cpp-coding-rules review src/core/Parser.cpp
```

Run the standalone audit scripts directly:

```bash
cd skills/cpp-coding-rules
scripts/audit.sh <dir|file>...               # uses rg, or falls back to GNU grep -P / Python 3
python3 scripts/audit_functions.py <dir>...  # requires Python 3
```

> **Existing codebases:** If a repo already uses forward declarations, anonymous namespaces in `.cpp`, or `.clang-format` conventions, declare those overrides in the project's root `AGENTS.md` so the agent respects them (§0).

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
