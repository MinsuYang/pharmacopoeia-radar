"""KP: 식약처 RSS(제개정고시, 입법/행정예고)에서 약전 관련 글을 모은다."""
import calendar
import datetime as dt
import hashlib
import html
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from collector import hwpx, web

KST = dt.timezone(dt.timedelta(hours=9))
BASE = "https://www.mfds.go.kr"
FEEDS = {
    "kp_final": {"brd": "data0008", "kind": "확정"},
    "kp_notice": {"brd": "data0009", "kind": "행정예고"},
}
WANTED = re.compile(r"대한민국\s*약전|기준\s*및\s*시험\s*방법")
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
# 의견서 양식과, 본문 전체를 담은 별표/전문은 요약 재료에서 뺀다
SKIP_FILE = re.compile(r"의견서|양식|별표|별첨|전문")


def parse_feed(xml):
    items = ET.fromstring(xml).findall(".//item")
    if not items:
        raise ValueError("RSS에서 글을 하나도 찾지 못했습니다")
    out = []
    for i in items:
        title = " ".join((i.findtext("title") or "").split())
        link = (i.findtext("link") or "").strip()
        if not title or not link.startswith(BASE + "/"):
            raise ValueError("RSS 형식이 바뀌었습니다")
        out.append({
            "guid": (i.findtext("guid") or link).strip(),
            "title": title,
            "url": link,
            "body": (i.findtext(CONTENT) or "").strip(),
            "posted": parsedate_to_datetime(i.findtext("pubDate")).astimezone(KST).date().isoformat(),
        })
    return out


def parse_files(page, url):
    files = []
    for name, href in re.findall(r'<strong>([^<]+\.\w+)\s*</strong>\s*<a href="([^"]*down\.do[^"]*)"', page):
        files.append({"name": html.unescape(name).strip(), "url": url.rsplit("/", 1)[0] + "/" + html.unescape(href).removeprefix("./")})
    if not files and "down.do?" in page:
        raise ValueError("첨부파일 목록 형식이 바뀌었습니다")
    return files


def short_name(title, kind):
    base = "생약규격집" if re.search(r"약전\s*외", title) else "대한민국약전" if re.search(r"대한민국\s*약전", title) else None
    if not base:
        m = re.search(r"「?\s*([^「」]+?)\s*기준\s*및\s*시험", title)
        base = m.group(1)[:14] if m else "기준 및 시험방법"
    m = re.search(r"제?\s*(\d{4})\s*[-－]\s*(\d+)\s*호", title)
    return base + (" 예고" if kind == "행정예고" else "") + (f" {m.group(1)}-{m.group(2)}" if m else "")


def whole_text(title, kind):
    """「대한민국약전」 전부개정이면 KP 품목 전체가 점검 대상이다."""
    if "전부개정" not in title.replace(" ", "") or not re.search(r"대한민국\s*약전(?!\s*외)", title):
        return None
    return "전부개정안이므로 KP 품목 전체의 영향 검토" if kind == "행정예고" else "전부개정이므로 KP 품목 전체의 근거 판 확인"


def issued_date(title, posted):
    m = re.search(r"(\d{4})\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})", title)
    try:
        return dt.date(*map(int, m.groups())) if m else dt.date.fromisoformat(posted)
    except ValueError:
        return dt.date.fromisoformat(posted)


def effective(text, kind, issued):
    """부칙의 시행일 문장을 읽어 (시행일, 추정 여부)를 돌려준다. 못 읽으면 (None, False)."""
    if kind == "행정예고":
        return None, False
    m = re.search(r"\(\s*시행일\s*\)\s*([^\n]{0,200}?시행한다)", text) or re.search(r"(이 고시는[^\n]{0,120}?시행한다)", text)
    if not m:
        return None, False
    s = m.group(1)
    d = re.search(r"(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일\s*부터", s)
    if d:
        return dt.date(*map(int, d.groups())).isoformat(), False
    d = re.search(r"고시\s*(?:한\s*날\s*로?부터|후|일부터)?\s*(\d+)\s*(개월|년)\s*이?\s*경과", s)
    if d:
        months = int(d.group(1)) * (12 if d.group(2) == "년" else 1)
        y, mo = divmod(issued.month - 1 + months, 12)
        y, mo = issued.year + y, mo + 1
        # '경과한 날'을 며칠로 볼지는 원문 해석이 필요하므로 추정으로 표시한다
        return dt.date(y, mo, min(issued.day, calendar.monthrange(y, mo)[1])).isoformat(), True
    if re.search(r"고시\s*(?:한\s*날|일)\s*부터\s*시행", s):
        return issued.isoformat(), False
    return None, False


def fetch(source_id, get=web.get):
    """RSS를 읽어 약전 관련 글만 표준 형식의 뼈대로 돌려준다."""
    feed = FEEDS[source_id]
    rows = parse_feed(get(f"{BASE}/www/rss/brd.do?brdId={feed['brd']}"))
    found = []
    for r in rows:
        if not WANTED.search(r["title"]):
            continue
        r["files"] = parse_files(get(r["url"]).decode("utf-8", "replace"), r["url"])
        key = "\n".join([r["title"], r["body"], *(f["name"] for f in r["files"])])
        found.append({
            **r,
            "id": "kp_" + r["guid"],
            "ph": "KP",
            "kind": feed["kind"],
            "short": short_name(r["title"], feed["kind"]),
            "all": whole_text(r["title"], feed["kind"]),
            "hash": hashlib.sha256(key.encode()).hexdigest(),
        })
    return len(rows), found


def source_text(entry, max_chars, get=web.get):
    """요약 재료(RSS 본문과 HWPX 첨부)를 모은다. 분량 때문에 뺀 첨부가 있으면 partial=True."""
    parts, used, partial = [entry["body"]], len(entry["body"]), False
    docs = []
    for f in entry["files"]:
        if f["name"].lower().endswith(".hwpx"):
            if SKIP_FILE.search(f["name"]):
                partial = partial or not re.search(r"의견서|양식", f["name"])
            else:
                docs.append((f["name"], hwpx.text(get(f["url"]))))
    for name, t in sorted(docs, key=lambda d: len(d[1])):
        if used + len(t) > max_chars:
            partial = True
            continue
        parts.append(f"[첨부] {name}\n{t}")
        used += len(t)
    return "\n\n".join(parts), partial
