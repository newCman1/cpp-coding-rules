#!/usr/bin/env bash
# cpp-coding-rules §8 mechanical audit. REVIEW-ONLY: it reports, it never edits a source file.
# The two canonical patterns are copied verbatim from SKILL.md §8 — do not edit them (§9 rule E-2).
# Extensions live in the EXTRA section and never merge into the canonical command.
#
# Usage: audit.sh [-x GLOB]... [-n TOP] [-a] <dir|file>...
#   -x GLOB   add an exclude glob (default: **/thirdparty/** **/build*/**); always echoed
#   -n TOP    per-file rows to print (default 20)
#   -a        print every per-file row
# Exit: 0 = both canonical checks clean, 1 = canonical hits, 2 = usage or missing target.
set -u

CHECK1='(^\s*(class|struct)\s+\w+\s*;)|(\bif\s*\((?:[^()]|\([^()]*\))+\)\s*(return|continue|break)\b)|(;\s*return\b)|((&&|\|\|).*(&&|\|\|).*(&&|\|\|))|(\bconst\s+(int|bool|char|long|short|float|double|size_t|u?int(8|16|32|64)_t)\s*&)'
CHECK2='(^\s*namespace(\s+\w+)?\s*\{)|(^\s*using\s+(?!namespace\b)\w+::)|(^static\s+(?!constexpr\b))|(^\s*class\s+\w+\b[^;]*$)'

TOP=20
ALL=0
EXCLUDES=('**/thirdparty/**' '**/build*/**')
TARGETS=()
while [ $# -gt 0 ]; do
    case "$1" in
        -x) EXCLUDES+=("$2"); shift 2 ;;
        -n) TOP="$2"; shift 2 ;;
        -a) ALL=1; shift ;;
        -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
        --) shift; TARGETS+=("$@"); break ;;
        -*) printf 'audit.sh: unknown option %s\n' "$1" >&2; exit 2 ;;
        *) TARGETS+=("$1"); shift ;;
    esac
done
[ "${#TARGETS[@]}" -gt 0 ] || { printf 'usage: audit.sh [-x GLOB]... [-n TOP] [-a] <dir|file>...\n' >&2; exit 2; }
for target in "${TARGETS[@]}"; do
    [ -e "$target" ] || { printf 'MISSING TARGET: %s\n' "$target" >&2; exit 2; }
done

ENGINE="${AUDIT_ENGINE:-}"
if [ -z "$ENGINE" ]; then
    if command -v rg >/dev/null 2>&1; then
        ENGINE="rg"
    elif printf 'a\n' | grep -P 'a' >/dev/null 2>&1; then
        ENGINE="grep"
    elif command -v python3 >/dev/null 2>&1; then
        ENGINE="python"
    else
        printf 'audit.sh: requires ripgrep (rg), GNU grep -P, or python3\n' >&2
        exit 2
    fi
elif [ "$ENGINE" != "rg" ] && [ "$ENGINE" != "grep" ] && [ "$ENGINE" != "python" ]; then
    printf 'audit.sh: unknown AUDIT_ENGINE %s\n' "$ENGINE" >&2
    exit 2
fi

H_GLOB=(-g '*.cpp' -g '*.h' -g '*.hpp')
CPP_GLOB=(-g '*.cpp')
EXC=()
for exclude in "${EXCLUDES[@]}"; do
    case "$exclude" in
        \*\*/*) ;;
        *) exclude="**/$exclude" ;;
    esac
    EXC+=(-g "!$exclude")
done
export EXCLUDES_NORMALIZED="${EXC[*]}"

is_excluded() {
    local norm="/${1#./}" glob pat
    for glob in "${EXCLUDES[@]}"; do
        case "$glob" in
            \*\*/*) ;;
            *) glob="**/$glob" ;;
        esac
        pat="${glob//\*\*/*}"
        # shellcheck disable=SC2053
        if [[ "$norm" == $pat ]]; then
            return 0
        fi
    done
    return 1
}

