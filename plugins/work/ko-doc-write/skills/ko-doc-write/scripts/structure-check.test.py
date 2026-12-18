"""Run with python3 structure-check.test.py. No network or user files required."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("structure-check.py")


class DocumentReview(unittest.TestCase):
    def review(self, source):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "테스트 문서.md")
            path.write_text(source, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(path)],
                capture_output=True, text=True, check=True, encoding="utf-8",
            )
            self.assertEqual(path.read_text(encoding="utf-8"), source)
            return result.stdout

    def test_positions_and_grouping(self):
        output = self.review(
            "---\ntitle: API 를\n---\n# 접근 권한\n\nAPI 를 호출합니다.\n"
            "`user_id` 를 확인하세요.\n**저장** 을 누르세요.\n"
            "설정 변경 작업을 진행합니다.\n여러 절차를 통한 검토를 통해 정합니다.\n"
            "적용 예정인 변경을 완료했습니다.\n"
        )
        self.assertIn("조사 앞 공백 (6행, 7행, 8행)", output)
        self.assertIn("이어진 명사 (9행)", output)
        self.assertIn("겹친 수식 (10행)", output)
        self.assertIn("시점과 확신 (11행)", output)

    def test_protected_and_clean_text(self):
        output = self.review(
            "# 설정 저장\n\n**저장**을 누르세요. API를 호출합니다.\n"
            "API 이름을 입력하세요. 개발 환경에 적용했습니다. 운영 일정은 검토 중입니다.\n"
            "> API 를\n“작업 완료 여부를”\n`API 를`\n    API 를\n"
            "~~~text\nAPI 를\n~~~\n````md\n```\nAPI 를\n```\n````\n"
            "다음 달에 적용할 예정입니다. 검토를 완료했습니다.\n"
            "설정에 따라 결과가 달라질 수 있습니다.\n"
            "```\nAPI 를\n"
        )
        self.assertNotIn("표현 검토", output)

    def test_existing_checks_after_fences(self):
        output = self.review("# 제목\n~~~\n#### 코드\n~~~\n#### 결과\nAPI 를 확인합니다.\n")
        self.assertIn("5행 H4", output)
        self.assertIn("조사 앞 공백 (6행)", output)
        self.assertNotIn("3행 H4", output)
        self.assertIn("개요 단락", output)

    def test_inline_backticks_do_not_hide_following_text(self):
        output = self.review("```cmd```를 실행합니다.\n#### 결과\nAPI 를 호출합니다.\n")
        self.assertIn("2행 H4", output)
        self.assertIn("조사 앞 공백 (3행)", output)

    def test_link_label_and_particle_spacing(self):
        output = self.review(
            "[API](https://example.org)를 호출합니다.\n"
            "[GitHub](../repo)에서 확인합니다.\n"
            "[API](https://example.org) 를 호출합니다.\n"
            "[GitHub](../repo) 에서 확인합니다.\n"
        )
        self.assertIn("조사 앞 공백 (3행, 4행)", output)

    def test_output_is_bounded(self):
        output = self.review("ExampleEmail 에 보냅니다.\n" * 10)
        self.assertIn("외 2곳", output)
        self.assertNotIn("ExampleEmail", output)


if __name__ == "__main__":
    unittest.main()
