#!/usr/bin/env python3
"""글 ID 하나의 첨부 이미지를 내려받는다.

gchat-summary 스킬의 기본 수집 방법(collect.py)에 딸린 보조 도구다. 읽기만 한다.
인증은 collect.py 와 같은 토큰 파일을 쓴다.

사용:
  python3 -I fetch_image.py --space spaces/XXXX --message <글 ID> --out <폴더> [--token <토큰 파일>]

- <글 ID> 는 수집 결과의 "[HH:MM | 글 <ID>]" 에 적힌 값이다.
- 이미지(image/*)만 받는다. 다른 파일은 건너뛰고 이름만 알린다.
- 받은 파일 경로를 한 줄씩 낸다. 요약을 마치면 --out 폴더를 통째로 지운다(SKILL.md 의 정리 단계).
"""
import argparse
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect as c  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--space", required=True, help="spaces/XXXX")
    p.add_argument("--message", required=True, help="수집 결과의 글 ID (예: mph0qNym7yI.ht9RwzkbqdQ)")
    p.add_argument("--out", required=True, help="이미지를 둘 임시 폴더")
    p.add_argument("--token", help="구글 OAuth 사용자 인증 JSON 경로. 생략하면 GCHAT_TOKEN_FILE")
    a = p.parse_args()

    if not re.fullmatch(r"spaces/[A-Za-z0-9_-]+", a.space):
        sys.exit(f"스페이스 형식이 아닙니다: {a.space}")
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", a.message):
        sys.exit(f"글 ID 형식이 아닙니다: {a.message}")
    os.makedirs(a.out, exist_ok=True)
    h = {"Authorization": f"Bearer {c.access_token(c.token_path(a.token))}"}
    msg = c.get(f"{c.API}/{a.space}/messages/{a.message}", h)

    got = 0
    for i, att in enumerate(msg.get("attachment") or [], 1):
        name = att.get("contentName") or "파일"
        if not (att.get("contentType") or "").startswith("image/"):
            print(f"건너뜀(이미지 아님): {name}")
            continue
        ref = (att.get("attachmentDataRef") or {}).get("resourceName")
        if not ref:
            print(f"건너뜀(내려받을 수 없는 첨부): {name}")
            continue
        req = urllib.request.Request(f"{c.API}/media/{ref}?alt=media", headers=h)
        try:
            data = urllib.request.urlopen(req, timeout=60).read()
        except urllib.error.HTTPError as e:
            print(f"실패 HTTP {e.code}: {name}")
            continue
        except c.TRANSIENT as e:
            print(f"실패 연결 오류({type(e).__name__}): {name}")
            continue
        safe = re.sub(r"[^\w.-]", "_", name)
        path = os.path.join(a.out, f"{a.message}-{i}-{safe}")
        with open(path, "wb") as f:
            f.write(data)
        print(path)
        got += 1
    if got == 0:
        print("받은 이미지 없음")


if __name__ == "__main__":
    main()
