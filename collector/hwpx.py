"""HWPX(한글 문서) 본문을 글자만 뽑는다. HWPX는 XML을 묶은 zip이라 표준 라이브러리로 충분하다."""
import io
import re
import xml.etree.ElementTree as ET
import zipfile

MAX_XML = 100_000_000


def _tag(e):
    return e.tag.rsplit("}", 1)[-1]


def text(data):
    lines = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)]
        if not names:
            raise ValueError("HWPX에서 본문을 찾지 못했습니다")
        for n in sorted(names, key=lambda s: int(re.search(r"\d+", s).group())):
            if z.getinfo(n).file_size > MAX_XML:
                raise ValueError("HWPX 본문이 너무 큽니다")
            for p in ET.fromstring(z.read(n)).iter():
                if _tag(p) != "p":
                    continue
                # 표 안의 문단은 iter가 따로 돌려주므로 이 문단에 직접 속한 글자만 모은다
                s = "".join("".join(t.itertext()) for run in p if _tag(run) == "run" for t in run if _tag(t) == "t").strip()
                if s:
                    lines.append(s)
    return "\n".join(lines)
