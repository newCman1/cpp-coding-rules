---
name: cpp-coding-rules
description: "Mandatory C++ coding, refactoring, and review rules plus §8 mechanical rg audit. Always read before writing, editing, refactoring, or reviewing any .cpp/.h/.hpp file."
license: MIT
---

# C++ Coding & Review Rules

Authoritative C++ rules for writing, refactoring, and reviewing `.h`/`.hpp`/`.cpp` code.

## 0. Precedence & Execution Scope

- **Project overrides win**: If a repo/module `AGENTS.md` or `.clang-format` specifies a different rule, follow the module convention. When adopting this skill on an existing repository that uses forward declarations or anonymous namespaces in `.cpp`, record those overrides in the repo's `AGENTS.md` instead of fighting the existing style.
- **Every rule below is a Hard Rule** unless an explicit narrow condition is written inline. Do not invent "judgment / more harm than good" excuses to skip a rule.
- **Two operating modes — do not confuse them**:
  1. **Feature / Bugfix mode** (normal task): Enforce all rules on **every new line and every function/declaration your diff touches**. Keep unrelated pre-existing code untouched so the diff stays surgical.
  2. **Explicit Audit / Refactor mode** (the user invokes `/skill:cpp-coding-rules` on a file/module/commit or asks to clean up rule violations): Enforce **all** rules across the entire named target — **never cite "pre-existing legacy" to leave violations behind inside a target the user asked you to audit/fix**. Only pause and ask if fixing an item would break public ABI or runtime behavior.

---

## 1. Structure & File Organization

- **No single-call-site helpers or wrapper layers**: Do not wrap a single use in a new function or type. A wrapper that only forwards a call, restates its callee's name, or has **1 call site** is a violation — inline it.
  - **Duplication requires extraction**: When ≥3 lines of logic appear **≥2 times** (including **two copies inside the same function** that differ only by a constant or variable), extract one shared `private:` method (or local lambda if used only inside one function) and call it.
  - **Strict gate on single-caller step/predicate splits**: A single-caller `private:` step or predicate is allowed **ONLY** when keeping it inline would push the caller **past 100 body lines**, OR push a condition **past 3 judgments (2 `&&`/`||` operators)** where inline early-returns cannot express it (plus bodies entered only via `override`/vtable, Qt signal/slot `connect`, registered callback tables, or test entry points). If inlining keeps the caller ≤100 lines and ≤3 judgments, the single-caller helper is a violation. Extracted steps must name a concrete responsibility (`buildOrderRow`, `isValidSlot`), never `doPart2()` / `helper()`.
- **Function length ≤100 body lines; hard cap 150** (excluding blank lines and comments):
  - Past 100 body lines, split into named `private:` member steps.
  - Exceeding 150 is forbidden except for generated code, exhaustive `switch`/table mappings, or linear wire packing — which **must** state that reason in a 1-line comment above the function.
- **Prefer `private:` member functions — NO file-scope `static` free functions in `.cpp`**:
  - Extracted steps, predicates, validators, and shared helpers belong on the owning class as **`private:` member functions** (or `private: static` when stateless).
  - If a unit has no stateful class, group its operations into a **`final` static class with `= delete` constructors** declared in `.h` — do not scatter loose namespace functions or file-scope `static` functions in `.cpp`.
  - *Narrow exception*: A `.cpp` implementing a pure C ABI (`CBridge.cpp`) or a JNI boundary (`extern "C"` entry points, `JNI_OnLoad`) or a header whose entire contract is a single standalone free function with no class may keep local `static` helpers.
- **Every `class` lives in `.h`, NEVER inside `.cpp`**:
  - Declare every `class` (especially `QObject` / `QWidget` / `QDialog` subclasses and any type with methods) in a `.h` file and define its methods in `.cpp`. Never hide a `class` definition inside a `.cpp` file.
- **No forward declarations**:
  - Never write `class Foo;` or `struct Bar;` (including Qt classes like `class QLabel;`). Reorder definitions or `#include` the header directly.
  - *Narrow exception*: An unavoidable two-header mutual cycle or ABI-mandated opaque handle/Pimpl, annotated with a 1-line comment naming the cycle.
- **`.cpp` uses `using namespace X;` at top — NO `namespace` blocks**:
  - Write `using namespace X;` after `#include`s and define `ClassName::method(...)` directly.
  - Never wrap `.cpp` code in `namespace X { ... }` or anonymous `namespace { ... }`, and never write `using X::Y;` (unless required by explicit template specialization or an unresolvable symbol/ADL collision).
  - File scope in `.cpp` may contain **only** `constexpr` constants and implementation-only read-only POD lookup tables (§3).
