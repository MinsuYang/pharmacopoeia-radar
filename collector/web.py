"""공개 페이지를 받아 오는 최소한의 도구."""
import time
import urllib.error
import urllib.request

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; pharmacopoeia-radar)"}


def get(url, tries=3, timeout=60, max_bytes=50_000_000):
    for n in range(1, tries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout) as r:
                data = r.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise ValueError(f"파일이 너무 큽니다: {url}")
            return data
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            # 404처럼 다시 시도해도 같은 오류는 바로 알린다
            if n == tries or (isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429):
                raise
            time.sleep(5 * n)
