#!/usr/bin/env python3
"""DOC-V2 CI-safe documentation checker. Python stdlib only; no Siemens runtime."""
from __future__ import annotations
import argparse
import csv
import hashlib
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit

SKIP = {".git", ".claude", ".superpowers", ".pytest_cache", "__pycache__",
        ".venv", "node_modules", "upstream", "dist", "bin", "_ref",
        "70-runs", "90-tmp", "40-projects"}
PRIVATE = {"70-runs", "90-tmp", "40-projects"}
BT = chr(96)
LINK = re.compile(r'!?\[[^\]\r\n]*\]\(\s*(?:<([^>]+)>|([^\s)]+))')
HTML_LINK = re.compile(r'<(?:a|img)\b[^>]*(?:href|src)\s*=\s*["\']([^"\']+)["\']', re.I)
HEADING = re.compile(r'^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$')
PRIVATE_MARK = re.compile(r'<!--\s*LOCAL_EVIDENCE\s*:\s*([^>]{8,})-->', re.I)
ACCEPTANCE_MARK = re.compile(r'<!--\s*ACCEPTANCE\s*:\s*(.*?)\s*-->', re.I)
REQUIRED = [
    "README.md", "SECURITY.md", "AGENTS.md", "CONTRIBUTING.md",
    "00-meta/decisiones/README.md", "docs/README.md", "docs/guia-inicio.md",
    "docs/arquitectura-contratos.md", "docs/evidencias-historico.md",
    "docs/glosario-operativo.md", "docs/DOC-V2-PLAN-MAESTRO.md",
]


def fingerprint(kind: str, source: str, target: str) -> str:
    return hashlib.sha256((kind + "\0" + source + "\0" + target).encode("utf8")).hexdigest()[:20]


def error(kind: str, source: str, target: str, detail: str = "") -> dict:
    # Private paths must not leak into a published CI JSON artifact.
    shown = "<private-local-evidence>" if set(target.replace("\\", "/").split("/")) & PRIVATE else target
    return {"id": fingerprint(kind, source, target), "kind": kind,
            "source": source, "target": shown, "detail": detail}


def mask_inline_code(line: str) -> str:
    result = list(line)
    i = 0
    while i < len(line):
        if line[i] != BT:
            i += 1
            continue
        j = i
        while j < len(line) and line[j] == BT:
            j += 1
        stop = line.find(line[i:j], j)
        if stop == -1:
            i = j
            continue
        for k in range(i, stop + j - i):
            result[k] = " "
        i = stop + j - i
    return "".join(result)


def content_lines(path: Path):
    text = path.read_text(encoding="utf-8-sig")
    if "\0" in text:
        raise ValueError("NUL found in Markdown")
    active = ""
    width = 0
    for index, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip(" ")
        if len(line) - len(stripped) <= 3 and stripped[:1] in (BT, "~"):
            char = stripped[0]
            length = len(stripped) - len(stripped.lstrip(char))
            if length >= 3:
                if not active:
                    active, width = char, length
                    continue
                if char == active and length >= width:
                    active, width = "", 0
                    continue
        if not active:
            yield index, line


def headings(path: Path) -> set[str]:
    used: Counter = Counter()
    result = set()
    for _, line in content_lines(path):
        match = HEADING.match(line)
        if match:
            text = re.sub(r'</?(?:em|strong|code|span|a|b|i|small)(?:\s+[^>]*)?>', "", match.group(1), flags=re.I)
            text = re.sub(r'!?\[([^\]]+)\]\([^)]+\)', r'\1', text)
            text = html.unescape(text.replace(BT, "")).lower()
            slug = "".join(c for c in text if c in "-_ " or unicodedata.category(c)[0] in "LN").replace(" ", "-")
            count = used[slug]
            used[slug] += 1
            result.add(slug if count == 0 else f"{slug}-{count}")
        result.update(re.findall(r'\bid=["\']([^"\']+)["\']', line))
    return result


