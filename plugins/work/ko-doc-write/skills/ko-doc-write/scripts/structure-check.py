#!/usr/bin/env python3
"""마크다운의 구조와 표현, HTML의 문구를 점검한다. 구조 검사는 토스 테크니컬 라이팅 가이드를 참고했다.

판정이 아니라 목록이다. 나온 항목을 보고 사람이 고칠지 정한다.

사용: python3 structure-check.py <문서.md 또는 보고서.html> [...]
"""
import os
import re
import sys
from html.parser import HTMLParser

# 독자가 풀어 쓰지 않아도 아는 약어. 이것 말고는 첫 등장 때 괄호로 풀어 썼는지 본다.
KNOWN_ABBR = {
    "API", "URL", "URI", "HTTP", "HTTPS", "JSON", "YAML", "HTML", "CSS", "SQL", "CLI", "UI",
    "ID", "IP", "DNS", "TLS", "SSL", "SSH", "OS", "CPU", "GPU", "PR", "CI", "CD", "GCP",
    "AWS", "GKE", "IAM", "SDK", "OK", "MB", "GB", "KB", "TB", "PDF", "PNG", "SVG", "MCP",
    "AI", "LLM", "FAQ", "README", "TODO", "UTC", "KST", "UUID", "JWT", "OIDC", "OAuth",
    "REST", "RBAC", "PVC", "PV", "VM", "LB", "DB", "ADR", "SHA", "QA",
    # 약어가 아니라 이름인 것 — 환경 이름 · git 참조
    "DEV", "PROD", "LAB", "STG", "STAGING", "HEAD",
}
# 대문자로 쓰지만 약어가 아닌 것 — HTTP 메서드 · 설정 값
NOT_ABBR = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "ON", "OFF", "DENY", "ALLOW", "TRUE", "FALSE", "NULL", "NONE", "ALL", "AND", "OR", "NOT"}
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def strip_code(text):
    """코드 블록은 행 번호를 보존하며 비운다. 닫히지 않은 블록도 처리한다."""
    fence = None
    out = []
    for line in text.splitlines(keepends=True):
        if fence:
            if fence.fullmatch(line.rstrip("\r\n")):
                fence = None
        else:
            opening = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
            # 백틱 울타리의 정보 문자열에는 백틱이 올 수 없다.
            if not opening or (opening[1][0] == "`" and "`" in line[opening.end():]):
                out.append(line)
                continue
            marker = opening.group(1)
            fence = re.compile(r" {0,3}" + marker[0] + "{%d,}" % len(marker) + r"[ \t]*")
        out.append("\n")
    return "".join(out)


def plain(title):
    title = re.sub(r"`([^`]*)`", r"\1", title)
    title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)
    return re.sub(r"[*_]", "", title).strip()


class HTMLCopy(HTMLParser):
    """정적 HTML에서 검토할 문구와 시작 행 번호만 수집한다."""
    skip = {"script", "style", "template", "pre", "blockquote", "q", "textarea", "noscript"}
    blocks = set((
        "article aside br div dl dt dd header footer h1 h2 h3 h4 h5 h6 li p section "
        "table td th tr details summary button nav figure figcaption text title"
    ).split())

    def __init__(self):
        super().__init__()
        self.chunks = []
        self.ignored = []
        self.parts = []

    def flush(self):
        if self.parts:
            line = self.parts[0][0]
            self.chunks.append((line, " ".join("".join(t for _, t in self.parts).split())))
            self.parts.clear()

    def handle_starttag(self, tag, attrs):
        if self.ignored:
            if tag in self.skip or tag == "code":
                self.ignored.append(tag)
            return
        if tag in self.blocks or tag in self.skip:
            self.flush()
        if tag in self.skip or tag == "code":
            if tag == "code":
                self.parts.append((self.getpos()[0], "`code`"))
            self.ignored.append(tag)
            return
        for key, value in attrs:
            if key in {"alt", "aria-label", "placeholder", "title"} and value:
                self.chunks.append((self.getpos()[0], value))

    def handle_endtag(self, tag):
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
        elif tag in self.blocks:
            self.flush()

    def handle_data(self, text):
        if not self.ignored and (self.parts or text.strip()):
            offset = 0 if self.parts else text[:len(text) - len(text.lstrip())].count("\n")
            self.parts.append((self.getpos()[0] + offset, text))


def html_notes(text):
    parser = HTMLCopy()
    parser.feed(text)
    parser.close()
    parser.flush()
    return wording_notes(parser.chunks)


