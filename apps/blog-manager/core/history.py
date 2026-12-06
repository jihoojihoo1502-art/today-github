"""이미 쓴 소재와 발행 기록. 새 소재를 고를 때 중복을 피하는 데 쓴다."""
from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta

from .config import app_dir

KST = timezone(timedelta(hours=9))

# 앱을 처음 실행할 때 넣어 두는 기존 원고 소재 (프로젝트 기록 기준)
SEED = [
    {"title": "LocalSend 갤럭시→PC 사진 전송", "repo": "localsend/localsend", "status": "기존 원고"},
    {"title": "ScreenToGif 메뉴 설명 GIF", "repo": "NickeManarin/ScreenToGif", "status": "기존 원고"},
    {"title": "Excalidraw 세 칸 도식", "repo": "excalidraw/excalidraw", "status": "기존 원고"},
    {"title": "Pixelorama 고양이 눈 깜빡임", "repo": "Orama-Interactive/Pixelorama", "status": "기존 원고"},
    {"title": "GitHub Releases 실행 파일 찾기", "repo": "docs.github.com/releases", "status": "기존 원고"},
    {"title": "PowerRename 사진 이름 일괄 변경", "repo": "microsoft/PowerToys", "status": "기존 원고"},
    {"title": "Godot 공식 데모 Dodge the Creeps", "repo": "godotengine/godot-demo-projects", "status": "기존 원고"},
    {"title": "Apollo-11 소스코드", "repo": "chrislgarry/Apollo-11", "status": "기존 원고"},
]


def _path():
    return app_dir() / "history.json"


def load() -> list[dict]:
    p = _path()
    if not p.exists():
        save(SEED)
        return list(SEED)
    return json.loads(p.read_text(encoding="utf-8"))


def save(items: list[dict]) -> None:
    _path().write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def add(title: str, repo: str, status: str, url: str = "", folder: str = "") -> None:
    items = load()
    items.append({
        "date": datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        "title": title, "repo": repo, "status": status, "url": url, "folder": folder,
    })
    save(items)


def used_summary() -> str:
    return "\n".join(f"- {i.get('repo','')} : {i.get('title','')}" for i in load())
