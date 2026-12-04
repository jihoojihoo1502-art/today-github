---
description: 오늘(또는 지정한 날짜)의 글을 크롬으로 네이버 블로그에 자동으로 올립니다
argument-hint: "[YYYY-MM-DD (생략하면 오늘)]"
---

`naver-publish` 스킬을 따라 네이버 블로그에 글을 올려 주세요.

- 날짜 인자: $ARGUMENTS (비어 있으면 한국 시간 기준 오늘)
- 그 날짜의 `naver/*.txt`가 없으면 먼저 `daily-post` 스킬로 글을 만든 뒤 올립니다.
