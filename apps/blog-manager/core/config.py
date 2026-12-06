"""설정과 저장 위치. API 키는 코드에 넣지 않고 사용자가 프로그램에서 입력한다."""
from __future__ import annotations

import base64
import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_NAME = "GithubBalgulNote"


def app_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    d = Path(base) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def profile_dir() -> Path:
    """네이버 로그인 상태가 남는 전용 브라우저 프로필."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".cache")
    d = Path(base) / APP_NAME / "browser-profile"
    d.mkdir(parents=True, exist_ok=True)
    return d


def posts_dir() -> Path:
    d = Path.home() / "Documents" / "깃허브발굴노트"
    d.mkdir(parents=True, exist_ok=True)
    return d


def resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "resources" / name


# ---- Windows DPAPI로 비밀값 보호 (다른 OS에서는 base64만) ----
def _protect(text: str) -> str:
    if not text:
        return ""
    raw = text.encode("utf-8")
    if os.name == "nt":
        try:
            raw = _dpapi(raw, encrypt=True)
            return "dpapi:" + base64.b64encode(raw).decode()
        except Exception:
            pass
    return "b64:" + base64.b64encode(raw).decode()


def _unprotect(value: str) -> str:
    if not value:
        return ""
    kind, _, data = value.partition(":")
    raw = base64.b64decode(data)
    if kind == "dpapi":
        raw = _dpapi(raw, encrypt=False)
    return raw.decode("utf-8")


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = BLOB(len(data), buf)
    blob_out = BLOB()
    crypt32 = ctypes.windll.crypt32
    fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out))
    if not ok:
        raise OSError("DPAPI 실패")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


DEFAULT_CATEGORIES = [
    "자료를 옮기고 설명하기",
    "그림과 게임으로 배우기",
    "깃허브에서 길 찾기",
    "다시 찾아 쓸 자료 정리",
]


@dataclass
class Settings:
    anthropic_api_key: str = ""
    github_token: str = ""
    model: str = "claude-opus-5-5"
    effort: str = "high"
    blog_id: str = "ihitihit"
    categories: list[str] = field(default_factory=lambda: list(DEFAULT_CATEGORIES))
    # 프로그램 카테고리 -> 네이버 블로그 카테고리 이름 (비우면 블로그 기본값 유지)
    naver_category_map: dict[str, str] = field(default_factory=dict)
    auto_publish: bool = True
    browser_channel: str = "msedge"  # msedge 또는 chrome
    skill_override_path: str = ""  # 새 플러그인 zip/SKILL.md를 불러오면 여기에 경로 저장

    @classmethod
    def load(cls) -> "Settings":
        p = app_dir() / "settings.json"
        s = cls()
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            for k, v in data.items():
                if k in ("anthropic_api_key", "github_token"):
                    try:
                        v = _unprotect(v)
                    except Exception:
                        v = ""
                if hasattr(s, k):
                    setattr(s, k, v)
        return s

    def save(self) -> None:
        data = asdict(self)
        data["anthropic_api_key"] = _protect(self.anthropic_api_key)
        data["github_token"] = _protect(self.github_token)
        (app_dir() / "settings.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def skill_text(self) -> str:
        """플러그인 글쓰기 지침(SKILL.md). 사용자가 새 플러그인을 불러왔으면 그것을 쓴다."""
        if self.skill_override_path and Path(self.skill_override_path).exists():
            return Path(self.skill_override_path).read_text(encoding="utf-8")
        return resource_path("SKILL.md").read_text(encoding="utf-8")


def import_plugin(path: str) -> Path:
    """플러그인 zip 또는 SKILL.md를 불러와 앱 폴더에 저장한다."""
    import zipfile

    dest = app_dir() / "plugin"
    dest.mkdir(exist_ok=True)
    src = Path(path)
    if src.suffix.lower() == ".zip":
        with zipfile.ZipFile(src) as z:
            names = [n for n in z.namelist() if n.endswith("draft-github-post/SKILL.md")]
            if not names:
                names = [n for n in z.namelist() if n.endswith("SKILL.md")]
            if not names:
                raise ValueError("zip 안에 SKILL.md가 없습니다.")
            text = z.read(names[0]).decode("utf-8")
    else:
        text = src.read_text(encoding="utf-8")
    out = dest / "SKILL.md"
    out.write_text(text, encoding="utf-8")
    return out