collect_files() {
    local mode="$1"
    shift
    local -a extra_excludes=("$@")
    if [ "$ENGINE" = "rg" ]; then
        if [ "$mode" = "cpp" ]; then
            rg --files "${CPP_GLOB[@]}" "${EXC[@]}" "${extra_excludes[@]}" "${TARGETS[@]}" 2>/dev/null
        else
            rg --files "${H_GLOB[@]}" "${EXC[@]}" "${extra_excludes[@]}" "${TARGETS[@]}" 2>/dev/null
        fi
        return
    fi
    local candidate extra
    while IFS= read -r candidate; do
        [ -n "$candidate" ] || continue
        if is_excluded "$candidate"; then
            continue
        fi
        local skip=0
        for extra in "${extra_excludes[@]}"; do
            local raw="${extra#!}" pat
            case "$raw" in
                \*\*/*) ;;
                *) raw="**/$raw" ;;
            esac
            pat="${raw//\*\*/*}"
            # shellcheck disable=SC2053
            if [[ "/${candidate#./}" == $pat ]]; then
                skip=1
                break
            fi
        done
        [ "$skip" -eq 0 ] && printf '%s\n' "$candidate"
    done < <(
        if [ "$mode" = "cpp" ]; then
            find "${TARGETS[@]}" -type f -not -path '*/.git/*' -name '*.cpp' 2>/dev/null | sort
        else
            find "${TARGETS[@]}" -type f -not -path '*/.git/*' \( -name '*.cpp' -o -name '*.h' -o -name '*.hpp' \) 2>/dev/null | sort
        fi
    )
}

python_scan() {
    local pattern="$1" top="$2" show_all="$3"
    shift 3
    python3 - "$pattern" "$top" "$show_all" "$@" <<'PY'
import re, sys
pat = re.compile(sys.argv[1])
top = int(sys.argv[2])
show_all = sys.argv[3] == "1"
total = 0
counts = []
for path in sys.argv[4:]:
    hits = 0
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            for line in f:
                if pat.search(line.rstrip("\r\n")):
                    hits += 1
    except OSError:
        continue
    if hits > 0:
        total += hits
        counts.append((hits, path))
print(total)
counts.sort(key=lambda x: (-x[0], x[1]))
if not show_all:
    counts = counts[:top]
for hits, path in counts:
    print(f"{path}:{hits}")
PY
}

printf '=== AUDIT SCOPE (copy this block into the report verbatim) ===\n'
printf 'ENGINE: %s\n' "$ENGINE"
printf 'TARGETS: %s\n' "${TARGETS[*]}"
printf 'EXCLUDES (rg globs): %s\n' "${EXC[*]}"
files=$(collect_files all)
cpp_files=$(collect_files cpp)
printf 'FILES_SCANNED: %s\n' "$(printf '%s\n' "$files" | grep -c .)"
printf 'COMMANDS: §8 check 1 over .h/.hpp/.cpp, §8 check 2 over .cpp only\n'
for target in "${TARGETS[@]}"; do
    repo_dir="$target"
    [ -d "$target" ] || repo_dir=$(dirname "$target")
    revision=$(git -C "$repo_dir" rev-parse --short HEAD 2>/dev/null)
    dirty=$(git -C "$repo_dir" status --porcelain 2>/dev/null | grep -c .)
    if [ -n "$revision" ]; then
        printf 'REV [%s]: %s (uncommitted files: %s)\n' "$target" "$revision" "$dirty"
    else
        printf 'REV [%s]: not a git repository\n' "$target"
    fi
done
printf 'FILES_WITHOUT_READING_NOTE: this block is the only proof the glob matched the intended tree\n'

