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
/naver-post                       # 오늘 글을 네이버 블로그에 자동 발행
```

`/naver-post`는 플러그인에 든 브라우저 스크립트로 네이버에 발행해요(크롬 확장 불필요). 처음 한 번 `/naver-post login`으로 뜨는 창에서 직접 로그인하고, `naver/config.json`에 블로그 아이디를 넣어 두면 돼요. 네이버는 공식 글쓰기 API가 없어 화면을 조작해 올리므로, 자동 게시를 어뷰징으로 보고 계정을 제한할 위험이 있어요.

매일 자동으로 돌리려면 Claude 예약 작업에 "today-github 저장소에서 /today-post 실행"을 매일 오전 9시로 걸어 두면 됩니다. 네이버까지 자동으로 올리려면 내 PC의 Claude 데스크톱 앱 예약 작업에서 "/today-post 후 /naver-post"를 실행하세요.

## 내 PC에서 매일 네이버 자동 발행

깃허브 블로그 글은 매일 09:07(한국 시간)에 Claude 예약 작업이 클라우드에서 써서 푸시해요. 네이버는 로그인이 클라우드에서 막히므로 내 PC가 매일 한 번 올려요. PC에서 한 번만:

```
git clone https://github.com/jihoojihoo1502-art/today-github
cd today-github
npm install --prefix plugins/today-github-writer/scripts
node plugins/today-github-writer/scripts/naver-post.mjs login          # 뜨는 창에서 직접 로그인
node plugins/today-github-writer/scripts/naver-post.mjs post naver/2026-12-04-apollo-11.txt --dry-run --headed   # 시험(발행 안 함)
node plugins/today-github-writer/scripts/naver-post.mjs schedule 10:30 # 매일 10:30 자동 발행 예약
```

매일 10:30에 `today` 명령이 `git pull`로 오늘 글을 받아 네이버에 발행해요. PC가 켜져 있고 로그인돼 있어야 해요. 기록은 `~/.today-github/naver-daily.log`에 남아요.