def scan(root: Path, modern: bool = True) -> tuple[dict, list[dict]]:
    root = root.resolve()
    count: Counter = Counter()
    problems = []
    heading_cache = {}
    for doc in sorted(root.rglob("*.md")):
        if set(doc.relative_to(root).parts) & SKIP:
            continue
        relative = doc.relative_to(root).as_posix()
        count["documents"] += 1
        try:
            lines = list(content_lines(doc))
        except (UnicodeError, OSError, ValueError) as exc:
            problems.append(error("BAD_ENCODING", relative, "<document>", str(exc)))
            continue
        for lineno, original in lines:
            line = mask_inline_code(original)
            marked_private = bool(PRIVATE_MARK.search(line))
            for marker in ACCEPTANCE_MARK.findall(line):
                if not re.search(r'\bdate=20\d\d-\d\d-\d\d\b', marker) or not re.search(
                    r'\bevidence=[A-Za-z0-9._/-]+\b', marker
                ):
                    problems.append(error("UNDATED_ACCEPTANCE", relative, f"line:{lineno}"))
            urls = [x.group(1) or x.group(2) for x in LINK.finditer(line)]
            urls += HTML_LINK.findall(line)
            for url in urls:
                url = html.unescape(url)
                if url.startswith(("https:", "http:", "mailto:", "tel:", "data:")):
                    count["external_unchecked"] += 1
                    if marked_private:
                        problems.append(error("MISLABELED_LOCAL_EVIDENCE", relative, url))
                    continue
                stem, _, frag = url.partition("#")
                stem = unquote(stem.split("?", 1)[0])
                if re.match(r'^[a-zA-Z]:[/\\]', stem) or stem.startswith(("file:", "/")):
                    problems.append(error("OUTSIDE_ROOT", relative, url))
                    continue
                path = (doc.parent / stem).resolve() if stem else doc.resolve()
                try:
                    parts = path.relative_to(root).parts
                except ValueError:
                    problems.append(error("OUTSIDE_ROOT", relative, url))
                    continue
                private = bool(parts and parts[0] in PRIVATE)
                if marked_private and not private:
                    problems.append(error("MISLABELED_LOCAL_EVIDENCE", relative, url))
                if private:
                    count["local_evidence"] += 1
                    continue
                if not path.exists():
                    problems.append(error("BROKEN_LINK", relative, url))
                    continue
                if frag and path.is_file() and path.suffix.lower() == ".md":
                    if path not in heading_cache:
                        try:
                            heading_cache[path] = headings(path)
                        except (UnicodeError, OSError, ValueError):
                            problems.append(error("BAD_ANCHOR_TARGET_ENCODING", relative, url))
                            continue
                    if unquote(frag) not in heading_cache[path]:
                        problems.append(error("BAD_ANCHOR", relative, url))
                        continue
                count["internal_resolved"] += 1
    if modern:
        for name in REQUIRED:
            path = root / name
            if not path.is_file():
                problems.append(error("MISSING_REQUIRED_DOC", name, name))
                continue
            if name != "README.md" and path.suffix == ".md":
                if not any(HEADING.match(text) for _, text in content_lines(path)):
                    problems.append(error("MISSING_DOC_HEADING", name, name))
        # Only static parsing, no binaries or TIA calls.
        man = root / "30-tools/mcp/servers.json"
        script = root / "30-tools/scripts/Sync-HarnessConfigs.ps1"
        if not man.is_file():
            problems.append(error("MISSING_CONFIG", "30-tools/mcp/servers.json", "servers.json"))
        else:
            try:
                cfg = json.loads(man.read_text(encoding="utf-8-sig"))["profiles"]
                if set(cfg["read"]["servers"]) != {"tia-inspect"}:
                    problems.append(error("UNSAFE_READ_PROFILE", "30-tools/mcp/servers.json", "read"))
                for name in ("write", "full"):
                    if not cfg[name].get("requiresFixtureRoot"):
                        problems.append(error("UNSAFE_WRITE_PROFILE", "30-tools/mcp/servers.json", name))
            except (ValueError, TypeError, KeyError) as exc:
                problems.append(error("BAD_CONFIG", "30-tools/mcp/servers.json", "profiles", str(exc)))
        if not script.is_file():
            problems.append(error("MISSING_SCRIPT", "30-tools/scripts/Sync-HarnessConfigs.ps1", "Sync-HarnessConfigs.ps1"))
        else:
            text = script.read_text(encoding="utf-8-sig")
            for param in ("Profile", "FixtureRoot", "AcknowledgeWriteProfile"):
                if not re.search(r'\$' + param + r'\b', text):
                    problems.append(error("MISSING_PARAMETER", "30-tools/scripts/Sync-HarnessConfigs.ps1", param))
        ev = root / "docs/auditoria-documental/D5-evidencias.csv"
        if not ev.is_file():
            problems.append(error("MISSING_EVIDENCE_INDEX", "docs/auditoria-documental/D5-evidencias.csv", "D5-evidencias.csv"))
        else:
            with ev.open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                columns = {"evidence_id", "event_date", "evidence_class", "original_source"}
                if not columns.issubset(set(reader.fieldnames or [])):
                    problems.append(error("BAD_EVIDENCE_SCHEMA", ev.relative_to(root).as_posix(), "<columns>"))
                else:
                    for record in reader:
                        if record["evidence_class"] in ("REPORTED_LIVE", "FUNCTIONAL_ACCEPTED", "VERIFIED_LIVE"):
                            if not re.fullmatch(r'20\d{2}-\d{2}-\d{2}', record["event_date"] or ""):
                                problems.append(error("UNDATED_ACCEPTANCE", ev.relative_to(root).as_posix(), record["evidence_id"]))
    count["raw_errors"] = len(problems)
    return dict(count), problems


def evaluate(problems: list[dict], baseline: dict) -> tuple[list[dict], list[dict]]:
    items = baseline.get("exceptions", [])
    exceptions = {x["id"]: x for x in items}
    if len(exceptions) != len(items):
        raise ValueError("Duplicate baseline IDs")
    accepted = [p for p in problems if p["id"] in exceptions and p["kind"] == exceptions[p["id"]]["kind"]]
    remaining = [p for p in problems if p not in accepted]
    return remaining, accepted


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--baseline", type=Path)
    ap.add_argument("--report", type=Path)
    ap.add_argument("--core-only", action="store_true", help="Legacy link triage without DOC-V2 required docs/metadata")
    args = ap.parse_args(argv)
    totals, problems = scan(args.root, modern=not args.core_only)
    baseline = {"schemaVersion": 1, "exceptions": []}
    if args.baseline:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8-sig"))
        if baseline.get("schemaVersion") != 1:
            raise ValueError("Invalid baseline version")
    failures, accepted = evaluate(problems, baseline)
    report = {"schemaVersion": 1, "passed": not failures, "summary": totals,
              "tolerated_debt": len(accepted), "errors": failures}
    serialized = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(serialized, encoding="utf8")
    print(serialized)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