LAST=0
report() {
    local label="$1" pattern="$2" mode="$3" scope="$4"
    shift 4
    local -a extra_excludes=("$@")
    local -a globs=("${H_GLOB[@]}")
    local target_list="$files"
    if [ "$scope" = "cpp" ]; then
        globs=("${CPP_GLOB[@]}")
        target_list="$cpp_files"
    elif [ "${#extra_excludes[@]}" -gt 0 ]; then
        target_list=$(collect_files all "${extra_excludes[@]}")
    fi

    local out="" total=0 printable="" i=0
    while [ "$i" -lt "${#globs[@]}" ]; do
        printable+=" ${globs[$i]} '${globs[$((i + 1))]}'"
        i=$((i + 2))
    done

    if [ "$ENGINE" = "rg" ]; then
        out=$(rg -P -n --no-heading "${globs[@]}" "${EXC[@]}" "${extra_excludes[@]}" -e "$pattern" "${TARGETS[@]}" 2>/dev/null)
        total=$(printf '%s' "$out" | grep -c .)
        LAST=$total
        printf '\n--- [%s] %s: %s hit(s)\n' "$mode" "$label" "$total"
        printf "    cmd: rg -P -n%s -e '%s' %s\n" "$printable" "$pattern" "${TARGETS[*]}"
        if [ "$total" -gt 0 ]; then
            if [ "$ALL" -eq 1 ]; then
                rg -P -c --no-heading "${globs[@]}" "${EXC[@]}" "${extra_excludes[@]}" -e "$pattern" "${TARGETS[@]}" 2>/dev/null | sort -t: -k2 -nr
            else
                rg -P -c --no-heading "${globs[@]}" "${EXC[@]}" "${extra_excludes[@]}" -e "$pattern" "${TARGETS[@]}" 2>/dev/null | sort -t: -k2 -nr | head -n "$TOP"
            fi
        fi
        return
    fi

    local -a file_arr=()
    while IFS= read -r line; do
        [ -n "$line" ] && file_arr+=("$line")
    done <<< "$target_list"

    if [ "$ENGINE" = "python" ]; then
        local py_out=""
        if [ "${#file_arr[@]}" -gt 0 ]; then
            py_out=$(python_scan "$pattern" "$TOP" "$ALL" "${file_arr[@]}")
            total="${py_out%%$'\n'*}"
        fi
        LAST=${total:-0}
        printf '\n--- [%s] %s: %s hit(s)\n' "$mode" "$label" "$LAST"
        printf "    cmd: python3 re scan -e '%s' <%s files>\n" "$pattern" "${#file_arr[@]}"
        if [ "$LAST" -gt 0 ]; then
            printf '%s\n' "$py_out" | tail -n +2
        fi
        return
    fi

    if [ "${#file_arr[@]}" -gt 0 ]; then
        out=$(grep -P -n -H -e "$pattern" "${file_arr[@]}" 2>/dev/null)
        total=$(printf '%s' "$out" | grep -c .)
    fi
    LAST=$total
    printf '\n--- [%s] %s: %s hit(s)\n' "$mode" "$label" "$total"
    printf "    cmd: grep -P -n -H -e '%s' <%s files>\n" "$pattern" "${#file_arr[@]}"
    if [ "$total" -gt 0 ]; then
        if [ "$ALL" -eq 1 ]; then
            grep -P -c -H -e "$pattern" "${file_arr[@]}" 2>/dev/null | grep -v ':0$' | sort -t: -k2 -nr
        else
            grep -P -c -H -e "$pattern" "${file_arr[@]}" 2>/dev/null | grep -v ':0$' | sort -t: -k2 -nr | head -n "$TOP"
        fi
    fi
}

printf '\n=== CHECK 1 (verbatim §8) — .h/.hpp/.cpp ===\n'
report 'CHECK1 combined' "$CHECK1" main all
hit1=$LAST
printf '\n=== CHECK 1 breakdown (sub-patterns of the verbatim command, same globs) ===\n'
report '1a forward declaration' '^\s*(class|struct)\s+\w+\s*;' sub all
report '1b if (…) return/continue/break' '\bif\s*\((?:[^()]|\([^()]*\))+\)\s*(return|continue|break)\b' sub all
report '1c statements before return' ';\s*return\b' sub all
report '1d condition with 3+ &&/||' '(&&|\|\|).*(&&|\|\|).*(&&|\|\|)' sub all
report '1e const scalar reference' '\bconst\s+(int|bool|char|long|short|float|double|size_t|u?int(8|16|32|64)_t)\s*&' sub all

