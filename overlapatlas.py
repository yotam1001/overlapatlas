#!/usr/bin/env python3
"""Find folders that contain overlapping file content, without changing files."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import html
from pathlib import Path
import sys


DEFAULT_EXCLUDES = {".git", "node_modules", "__pycache__", ".venv"}


def digest_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan(roots: list[Path], excludes: set[str]) -> tuple[dict[tuple[int, Path], dict[str, list[str]]], int, list[str]]:
    """Map every directory to its descendant content hashes and relative file paths."""
    folders: dict[tuple[int, Path], dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    errors: list[str] = []
    file_count = 0
    for root_index, root in enumerate(roots):
        stack = [root]
        while stack:
            directory = stack.pop()
            try:
                entries = sorted(directory.iterdir(), key=lambda item: item.name.lower())
            except OSError as exc:
                errors.append(f"Cannot read {directory}: {exc}")
                continue
            for entry in entries:
                try:
                    if entry.is_symlink():
                        continue
                    if entry.is_dir():
                        if entry.name not in excludes:
                            stack.append(entry)
                        continue
                    if not entry.is_file():
                        continue
                    before = entry.stat()
                    identity = digest_file(entry)
                    after = entry.stat()
                    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                        errors.append(f"Changed during scan: {entry}")
                        continue
                    relative = entry.relative_to(root).as_posix()
                    current = entry.parent
                    while True:
                        folders[(root_index, current)][identity].append(relative)
                        if current == root:
                            break
                        current = current.parent
                    file_count += 1
                except OSError as exc:
                    errors.append(f"Cannot read {entry}: {exc}")
    return folders, file_count, errors


def is_ancestor(left: tuple[int, Path], right: tuple[int, Path]) -> bool:
    if left[0] != right[0]:
        return False
    return left[1] == right[1] or left[1] in right[1].parents or right[1] in left[1].parents


def compare(folders: dict[tuple[int, Path], dict[str, list[str]]], min_shared: int, min_score: float, limit: int) -> list[dict]:
    """Use a content-hash index so unrelated folder pairs need no comparison."""
    keys = sorted(folders, key=lambda key: (key[0], str(key[1])))
    inverted: dict[str, list[int]] = defaultdict(list)
    for index, key in enumerate(keys):
        for digest in folders[key]:
            inverted[digest].append(index)
    candidates: dict[tuple[int, int], int] = defaultdict(int)
    for indices in inverted.values():
        for position, left in enumerate(indices):
            for right in indices[position + 1 :]:
                if not is_ancestor(keys[left], keys[right]):
                    candidates[(left, right)] += 1
    matches = []
    for (left, right), shared_count in candidates.items():
        if shared_count < min_shared:
            continue
        left_hashes = folders[keys[left]]
        right_hashes = folders[keys[right]]
        score = shared_count / (len(left_hashes) + len(right_hashes) - shared_count)
        if score < min_score:
            continue
        shared = left_hashes.keys() & right_hashes.keys()
        only_left = left_hashes.keys() - shared
        only_right = right_hashes.keys() - shared
        matches.append({
            "left": str(keys[left][1]),
            "right": str(keys[right][1]),
            "score": score,
            "shared": shared_count,
            "left_count": len(left_hashes),
            "right_count": len(right_hashes),
            "left_unique": sorted(path for digest in only_left for path in left_hashes[digest]),
            "right_unique": sorted(path for digest in only_right for path in right_hashes[digest]),
            "shared_examples": sorted((left_hashes[digest][0], right_hashes[digest][0]) for digest in shared),
        })
    matches.sort(key=lambda item: (-item["score"], -item["shared"], item["left"], item["right"]))
    return matches[:limit]


STYLE = """
:root{font-family:Inter,ui-sans-serif,system-ui,sans-serif;color:#0b1828;background:#f8faf9}
*{box-sizing:border-box}body{margin:0}main{max-width:1160px;margin:auto;padding:36px 24px 80px}
h1{font-size:clamp(2rem,5vw,3.5rem);letter-spacing:-.05em;margin:48px 0 8px}p{color:#53677a;line-height:1.6}
.top{font-weight:750;font-size:1.35rem;color:#087f7c}.summary{margin-bottom:32px}
.toolbar{display:flex;gap:16px;align-items:center;margin:28px 0}.toolbar input{width:min(500px,100%);padding:13px 15px;border:1px solid #bed3d5;border-radius:8px;font:inherit}
.pair{background:#fff;border:1px solid #d7e2e3;border-radius:10px;margin:14px 0;overflow:hidden}
.pair summary{list-style:none;cursor:pointer;display:grid;grid-template-columns:minmax(0,1fr) 110px 100px 100px;gap:16px;padding:22px;align-items:center}
.pair summary::-webkit-details-marker{display:none}.names{display:grid;gap:4px;min-width:0}.names strong,.names span{overflow-wrap:anywhere}.names span{color:#53677a}
.score{color:#087f7c;font-weight:750;font-size:1.3rem}.metric{color:#53677a}.metric b{display:block;color:#0b1828}
.detail{border-top:1px solid #e1e9e9;padding:20px 22px;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px}
.detail h3{font-size:1rem;margin:0 0 10px}.detail ul{margin:0;padding-left:18px;max-height:270px;overflow:auto;font-size:.86rem;line-height:1.6;overflow-wrap:anywhere}
.warn{background:#fff8e9;border:1px solid #e8d3a5;padding:16px;border-radius:8px}.empty{padding:40px 0;color:#53677a}
@media(max-width:680px){.pair summary{grid-template-columns:1fr 80px}.metric{display:none}.detail{grid-template-columns:1fr}}
"""


def list_html(items: list[str] | list[tuple[str, str]], paired: bool = False) -> str:
    if not items:
        return "<p>None</p>"
    if paired:
        contents = "".join(f"<li>{html.escape(a)} ↔ {html.escape(b)}</li>" for a, b in items)
    else:
        contents = "".join(f"<li>{html.escape(item)}</li>" for item in items)
    return f"<ul>{contents}</ul>"


def render(matches: list[dict], roots: list[Path], file_count: int, errors: list[str]) -> str:
    cards = []
    for item in matches:
        left = html.escape(item["left"])
        right = html.escape(item["right"])
        cards.append(f"""<details class="pair" data-names="{html.escape((item['left'] + ' ' + item['right']).lower(), quote=True)}">
<summary><div class="names"><strong>{left}</strong><span>{right}</span></div><div class="score">{item['score']:.0%}</div>
<div class="metric"><b>{item['shared']}</b>shared</div><div class="metric"><b>{len(item['left_unique'])} / {len(item['right_unique'])}</b>unique</div></summary>
<div class="detail"><section><h3>Shared content</h3>{list_html(item['shared_examples'], True)}</section>
<section><h3>Only in {left}</h3>{list_html(item['left_unique'])}</section>
<section><h3>Only in {right}</h3>{list_html(item['right_unique'])}</section></div></details>""")
    warning = f'<div class="warn"><strong>{len(errors)} scan warnings.</strong><ul>{"".join(f"<li>{html.escape(error)}</li>" for error in errors)}</ul></div>' if errors else ""
    body = "".join(cards) or '<div class="empty">No folder pairs matched these thresholds.</div>'
    root_text = ", ".join(html.escape(str(root)) for root in roots)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OverlapAtlas comparison report</title><style>{STYLE}</style></head><body><main><div class="top">▣ OverlapAtlas</div>
<h1>Similar folders</h1><p class="summary">{len(matches)} pairs · {file_count} files scanned · {html.escape(datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'))}<br>Roots: {root_text}</p>
<p>Scores compare distinct SHA-256 file contents: shared ÷ union. Folder names and paths do not affect the score. This report is read-only; review every file before making changes.</p>
{warning}<div class="toolbar"><input id="search" type="search" placeholder="Filter folder names" aria-label="Filter folder names"><span id="visible"></span></div>
<div id="pairs">{body}</div></main><script>const input=document.getElementById('search'),cards=[...document.querySelectorAll('.pair')],visible=document.getElementById('visible');function filter(){{let n=0;for(const card of cards){{const show=card.dataset.names.includes(input.value.toLowerCase());card.hidden=!show;if(show)n++}}visible.textContent=n+' visible'}}input.addEventListener('input',filter);filter();</script></body></html>"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="+", type=Path, help="One or more directories to scan")
    parser.add_argument("--output", type=Path, default=Path("overlapatlas-report.html"), help="HTML report path")
    parser.add_argument("--min-shared", type=int, default=2, help="Minimum distinct matching file contents (default: 2)")
    parser.add_argument("--min-score", type=float, default=0.2, help="Minimum Jaccard similarity, 0 to 1 (default: 0.2)")
    parser.add_argument("--limit", type=int, default=100, help="Maximum pairs to report (default: 100)")
    parser.add_argument("--exclude", action="append", default=[], help="Directory name to skip; can be repeated")
    args = parser.parse_args(argv)
    if args.min_shared < 1 or not 0 <= args.min_score <= 1 or args.limit < 1:
        parser.error("--min-shared and --limit must be positive; --min-score must be from 0 to 1")
    roots = [root.expanduser().resolve() for root in args.roots]
    if any(not root.is_dir() for root in roots):
        parser.error("every root must be an existing directory")
    if len(set(roots)) != len(roots):
        parser.error("scan roots must be distinct")
    output = args.output.expanduser().resolve()
    if any(output == root or root in output.parents for root in roots):
        parser.error("write the report outside the scanned roots so it cannot affect a later scan")
    folders, file_count, errors = scan(roots, DEFAULT_EXCLUDES | set(args.exclude))
    matches = compare(folders, args.min_shared, args.min_score, args.limit)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render(matches, roots, file_count, errors), encoding="utf-8")
    print(f"Scanned {file_count} files; found {len(matches)} folder pairs; wrote {output}")
    if errors:
        print(f"Warning: {len(errors)} files or directories could not be scanned; see the report.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
