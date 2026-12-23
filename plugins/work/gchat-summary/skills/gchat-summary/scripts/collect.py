#!/usr/bin/env python3
"""구글챗 스페이스 하나의 하루치 메시지를 스레드별로 묶어 수집 결과 형식으로 낸다.

gchat-summary 스킬의 기본 수집 방법이다. 수집만 하고 판정하지 않는다.
이모지 반응은 누가 무엇을 눌렀는지 그대로 내고, 뜻은 스킬이 설정의 긍정 이모지로 판정한다.
읽기만 한다(메시지를 보내거나 고치지 않는다).

사용:
  python3 -I collect.py --space spaces/XXXX [--date YYYY-MM-DD] [--token <토큰 파일>]

- --date 를 생략하면 어제(KST). 범위는 그 날짜의 [00:00, 24:00) KST.
- --token 을 생략하면 환경 변수 GCHAT_TOKEN_FILE 의 경로를 쓴다.
  토큰 파일은 구글 OAuth 사용자 인증 JSON 이다(client_id · client_secret · refresh_token · token_uri).
  구글챗 읽기 범위(chat.messages.readonly, chat.memberships.readonly)가 있어야 한다.
- 삭제된 메시지는 뺀다. 봇만 글을 쓴 스레드도 뺀다.
- 사람 글에는 글 ID 를 붙인다: "[HH:MM | 글 <스레드>.<글>] 이름: 본문"
- 봇 글은 "[HH:MM] [봇] 이름: …" 로 앞부분만 남긴다.
- 본문 없이 첨부만 있는 글은 "(본문 없음)" 과 첨부 이름으로 남긴다.
- 다른 글을 인용하거나 전달한 글은 "[인용: …]" · "[전달: …]" 로 원글 앞부분을 붙인다.
- 이모지 반응은 "[반응: 이름=👍 :okay:, 이름=✅]" 처럼 사람별로 누른 이모지를 그대로 붙인다.
  반응을 읽지 못했으면 "[반응: 가져오지 못함]" 을 붙인다.
- 연결이 끊기는 등 일시적인 오류는 잠시 쉬었다가 다시 시도한다. 끝내 실패하면 아무것도 출력하지 않고
  0 이 아닌 값으로 끝난다. 결과는 다 모은 뒤 한 번에 출력하므로, 잘린 결과가 남지 않는다.
- 그날 답글만 달린 스레드는 원글 앞부분을 "맥락" 줄로 함께 낸다. 맥락 줄은 그날의 대화가 아니다.
"""
import argparse
import http.client
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

API = "https://chat.googleapis.com/v1"
KST = timezone(timedelta(hours=9))
CLIP = 200  # 맥락 · 봇 · 인용 글에서 남기는 글자 수
RETRIES = 3  # 일시적인 오류에서 시도하는 횟수
TRANSIENT = (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError, socket.timeout, ssl.SSLError)


def token_path(arg):
    path = arg or os.environ.get("GCHAT_TOKEN_FILE")
    if not path:
        sys.exit("토큰 파일이 없습니다. --token 으로 경로를 주거나 환경 변수 GCHAT_TOKEN_FILE 을 설정하세요.")
    path = os.path.expanduser(path)
    if not os.path.exists(path):
        sys.exit(f"토큰 파일을 찾지 못했습니다: {path}")
    return path


def access_token(path):
    t = json.load(open(path))
    data = urllib.parse.urlencode({
        "client_id": t["client_id"], "client_secret": t["client_secret"],
        "refresh_token": t["refresh_token"], "grant_type": "refresh_token",
    }).encode()
    uri = t.get("token_uri") or "https://oauth2.googleapis.com/token"
    return fetch(urllib.request.Request(uri, data))["access_token"]


def fetch(req):
    """JSON 을 받는다. 연결 끊김 · 시간 초과 · 429 · 5xx 는 잠시 쉬었다가 다시 시도한다.
    끝내 실패하면 멈춘다. 그 밖의 HTTP 오류(4xx)는 다시 시도하지 않고 호출한 쪽에 넘긴다."""
    for attempt in range(1, RETRIES + 1):
        try:
            return json.load(urllib.request.urlopen(req, timeout=60))
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500:
                raise
            err = f"HTTP {e.code}"
        except TRANSIENT as e:
            err = f"{type(e).__name__}: {e}"
        if attempt == RETRIES:
            sys.exit(f"연결 오류로 수집하지 못했습니다({RETRIES}번 시도). 결과를 내지 않습니다. 마지막 오류: {err}")
        time.sleep(2 * attempt)


