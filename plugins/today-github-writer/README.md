# today-github-writer 플러그인

Claude Code에서 `/today-post`를 실행하면 오늘의 깃허브 저장소 소개 글을 한 편 써서 블로그에 올리고, 네이버 블로그에 붙여넣을 글(`naver/` 폴더)도 만들어 줍니다.

## 설치

Claude Code에서:

```
/plugin marketplace add jihoojihoo1502-art/today-github
/plugin install today-github-writer@today-github
```

## 사용

today-github 저장소 폴더에서:

```
/today-post                       # 소재 목록 맨 위 저장소로 작성
/today-post chubin/wttr.in        # 저장소 지정
```

매일 자동으로 돌리려면 Claude 예약 작업에 "today-github 저장소에서 /today-post 실행"을 매일 오전 9시로 걸어 두면 됩니다.
