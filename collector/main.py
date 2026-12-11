"""수집기 실행: python -m collector.main

출처를 하나씩 돌며 새 공지나 바뀐 공지만 요약해 data/ 아래 파일을 갱신한다.
한 출처가 실패해도 나머지는 계속하고, 실패가 있으면 종료 코드 1로 끝난다.
"""
import datetime as dt
import json
import os
import pathlib
import sys
import traceback

from collector import summarize as ai
from collector.sources import kp

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCES = {"kp_final": kp, "kp_notice": kp}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def reason(e):
    return f"{type(e).__name__}: {e}"[:200]


def build(entry, now, cfg, api, old=None):
    """공지 하나를 notices.json 형식으로 만든다. (공지, 처리 상태, 첨부 오류)를 돌려준다."""
    try:
        (text, partial), error = SOURCES[entry["source"]].source_text(entry, cfg["source_max_chars"]), None
    except Exception as e:
        # 첨부를 못 읽어도 제목과 링크는 싣고, 실패는 출처 상태에 남긴다
        traceback.print_exc()
        text, partial, error = entry["body"], False, f"첨부 처리 실패 ({entry['short']}) {reason(e)}"
    issued = kp.issued_date(entry["title"], entry["posted"])
    eff, est = kp.effective(text, entry["kind"], issued)
    n = {
        "id": entry["id"], "ph": entry["ph"], "kind": entry["kind"], "title": entry["title"], "short": entry["short"],
        "posted": entry["posted"], "eff": eff, "est": est, "url": entry["url"], "sum": None, "items": [], "gen": [],
        "src": "auto", "collected": now, "hash": entry["hash"],
    }
    if old and old.get("hash") == entry["hash"] and old.get("sum"):
        # 같은 원문을 다시 요약하는 동안에는 이전 요약을 보여 준다
        n.update({k: old[k] for k in ("title", "sum", "items", "gen", "eff")})
    if entry["all"]:
        n["all"] = entry["all"]
    if partial:
        n["partial"] = True
    if error or api["error"]:
        return n, "pending", error
    try:
        s = ai.summarize(entry, text, cfg, known_dates=(eff, issued.isoformat()) if eff else (None, issued.isoformat()), down=api["down"])
    except ai.Unavailable as e:
        api.update(error=str(e), temporary=e.temporary)
        return n, "pending", None
    except ai.Invalid as e:
        print(f"::warning::{entry['id']} 요약 검증 실패: {e}")
        return n, "failed", None
    n.update(title=s["title"], sum=s["sum"], items=s["items"], gen=s["gen"])
    if not eff and entry["kind"] != "행정예고":
        n["eff"] = s["eff"]
    return n, "done", None


def run(data=ROOT / "data", cfg=None):
    cfg = cfg or load(ROOT / "collector" / "config.json")
    now = dt.datetime.now(kp.KST).isoformat(timespec="seconds")
    notices = {n["id"]: n for n in load(data / "notices.json")}
    seen, status = load(data / "seen.json"), load(data / "status.json")
    api = {"error": None if os.environ.get("GEMINI_API_KEY") else "API 키가 등록되지 않았습니다", "down": {}, "temporary": False}
    failed = False

    for s in status["sources"]:
        if s["id"] not in SOURCES:
            continue
        s["last_attempt"] = now
        try:
            total, entries = SOURCES[s["id"]].fetch(s["id"])
            print(f"{s['name']}: 전체 {total}건, 약전 관련 {len(entries)}건")
            errors = []
            for e in entries:
                old = seen.get(e["id"], {})
                same = old.get("hash") == e["hash"]
                tries = old.get("tries", 0) if same else 0
                if same and (old["state"] == "done" or tries >= cfg["summary_max_tries"]):
                    continue
                print(f"- {e['title']}")
                notice, state, error = build({**e, "source": s["id"]}, now, cfg, api, notices.get(e["id"]))
                if error:
                    errors.append(error)
                notices[e["id"]] = notice
                seen[e["id"]] = {"hash": e["hash"], "state": state, "tries": tries + (state == "failed")}
                if state == "pending":
                    seen[e["id"]]["since"] = (old.get("since") if same else None) or now
            if errors:
                raise RuntimeError("; ".join(errors))
            s.update(last_success=now, error=None)
        except Exception as err:
            traceback.print_exc()
            s["error"] = reason(err)
            failed = True

    # 서버 혼잡은 다음 실행에서 풀리는 일이 많으므로, 하루 넘게 밀렸을 때만 실패로 알린다
    waiting = [v["since"] for v in seen.values() if v.get("since")]
    late = any(dt.datetime.fromisoformat(now) - dt.datetime.fromisoformat(w) > dt.timedelta(hours=24) for w in waiting)
    if api["error"] and api["temporary"] and not late:
        print(f"::warning::요약 {len(waiting)}건은 다음 실행으로 미룸: {api['error']}")
        api["error"] = None
    status["summary"] = {"model": cfg["summary_models"][0], "pending": len(waiting), "error": api["error"]}
    rows = sorted(notices.values(), key=lambda n: (n["posted"], n["id"]), reverse=True)
    out = "[\n" + ",\n".join("  " + json.dumps(n, ensure_ascii=False) for n in rows) + "\n]\n"
    (data / "notices.json").write_text(out, encoding="utf-8", newline="\n")
    for name, value in (("seen.json", seen), ("status.json", status)):
        (data / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    if api["error"]:
        print(f"::error::요약 작성 실패: {api['error']}")
    return 1 if failed or api["error"] else 0


if __name__ == "__main__":
    sys.exit(run())