printf '\n=== CHECK 2 (verbatim §8) — .cpp only ===\n'
report 'CHECK2 combined' "$CHECK2" main cpp
hit2=$LAST
printf '\n=== CHECK 2 breakdown ===\n'
report '2a namespace block in .cpp' '^\s*namespace(\s+\w+)?\s*\{' sub cpp
report '2b using X::Y' '^\s*using\s+(?!namespace\b)\w+::' sub cpp
report '2c file-scope static (non-constexpr)' '^static\s+(?!constexpr\b)' sub cpp
report '2d class defined inside .cpp' '^\s*class\s+\w+\b[^;]*$' sub cpp

printf '\n=== EXTRA checks — locate-only, judge each hit by its rule; they do NOT set the exit code ===\n'
report 'E1 file-scope static const (subset of 2c; §1/§3 prefer constexpr)' '^static\s+const\b' extra cpp
report 'E2 const Qt scalar reference (§5)' '\bconst\s+(quint\d+|qint\d+)\s*&' extra all
report 'E3 test hooks in production (§6)' '\b(isTest|forTest|testOnly|dirtyFilter|testFilter)\b|#\s*ifdef\s+UNIT_TEST' extra all
report 'E4 candidate QObject in smart pointer — verify the base class (§5)' '(unique_ptr|shared_ptr)\s*<\s*Q\w+' extra all
report 'E5 Mock/Fake class outside tests/support (§6)' '\bclass\s+(Mock|Fake)\w+' extra all -g '!**/tests/support/**'
report 'E6 mechanism-named callable member (§2)' '\b(mCallback|mFunc|mListener|mCb)\b' extra all

printf '\n=== EXTRA E7 banned bucket header names (§3) ===\n'
bucket=$(printf '%s\n' "$files" | grep -E '(^|/)(Types|FuncType|Data|Defs|Common|Utils)\.h$')
printf -- '--- [extra] E7 bucket header names: %s hit(s)\n' "$(printf '%s' "$bucket" | grep -c .)"
if [ -n "$bucket" ]; then
    printf '%s\n' "$bucket"
fi

report 'E8 broad/empty catch or throwing std::sto* parse — verify boundary rule (§4)' '\bcatch\s*\(\s*\.\.\.\s*\)|\bcatch\s*\([^)]*\)\s*\{\s*\}|\bstd::sto(i|l|ul|ll|ull|f|d)\s*\(' extra all

printf '\n=== NOT VERIFIABLE MECHANICALLY — report as NOT VERIFIED or hand-verify ===\n'
printf 'N1 function body >100 lines / >150 hard cap: python3 %s <dir>...\n' "$(dirname "$0")/audit_functions.py"
printf 'N2 single-caller private: helper gate (>100-line body or >3-judgment condition)\n'
printf 'N3 non-owning back-pointer missing the // borrowed comment\n'
printf 'N4 magic literals (§3), duplicated blocks (§1), dead code (§7)\n'
printf 'N5 silent exception swallowing, continuing on corrupted state, or symptom-masking guards (§4)\n'

printf '\n=== SUMMARY ===\n'
printf 'CHECK1_HITS: %s\n' "$hit1"
printf 'CHECK2_HITS: %s\n' "$hit2"
if [ "$hit1" -gt 0 ] || [ "$hit2" -gt 0 ]; then
    printf 'RESULT: FAIL (canonical §8 checks have hits)\n'
    printf 'EXIT: 1\n'
    exit 1
fi
printf 'RESULT: PASS (canonical §8 checks clean; EXTRA and NOT VERIFIED still need judgment)\n'
printf 'EXIT: 0\n'
exit 0
