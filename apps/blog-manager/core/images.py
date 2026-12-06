"""글에 넣을 이미지 준비: 실제 프로그램 화면, 설치 방법 인포그래픽, 기능 비교 이미지, 작동 GIF."""
from __future__ import annotations

import io
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import github_source

W = 1080
BG = (247, 248, 250)
INK = (31, 35, 40)
SUB = (87, 96, 106)
ACCENT = (35, 134, 54)   # GitHub 초록
ACCENT2 = (9, 105, 218)  # GitHub 파랑
LINE = (208, 215, 222)

FONT_CANDIDATES = {
    "regular": [r"C:\Windows\Fonts\malgun.ttf", "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
                "/usr/share/fonts/truetype/nanum/NanumSquareRoundR.ttf"],
    "bold": [r"C:\Windows\Fonts\malgunbd.ttf", "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
             "/usr/share/fonts/truetype/nanum/NanumSquareRoundB.ttf"],
}


def font(size: int, bold: bool = False):
    for p in FONT_CANDIDATES["bold" if bold else "regular"] + FONT_CANDIDATES["regular"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def wrap(draw, text: str, f, width: int) -> list[str]:
    lines, cur = [], ""
    for ch in text.replace("\r", ""):
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if draw.textlength(cur + ch, font=f) > width and cur:
            # 공백 기준으로 자를 수 있으면 단어를 넘기지 않는다
            if " " in cur.strip():
                head, _, tail = cur.rpartition(" ")
                lines.append(head)
                cur = tail + ch
            else:
                lines.append(cur)
                cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def _footer(draw, y, text):
    f = font(22)
    draw.text((60, y), text, font=f, fill=SUB)


# ---------------- 설치 방법 인포그래픽 ----------------
def install_infographic(title: str, steps: list[dict], source: str, out: Path) -> Path:
    steps = steps[:6] or [{"title": "공식 배포처에서 받기", "detail": source}]
    tmp = Image.new("RGB", (W, 100))
    d = ImageDraw.Draw(tmp)
    ft, fs, fd = font(46, True), font(32, True), font(27)
    title_lines = wrap(d, title, ft, W - 120)
    blocks = []
    for s in steps:
        dl = wrap(d, s.get("detail", ""), fd, W - 240)
        blocks.append((wrap(d, s.get("title", ""), fs, W - 240), dl))
    h = 70 + len(title_lines) * 60 + 50
    for tl, dl in blocks:
        h += 40 + len(tl) * 44 + len(dl) * 38 + 30
    h += 110
    img = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 14], fill=ACCENT)
    y = 60
    d.text((60, y - 12), "설치 방법 한눈에 보기", font=font(26, True), fill=ACCENT)
    y += 30
    for line in title_lines:
        d.text((60, y), line, font=ft, fill=INK)
        y += 60
    y += 20
    for i, (tl, dl) in enumerate(blocks, 1):
        card_h = len(tl) * 44 + len(dl) * 38 + 50
        d.rounded_rectangle([50, y, W - 50, y + card_h], radius=22, fill=(255, 255, 255), outline=LINE, width=2)
        cx, cy = 110, y + 50
        d.ellipse([cx - 32, cy - 32, cx + 32, cy + 32], fill=ACCENT2)
        num = str(i)
        nf = font(34, True)
        d.text((cx - d.textlength(num, font=nf) / 2, cy - 22), num, font=nf, fill=(255, 255, 255))
        ty = y + 22
        for line in tl:
            d.text((175, ty), line, font=fs, fill=INK)
            ty += 44
        for line in dl:
            d.text((175, ty), line, font=fd, fill=SUB)
            ty += 38
        if i < len(blocks):
            d.line([cx, y + card_h, cx, y + card_h + 30], fill=ACCENT2, width=4)
        y += card_h + 30
    _footer(d, h - 70, f"깃허브 발굴노트 · 공식 자료를 바탕으로 만든 설명용 그림 · {source}")
    img.save(out)
    return out


