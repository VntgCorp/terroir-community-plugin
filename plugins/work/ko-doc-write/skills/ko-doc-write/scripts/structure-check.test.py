"""Run with python3 structure-check.test.py. No network or user files required."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("structure-check.py")


class DocumentReview(unittest.TestCase):
    def review(self, source, ext="md", style="default"):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, f"테스트 문서.{ext}")
            path.write_text(source, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(path)],
                capture_output=True, text=True, check=True, encoding="utf-8",
                env={**os.environ, "KO_DOC_WRITE_STYLE": style},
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

    def test_html_copy(self):
        result = self.review(
            '<h2>바뀐 것 전후</h2>\n'
            '<p><strong>PR</strong>&nbsp;을 검토합니다.</p>\n'
            '<details><summary>일정</summary>12/22 에 배포합니다.</details>\n'
            '<button aria-label="90% 가 기준">확인</button>\n'
            '<table><tr><td>화면의 부품</td><td>CI가 죽을 때</td></tr></table>\n'
            '<div><span>스프린트 전체</span><span>들어감</span></div>\n'
            '<p>설정 값 파일 이전을 <em>설계해 본 뒤 하지 않기로</em> 했습니다.</p>',
            "html")
        self.assertIn("조사 앞 공백 (2행, 3행, 4행)", result)
        self.assertIn("기술 용어 (5행)", result)
        self.assertIn("기술 동작 (5행)", result)
        self.assertIn("업무 제목과 지표 (1행, 6행)", result)
        self.assertIn("결정과 구현 (7행)", result)
        self.assertNotIn("개요 단락", result)

    def test_protected_html(self):
        result = self.review(
            '<style>/* PR 을 */</style><script>const x="CI 가";</script>\n'
            '<!-- PR 을 --><pre>CI 가</pre><code>CI 가</code><q>PR 을</q>\n'
            '<blockquote><p>화면의 부품</p></blockquote><template>PR 을</template>\n'
            '<p>“CI 가”와 ‘PR 을’은 잘못된 예입니다.</p>'
            '<p><b>PR</b>을 검토합니다. <code>main</code>의 설정입니다.</p>'
            '<p>장비 부품을 교체했습니다. CI가 실패했습니다.</p>'
            '<p>이월 티켓 0건</p><p>12/22에 배포했고 사용률은 90%가 됐습니다.</p>',
            'htm')
        self.assertNotIn("표현 검토", result)

    def test_technical_context(self):
        result = self.review(
            "환경마다 자기 브랜치의 설정 파일 읽기\n러너를 63일 안에 올리지 않으면\n"
            "추정대로 하면 어디까지 들어가나\n먼저 할 순서로 쌓았습니다.\n"
            "CI가 메모리 부족으로 종료됐습니다.\nPR을 올리고 러너를 업데이트합니다.\n"
            "다음 스프린트 예상 작업 범위\n개발 환경에서는 develop 브랜치의 파일을 읽습니다.")
        self.assertIn("기술 용어 (1행)", result)
        self.assertIn("기술 동작 (2행)", result)
        self.assertIn("업무 제목과 지표 (3행, 4행)", result)
        self.assertNotRegex(result, r"[5-8]행")

    def test_development_and_deployment(self):
        result = self.review(
            "기능을 시작한 날 운영까지 반영함\n"
            "개발을 시작한 날 운영 환경에 배포했습니다.\n"
            "버그를 수정한 뒤 테스트를 완료했습니다.")
        self.assertIn("개발과 배포 (1행)", result)
        self.assertNotRegex(result, r"[23]행")

    def test_numeric_and_code_boundaries(self):
        result = self.review(
            "<div>12/22 에 <code>main</code> 을 확인합니다.</div>\n"
            "<p><strong>75%</strong> · 90% 가 기준입니다.</p>\n"
            "<p>CI</p><p>가</p><p>GitHub 이름</p>\n"
            "<p>사용량은 90%가 맞습니다.</p>\n"
            "<p>\n   <a href='/doc'>GitHub</a> 에서 확인하세요.</p>",
            "HTML")
        self.assertIn("조사 앞 공백 (1행, 2행, 6행)", result)

    def test_total_and_subset(self):
        output = self.review(
            "5건을 검토했습니다.\n그중 2건은 이월했습니다.\n"
            "그 중에서도 검색이 문제였습니다.\n목록을 보니 그중에는 오류도 있었습니다.\n")
        self.assertIn("전체와 일부 (2행, 3행)", output)

    def test_style_is_optional(self):
        sample = "그중 하나는 제가 맡을게요.\n목록을 보니 그중에는 오류도 있었습니다.\n"
        self.assertNotIn("전체와 일부", self.review(sample))
        self.assertIn("전체와 일부 (1행, 2행)", self.review(sample, style="concise"))
        self.assertNotIn("전체와 일부", self.review(
            "“그중 하나”\n> 그중 2건\n`그중`\n그 중간에서\n", style="concise"))

    def test_similar_sentence_patterns(self):
        output = self.review(
            "티켓 **23건**을 검토했습니다.\n이 중 4건을 보류했습니다.\n"
            "사진 20장을 골랐어요. 그 가운데 7장을 인쇄했어요.\n"
            "18건을 완료했습니다.\n\n이 중 2건은 예시입니다.\n")
        self.assertIn("전체와 일부 (2행, 3행)", output)

    def test_quoted_or_unrelated(self):
        output = self.review(
            "‘그중’과 “그 중”과 '그중'과 「그중」과 『그중』\n"
            "> 그중 1건\n~~~\n그중 2건\n~~~\n`그중`\n"
            "그 중간에 있는 파일과 그 중국어 문서\n이 중 2개를 선택하세요.\n"
            "계정 7개가 있습니다.\n가운데 숫자는 3입니다.\n")
        self.assertNotIn("전체와 일부", output)

    def test_joined_counts(self):
        output = self.review(
            "문의 8건을 받았고, 이 중 4건에 답했습니다.\n"
            "요청 11건을 검토했으며 그 가운데 2건을 반려했습니다.\n"
            "파일 6개를 확인했고\n그중 1개를 삭제했습니다.\n"
            "검토한 요청 11건 중 2건을 반려했습니다.\n"
            "계정 5개를 만들었고 이중 인증은 1개만 설정했습니다.\n"
            "보내 주신 내용을 읽었고 그중 하나를 골랐습니다.\n")
        self.assertIn("전체와 일부 (1행, 2행, 4행)", output)

    def test_preview_and_references(self):
        output = self.review(
            "이 절에서는 내보내기 방법을 살펴보겠습니다.\n"
            "제2절에서는 적용 범위를 설명합니다.\n"
            "이 절에서 정의한 용어는 부록에서도 사용합니다.\n"
            "‘이 절에서는 정책을 설명합니다.’\n"
            "『이 절에서는 용어를 설명합니다.』\n"
            "'이 절에서는 조건을 설명합니다.'\n")
        self.assertIn("내용 예고 (1행)", output)

    def test_count_then_breakdown(self):
        output = self.review(
            "접수한 안건은 12건으로 이 중 5건은 보류했습니다.\n"
            "총 10명이고 이 가운데 2명이 처음 왔습니다.\n"
            "10명 중 2명은 신규 회원입니다.\n"
            "계정 5개에 순서대로 이중 인증을 설정합니다.\n"
            "문의가 4건이고 이 중간에 답변을 달았습니다.\n")
        self.assertIn("전체와 일부 (1행, 2행)", output)

    def test_joined_and_preview_html(self):
        output = self.review(
            "<p>신청을 8건 받았고 이 중 <b>2건</b>을 승인했습니다.</p>\n"
            "<p>이 절에서는 <i>설정</i>을 설명합니다.</p>\n"
            "<blockquote>이 절에서는 결과를 설명합니다.</blockquote>", "html")
        self.assertIn("전체와 일부 (1행)", output)
        self.assertIn("내용 예고 (2행)", output)

    def test_subset_in_html(self):
        output = self.review(
            "<p>항목을 검토했습니다. 그<strong>중</strong> 2건입니다.</p>\n"
            "<q>그중 한 명</q><code>그중</code><script>그중</script>\n"
            "<p>기록이 5건입니다.</p>\n<p>이 가운데 2건입니다.</p>", "html")
        self.assertIn("전체와 일부 (1행, 4행)", output)

    def test_metric_summary_with_scope(self):
        text = (
            "작업 3건에서 잰 항목 6개 중 4개가 좋아졌고 2개가 나빠졌습니다.\n"
            "지표 8개를 비교했습니다.\n"
            "**7개는 개선되고** 1개는 악화됐습니다.\n"
            "검사 항목 8개 중 7개에 답했습니다.\n"
            "지표 8개 · 개선 7개 · 악화 1개\n"
            "지표 8개를 비교했습니다.\n\n"
            "3개는 좋아지고 1개는 나빠졌습니다.\n"
            "“항목 6개 중 4개가 좋아졌고 2개가 나빠졌습니다.”\n"
            "설문 자료는 질문과 답변 8쌍입니다.\n")
        self.assertIn("지표 나열 (1행, 3행)", self.review(text))

    def test_metric_summary_in_caption_and_note(self):
        output = self.review(
            "<figcaption>지표 8개 중 <b>7개가</b> 개선되고 1개는 악화됐습니다.</figcaption>\n"
            "<p><small>항목 6개 중 4개가 좋아졌고 2개가 나빠졌습니다.</small></p>\n"
            "<code>지표 6개 중 4개가 좋아졌고 2개가 나빠졌습니다.</code>", "html")
        self.assertIn("지표 나열 (1행, 2행)", output)

    def test_chart_label_and_examples(self):
        text = (
            "<h3>한 달을 어디에 썼나 <small>일할 수 있던 17일</small></h3>\n"
            "<h3>업무별 소요 시간 <small>업무일 17일 기준</small></h3>\n"
            "<p>문장 예시 5쌍을 확인해 보세요.</p>\n"
            "<p>수정 전후 예문 5쌍입니다.</p>\n"
            "<p>질문과 답변 5쌍으로 평가했습니다.</p>\n"
            "<p>예문 5개를 원본과 비교해 보세요.</p>\n"
            "<p>“수정 전후 예시 5쌍”</p>\n"
            "<h3>업무 시간 <small>일할 수 있었던 8.5일 기준</small></h3>\n")
        output = self.review(text, "html")
        self.assertIn("업무 제목과 지표 (1행, 8행)", output)
        self.assertIn("비교 자료 소개 (3행, 4행)", output)

    def test_duplicate_label(self):
        output = self.review(
            "제안: 두 팀이 함께 시험해 볼 것을 제안합니다.\n"
            "- **요청**: 신청서 검토를 요청드립니다.\n"
            "안내: 점검은 오후 3시에 끝납니다.\n"
            "제안: 초안을 검토한 뒤 결과를 안내합니다.\n"
            "“요청: 설치를 요청드립니다.”\n")
        self.assertIn("겹친 안내 (1행, 2행)", output)

    def test_specific_introductions(self):
        out = self.review(
            "이 글에서는 회의 결과를 안내합니다.\n"
            "현재까지 확인된 사실은 다음과 같습니다.\n"
            "이 문서를 읽으면 로그인 방법을 알 수 있습니다.\n"
            "개선안을 두 축으로 나눴습니다.\n"
            "이 문서에서 말하는 시간은 모두 한국 표준시입니다.\n"
            "가로축과 세로축의 단위는 같습니다.\n"
            "반죽을 틀에 붓습니다.\n"
            "> 협업의 틀을 마련했습니다.\n")
        self.assertIn("반복 도입 (1행, 2행, 3행)", out)
        self.assertIn("추상적인 분류 (4행)", out)

    def test_output_is_bounded(self):
        output = self.review("ExampleEmail 에 보냅니다.\n" * 10)
        self.assertIn("외 2곳", output)
        self.assertNotIn("ExampleEmail", output)


if __name__ == "__main__":
    unittest.main()
