#!/usr/bin/env python3
"""Record one completed article and retain only the newest three records."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
import sys


SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_STATE = SKILL_DIR / "state" / "recent-articles.json"
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from validate_article import article_content_signature  # noqa: E402


def record(state: dict[str, object], entry: dict[str, object]) -> dict[str, object]:
    max_entries = int(state.get("maxEntries", 3))
    current = state.get("entries", [])
    entries = [item for item in current if isinstance(item, dict)] if isinstance(current, list) else []
    identity = (entry["title"], entry["ideaReferenceUrl"], entry["writingMasterId"])
    entries = [
        item
        for item in entries
        if (str(item.get("title")), str(item.get("ideaReferenceUrl")), str(item.get("writingMasterId") or item.get("type")))
        != identity
    ]
    entries.insert(0, entry)
    return {"maxEntries": max_entries, "entries": entries[:max_entries]}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--article-file", type=Path, required=True, help="검증을 통과한 원고 파일")
    parser.add_argument("--title", required=True)
    parser.add_argument("--keyword", required=True)
    parser.add_argument("--idea-reference-id", required=True)
    parser.add_argument("--idea-reference-title", required=True)
    parser.add_argument("--idea-reference-url", required=True)
    parser.add_argument("--idea-type", required=True)
    parser.add_argument("--title-pattern-id", required=True)
    parser.add_argument("--writing-master-id", required=True)
    parser.add_argument("--writing-reference-url", required=True)
    parser.add_argument("--written-at", default=date.today().isoformat())
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        state = json.loads(args.state.read_text(encoding="utf-8")) if args.state.exists() else {"maxEntries": 3, "entries": []}
        raw_article = args.article_file.read_text(encoding="utf-8")
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SystemExit(f"원고 또는 최근 발행 이력을 읽을 수 없습니다: {exc}")
    content_signature = article_content_signature(raw_article, args.keyword)
    if not content_signature.get("normalizedLength"):
        raise SystemExit("본문 지문을 만들 수 없어 최근 발행 이력을 기록하지 않았습니다.")
    entry = {
        "title": args.title.strip(),
        "mainKeyword": args.keyword.strip(),
        "ideaReferenceId": args.idea_reference_id,
        "ideaReferenceTitle": args.idea_reference_title,
        "ideaReferenceUrl": args.idea_reference_url,
        "ideaType": args.idea_type,
        "titlePatternId": args.title_pattern_id,
        "writingMasterId": args.writing_master_id,
        "writingReferenceUrl": args.writing_reference_url,
        "writtenAt": args.written_at,
        "contentSignature": content_signature,
    }
    updated = record(state, entry)
    args.state.parent.mkdir(parents=True, exist_ok=True)
    args.state.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(updated, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
