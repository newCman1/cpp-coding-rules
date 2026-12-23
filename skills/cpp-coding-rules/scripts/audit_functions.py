#!/usr/bin/env python3
"""Heuristic function-length check for cpp-coding-rules §8 "also verify" item.

Body lines = non-blank, non-comment lines between a definition's braces. Strings, line
comments and block comments are stripped before brace counting, so a `{` inside a string
cannot shift the depth. Heuristic: a definition whose opening brace sits more than 25 lines
below its name, or that is generated code, can be missed — never report a clean result from
this script alone for a file you have not read.

Usage: audit_functions.py [--limit 100] [--exclude GLOB]... <dir|file>...
Exit: 0 when nothing exceeds the limit, 1 otherwise, 2 on usage error.
"""
import argparse
import os
import re
import sys

SKIP_PARTS = ('thirdparty', '/build/', 'build_linux', 'build_win64', 'build_cov')
QUALIFIED = re.compile(r'^(?:[\w:<>,\s*&~]+?)\b(\w+)::(~?\w+)\s*\(')
PLAIN = re.compile(r'^(?:static\s+)?(?:const\s+)?[\w:<>,\s*&~]+?\b(\w+)\s*\([^;]*$')
NOT_A_NAME = {'if', 'for', 'while', 'switch', 'return', 'catch', 'sizeof', 'emit'}


def strip_code(line):
    line = re.sub(r'//.*$', '', line)
    line = re.sub(r'"(?:[^"\\]|\\.)*"', '""', line)
    line = re.sub(r"'(?:[^'\\]|\\.)*'", "''", line)
    return line


def block_comment_mask(lines):
    mask = [False] * len(lines)
    inside = False
    for index, line in enumerate(lines):
        if inside:
            mask[index] = True
            if '*/' in line:
                inside = False
                tail = line.split('*/', 1)[1]
                if '/*' in tail and '*/' not in tail.split('/*', 1)[1]:
                    inside = True
        else:
            start = line.find('/*')
            if start >= 0 and '*/' not in line[start:]:
                mask[index] = True
                inside = True
    return mask


def body_of(lines, start):
    """Return (body_line_count, end_index) for a definition starting at `start`, else None."""
    opened = None
    for k in range(start, min(len(lines), start + 26)):
        text = strip_code(lines[k])
        if '{' in text:
            opened = k
            break
        if ';' in text:
            return None
    if opened is None:
        return None
    depth = 0
    block_comment = False
    for k in range(opened, len(lines)):
        text = lines[k]
        if block_comment:
            close = text.find('*/')
            if close < 0:
                continue
            text = text[close + 2:]
            block_comment = False
        open_at = text.find('/*')
        if open_at >= 0 and text.find('*/', open_at) < 0:
            block_comment = True
            text = text[:open_at]
        text = strip_code(text)
        depth += text.count('{') - text.count('}')
        if depth <= 0:
            body = [l for l in lines[opened + 1:k]
                    if l.strip() and not l.strip().startswith('//')]
            return len(body), k
    return None


def comment_above(lines, index):
    for k in range(index - 1, max(-1, index - 4), -1):
        text = lines[k].strip()
        if not text:
            continue
        return text.endswith('*/') or text.startswith('//') or text.startswith('/*')
    return False


def collect(paths, excludes):
    for target in paths:
        if os.path.isfile(target):
            yield target
            continue
        for root, dirs, names in os.walk(target):
            normalized = '/' + root.replace(os.sep, '/').lstrip('/') + '/'
            if any(part in normalized for part in SKIP_PARTS):
                continue
            for name in names:
                if not name.endswith(('.cpp', '.h', '.hpp')):
                    continue
                full = os.path.join(root, name)
                if any(re.search(g, full) for g in excludes):
                    continue
                yield full


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('paths', nargs='+')
    parser.add_argument('--limit', type=int, default=100)
    parser.add_argument('--exclude', action='append', default=[])
    args = parser.parse_args()
    missing = [path for path in args.paths if not os.path.exists(path)]
    if missing:
        print('missing path: %s' % missing[0], file=sys.stderr)
        return 2
    over, capped = [], []
    functions = 0
    parsed_files = 0
    for path in collect(args.paths, args.exclude):
        with open(path, encoding='utf-8', errors='ignore') as handle:
            lines = handle.read().split('\n')
        parsed_files += 1
        comment_mask = block_comment_mask(lines)
        index = 0
        while index < len(lines):
            line = lines[index]
            if comment_mask[index] or not line.strip() or line.lstrip().startswith(('*', '//', '/*')):
                index += 1
                continue
            match = QUALIFIED.match(line) or PLAIN.match(line)
            if not match or match.group(1) in NOT_A_NAME or line.rstrip().endswith(';'):
                index += 1
                continue
            found = body_of(lines, index)
            if not found:
                index += 1
                continue
            body_lines, end = found
            functions += 1
            name = match.group(0).strip()[:60]
            row = (body_lines, end - index + 1, '%s:%d' % (path, index + 1), name,
                   comment_above(lines, index))
            if body_lines > args.limit:
                over.append(row)
            if body_lines > 150:
                capped.append(row)
            index = end + 1
    over.sort(reverse=True)
    capped.sort(reverse=True)
    print('FILES_PARSED: %d' % parsed_files)
    print('FUNCTIONS_PARSED: %d  (heuristic)' % functions)
    print('\n=== body > %d lines — split into named private: steps ===' % args.limit)
    for body_lines, span, where, name, commented in over:
        print('%4d body %4d span  %s  %s  [comment above: %s]'
              % (body_lines, span, where, name, 'yes' if commented else 'NO'))
    print('\n=== body > 150 lines — hard cap, needs a 1-line reason comment ===')
    for body_lines, span, where, name, commented in capped:
        print('%4d body %4d span  %s  %s  [comment above: %s]'
              % (body_lines, span, where, name, 'yes' if commented else 'NO'))
    print('\nRESULT: %s' % ('FAIL' if over else 'PASS'))
    return 1 if over else 0


if __name__ == '__main__':
    sys.exit(main())