- **One statement per line & one wrapped item per line**:
  - Never put two statements or a guard + jump on one line: `if (bad) return;`, `doThing(); return;`, and `if (bad) { refuse(); return; }` are **violations**. Always put the body on its own indented line.
  - *Allowed single-line forms*: a single-expression lambda (`[this](int r) { return label(r); }`), a trivial inline getter in `.h` (`bool done() const { return mDone; }`), and `for (...; ...; ...)`.
  - Keep lines that fit on one line; once parameters, initializer lists, or enumerators wrap, put **one per line** (never two on one wrapped line).

```cpp
// ❌ BAD (.h / .cpp)
class QLabel;                                   // forward declaration
namespace {                                     // anonymous namespace in .cpp
static int clampLimit(int v) { ... }            // file-scope static free function + 1-char 'v'
class HelperDialog : public QDialog { ... };    // class hidden inside .cpp
}
void MyWidget::apply(int v) { if (v < 0) return; setLimit(v); } // 1-line if-return + 2 stmts

// ✅ GOOD (.h)
#include <QLabel>
class MyWidget final : public QWidget {
    ...
private:
    static int clampLimit(int maxItems);        // stateless helper -> private static member
    QLabel* mTitleLabel = nullptr;              // Qt parent-owned -> raw pointer
};
// ✅ GOOD (.cpp)
using namespace acme::ui;
static constexpr int kMinLimit = 0;             // file-scope constexpr constant is fine
void MyWidget::apply(int maxItems)
{
    if (maxItems < kMinLimit)
        return;
    setLimit(clampLimit(maxItems));
}
```

---

## 2. Naming

- **Different semantics must never share a name** across classes or layers (exempt: `override`, constructors/destructors, operator overloads, intentional overloads of the same operation, framework signals/slots).
- **No cryptic single-letter or opaque abbreviated variable names**: Ban `t`, `v`, `r`, `s`, `cb`, `fn`, `tmp`, `ret`, `val` (plain loop counters `i`/`j` and tight math coordinates `x`/`y` excepted). Name what the value holds (`trimmedLine`, `statusCode`, `rowCount`).
- **No suffix-only wrapper names**: Ban `Xxx` + `XxxRaw` / `XxxImpl` / `XxxInner` / `Xxx2`. Name which layer runs and what it adds (`parsePayload` vs `readValidatedBlock`).
- **Callables named by role, one consistent role word per hook kind**:
  - Ban mechanism names: `mCallback`, `callback`, `mFunc`, `fn`, `mListener` (when mixed with `Handler`).
  - Name what the callee does: `...Handler`, `on<Event>`, `...Observer`, `...Relay`, `...Consumer`, `...Provider`, `...Factory`.
  - Multi-layer callback chains differ by role word (`mTaskHandler` → `mTaskConsumer`), never by suffix (`mTaskHandler2` / `mTaskHandlerInner`).

---

## 3. Constants, Data Tables & Reuse

