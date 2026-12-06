"""소재 선정 → 자료 확인 → 원고 → 이미지 → 발행까지 한 번에 묶는다."""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import requests

from . import github_source, history, images
from .claude_writer import KST, ClaudeWriter
from .config import Settings, posts_dir

REQUIRED = ("screenshot", "install", "compare")


@dataclass
class Post:
    category: str
    topic: dict
    folder: Path
    title: str = ""
    blocks: list[dict] = field(default_factory=list)  # type: paragraph/heading/image(+path)
    tags: list[str] = field(default_factory=list)
    source_url: str = ""
    url: str = ""

    def as_text(self) -> str:
        out = [f"제목: {self.title}", ""]
        for b in self.blocks:
            if b["type"] == "image":
                out.append(f"[이미지: {Path(b['path']).name}]")
            elif b["type"] == "heading":
                out.append(f"■ {b['text']}")
            else:
                out.append(b["text"])
            out.append("")
        out.append("태그: " + ", ".join(self.tags))
        return "\n".join(out)

    def save(self):
        (self.folder / "원고.txt").write_text(self.as_text(), encoding="utf-8")
        data = {"category": self.category, "topic": self.topic, "title": self.title, "blocks": self.blocks,
                "tags": self.tags, "source_url": self.source_url, "url": self.url}
        (self.folder / "post.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, folder: Path) -> "Post":
        d = json.loads((folder / "post.json").read_text(encoding="utf-8"))
        return cls(category=d["category"], topic=d["topic"], folder=folder, title=d["title"],
                   blocks=d["blocks"], tags=d["tags"], source_url=d.get("source_url", ""), url=d.get("url", ""))


def _slug(text: str) -> str:
    return re.sub(r"[^\w가-힣-]+", "-", text).strip("-")[:40] or "post"


def _docs_text(url: str) -> str:
    try:
        html = requests.get(url, timeout=30, headers={"User-Agent": "github-balgul-note-desktop"}).text
    except Exception:
        return ""
    html = re.sub(r"(?s)<(script|style|nav|header|footer)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", text)[:30000]


def prepare(settings: Settings, log=print, category: str | None = None, hint: str = "") -> Post:
    writer = ClaudeWriter(settings, log)
    category = category or random.choice(settings.categories)
    log(f"1/5 카테고리 무작위 선택: {category}")

    log("2/5 Claude가 소재를 고르는 중 (웹 검색 포함)...")
    topic = writer.pick_topic(category, history.used_summary(), hint)
    log(f"  소재: {topic.get('working_title')} / {topic.get('repo') or topic.get('docs_url')}")

    log("3/5 공식 자료 확인 중...")
    info = None
    sources = ""
    if topic.get("repo"):
        info = github_source.fetch_repo(github_source.parse_repo(topic["repo"]), settings.github_token)
        sources = github_source.source_bundle(info)
        topic["repo"] = info.full_name
    if topic.get("docs_url"):
        sources += f"\n\n===== GitHub Docs 원문 ({topic['docs_url']}) =====\n" + _docs_text(topic["docs_url"])
    if not sources.strip():
        raise RuntimeError("확인할 수 있는 공식 자료가 없어 원고를 쓰지 않았습니다.")
    source_url = topic.get("docs_url") or (info.html_url if info else "")

    stamp = datetime.now(KST).strftime("%Y%m%d-%H%M")
    folder = posts_dir() / f"{stamp}-{_slug(topic.get('working_title') or topic.get('repo', 'post'))}"
    folder.mkdir(parents=True, exist_ok=True)

    # 실제 화면: README 속 공식 이미지 → 없으면 공식 사이트/문서/저장소 페이지 캡처
    shot = gif = None
    shot_src = gif_src = ""
    if info and info.image_urls and not topic.get("kind") == "github_tip":
        shot, gif, shot_url, gif_url = images.pick_readme_media(info.image_urls, folder, log)
        shot_src = f"{info.full_name} 공식 README 이미지" if shot else ""
        gif_src = f"{info.full_name} 공식 README GIF" if gif else ""
    if not shot:
        target = topic.get("docs_url") or (info.homepage if info and info.homepage else "") or (info.html_url if info else "")
        log(f"  README에 쓸 만한 화면이 없어 실제 페이지를 캡처합니다: {target}")
        shot = images.page_screenshot(target, folder / "screenshot.png", settings.browser_channel, log)
        shot_src = f"실제 화면 캡처: {target}"
    if not shot:
        raise RuntimeError("실제 프로그램 화면을 구하지 못해 발행 조건(실제 화면 1장 이상)을 채울 수 없습니다.")
    images.shrink(shot)

    log("4/5 Claude가 원고를 쓰는 중...")
    draft = writer.write_draft(category, topic, sources, has_gif=bool(gif))

    log("  설치 방법 인포그래픽과 기능 비교 이미지를 만드는 중...")
    paths = {
        "screenshot": shot,
        "install": images.install_infographic(draft["title"], draft["install_steps"], source_url, folder / "install.png"),
        "compare": images.comparison_image(draft["comparison"], source_url, folder / "compare.png"),
    }
    if gif:
        paths["gif"] = gif
    captions = {
        "screenshot": f"▲ {draft.get('screenshot_caption') or '실제 프로그램 화면'} (출처: {shot_src})",
        "gif": f"▲ 작동 모습 (출처: {gif_src})",
        "install": "▲ 설치 방법 요약 (공식 자료를 바탕으로 만든 설명용 그림)",
        "compare": "▲ 기능 비교 (공식 문서 기준으로 정리한 설명용 그림)",
    }
    blocks = []
    for b in draft["blocks"]:
        if b["type"] == "image":
            key = b["image"]
            if key in paths:
                blocks.append({"type": "image", "key": key, "path": str(paths[key])})
                blocks.append({"type": "paragraph", "text": captions[key]})
        elif b["text"].strip():
            blocks.append({"type": b["type"], "text": b["text"].strip()})
    post = Post(category=category, topic=topic, folder=folder, title=draft["title"], blocks=blocks,
                tags=draft["tags"], source_url=source_url)
    check_images(post)
    post.save()
    history.add(post.title, topic.get("repo") or topic.get("docs_url", ""), "원고 준비", folder=str(folder))
    log(f"  원고와 이미지 저장: {folder}")
    return post


def check_images(post: Post) -> None:
    keys = {b.get("key") for b in post.blocks if b["type"] == "image" and Path(b["path"]).exists()}
    missing = [k for k in REQUIRED if k not in keys]
    if missing:
        names = {"screenshot": "실제 프로그램 화면", "install": "설치 방법 인포그래픽", "compare": "기능 비교 이미지"}
        raise RuntimeError("필수 이미지가 빠져 발행하지 않습니다: " + ", ".join(names[m] for m in missing))


def publish(settings: Settings, post: Post, log=print) -> str:
    from .naver_publisher import NaverPublisher, PublishError

    check_images(post)
    log("5/5 네이버 스마트에디터에 입력하는 중... (브라우저 창을 건드리지 말아 주세요)")
    with NaverPublisher(settings, log) as nv:
        n = nv.fill(post.title, post.blocks)
        need = sum(1 for b in post.blocks if b["type"] == "image")
        if n < need:
            raise PublishError(f"편집기에 이미지가 {n}장만 들어가 발행을 멈췄습니다 (필요 {need}장).")
        if not settings.auto_publish:
            log("  '발행 직전에 멈추기'가 켜져 있어 여기서 멈춥니다. 확인 후 창을 닫으면 임시 저장됩니다.")
            nv.page.wait_for_event("close", timeout=0)
            return ""
        url = nv.publish(post.tags, settings.naver_category_map.get(post.category, ""))
    post.url = url
    post.save()
    history.add(post.title, post.topic.get("repo") or post.topic.get("docs_url", ""), "발행 완료", url, str(post.folder))
    log(f"발행 완료: {url}")
    return url
