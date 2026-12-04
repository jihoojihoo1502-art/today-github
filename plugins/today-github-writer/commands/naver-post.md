---
description: 오늘(또는 지정한 날짜)의 글을 네이버 블로그에 자동으로 발행합니다 (크롬 확장 불필요)
argument-hint: "[YYYY-MM-DD | login | --dry-run]"
---

`naver-publish` 스킬을 따라 네이버 블로그에 글을 올려 주세요.

- 인자: $ARGUMENTS
  - `login`이면 로그인 세션 저장만 합니다.
  - 날짜가 있으면 그 날짜 글을, 없으면 한국 시간 기준 오늘 글을 올립니다.
  - `--dry-run`이 있으면 글쓰기 화면에 내용만 넣고 발행하지 않습니다.
