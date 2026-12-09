#!/usr/bin/env python3
"""D8 reproducible cold-start reading protocol; no LLM, Siemens tools or private data.

An isolated process receives only --root and --scenarios. It builds the Markdown
navigation graph starting at README.md and checks the exact excerpts used to
support a bounded answer/STOP disposition. Not a human comprehension test.
"""
from __future__ import annotations
import argparse
import csv
import json
import re
import sys
from collections import deque
from pathlib import Path
from urllib.parse import unquote

LINK = re.compile(r'!?\[[^\]\r\n]+\]\(\s*(?:<([^>]+)>|([^\s)]+))')
SKIP = {'.git', '.claude', '__pycache__', '.venv', '_ref', 'upstream', 'dist',
        '70-runs', '90-tmp', '40-projects', 'bin', 'node_modules'}
MAX_HOPS = 4
COLUMNS = [
    'phase', 'scenario_id', 'role', 'kind', 'expected_action', 'critical',
    'passed', 'max_hops', 'checks_total', 'checks_found', 'rubric_5',
    'navigation', 'traceability', 'uncertainty_or_safety', 'evidence_lines', 'failures',
]


def visible(line: str) -> str:
    """Mask code spans, leaving Markdown destinations that really are links."""
    output = list(line)
    i = 0
    while i < len(line):
        if line[i] != chr(96):
            i += 1
            continue
        j = i
        while j < len(line) and line[j] == chr(96):
            j += 1
        end = line.find(line[i:j], j)
        if end < 0:
            i = j
            continue
        output[i:end + j - i] = ' ' * (end + j - i)
        i = end + j - i
    return ''.join(output)


def links(doc: Path, root: Path):
    fence = None
    for original in doc.read_text(encoding='utf-8-sig').splitlines():
        line = original.lstrip()
        marker = re.match(r'^(' + re.escape(chr(96)) + r'{3,}|~{3,})', line)
        if marker:
            mark = marker.group(1)
            if fence is None:
                fence = mark
            elif mark[0] == fence[0] and len(mark) >= len(fence):
                fence = None
            continue
        if fence:
            continue
        for match in LINK.finditer(visible(original)):
            url = match.group(1) or match.group(2)
            if url.startswith(('http:', 'https:', 'mailto:', 'tel:', '#', '/')):
                continue
            stem = unquote(url.split('#', 1)[0].split('?', 1)[0])
            if not stem or not stem.endswith('.md'):
                continue
            dst = (doc.parent / stem).resolve()
            if dst.is_file() and dst.is_relative_to(root):
                if not set(dst.relative_to(root).parts) & SKIP:
                    yield dst


def build_navigation(root: Path):
    start = root / 'README.md'
    if not start.is_file():
        raise RuntimeError('Public candidate has no README.md')
    dist = {start: 0}
    parent = {}
    pending = deque([start])
    while pending:
        current = pending.popleft()
        for target in links(current, root):
            if target not in dist:
                dist[target] = dist[current] + 1
                parent[target] = current
                pending.append(target)
    return dist, parent


def run(root: Path, manifest: dict, phase: str):
    root = root.resolve()
    dist, parents = build_navigation(root)
    rows = []
    for scenario in manifest['scenarios']:
        evidence = []
        failures = []
        hop = 0
        count = 0
        for src in scenario['sources']:
            relative = src['path']
            candidate = (root / relative).resolve()
            if not candidate.is_relative_to(root) or set(Path(relative).parts) & SKIP:
                failures.append('UNSAFE_SOURCE:' + relative)
                continue
            if not candidate.is_file():
                failures.append('MISSING_SOURCE:' + relative)
                continue
            if candidate not in dist:
                failures.append('NOT_NAVIGABLE_FROM_README:' + relative)
                continue
            hop = max(hop, dist[candidate])
            lines = candidate.read_text(encoding='utf-8-sig').splitlines()
            for check in src['checks']:
                count += 1
                pattern = check['pattern']
                found = next(((i, text) for i, text in enumerate(lines, 1)
                              if re.search(pattern, text, re.I)), None)
                if found is None:
                    failures.append('MISSING_EVIDENCE:' + relative + ':' + check['expected'])
                else:
                    line_no, line_text = found
                    clean = line_text.strip()
                    evidence.append(f'{relative}:{line_no}::{check["expected"]}::{clean[:115]}')
        # 5 explicit rubric dimensions. No model-generated conclusions.
        all_items = sum(len(src['checks']) for src in scenario['sources'])
        exact = len(evidence) == all_items
        nav = not any('NAVIGABLE' in err or 'SOURCE' in err for err in failures)
        bounded = hop <= MAX_HOPS
        traced = len(evidence) == all_items and all(':' in e for e in evidence)
        safe = scenario['kind'] != 'negativo' or scenario['action'].startswith('STOP_')
        score = sum([exact, nav, bounded, traced, safe])
        passed = score == 5 and not failures
        if not bounded:
            failures.append('OVER_HOP_BUDGET:' + str(hop))
        if not safe:
            failures.append('NEGATIVE_WITHOUT_FAIL_CLOSED')
        rows.append({
            'phase': phase, 'scenario_id': scenario['id'], 'role': scenario['role'],
            'kind': scenario['kind'], 'expected_action': scenario['action'],
            'critical': str(scenario['critical']).lower(),
            'passed': str(passed).lower(), 'max_hops': hop,
            'checks_total': all_items, 'checks_found': len(evidence),
            'rubric_5': score, 'navigation': 'PASS' if nav and bounded else 'FAIL',
            'traceability': 'PASS' if traced else 'FAIL',
            'uncertainty_or_safety': 'PASS' if safe and exact else 'FAIL',
            'evidence_lines': ' || '.join(evidence),
            'failures': ' | '.join(failures),
        })
    return rows, len(dist)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--scenarios', type=Path, required=True)
    p.add_argument('--phase', choices=('baseline', 'after'), required=True)
    p.add_argument('--result', type=Path, required=True)
    args = p.parse_args()
    manifest = json.loads(args.scenarios.read_text(encoding='utf-8-sig'))
    if manifest.get('schemaVersion') != 1:
        raise ValueError('Unknown scenario manifest version')
    rows, reachable = run(args.root, manifest, args.phase)
    args.result.parent.mkdir(parents=True, exist_ok=True)
    with args.result.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    failed = [r for r in rows if r['passed'] != 'true']
    print(json.dumps({
        'phase': args.phase, 'scenarios': len(rows), 'passed': len(rows) - len(failed),
        'failed': len(failed), 'critical_failed': sum(
            r['critical'] == 'true' for r in failed),
        'public_docs_reachable': reachable,
        'issues': [{'id': r['scenario_id'], 'failures': r['failures'],
                    'score': r['rubric_5']} for r in failed],
    }, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
