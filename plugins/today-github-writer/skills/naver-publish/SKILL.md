---
name: naver-publish
description: "'오늘의 깃허브' 글(naver/ 폴더의 .txt)을 플러그인에 든 Playwright 스크립트로 네이버 블로그에 자동 발행할 때 사용합니다. 크롬 확장은 필요 없습니다."
---

# 네이버 블로그 자동 발행

네이버는 공식 글쓰기 API를 종료했기 때문에, 플러그인에 들어 있는 스크립트
`${CLAUDE_PLUGIN_ROOT}/scripts/naver-post.mjs`가 브라우저(Playwright)로 글쓰기 화면을 조작해 발행합니다.
크롬 확장(Claude in Chrome)은 쓰지 않습니다.

## 처음 한 번 준비
1. 스크립트 의존성 설치 (`node_modules`가 없을 때만):
   ```bash
   npm install --prefix "${CLAUDE_PLUGIN_ROOT}/scripts"
   ```
   PC에 크롬이 설치돼 있으면 그대로 씁니다. 크롬이 없으면 `npx --prefix "${CLAUDE_PLUGIN_ROOT}/scripts" playwright install chromium`도 실행합니다.
2. 저장소 루트에 `naver/config.json`이 없으면 사용자에게 블로그 아이디를 물어 만듭니다.
   ```json
   { "blog_id": "네이버블로그아이디", "category": "오늘의 깃허브", "visibility": "public" }
   ```
3. 로그인 세션 저장: 사용자에게 "브라우저 창이 열리면 직접 로그인해 주세요"라고 알린 뒤 실행합니다.
   ```bash
   node "${CLAUDE_PLUGIN_ROOT}/scripts/naver-post.mjs" login
   ```
   비밀번호나 인증번호를 사용자에게 묻거나 대신 입력하지 않습니다. 세션은 `~/.today-github/naver-profile`에 쿠키로만 남습니다.

## 발행
1. `naver/YYYY-MM-DD-*.txt`가 있는지 확인합니다. 없으면 `daily-post` 스킬로 먼저 만듭니다.
2. 처음 몇 번은 `--dry-run --headed`로 화면을 보며 확인하는 것을 권합니다.
3. 실행:
   ```bash
   node "${CLAUDE_PLUGIN_ROOT}/scripts/naver-post.mjs" post naver/YYYY-MM-DD-슬러그.txt
   ```
4. 결과 처리:
   - `✓ 발행했어요: 주소` → `naver/published.json`이 갱신됐으니 커밋·푸시하고 사용자에게 주소를 알려 줍니다.
   - `• 같은 제목의 글이 이미 있어서` → 아무것도 하지 않습니다.
   - 종료 코드 2 (로그인 만료, 보안 확인) → 사용자에게 `login`을 다시 해 달라고 알리고 멈춥니다.
   - 그 밖의 실패 → 출력된 스크린샷 경로를 읽어 원인을 보고, 한 번만 다시 시도합니다. 또 실패하면 멈추고 스크린샷과 함께 알립니다. 반복 시도하지 않습니다(계정 제한 위험).

## 한계와 주의
- 네이버 화면 구조가 바뀌면 스크립트의 선택자를 고쳐야 합니다.
- 자동 게시는 네이버가 어뷰징으로 보고 계정을 제한할 수 있습니다. 하루 한 편만 올립니다.
- 클라우드 서버에서 실행하면 해외 IP로 보여 로그인 보안 확인이 자주 뜹니다. 사용자 PC의 Claude Code에서 실행하세요.
- 매일 자동으로 돌리려면 그 PC의 Claude 데스크톱 앱 예약 작업에 "today-github 폴더에서 /today-post 후 /naver-post 실행"을 걸어 둡니다.
