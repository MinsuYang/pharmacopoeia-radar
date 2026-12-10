# 공정서 개정 레이더

USP, EP, BP, KP, JP의 공개 개정 공지를 한국어로 요약해 모으고, 품목 엑셀을 올리면 브라우저 안에서 대조해 확인할 개정만 골라 주는 사이트입니다.

**사이트:** https://minsuyang.github.io/pharmacopoeia-radar/

- 올린 품목 파일은 브라우저 안에서만 읽고 어떤 서버로도 보내지 않습니다.
- 공개 페이지만 수집하며, 공정서 본문은 싣지 않고 짧은 요약과 원문 링크만 싣습니다.
- 요약은 AI 요약이며 판단은 원문 기준입니다.

## 구조

| 경로 | 내용 |
|---|---|
| `site/` | 화면과 품목 양식 |
| `data/notices.json` | 화면이 읽는 소식 |
| `data/status.json` | 출처별 마지막 수집 시각과 오류 |
| `data/seen.json` | 이미 처리한 공지와 본문 해시 |
| `collector/` | 파이썬 수집기 |
| `collector/config.json` | 요약 모델 등 설정값 |

KP는 매일 06:17(한국시간)쯤 GitHub Actions가 식약처 RSS에서 모읍니다. 나머지 공정서는 아직 손으로 정리한 내용입니다.

## 내 컴퓨터에서 보기

```bash
cp -r site _site && cp -r data _site/data
python -m http.server -d _site
```

## 수집기 실행

```bash
pip install -r collector/requirements.txt pytest
python -m pytest collector
python -m collector.main   # GEMINI_API_KEY 환경변수가 있어야 요약까지 됩니다
```

요약 모델은 `collector/config.json`의 `summary_models`에서 바꿉니다. 앞 모델이 한도에 걸리거나 검증에 실패하면 다음 모델을 씁니다.

## 사용한 라이브러리

[SheetJS CE](https://sheetjs.com) 0.20.3 (Apache-2.0). 외부 CDN이 막힌 네트워크에서도 쓸 수 있게 `site/vendor/`에 넣었습니다.
