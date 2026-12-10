#!/usr/bin/env python3
"""Claude Code 세션 기록을 날짜 · 세션별 요약으로 줄인다.

이 컴퓨터의 ~/.claude/projects/*/*.jsonl 을 읽어, 스프린트 기간 안의 날짜마다
세션별로 사용자 요청 첫 줄 · 언급한 티켓 키 · 결과물 링크만 뽑는다.
원문과 도구 실행 결과는 내보내지 않는다. 표준 라이브러리만 쓴다.

예
  python3 session-digest.py --start 2026-11-26 --end 2026-12-10 --key 'RDDP-\\d+' > digest.md
"""
import argparse
import collections
import datetime as dt
import glob
import json
import os
import re
import sys

PROMPT_CHARS = 160
PROMPTS_PER_DAY = 12


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", required=True, help="시작 날짜(포함) YYYY-MM-DD 또는 YYYY-MM-DDTHH:MM")
    p.add_argument("--end", required=True, help="끝 날짜(제외) YYYY-MM-DD 또는 YYYY-MM-DDTHH:MM")
    p.add_argument("--key", default=r"[A-Z][A-Z0-9]+-\d+", help="티켓 키 정규식 (기본: 대문자 프로젝트 키)")
    p.add_argument("--tz", type=float, default=9, help="표시할 시간대의 UTC 차이(시간). 기본 9(한국)")
    p.add_argument("--projects", default=os.path.expanduser("~/.claude/projects"), help="세션 기록 폴더")
    return p.parse_args()


def local_time(ts, tz):
    t = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if t.tzinfo is not None:
        t = t.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return t + dt.timedelta(hours=tz)


def texts_of(message):
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return [content]
    out = []
    if isinstance(content, list):
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                out.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                out.append(json.dumps(block.get("input", {}), ensure_ascii=False)[:3000])
    return out


def main():
    a = parse_args()
    start = dt.datetime.fromisoformat(a.start)
    end = dt.datetime.fromisoformat(a.end)
    key_re = re.compile(r"\b(" + a.key + r")\b")
    link_re = re.compile(r"https://(?:claude\.ai/artifact/[\w-]+|github\.com/[\w.-]+/[\w.-]+/pull/\d+)")

    days = collections.defaultdict(dict)
    files = glob.glob(os.path.join(a.projects, "*", "*.jsonl"))
    for path in files:
        sid = os.path.basename(path)[:8]
        project = os.path.basename(os.path.dirname(path))
        try:
            fh = open(path, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                ts = o.get("timestamp")
                if not ts:
                    continue
                t = local_time(ts, a.tz)
                if not (start <= t < end):
                    continue
                day = t.strftime("%m-%d")
                e = days[day].setdefault(sid, {"project": project, "n": 0, "prompts": [],
                                                "keys": collections.Counter(), "links": set()})
                e["n"] += 1
                msg = o.get("message", {})
                for text in texts_of(msg):
                    e["keys"].update(key_re.findall(text))
                    e["links"].update(link_re.findall(text))
                content = msg.get("content") if isinstance(msg, dict) else None
                if (o.get("type") == "user" and isinstance(content, str) and not o.get("isMeta")
                        and not content.lstrip().startswith("<")):
                    s = re.sub(r"\s+", " ", content).strip()
                    if s:
                        e["prompts"].append(t.strftime("%H:%M") + " " + s[:PROMPT_CHARS])

    out = [f"# Claude 세션 요약 {a.start} ~ {a.end} (세션 파일 {len(files)}개에서)"]
    for day in sorted(days):
        sessions = sorted(days[day].items(), key=lambda kv: kv[1]["prompts"][0] if kv[1]["prompts"] else "99")
        for sid, e in sessions:
            if not e["prompts"] and e["n"] < 5:
                continue
            out.append(f"## {day} {sid} msgs={e['n']} project={e['project']}")
            out.append("keys: " + ", ".join(f"{k}({v})" for k, v in e["keys"].most_common(8)))
            if e["links"]:
                out.append("links: " + " ".join(sorted(e["links"])[:6]))
            out += ["  " + p for p in e["prompts"][:PROMPTS_PER_DAY]]
            if len(e["prompts"]) > PROMPTS_PER_DAY:
                out.append(f"  ... 요청 {len(e['prompts']) - PROMPTS_PER_DAY}개 더")
    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