def check(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if str(path).lower().endswith((".html", ".htm")):
        return html_notes(text)
    # front matter 는 줄 수만큼 빈 줄로 바꾼다. 지우면 뒤의 행 번호가 그만큼 어긋난다
    text = re.sub(r"^---\n.*?\n---\n", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    text = strip_code(text)
    lines = text.splitlines()
    heads = []
    for no, line in enumerate(lines, 1):
        m = HEADING.match(line)
        if m:
            heads.append((no, len(m.group(1)), plain(m.group(2))))

    out = []

    # 한 페이지에서 하나만 다루기
    h1 = [h for h in heads if h[1] == 1]
    if len(h1) > 1:
        out.append(f"H1 이 {len(h1)}개입니다 — 한 페이지에 주제가 둘 이상인지 봅니다")
    deep = [h for h in heads if h[1] >= 4]
    for no, lv, t in deep:
        out.append(f"{no}행 H{lv} 「{t}」 — 제목이 4단계까지 내려갔습니다. 하위 개념을 별도 문서로 나눌지 봅니다")

    # 개요 빠트리지 않기 — 첫 제목 바로 아래에 본문 단락이 있는가
    if heads:
        first = heads[0][0]
        nxt = next((h[0] for h in heads[1:]), len(lines) + 1)
        body = [l for l in lines[first:nxt - 1] if l.strip() and not l.lstrip().startswith(("|", ">", "<"))]
        if not body:
            out.append(f"{first}행 첫 제목 아래 개요 단락이 없습니다 — 독자가 찾는 답이나 첫 단계가 바로 보이는지 확인합니다")

    # 효과적인 제목 쓰기
    for no, lv, t in heads:
        # 한글이 없는 제목은 파일 경로·식별자다. 길이를 줄일 수 없으니 세지 않는다
        if len(t) > 30 and re.search(r"[가-힣]", t):
            out.append(f"{no}행 제목 {len(t)}자 「{t}」 — 30자 이내로 줄입니다")
        if t.endswith(("?", "!")):
            out.append(f"{no}행 제목 「{t}」 — 물음표·느낌표 대신 평서문으로 씁니다")

    # 같은 수준 제목의 형태 — '~하기' 와 명사구가 섞였는가
    by_level = {}
    for no, lv, t in heads:
        if lv >= 2:
            by_level.setdefault(lv, []).append((no, t))
    for lv, items in by_level.items():
        if len(items) < 3:
            continue
        hagi = [i for i in items if re.search(r"하기$|기$", i[1])]
        if 0 < len(hagi) < len(items):
            rest = [t for _, t in items if (_, t) not in hagi]
            out.append(
                f"H{lv} {len(items)}개 중 {len(hagi)}개만 「~하기」 형태입니다 — 한 형태로 맞출지 봅니다 "
                f"(나머지: {', '.join(rest[:5])})"
            )

    # 약어는 먼저 풀어쓴 뒤 사용하기
    body = re.sub(r"`[^`\n]*`", " ", text)
    body = re.sub(r"\]\([^)]*\)", "]", body)
    seen, missing = set(), []
    for m in re.finditer(r"(?<![A-Za-z0-9_.-])([A-Z][A-Z0-9]{1,4}s?)(?![A-Za-z0-9_-])", body):
        abbr = m.group(1)[:-1] if m.group(1).endswith("s") else m.group(1)
        # 숫자가 섞이면 약어가 아니라 코드다 (E001 · S3 · H4). 여섯 글자 이상은 enum 값·상수명이다
        if abbr in seen or abbr in KNOWN_ABBR or abbr in NOT_ABBR or len(abbr) < 2 or re.search(r"\d", abbr):
            continue
        seen.add(abbr)
        after = body[m.end():m.end() + 2]
        before = body[max(0, m.start() - 60):m.start()]
        if after.startswith("(") or re.search(r"\([^)]*$", before):
            continue
        missing.append(f"{abbr}({body.count(chr(10), 0, m.start()) + 1}행)")
    if missing:
        out.append(
            f"처음 나온 자리에서 풀어 쓰지 않은 약어 {len(missing)}개 — {', '.join(missing)}. "
            "독자가 모를 약어만 골라 괄호로 풀어 씁니다"
        )

    out += long_sentences(lines)
    out += wording_notes(enumerate(lines, 1))
    return out


# 한 문장 어절 수 상한. 벤더 문서 9개의 본문 문장 2,586개를 재 보니 25어절을 넘는 문장이
# 0~2%(MDN 만 7%)였고 사내 문서 3묶음은 3.0~4.7%였다. 중앙값은 양쪽 다 9~11어절이라
# 차이는 꼬리에서 난다 (2026-11-03, ko-style/sources.md 「문장 길이 실측」).
LONG_SENTENCE = 25


def long_sentences(lines):
    """본문 단락·목록 항목에서 LONG_SENTENCE 어절을 넘는 문장을 행 번호와 함께 낸다."""
    blocks, buf, start = [], [], 0
    for no, line in enumerate(lines, 1):
        s = line.strip()
        item = re.match(r"^([-*+]|\d+\.)\s+", s)
        if not s or s.startswith(("#", "|", ">", "<", "---")) or item:
            if buf:
                blocks.append((start, " ".join(buf)))
            buf = []
            if item:
                buf, start = [s[item.end():]], no
            continue
        if not buf:
            start = no
        buf.append(s)
    if buf:
        blocks.append((start, " ".join(buf)))

    found = []
    for no, block in blocks:
        block = re.sub(r"`[^`]*`", "X", block)
        block = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", block)
        block = re.sub(r"\*\*|__", "", block)  # 강조 기호가 마침표 뒤에 붙으면 문장이 안 나뉜다
        # 문장 끝 — 「…다.」 「…다(예시).」 「…다」.」 뒤에서 나눈다
        block = re.sub(r"([다요죠](?:\([^)]*\))?[)」]?)[.!?](?:\s+|$)", "\\1\n", block)
        for sent in block.split("\n"):
            # · → — 같은 기호만 있는 토막은 어절로 세지 않는다
            words = [w for w in sent.split() if re.search(r"[가-힣A-Za-z0-9]", w)]
            if len(words) > LONG_SENTENCE and re.search(r"[가-힣]", sent):
                found.append(f"{no}행({len(words)}어절) 「{' '.join(words[:6])} …」")
    if not found:
        return []
    return [
        f"{LONG_SENTENCE}어절을 넘는 문장 {len(found)}개 — {', '.join(found[:10])}"
        + (f" 외 {len(found) - 10}개" if len(found) > 10 else "")
        + ". 생각이 둘이면 두 문장으로 나눕니다"
    ]


# 자동으로 바꾸지 않는다. 원문에 계정명이나 주소가 있어도 행 번호만 출력한다.
WORDING = [
    (r"^\s*(?:[-*]\s+)?(?:\*\*|__)?(제안|요청|안내)(?:\*\*|__)?\s*[:：]\s*"
     r"[^.!?]{1,90}\1(?:합니다|드립니다|드려요|해요)",
     "겹친 안내", "제목과 문장 끝에 같은 말이 나오면 한 번만 남깁니다. 요청이나 제안의 뜻은 유지합니다."),
    (r"(?:예시|예문)\s*\d+\s*쌍[^.?!]{0,45}(?:비교해|확인해|확인하|모아|담았|살펴)"
     r"|(?:수정|변경|교정) 전후[^.?!]{0,25}(?:예시|예문)\s*\d+\s*쌍",
     "비교 자료 소개", "공유글이라면 무엇이 어떻게 바뀌었는지 적습니다. 실험 표본과 지정된 단위는 그대로 둡니다."),
    (r"(?:^|[.!?]\s+)(?:이 (?:글을|문서를) 읽으면 [^.!?]{1,75}(?:수 있습니다|됩니다)"
     r"|이 (?:글|문서)에서(?:는)? [^.!?]{1,75}(?:안내|소개|설명)합니다"
     r"|(?:현재까지 )?확인된 (?:사실|내용)은 다음과 같습니다)",
     "반복 도입", "뒤의 문장이 같은 내용을 설명한다면 예고를 덜고 실제 상황이나 사용자가 할 일부터 씁니다."),
    (r"(?:\d+|두|세|네)\s*(?:가지\s*)?축(?:을 중심으로|으로 (?:나누|나눠|나뉘|나눴|정리))"
     r"|(?:협업|소통|업무|논의)의 틀을 (?:잡|마련)",
     "추상적인 분류", "구분할 일이나 바뀐 절차를 이름으로 적습니다. 도표의 축과 실제 양식은 그대로 둡니다."),
    (r"(?:^|[.!?]\s+)(?:이|이번|다음)\s+절에서(?:는)?\s+[^.?!]{1,70}"
     r"(?:(?:살펴보|알아보|설명하|소개하|다루)(?:겠습니다|도록 하겠습니다)|살펴봅니다|알아봅니다|설명합니다|소개합니다|다룹니다)",
     "내용 예고", "바로 뒤에 같은 내용이 나오면 첫 단계나 결과부터 적습니다. 정식 번호와 참조는 유지합니다."),
    (r"(?:화면|프론트엔드|UI)(?:의|에서 쓰던|에서 사용하던)? +부품|(?:환경마다|환경별로) +자기 +브랜치",
     "기술 용어", "화면 구성 요소라면 컴포넌트로 쓰고 환경별 브랜치는 실제 이름을 확인합니다."),
    (r"(?:기능|화면|버그|오류)[을를] +시작한 +(?:날|당일)|(?:시작한 +날|당일) +운영까지 +반영",
     "개발과 배포", "개발이나 수정을 시작한 시점과 운영 환경에 배포한 시점을 구분합니다."),
    (r"러너(?:를| 버전을) +(?:[^.?!]{0,18} +)?(?:올리|올려|올렸)"
     r"|(?:CI|빌드|프로세스|러너) *[가이] +(?:[^.?!]{0,20} +)?죽|빨간불만? +(?:띄우|표시)",
     "기술 동작", "버전 업데이트, 실행 실패, 프로세스 종료, 경고 표시 중 확인된 동작을 적습니다."),
    (r"(?:\d+\s*(?:주|개월|일)|한 달|이번 (?:주|달))[^.?!]{0,10}어디에 (?:시간을 )?썼나"
     r"|일할 수 있(?:었)?던 \d+(?:\.\d+)?일(?: 기준|$)"
     r"|(?:추정|산정) +없이 +한 +일|(?:예상|추정)대로 +하면 +어디까지 +들어가|먼저 +할 +순서로 +쌓"
     r"|(?:스프린트|계획) +전체[ /·]*들어감|바뀐 +것 +전후|동안 +끝낸 +날|^(?:#{1,6} +)?끝낸 +날$",
     "업무 제목과 지표", "우선순위, 예상 작업 범위, 완료일, 이월 건수처럼 독자가 확인할 내용을 제목과 값으로 구분합니다."),
    (r"설정 ?값 +파일 +이전|설계(?:해 +본)? +뒤 +하지 +않기로",
     "결정과 구현", "무엇을 검토했고 어떤 방식을 채택했는지 구분합니다. 파일 자체를 이전했는지도 확인합니다."),
    (r"(?<![A-Za-z0-9_.-])(?:[A-Za-z][A-Za-z0-9_.-]*|[0-9]+(?:[./:-][0-9]+)*%?|`code`|\*\*[^*]+\*\*)[ \t]+"
     r"(?:에서|으로|부터|까지|에게|처럼|만|의|을|를|은|는|이|가|에|로|와|과|도)(?![\w])",
     "조사 앞 공백", "조사라면 앞말에 붙입니다. ‘API를’, ‘GitHub에서’처럼 씁니다."),
    (r"(?:처리|작업|구성|적용|진행|수행|실시|반영|여부|확인|변경|완료)\s+"
     r"(?:처리|작업|진행|수행|실시|여부|확인|완료)(?:을|를|이|가|에|의|하는|하기|하여|\s|$)",
     "이어진 명사", "누가 무엇을 하는지 동사로 풀어 봅니다. 화면에 표시된 이름은 유지합니다."),
    (r"(?:관련(?:하여|해서)|통해|통한|위해서는|하는 부분에|하는 과정에)[^.?!。]{0,45}"
     r"(?:관련(?:하여|해서)|통해|통한|위해서는|하는 부분에|하는 과정에)",
     "겹친 수식", "수식어를 덜어내고 조건과 결과를 가까이 둡니다."),
    (r"(?:예정|계획|검토 중|논의 중|가능성|추정)[^.?!。]{0,38}(?:확정|완료|적용됐|적용되었)",
     "시점과 확신", "계획과 완료가 같은 일을 가리키는지 확인합니다. 근거가 없으면 단정하지 않습니다."),
]


# 단어 자체보다 직전 문장과의 관계를 살핀다. 단독 사용은 간결한 문체에서만 알린다.
SUBSET = re.compile(r"(?<!\w)그[ \t]*중(?:에서도|에서는|에서|에는|에도|에|의|은|을|만|엔|과|이|이라도)?(?!\w)")
TRANSITION = re.compile(
    r"(?:^|(?<=[.!])|(?<=[고며로],)|(?<=[고며로]))\s*(?:그[ \t]*중|이[ \t]+중|[그이][ \t]*가운데)"
    r"(?:에서도|에서는|에서|에는|에도|에|엔)?(?!\w)"
)
SENTENCE_END = re.compile(r"(?:니다|어요|아요|예요|해요|했죠|했다|됐다|였다|이다)[.!]$")
JOINED_COUNT = re.compile(r"(?:(?:했|됐|었|았|있|였)(?:고|으며)|이[고며]|(?:건|명|곳|개|회|장)(?:으)?로),?$")


def subset_transition(text, previous):
    for match in TRANSITION.finditer(text):
        lead = text[:match.start()].rstrip() or previous
        complete = SENTENCE_END.search(lead)
        if complete and SUBSET.fullmatch(match[0].strip()):
            return True
        # ‘…했고 이 중 …’처럼 두 문장을 이어 쓴 경우에도 앞뒤에 수치가 있어야 한다.
        if not complete and not JOINED_COUNT.search(lead):
            continue
        if re.search(r"\d[^.!?]{0,90}[.!]?$", lead) and re.match(r"[^.!?]{0,80}\d", text[match.end():]):
            return True
    return False


# 여러 집계 단위를 한 문장에 넣거나 앞뒤 문장으로 쪼갠 경우만 살핀다.
# "전체 7개 · 개선 5개 · 악화 2개"처럼 따로 적은 집계는 제외한다.
METRIC_TOTAL = re.compile(r"(?:지표|항목)\s*\d+\s*개|\d+\s*개(?:의)?\s*(?:지표|항목)")
METRIC_CHANGE = re.compile(
    r"\d+\s*개(?:가|는|만|에서)?\s*(?:좋아졌|좋아지|개선|나빠졌|나빠지|악화)"
    r"[^.?!]{0,24}?\d+\s*개(?:가|는|만|에서)?\s*(?:(?:좋아|나빠)졌|(?:개선|악화)(?:됐|되었|했|하였))"
)


def metric_summary(text, previous):
    for result in METRIC_CHANGE.finditer(text):
        lead = text[:result.start()].strip() or previous
        if METRIC_TOTAL.search(lead[-100:]):
            return True
    return False


def wording_notes(numbered):
    """문맥에 따라 달라지는 표현을 규칙별로 모은다. 원문은 바꾸지 않는다."""
    groups = {name: set() for _, name, _ in WORDING}
    subset_rows = set()
    metric_rows = set()
    concise = os.environ.get("KO_DOC_WRITE_STYLE") == "concise"
    previous = ""
    for no, line in numbered:
        if line.lstrip().startswith(">") or line.startswith(("    ", "\t")):
            previous = ""
            continue
        # 링크 문구와 조사 사이의 공백은 원문 그대로 둔다.
        line = re.sub(r"\[([^\]\n]*)\]\((?:[^()\n]|\([^()\n]*\))*\)", r"\1", line)
        line = re.sub(r'https?://\S+|“[^”]*”|‘[^’]*’|「[^」]*」|"[^"]*"', " ", line)
        # 인라인 코드 경계만 남겨 닫는 기호 뒤에 떨어진 조사도 찾는다.
        line = re.sub(r"(`+)[^`]+\1", "`code`", line)
        line = re.sub(r"『[^』]*』|'[^']*'", " ", line)
        prose = re.sub(r"[*_]{2}", "", line).strip()
        if metric_summary(prose, previous):
            metric_rows.add(no)
        if subset_transition(prose, previous) or (concise and SUBSET.search(prose)):
            subset_rows.add(no)
        previous = prose
        for pattern, name, _ in WORDING:
            if re.search(pattern, line):
                groups[name].add(no)

    notes = [(name, tip, groups[name]) for _, name, tip in WORDING]
    notes.append(("지표 나열", "어떤 지표가 어떻게 달라졌는지 설명합니다. 총계가 필요하면 작업 수와 지표를 구분합니다.", metric_rows))
    notes.append(("전체와 일부", "비중을 보여 주려면 두 수치를 함께 쓰고 부탁이나 예외가 중요하면 그 내용부터 씁니다. 연결어만 바꾸지 않습니다.", subset_rows))
    return [
        f"표현 검토 · {name} ({', '.join(str(i) + '행' for i in sorted(rows)[:8])}"
        + (f" 외 {len(rows) - 8}곳" if len(rows) > 8 else "")
        + f") — {tip}"
        for name, tip, rows in notes if rows
    ]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    total = 0
    for path in sys.argv[1:]:
        items = check(path)
        total += len(items)
        print(f"## {path} — {len(items)}건")
        for i in items:
            print(f"- {i}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