- **No magic literals inline**: Extract a `static constexpr` class member or constants-header entry (`k` prefix, e.g. `kHeaderBytes`) whenever the value appears ≥2 times OR its meaning/unit is not obvious at a glance. Self-evident one-off literals (`0`, `1`, empty string) stay inline. Prefer `constexpr` over out-of-line `static const` in headers.
- **Where POD data records and tables live (decided by who reads them)**:
  - **Implementation-only POD lookup table → stays in `.cpp`**: A pure data-only `struct` + `static constexpr` array read by only one `.cpp` stays in `.cpp` (place the POD `struct` in the owning class's `private:` section or give it a TU-unique POD name under ODR; **behavioral classes still go in `.h` per §1**).
  - **Large `.cpp` mixing a private table with unrelated logic → split `.cpp`, not `*Types.h`**: Move the private table and the methods that walk it into a second `.cpp` while keeping declarations in the existing `.h`.
  - **Contract / cross-TU data → dedicated data-named header**: When ≥2 translation units (mapper, encoder/decoder, test) read the type/entries, or when the table *is* an external contract (record field layout, error code map, command table, UI option spec), move **types, constants, and tables only** (plus at most a trivial accessor) into a dedicated header; keep traversal logic in `.cpp`.
  - **Ban bucket header names**: **`Types.h`, `FuncType.h`, `Data.h`, `Defs.h`, `Common.h`, `Utils.h` are violations**. Name the header after its specific data (`RecordLayout.h`, `FieldBindings.h`, `CommandTable.h`, `StatusTypes.h`).
  - **Attach a ≤2-line invariant comment above the struct/table** stating what types alone cannot (`big-endian u16`, `milliseconds`, `index 0..8`).
- **Reuse existing functions directly**: Never copy-and-tweak an implementation, and never add a 1-line convenience wrapper around an existing function.

---

## 4. Conditions, Branches & Fail-Fast Error Handling

- **At most 3 judgments (≤2 `&&` / `||` operators) in any single condition expression**:
  - Binds `if (...)`, `while (...)`, `?:`, and `return a && b && c && d;` alike.
  - Bitwise/arithmetic operands (`(flags & kReadyMask) == 0`) count as 1 judgment; generated code is exempt.
  - Applies per condition expression, not to the count of sequential `if` guards in a function.
- **Required shapes when a 4th judgment appears (or checks have distinct reasons)**:
  - **Enum / discrete values → `switch`**: Omit `default:` on enum switches so `-Wswitch -Werror=switch` catches new enumerators, followed by a post-`switch` fallback `return` for out-of-range casts.
  - **Same variable compared against ≥3 constants** (`x != A && x != B && x != C`) → `switch` or `constexpr` array lookup.
  - **Independent preconditions → one `if` + early `return` per check**: Never pack checks into `const bool ok = a && b && c;` / `ok1 && ok2` just to hide operator count — a packed `bool` hides which check failed. Name a `bool` only when the name adds domain meaning (`const bool legacyLayout = ...`).
  - **Shared refusal action across guards** → declare one local lambda (`auto refuse = [&]() { ... };`) above the guards and `return refuse();` from each `if`.
- **Fail-fast — never swallow errors or continue on corrupted state**:
  - **No broad `catch (...)` or silent `catch (const std::exception&)` in business/protocol/parsing code**: Never swallow exceptions with an empty `catch`, a silent `return`, or a fallback magic value (`id = 0`, empty string/list) that lets callers proceed on corrupted or half-initialized state.
  - *Narrow boundary exception*: `catch (...)` is allowed **only** at exception-forbidding boundaries — `extern "C"` C ABI / JNI entry points, `main()`, thread entry points, Qt top-level event boundaries, and destructors/`noexcept` functions. Every boundary catch **must** log the failure and translate it into an explicit error code / failure state (never return success; destructors/`noexcept` must at least log and never fabricate a healthy state).
  - **Recoverable specific catches only**: Catch a specific exception type only when you have a concrete recovery path; if an invariant is broken or recovery fails, roll back partial state and propagate the failure (explicit error return or `throw;`).
  - **Use non-throwing explicit-status parsers**: Never wrap `std::stoi`/`std::stoul`/`std::stod` in `try/catch (...)`; use `std::from_chars`, `strtol`/`strtod` (checking `endptr` and `errno`), or `QString::toInt(&ok)` / `toDouble(&ok)` and handle failure explicitly.
  - **Fix causes, never add symptom-masking guards**: When diagnosing a crash or invalid state, trace and fix the upstream invariant violation. Never paper over a crash downstream with a speculative `try-catch` or an uncontracted `if (!ptr) return;` unless null is a documented valid input for that API.

```cpp
// ❌ BAD: 4 judgments in return, or packed bools hiding failure reasons
const bool rangeOk = offset >= 0 && offset <= kMaxOffset && limit >= 0 && limit <= kMaxLimit;
return (mode == kModeA || mode == kModeB) && rangeOk;

// ❌ BAD: broad catch swallows parse failure into magic default / silent return
try { id = std::stoul(textId); } catch (...) { id = 0; }

// ✅ GOOD: one guard per check with early return
if (mode != kModeA && mode != kModeB)
    return false;
if (offset < 0 || offset > kMaxOffset)
    return false;
return limit >= 0 && limit <= kMaxLimit;

// ✅ GOOD: explicit non-throwing parse, fail-fast on invalid input
uint32_t parsedId = 0;
const auto result = std::from_chars(textId.data(), textId.data() + textId.size(), parsedId);
if (result.ec != std::errc{} || result.ptr != textId.data() + textId.size())
    return false;
```

---

## 5. Pointers, Ownership & Parameters

- **Smart pointers for code-owned heap objects**: `std::unique_ptr` for sole ownership; `std::shared_ptr` when an owner/registry keeps the object alive and callers borrow it.
- **Never wrap parent-/framework-managed objects in smart pointers** (causes double-free): Any `QObject`/`QWidget` with a `parent` (added to a layout or constructed with `this`) stays a **raw pointer** and is cast with `qobject_cast`; only parentless self-owned objects go into smart pointers.
- **Non-owning back-pointers & observers**:
  - Child → owner back-pointer is a raw pointer and **must carry a `// borrowed` comment** (use `T&` only if non-null and fixed for the object's entire lifetime).
  - Async callbacks, caches, or cross-object observers targeting `shared_ptr`-owned objects use `std::weak_ptr` (or `QPointer` for `QObject`).
- **Smart-pointer casts & C ABI**: Use `std::static_pointer_cast` when key/construction fixes the concrete type; `std::dynamic_pointer_cast` only when runtime type genuinely varies. C ABI / JNI boundary layers (`CBridge.{h,cpp}`) keep raw pointers and document deallocation ownership in the header comment.
- **Parameters & return values**:
  - Class/struct inputs: `const T&`; in-out/outputs: `T&` (**never** `const T&` on an output).
  - Scalars and enums (`int`, `bool`, `double`, `EnumT`): **always by value** (`const int&` and `const EnumT&` are violations).
  - Parent-owned Qt/framework objects: raw `T*`.
  - Prefer a return value over an output parameter whenever returning the value suffices.

---

## 6. Test Isolation

- **Zero test logic in production code**: No `isTest` / `forTest` / `testOnly` / `dirtyFilter` / `testFilter` parameters, no test-only runtime branches, and no `#ifdef UNIT_TEST` in `src/` (normal build/sanitizer flags like `NDEBUG`/`DEBUG` excepted).
- **Unavoidable test seams (`ForTests` / `onlyTest`)**:
  - Test-only methods end in plural **`ForTests`** (`itemsForTests()`, `setClockForTests()`; singular `ForTest` and bare `testXxx()` are banned). Product domain terms (`testData()`, `testMode()`) are business APIs and keep their names.
  - Test-only member variables start with **`onlyTest`** (never `m*Test*`).
  - Place all seams together at the bottom of the class after business members under exact header **`public:  // Test-only access (ForTests)`**; production code never calls `*ForTests()`.
  - Keep `Mock*` / `Fake*` test doubles under `tests/support/`, never in `src/`. Prefer DI or `ForTests` seams over `friend class ...Test`.

---

## 7. Comments, Text & Dead Code

- **Comments ≤2 lines (1 line preferred)**: Write only what the code cannot express — non-obvious "why", units, hardware/protocol specs, or required `// borrowed` / `>150 lines` / header-cycle markers. No restating code, no step narration, no commented-out code.
- **Localization**: User-facing product UI uses `tr()` / localization; internal engineering/debug UI and log strings stay untranslated English.
- **Dead code**: Delete old paths, write-only fields, unused `#include`s, and orphaned helpers created by your change. Outside your change, delete only when confirmed 0-reference across `src/` and `tests/`.

---

## 8. Mandatory Mechanical Audit (Run Before Claiming Done)

**Never rely on a mental self-check.** Before reporting completion or committing, run these two read-only `rg -P` checks on every created/modified C++ file (`-P` is required for lookahead; **0 matches = PASS**):

```bash
# 1) On ALL touched .h/.hpp/.cpp: forward decls, 1-line if+jump, multi-stmt return, >=4-item conditions, const scalar refs
rg -P -n '(^\s*(class|struct)\s+\w+\s*;)|(\bif\s*\((?:[^()]|\([^()]*\))+\)\s*(return|continue|break)\b)|(;\s*return\b)|((&&|\|\|).*(&&|\|\|).*(&&|\|\|))|(\bconst\s+(int|bool|char|long|short|float|double|size_t|u?int(8|16|32|64)_t)\s*&)' <TOUCHED_H_AND_CPP...>

# 2) On touched .cpp ONLY: namespace blocks, using X::Y, file-scope static functions, classes hidden in .cpp
rg -P -n '(^\s*namespace(\s+\w+)?\s*\{)|(^\s*using\s+(?!namespace\b)\w+::)|(^static\s+(?!constexpr\b))|(^\s*class\s+\w+\b[^;]*$)' <TOUCHED_CPP...>
```

*(If `rg` is not installed, run `scripts/audit.sh <files...>` — it falls back automatically to GNU `grep -P` or Python 3 — or substitute `grep -rnP` with the exact same patterns.)*

Also verify on every touched file:
- Function bodies stay **≤100 lines** (hard cap **150**, with a 1-line reason comment if exempt).
- Every single-caller `private:` helper is justified by the >100-line or >3-judgment gate (otherwise inline it).
- Raw non-owning back-pointers carry `// borrowed`, parented `QObject`/`QWidget` pointers stay raw, and test seams sit at the bottom under `public:  // Test-only access (ForTests)`.
- No silent exception swallowing (`catch (...)` outside ABI/`main`/thread/`noexcept` boundaries, `std::sto*` + `catch`, or downstream symptom-masking guards hiding upstream invariant bugs).

---

## 9. Audit Run Protocol (module-wide scan or any audit-mode report)

For module-wide audits or full audit-mode reports, read `references/audit-protocol.md` and run `scripts/audit.sh` / `scripts/audit_functions.py` from this skill directory. Do not rely on ad-hoc globs or edit the §8 canonical patterns.
