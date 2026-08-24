from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


selector = load_module("select_topic_idea", SKILL_DIR / "scripts" / "select_topic_idea.py")
recorder = load_module("record_article_state", SKILL_DIR / "scripts" / "record_article_state.py")


class TopicIdeaLibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.library = json.loads((SKILL_DIR / "references" / "topic-idea-library.json").read_text(encoding="utf-8"))

    def test_catalog_has_all_188_compact_profiles(self) -> None:
        articles = self.library["articles"]
        self.assertEqual(len(articles), 188)
        self.assertEqual(self.library["source"]["observedPublicPostCount"], 188)
        self.assertEqual(len({article["id"] for article in articles}), 188)
        self.assertEqual(len({article["sourceUrl"] for article in articles}), 188)
        for article in articles:
            self.assertTrue(article["sourceFactsBlocked"])
            self.assertNotIn("analysisText", article)
            self.assertNotIn("body", article)
            self.assertTrue(article["answerAgenda"])
            self.assertTrue(article["titlePatternId"])

    def test_selector_avoids_recent_dimensions_and_returns_registered_master(self) -> None:
        state = {
            "maxEntries": 3,
            "entries": [
                {
                    "ideaType": "price-mechanism",
                    "titlePatternId": "keyword-specific-promise",
                    "ideaReferenceUrl": self.library["articles"][0]["sourceUrl"],
                    "writingMasterId": "price-reader-objections-01",
                }
            ],
        }
        chosen = selector.select_ideas(self.library, state, "광주 휴대폰 매장", count=3, seed="test-seed")
        self.assertEqual(len(chosen), 3)
        self.assertEqual(len({item["ideaReferenceUrl"] for item in chosen}), 3)
        self.assertNotIn(self.library["articles"][0]["sourceUrl"], {item["ideaReferenceUrl"] for item in chosen})
        self.assertTrue(all(item["writingMasterId"] in self.library["writingMasterRegistry"] for item in chosen))
        self.assertTrue(all("never transfer facts" in item["factPolicy"] for item in chosen))

        five = selector.select_ideas(self.library, state, "광주 휴대폰 매장", count=5, seed="test-seed")
        self.assertEqual(len({item["ideaReferenceId"] for item in five}), 5)

    def test_selector_uses_changed_keyword_even_when_history_is_unchanged(self) -> None:
        state = {"maxEntries": 3, "entries": []}
        keywords = [
            "광주 휴대폰 계약",
            "광주 휴대폰 견적",
            "광주 휴대폰 요금제",
            "광주 휴대폰 기기변경",
            "광주 휴대폰 번호이동",
        ]

        selected_ids = {
            selector.select_ideas(self.library, state, keyword, seed="2026-08-24")[0]["ideaReferenceId"]
            for keyword in keywords
        }

        self.assertGreaterEqual(len(selected_ids), 4)

    def test_state_recorder_keeps_newest_three(self) -> None:
        state = {
            "maxEntries": 3,
            "entries": [{"title": f"old-{index}", "ideaReferenceUrl": f"u-{index}", "type": f"m-{index}"} for index in range(3)],
        }
        entry = {
            "title": "new",
            "mainKeyword": "광주 휴대폰 매장",
            "ideaReferenceId": "sungji-test",
            "ideaReferenceTitle": "source",
            "ideaReferenceUrl": "new-url",
            "ideaType": "fraud-prevention",
            "titlePatternId": "keyword-warning-loss",
            "writingMasterId": "warning-seller-lines-01",
            "writingReferenceUrl": "writing-url",
            "writtenAt": "2026-08-08",
        }
        updated = recorder.record(state, entry)
        self.assertEqual(len(updated["entries"]), 3)
        self.assertEqual(updated["entries"][0]["title"], "new")
        self.assertNotIn("old-2", {item["title"] for item in updated["entries"]})

    def test_state_recorder_keeps_only_non_reversible_content_signature(self) -> None:
        raw = "# 새 제목\n\n" + "\n\n".join(
            [
                "광주 휴대폰 계약을 앞둔 고객에게 할부원금부터 설명하는 문단입니다.",
                "계약서에서 할부 개월 수와 월 기기 할부금을 나누어 확인하는 문단입니다.",
                "요금제와 부가서비스는 기기 대금과 다른 항목이라는 점을 설명하는 문단입니다.",
                "말로 들은 조건이 신청서에 적혔는지 마지막으로 확인하는 문단입니다.",
            ]
        )
        entry = {
            "title": "새 제목",
            "mainKeyword": "광주 휴대폰 계약",
            "ideaReferenceUrl": "idea-url",
            "writingMasterId": "master-id",
            "contentSignature": recorder.article_content_signature(raw, "광주 휴대폰 계약"),
        }

        updated = recorder.record({"maxEntries": 3, "entries": []}, entry)
        stored = updated["entries"][0]

        self.assertIn("normalizedBodyHash", stored["contentSignature"])
        self.assertNotIn("body", stored)
        self.assertNotIn("articleText", stored)
        self.assertNotIn("할부원금부터 설명", json.dumps(stored, ensure_ascii=False))

    def test_record_article_state_cli_requires_article_and_writes_signature(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            article_path = temp_root / "article.md"
            state_path = temp_root / "recent-articles.json"
            article_path.write_text(
                "# 새 제목\n\n광주 휴대폰 계약을 앞둔 고객에게 할부원금과 계약서를 설명하는 충분히 긴 문단입니다.\n\n"
                "요금제와 부가서비스를 구분하고 말로 들은 조건이 서류에 적혔는지 확인하는 문단입니다.",
                encoding="utf-8",
            )
            command = [
                sys.executable,
                str(SKILL_DIR / "scripts" / "record_article_state.py"),
                "--state",
                str(state_path),
                "--article-file",
                str(article_path),
                "--title",
                "새 제목",
                "--keyword",
                "광주 휴대폰 계약",
                "--idea-reference-id",
                "idea-id",
                "--idea-reference-title",
                "아이디어 제목",
                "--idea-reference-url",
                "https://example.com/idea",
                "--idea-type",
                "fraud-prevention",
                "--title-pattern-id",
                "keyword-warning-loss",
                "--writing-master-id",
                "warning-seller-lines-01",
                "--writing-reference-url",
                "https://example.com/master",
            ]

            completed = subprocess.run(command, check=False, capture_output=True, text=True)
            stored = json.loads(state_path.read_text(encoding="utf-8"))["entries"][0]

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertGreater(stored["contentSignature"]["normalizedLength"], 0)
        self.assertNotIn("body", stored)


if __name__ == "__main__":
    unittest.main()
