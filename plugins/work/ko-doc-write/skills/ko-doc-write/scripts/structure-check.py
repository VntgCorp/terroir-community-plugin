#!/usr/bin/env python3
"""마크다운의 구조와 표현을 점검한다. 구조 검사는 토스 테크니컬 라이팅 가이드를 참고했다.

판정이 아니라 목록이다. 나온 항목을 보고 사람이 고칠지 정한다.

사용: python3 structure-check.py <문서.md> [...]
"""
import re
import sys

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


def check(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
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
            out.append(f"{first}행 첫 제목 아래 개요 단락이 없습니다 — 이 문서를 읽으면 무엇을 할 수 있는지 씁니다")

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
    out += wording_notes(lines)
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
    (r"(?<![A-Za-z0-9_.-])(?:[A-Za-z][A-Za-z0-9_.-]*|[0-9]+%|`code`|\*\*[^*]+\*\*)[ \t]+"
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


def wording_notes(lines):
    """문맥에 따라 달라지는 표현을 규칙별로 모은다. 원문은 바꾸지 않는다."""
    groups = {name: [] for _, name, _ in WORDING}
    for no, line in enumerate(lines, 1):
        if line.lstrip().startswith(">") or line.startswith(("    ", "\t")):
            continue
        # 링크 문구와 조사 사이의 공백은 원문 그대로 둔다.
        line = re.sub(r"\[([^\]\n]*)\]\((?:[^()\n]|\([^()\n]*\))*\)", r"\1", line)
        line = re.sub(r'https?://\S+|“[^”]*”|「[^」]*」|"[^"]*"', " ", line)
        # 인라인 코드 경계만 남겨 닫는 기호 뒤에 떨어진 조사도 찾는다.
        line = re.sub(r"(`+)[^`]+\1", "`code`", line)
        for pattern, name, _ in WORDING:
            if re.search(pattern, line):
                groups[name].append(no)
    return [
        f"표현 검토 · {name} ({', '.join(str(i) + '행' for i in groups[name][:8])}"
        + (f" 외 {len(groups[name]) - 8}곳" if len(groups[name]) > 8 else "")
        + f") — {tip}"
        for _, name, tip in WORDING if groups[name]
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