# ---------------- 기능 비교 이미지 ----------------
def comparison_image(comp: dict, source: str, out: Path) -> Path:
    cols = comp.get("columns") or ["이 도구", "대안"]
    rows = comp.get("rows") or []
    n = len(cols)
    first_w = 300
    col_w = (W - 100 - first_w) // max(n, 1)
    tmp = ImageDraw.Draw(Image.new("RGB", (W, 100)))
    fh, fc = font(28, True), font(26)
    head_lines = [wrap(tmp, c, fh, col_w - 30) for c in cols]
    head_h = max(len(h) for h in head_lines) * 36 + 36
    row_layout = []
    for r in rows:
        vals = (r.get("values") or []) + [""] * n
        cells = [wrap(tmp, r.get("feature", ""), font(26, True), first_w - 30)] + \
                [wrap(tmp, v, fc, col_w - 30) for v in vals[:n]]
        row_layout.append((cells, max(len(c) for c in cells) * 34 + 34))
    title_lines = wrap(tmp, comp.get("title") or "기능 비교", font(42, True), W - 120)
    h = 60 + 40 + len(title_lines) * 56 + 30 + head_h + sum(r[1] for r in row_layout) + 110
    img = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 14], fill=ACCENT2)
    y = 48
    d.text((60, y), "기능 비교", font=font(26, True), fill=ACCENT2)
    y += 40
    for line in title_lines:
        d.text((60, y), line, font=font(42, True), fill=INK)
        y += 56
    y += 20
    x0 = 50
    d.rounded_rectangle([x0, y, W - 50, y + head_h + sum(r[1] for r in row_layout)], radius=18,
                        fill=(255, 255, 255), outline=LINE, width=2)
    d.rounded_rectangle([x0, y, W - 50, y + head_h], radius=18, fill=(36, 41, 47))
    d.rectangle([x0, y + head_h - 18, W - 50, y + head_h], fill=(36, 41, 47))
    for i, hl in enumerate(head_lines):
        cx = x0 + first_w + i * col_w + 15
        ty = y + 18
        for line in hl:
            d.text((cx, ty), line, font=fh, fill=(255, 255, 255))
            ty += 36
    y += head_h
    for ri, (cells, rh) in enumerate(row_layout):
        if ri % 2 == 1:
            d.rectangle([x0 + 2, y, W - 52, y + rh], fill=(246, 248, 250))
        for ci, cell in enumerate(cells):
            cx = x0 + 15 if ci == 0 else x0 + first_w + (ci - 1) * col_w + 15
            ty = y + 17
            for line in cell:
                d.text((cx, ty), line, font=font(26, True) if ci == 0 else fc, fill=INK)
                ty += 34
        d.line([x0, y + rh, W - 50, y + rh], fill=LINE, width=1)
        y += rh
    _footer(d, h - 70, f"깃허브 발굴노트 · 공식 문서 기준 비교(설명용 그림) · {source}")
    img.save(out)
    return out


# ---------------- 실제 화면과 GIF ----------------
def pick_readme_media(image_urls: list[str], workdir: Path, log=print) -> tuple[Path | None, Path | None, str, str]:
    """README 이미지 중 실제 화면 한 장과 작동 GIF 한 개를 고른다."""
    shot = gif = None
    shot_url = gif_url = ""
    for i, url in enumerate(image_urls[:15]):
        if shot and gif:
            break
        tmp = workdir / f"readme_{i}"
        if not github_source.download(url, tmp):
            continue
        try:
            im = Image.open(io.BytesIO(tmp.read_bytes()))  # 파일을 잠그지 않도록 메모리로 연다
            w, h = im.size
            animated = getattr(im, "is_animated", False)
        except Exception:
            continue
        if w < 400 or h < 200:
            continue
        if animated and im.format == "GIF":
            if not gif and tmp.stat().st_size <= 10 * 1024 * 1024:
                gif = workdir / "demo.gif"
                gif.write_bytes(tmp.read_bytes())
                gif_url = url
            if not shot:  # 첫 프레임을 정지 화면으로도 쓴다
                im.seek(0)
                shot = workdir / "screenshot.png"
                im.convert("RGB").save(shot)
                shot_url = url
            continue
        if not shot:
            shot = workdir / "screenshot.png"
            im.convert("RGB").save(shot)
            shot_url = url
    return shot, gif, shot_url, gif_url


def page_screenshot(url: str, out: Path, channel: str = "msedge", log=print) -> Path | None:
    """공식 사이트나 GitHub 페이지의 실제 화면을 캡처한다 (로그인 없는 일반 창)."""
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as p:
            try:
                b = p.chromium.launch(channel=channel, headless=True)
            except Exception:
                b = p.chromium.launch(channel="chrome", headless=True)
            pg = b.new_page(viewport={"width": 1280, "height": 860}, device_scale_factor=1, locale="ko-KR")
            pg.goto(url, wait_until="load", timeout=45000)
            pg.wait_for_timeout(1500)
            pg.screenshot(path=str(out))
            b.close()
        return out
    except Exception as e:
        log(f"  화면 캡처 실패: {e}")
        return None


def shrink(path: Path, max_w: int = 1600) -> Path:
    im = Image.open(path)
    if getattr(im, "is_animated", False):
        return path
    if im.width > max_w:
        im = im.resize((max_w, int(im.height * max_w / im.width)))
        im.save(path)
    return path
