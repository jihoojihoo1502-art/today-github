"""네이버 블로그 공식 스마트에디터를 브라우저로 조작해 글을 발행한다.

네이버 블로그 글쓰기 오픈 API는 2020-05-06에 종료됐다(https://developers.naver.com/notice/article/7527).
그래서 이 프로그램은 사용자의 PC에 있는 Edge(또는 Chrome)를 전용 프로필로 열어
사용자가 직접 로그인한 세션으로 공식 편집기 화면을 조작한다. 아이디·비밀번호는 저장하지 않는다.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from .config import Settings, profile_dir

TITLE_SEL = ".se-documentTitle .se-text-paragraph"
BODY_SEL = ".se-component.se-text .se-text-paragraph"
IMAGE_BTN = "button.se-image-toolbar-button, button[data-name='image']"
IMAGE_COMP = ".se-component.se-image"
PUBLISH_BTN = "button[data-click-area='tpb.publish'], button[class*='publish_btn']"
CONFIRM_BTN = "button[data-click-area='tpb*i.publish'], div[class*='layer_btn'] button[class*='confirm_btn']"
TAG_INPUT = "#tag-input, input[placeholder*='태그']"


class PublishError(RuntimeError):
    pass


class NaverPublisher:
    def __init__(self, settings: Settings, log=print):
        self.s = settings
        self.log = log
        self._pw = None
        self.ctx = None
        self.page = None

    # ---------- 브라우저 ----------
    def __enter__(self):
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        args = dict(user_data_dir=str(profile_dir()), headless=False, no_viewport=True,
                    args=["--start-maximized"], locale="ko-KR")
        try:
            self.ctx = self._pw.chromium.launch_persistent_context(channel=self.s.browser_channel, **args)
        except Exception:
            other = "chrome" if self.s.browser_channel == "msedge" else "msedge"
            self.log(f"  {self.s.browser_channel} 실행 실패, {other}로 다시 시도합니다.")
            self.ctx = self._pw.chromium.launch_persistent_context(channel=other, **args)
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        return self

    def __exit__(self, *exc):
        try:
            if self.ctx:
                self.ctx.close()
        finally:
            if self._pw:
                self._pw.stop()

    # ---------- 로그인 ----------
    def is_logged_in(self) -> bool:
        return any(c["name"] == "NID_AUT" for c in self.ctx.cookies("https://naver.com"))

    def login_interactive(self, timeout_s: int = 600) -> bool:
        if not self.is_logged_in():
            self.page.goto("https://nid.naver.com/nidlogin.login?url=https%3A%2F%2Fblog.naver.com%2F" + self.s.blog_id)
            self.log("  브라우저 창에서 네이버에 직접 로그인해 주세요. (아이디·비밀번호는 프로그램이 저장하지 않습니다)")
        end = time.time() + timeout_s
        while time.time() < end:
            if self.is_logged_in():
                self.log("  네이버 로그인 확인됨")
                return True
            self.page.wait_for_timeout(1500)
        return False

    # ---------- 편집기 ----------
    def _editor(self):
        """편집기는 iframe(mainFrame) 안에 있을 때와 페이지에 바로 있을 때가 있다."""
        for fr in [self.page.main_frame] + list(self.page.frames):
            try:
                if fr.locator(".se-documentTitle").count():
                    return fr
            except Exception:
                continue
        return None

    def open_editor(self):
        url = f"https://blog.naver.com/{self.s.blog_id}/postwrite"
        self.page.goto(url, wait_until="domcontentloaded")
        if "nid.naver.com" in self.page.url or not self.is_logged_in():
            if not self.login_interactive():
                raise PublishError("네이버 로그인을 기다리다 시간이 지났습니다.")
            self.page.goto(url, wait_until="domcontentloaded")
        ed = None
        for _ in range(40):
            ed = self._editor()
            if ed:
                break
            self.page.wait_for_timeout(500)
        if not ed:
            raise PublishError(f"스마트에디터를 찾지 못했습니다. 현재 주소: {self.page.url}")
        self.page.wait_for_timeout(2500)
        # '작성 중인 글이 있습니다' 팝업: 기존 임시 글은 그대로 두고 새 글로 시작
        try:
            pop = ed.locator(".se-popup-button-cancel")
            if pop.count() and pop.first.is_visible():
                pop.first.click()
                self.log("  이전에 작성 중이던 글은 임시 저장 상태로 두고 새 글로 시작합니다.")
                self.page.wait_for_timeout(800)
        except Exception:
            pass
        try:
            hp = ed.locator(".se-help-panel-close-button")
            if hp.count() and hp.first.is_visible():
                hp.first.click()
        except Exception:
            pass
        title_now = ed.locator(TITLE_SEL).first.inner_text().strip()
        if title_now:
            raise PublishError("편집기에 다른 글이 이미 들어 있어 덮어쓰지 않았습니다.")
        return ed

    def _type_lines(self, text: str, bold: bool = False):
        kb = self.page.keyboard
        if bold:
            kb.press("Control+B")
        lines = text.split("\n")
        for i, line in enumerate(lines):
            if line:
                kb.insert_text(line)
            if i < len(lines) - 1:
                kb.press("Enter")
        if bold:
            kb.press("Control+B")
        kb.press("Enter")
        self.page.wait_for_timeout(120)

    def _insert_image(self, ed, path: Path):
        before = ed.locator(IMAGE_COMP).count()
        with self.page.expect_file_chooser(timeout=15000) as fc:
            ed.locator(IMAGE_BTN).first.click()
        fc.value.set_files(str(path))
        end = time.time() + 90
        while time.time() < end:
            if ed.locator(IMAGE_COMP).count() > before:
                break
            self.page.wait_for_timeout(500)
        else:
            raise PublishError(f"이미지 업로드가 끝나지 않았습니다: {path.name}")
        self.page.wait_for_timeout(1500)
        # 사진 뒤에 새 문단을 만들고 커서를 둔다
        last = ed.locator(IMAGE_COMP).nth(before)
        last.scroll_into_view_if_needed()
        last.click()
        self.page.keyboard.press("Enter")
        self.page.wait_for_timeout(300)

    def fill(self, title: str, blocks: list[dict]) -> int:
        ed = self.open_editor()
        ed.locator(TITLE_SEL).first.click()
        self.page.keyboard.insert_text(title)
        self.log("  제목 입력")
        ed.locator(BODY_SEL).first.click()
        for b in blocks:
            if b["type"] == "image":
                self._insert_image(ed, Path(b["path"]))
                self.log(f"  이미지 삽입: {Path(b['path']).name}")
            elif b["type"] == "heading":
                self._type_lines("■ " + b["text"], bold=True)
            else:
                self._type_lines(b["text"])
        n = ed.locator(IMAGE_COMP).count()
        self.log(f"  본문 입력 완료 (이미지 {n}장)")
        return n

    def publish(self, tags: list[str], naver_category: str = "") -> str:
        ed = self._editor()
        ed.locator(PUBLISH_BTN).first.click()
        self.page.wait_for_timeout(1500)
        if naver_category:
            try:
                ed.locator("button[class*='selectbox_button']").first.click()
                self.page.wait_for_timeout(500)
                ed.locator("[class*='option_list'] label, [class*='option_list'] span", has_text=naver_category).first.click()
                self.log(f"  네이버 카테고리: {naver_category}")
            except Exception:
                self.log(f"  카테고리 '{naver_category}'를 찾지 못해 기본 카테고리로 둡니다.")
        try:
            tag_box = ed.locator(TAG_INPUT).first
            for t in tags[:10]:
                tag_box.click()
                self.page.keyboard.insert_text(t.lstrip("#").replace(" ", ""))
                self.page.keyboard.press("Enter")
                self.page.wait_for_timeout(200)
            self.log(f"  태그 {len(tags[:10])}개 입력")
        except Exception:
            self.log("  태그 입력란을 찾지 못해 태그 없이 진행합니다.")
        before = self.page.url
        ed.locator(CONFIRM_BTN).last.click()
        self.log("  발행 버튼 누름, 게시 주소를 확인하는 중...")
        end = time.time() + 60
        pat = re.compile(rf"(logNo=\d+|blog\.naver\.com/{re.escape(self.s.blog_id)}/\d+)")
        while time.time() < end:
            for u in [self.page.url] + [f.url for f in self.page.frames]:
                m = pat.search(u)
                if m and u != before:
                    no = re.search(r"(\d{6,})", m.group(1)).group(1)
                    return f"https://blog.naver.com/{self.s.blog_id}/{no}"
            self.page.wait_for_timeout(1000)
        raise PublishError("발행 버튼은 눌렀지만 게시 주소를 확인하지 못했습니다. 블로그 글 목록에서 확인해 주세요. "
                           "(중복 발행을 막기 위해 다시 누르지 않았습니다)")