def get(url, headers, allow_missing=False):
    try:
        return fetch(urllib.request.Request(url, headers=headers))
    except urllib.error.HTTPError as e:
        if allow_missing and e.code in (403, 404):
            return None
        sys.exit(f"HTTP {e.code}: {e.read().decode()[:800]}")


def parse_time(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def utc(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def msg_id(msg):
    """글 ID: messages/ 뒤의 값. 스레드 ID 와 글 ID 를 점으로 이은 것이다."""
    return msg["name"].split("/")[-1]


def sender_name(msg):
    return (msg.get("sender") or {}).get("displayName") or "알 수 없음"


def clip(text, limit):
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit] + " …(이하 생략)"


def card_text(msg):
    """본문 없이 카드만 있는 글(주로 봇 알림)에서 제목과 문단 글자를 뽑는다."""
    out = []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("title", "subtitle", "text", "content", "topLabel", "bottomLabel") and isinstance(value, str):
                    out.append(re.sub(r"<[^>]+>", "", value))
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(msg.get("cardsV2") or [])
    walk(msg.get("cards") or [])  # 옛 카드 형식
    return " · ".join(t.strip() for t in out if t.strip())


def body(msg):
    return (msg.get("text") or "").strip() or card_text(msg)


def is_bot(msg):
    return (msg.get("sender") or {}).get("type") == "BOT"


def quoted(msg):
    q = msg.get("quotedMessageMetadata") or {}
    snap = q.get("quotedMessageSnapshot") or {}
    if not snap.get("text"):
        return ""
    kind = "전달" if q.get("quoteType") == "FORWARD" else "인용"
    return f" [{kind}: {snap.get('sender') or '알 수 없음'}: {clip(snap['text'], CLIP)}]"


def emoji_label(emoji, custom_names):
    if emoji.get("unicode"):
        return emoji["unicode"]
    uid = (emoji.get("customEmoji") or {}).get("uid", "")
    name = custom_names.get(uid)
    return f":{name.strip(':')}:" if name else ":이름 모를 팀 이모지:"


class Members:
    """반응만 누른 사람의 표시 이름을 스페이스 구성원 목록에서 찾는다. 처음 필요할 때 한 번만 읽는다."""

    def __init__(self, headers, space):
        self.headers, self.space, self.names = headers, space, None

    def load(self):
        if self.names is not None:
            return self.names
        self.names, token = {}, None
        while True:
            q = {"pageSize": 1000}
            if token:
                q["pageToken"] = token
            res = get(f"{API}/{self.space}/members?{urllib.parse.urlencode(q)}", self.headers, allow_missing=True) or {}
            for m in res.get("memberships", []):
                u = m.get("member") or {}
                if u.get("displayName"):
                    self.names[u["name"]] = u["displayName"]
            token = res.get("nextPageToken")
            if not token:
                break
        return self.names


def reactions(msg, names, headers, members):
    """글에 달린 이모지 반응을 사람별로 그대로 낸다. 뜻은 판정하지 않는다."""
    summaries = msg.get("emojiReactionSummaries") or []
    if not summaries:
        return ""
    custom_names = {}
    for s in summaries:
        ce = (s.get("emoji") or {}).get("customEmoji")
        if ce and ce.get("emojiName"):
            custom_names[ce["uid"]] = ce["emojiName"]
    by_user, token = {}, None
    while True:
        q = {"pageSize": 200}
        if token:
            q["pageToken"] = token
        res = get(f"{API}/{msg['name']}/reactions?{urllib.parse.urlencode(q)}", headers, allow_missing=True)
        if res is None:
            return " [반응: 가져오지 못함]"
        for r in res.get("reactions", []):
            uid = (r.get("user") or {}).get("name", "")
            by_user.setdefault(uid, []).append(emoji_label(r.get("emoji") or {}, custom_names))
        token = res.get("nextPageToken")
        if not token:
            break
    if any(uid not in names for uid in by_user):
        names.update({k: v for k, v in members.load().items() if k not in names})
    parts = [f"{names.get(uid) or '알 수 없음'}={' '.join(emojis)}" for uid, emojis in by_user.items()]
    return f" [반응: {', '.join(parts)}]" if parts else ""


def line(msg, with_date=False, short=False):
    t = parse_time(msg["createTime"]).astimezone(KST)
    stamp = t.strftime("%m/%d %H:%M" if with_date else "%H:%M")
    text = body(msg) or "(본문 없음)"
    if short:
        text = clip(text, CLIP)
    files = [a.get("contentName") or "파일" for a in msg.get("attachment") or []]
    tail = f" [첨부: {', '.join(files)}]" if files else ""
    if is_bot(msg):
        return f"[{stamp}] [봇] {sender_name(msg)}: {text}{tail}{quoted(msg)}"
    return f"[{stamp} | 글 {msg_id(msg)}] {sender_name(msg)}: {text}{tail}{quoted(msg)}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--space", required=True, help="spaces/XXXX")
    p.add_argument("--date", help="YYYY-MM-DD (KST). 생략하면 어제")
    p.add_argument("--token", help="구글 OAuth 사용자 인증 JSON 경로. 생략하면 GCHAT_TOKEN_FILE")
    a = p.parse_args()
    if not re.fullmatch(r"spaces/[A-Za-z0-9_-]+", a.space):
        sys.exit(f"스페이스 형식이 아닙니다: {a.space} (예: spaces/AAQA1234567)")

    day = date.fromisoformat(a.date) if a.date else datetime.now(KST).date() - timedelta(days=1)
    start = datetime(day.year, day.month, day.day, tzinfo=KST)
    end = start + timedelta(days=1)

    h = {"Authorization": f"Bearer {access_token(token_path(a.token))}"}
    members = Members(h, a.space)
    names = {}  # users/ID -> 표시 이름. 그날 글을 쓴 사람부터 채운다

    # API 필터는 > 와 < 만 받는다. 1초 넓게 받아 아래에서 [start, end) 로 다시 거른다.
    flt = f'createTime > "{utc(start - timedelta(seconds=1))}" AND createTime < "{utc(end)}"'
    msgs, token = [], None
    while True:
        q = {"pageSize": 1000, "filter": flt, "orderBy": "createTime asc"}
        if token:
            q["pageToken"] = token
        res = get(f"{API}/{a.space}/messages?{urllib.parse.urlencode(q)}", h)
        msgs += res.get("messages", [])
        token = res.get("nextPageToken")
        if not token:
            break

    total = len(msgs)
    for m in msgs:
        s = m.get("sender") or {}
        if s.get("name") and s.get("displayName"):
            names[s["name"]] = s["displayName"]
    live = [m for m in msgs
            if start <= parse_time(m["createTime"]) < end
            and not m.get("deleteTime")
            and (body(m) or m.get("attachment"))]
    kept = [m for m in live if not is_bot(m)]
    with_text = sum(1 for m in kept if (m.get("text") or "").strip())

    threads = {}
    for m in live:
        threads.setdefault(m["thread"]["name"], []).append(m)
    # 사람 글이 하나도 없는 스레드(알림 등)는 뺀다.
    out = []  # 다 모은 뒤 한 번에 출력한다. 중간에 멈추면 아무것도 출력하지 않는다
    ordered = sorted((ms for ms in threads.values() if any(not is_bot(m) for m in ms)),
                     key=lambda ms: ms[0]["createTime"])

    out.append(f"# {day.isoformat()} ({'월화수목금토일'[day.weekday()]}) {a.space}")
    out.append(f"# 범위: {day.isoformat()} 00:00 ~ 24:00 KST")
    out.append(f"# 받은 메시지 {total}건 / 사람 메시지 {len(kept)}건 (본문 있는 글 {with_text}건) / 스레드 {len(ordered)}개")

    for i, ms in enumerate(ordered, 1):
        thread_id = ms[0]["thread"]["name"].split("/")[-1]
        root_name = f"{a.space}/messages/{thread_id}.{thread_id}"
        out.append(f"\n===== 스레드 {i} ({thread_id}) =====")
        if ms[0]["name"] != root_name:
            root = get(f"{API}/{root_name}", h, allow_missing=True)
            if root:
                out.append("맥락(이전 원글, 그날 대화 아님): " + line(root, with_date=True, short=True))
            else:
                out.append("맥락(이전 원글, 그날 대화 아님): 원글을 가져오지 못함")
        for m in ms:
            out.append(line(m, short=is_bot(m)) + reactions(m, names, h, members))

    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
