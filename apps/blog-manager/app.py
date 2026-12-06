"""깃허브 발굴노트 블로그 매니저 (Windows 데스크톱).

Claude 앱이나 네이버 블로그를 직접 열지 않고 소재 선정 → 원고 → 이미지 → 발행까지 한다.
`--auto` 옵션으로 실행하면 창 없이 한 편을 준비해 발행한다(작업 스케줄러 예약용).
"""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import traceback
import webbrowser
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core import history, pipeline
from core.config import Settings, app_dir, import_plugin, posts_dir

VERSION = "0.1.0"
MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-haiku-5-5"]
TASK_NAME = "GithubBalgulNote-DailyPost"


def file_logger():
    log_path = app_dir() / "auto.log"

    def log(msg):
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")
    return log


def run_auto():
    log = file_logger()
    s = Settings.load()
    try:
        post = pipeline.prepare(s, log)
        pipeline.publish(s, post, log)
    except Exception as e:
        log("실패: " + str(e))
        log(traceback.format_exc())
        history.add("(자동 실행 실패)", "", f"실패: {e}")
        sys.exit(1)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"깃허브 발굴노트 블로그 매니저 {VERSION}")
        self.geometry("1100x780")
        self.minsize(900, 640)
        self.s = Settings.load()
        self.q: queue.Queue = queue.Queue()
        self.post: pipeline.Post | None = None
        self.busy = False

        style = ttk.Style(self)
        try:
            style.theme_use("vista" if os.name == "nt" else "clam")
        except tk.TclError:
            pass
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        self.tab_write = ttk.Frame(nb)
        self.tab_hist = ttk.Frame(nb)
        self.tab_set = ttk.Frame(nb)
        nb.add(self.tab_write, text="  글 만들기·발행  ")
        nb.add(self.tab_hist, text="  발행 기록  ")
        nb.add(self.tab_set, text="  설정  ")
        self._build_write()
        self._build_history()
        self._build_settings()
        self.after(150, self._drain)
        if not self.s.anthropic_api_key:
            nb.select(self.tab_set)
            self.after(400, lambda: messagebox.showinfo(
                "처음 설정", "설정 탭에서 Anthropic API 키를 입력하고, '네이버 로그인'을 한 번 해 주세요."))

    # ------------------------------------------------------------ 글 만들기
    def _build_write(self):
        f = self.tab_write
        top = ttk.Frame(f)
        top.pack(fill="x", pady=(6, 4))
        ttk.Label(top, text="카테고리").pack(side="left")
        self.cat_var = tk.StringVar(value="무작위")
        self.cat_box = ttk.Combobox(top, textvariable=self.cat_var, width=24, state="readonly",
                                    values=["무작위"] + self.s.categories)
        self.cat_box.pack(side="left", padx=6)
        ttk.Label(top, text="저장소 주소/주제 (비우면 Claude가 고름)").pack(side="left", padx=(12, 4))
        self.hint_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.hint_var, width=46).pack(side="left", fill="x", expand=True)

        btns = ttk.Frame(f)
        btns.pack(fill="x", pady=4)
        self.b_all = ttk.Button(btns, text="▶ 한 번에: 원고 준비 + 발행", command=self.on_all)
        self.b_all.pack(side="left")
        self.b_prep = ttk.Button(btns, text="원고만 준비", command=self.on_prepare)
        self.b_prep.pack(side="left", padx=6)
        self.b_pub = ttk.Button(btns, text="준비된 원고 발행", command=self.on_publish, state="disabled")
        self.b_pub.pack(side="left")
        ttk.Button(btns, text="원고 폴더 열기", command=self.open_folder).pack(side="left", padx=6)
        ttk.Button(btns, text="지난 원고 불러오기", command=self.load_post).pack(side="left")
        self.status = ttk.Label(btns, text="대기 중", foreground="#57606a")
        self.status.pack(side="right")

        pw = ttk.PanedWindow(f, orient="vertical")
        pw.pack(fill="both", expand=True, pady=4)
        pv = ttk.LabelFrame(pw, text="원고 미리보기")
        self.preview = tk.Text(pv, wrap="word", font=("Malgun Gothic", 11), height=18)
        sb = ttk.Scrollbar(pv, command=self.preview.yview)
        self.preview.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.preview.pack(fill="both", expand=True)
        lg = ttk.LabelFrame(pw, text="진행 기록")
        self.logbox = tk.Text(lg, wrap="word", height=10, font=("Consolas", 10), background="#f6f8fa")
        self.logbox.pack(fill="both", expand=True)
        pw.add(pv, weight=3)
        pw.add(lg, weight=2)

    def log(self, msg):
        self.q.put(("log", msg))

    def _drain(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.logbox.insert("end", f"[{datetime.now():%H:%M:%S}] {val}\n")
                    self.logbox.see("end")
                elif kind == "post":
                    self.show_post(val)
                elif kind == "done":
                    self.busy = False
                    self._set_buttons()
                    self.status.config(text=val)
                    self.refresh_history()
                elif kind == "error":
                    messagebox.showerror("문제가 생겼습니다", val)
        except queue.Empty:
            pass
        self.after(150, self._drain)

    def _set_buttons(self):
        st = "disabled" if self.busy else "normal"
        self.b_all.config(state=st)
        self.b_prep.config(state=st)
        self.b_pub.config(state="normal" if (self.post and not self.busy and not self.post.url) else "disabled")

    def _run(self, label, fn):
        if self.busy:
            return
        self.s = Settings.load()
        self.busy = True
        self._set_buttons()
        self.status.config(text=label)

        def work():
            try:
                fn()
                self.q.put(("done", "완료"))
            except Exception as e:
                self.log("실패: " + str(e))
                self.log(traceback.format_exc().splitlines()[-1])
                self.q.put(("error", str(e)))
                self.q.put(("done", "실패"))
        threading.Thread(target=work, daemon=True).start()

    def _category(self):
        c = self.cat_var.get()
        return None if c == "무작위" else c

    def _prepare(self):
        post = pipeline.prepare(self.s, self.log, self._category(), self.hint_var.get().strip())
        self.post = post
        self.q.put(("post", post))

    def _publish(self):
        url = pipeline.publish(self.s, self.post, self.log)
        if url:
            self.q.put(("post", self.post))

    def on_prepare(self):
        self._run("원고 준비 중...", self._prepare)

    def on_publish(self):
        self._run("발행 중...", self._publish)

    def on_all(self):
        self._run("원고 준비 + 발행 중...", lambda: (self._prepare(), self._publish()))

    def show_post(self, post):
        self.preview.delete("1.0", "end")
        if post.url:
            self.preview.insert("end", f"게시 주소: {post.url}\n\n")
        self.preview.insert("end", post.as_text())
        self._set_buttons()

    def open_folder(self):
        target = self.post.folder if self.post else posts_dir()
        if os.name == "nt":
            os.startfile(target)  # noqa
        else:
            subprocess.Popen(["xdg-open", str(target)])

    def load_post(self):
        d = filedialog.askdirectory(initialdir=str(posts_dir()), title="원고 폴더 선택")
        if d and (Path(d) / "post.json").exists():
            self.post = pipeline.Post.load(Path(d))
            self.show_post(self.post)

    # ------------------------------------------------------------ 발행 기록
    def _build_history(self):
        f = self.tab_hist
        cols = ("date", "title", "repo", "status", "url")
        self.tree = ttk.Treeview(f, columns=cols, show="headings")
        for c, t, w in zip(cols, ("날짜", "제목", "저장소", "상태", "게시 주소"), (120, 360, 220, 90, 260)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True, pady=6)
        self.tree.bind("<Double-1>", self._open_hist)
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Button(bar, text="새로고침", command=self.refresh_history).pack(side="left")
        ttk.Button(bar, text="블로그 열기", command=lambda: webbrowser.open(f"https://blog.naver.com/{self.s.blog_id}")).pack(side="left", padx=6)
        ttk.Label(bar, text="두 번 누르면 게시 글이나 원고 폴더가 열립니다.").pack(side="left", padx=10)
        self.refresh_history()

    def refresh_history(self):
        self.tree.delete(*self.tree.get_children())
        for i, h in enumerate(reversed(history.load())):
            self.tree.insert("", "end", iid=str(i), values=(h.get("date", ""), h.get("title", ""), h.get("repo", ""),
                                                             h.get("status", ""), h.get("url", "")))

    def _open_hist(self, _e):
        sel = self.tree.selection()
        if not sel:
            return
        h = list(reversed(history.load()))[int(sel[0])]
        if h.get("url"):
            webbrowser.open(h["url"])
        elif h.get("folder") and Path(h["folder"]).exists():
            self.post = pipeline.Post.load(Path(h["folder"]))
            self.show_post(self.post)

    # ------------------------------------------------------------ 설정
    def _build_settings(self):
        f = ttk.Frame(self.tab_set)
        f.pack(fill="both", expand=True, padx=12, pady=10)
        r = 0

        def row(label, widget, note=""):
            nonlocal r
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="nw", pady=4)
            widget.grid(row=r, column=1, sticky="we", pady=4)
            if note:
                ttk.Label(f, text=note, foreground="#57606a").grid(row=r, column=2, sticky="w", padx=8)
            r += 1

        self.v_key = tk.StringVar(value=self.s.anthropic_api_key)
        row("Anthropic API 키", ttk.Entry(f, textvariable=self.v_key, show="•", width=60),
            "console.anthropic.com에서 발급. 이 PC에만 암호화해 저장")
        self.v_gh = tk.StringVar(value=self.s.github_token)
        row("GitHub 토큰 (선택)", ttk.Entry(f, textvariable=self.v_gh, show="•", width=60), "없어도 됨. 조회 한도를 늘릴 때만")
        self.v_model = tk.StringVar(value=self.s.model)
        row("Claude 모델", ttk.Combobox(f, textvariable=self.v_model, values=MODELS, width=30))
        self.v_effort = tk.StringVar(value=self.s.effort)
        row("생각 깊이(effort)", ttk.Combobox(f, textvariable=self.v_effort, values=["low", "medium", "high", "xhigh"], width=30, state="readonly"))
        self.v_blog = tk.StringVar(value=self.s.blog_id)
        row("네이버 블로그 ID", ttk.Entry(f, textvariable=self.v_blog, width=30))
        self.t_cats = tk.Text(f, height=5, width=60)
        self.t_cats.insert("1.0", "\n".join(self.s.categories))
        row("글 카테고리 (한 줄에 하나)", self.t_cats, "이 중에서 무작위로 고릅니다")
        self.t_map = tk.Text(f, height=4, width=60)
        self.t_map.insert("1.0", "\n".join(f"{k} = {v}" for k, v in self.s.naver_category_map.items()))
        row("네이버 카테고리 연결 (선택)", self.t_map, "예: 깃허브에서 길 찾기 = 깃허브 기초")
        self.v_chan = tk.StringVar(value=self.s.browser_channel)
        row("브라우저", ttk.Combobox(f, textvariable=self.v_chan, values=["msedge", "chrome"], width=30, state="readonly"))
        self.v_auto = tk.BooleanVar(value=self.s.auto_publish)
        row("자동 발행", ttk.Checkbutton(f, text="마지막 '발행' 버튼까지 자동으로 누르기 (끄면 발행 직전에 멈춤)", variable=self.v_auto))
        self.v_time = tk.StringVar(value="09:00")
        sched = ttk.Frame(f)
        ttk.Entry(sched, textvariable=self.v_time, width=8).pack(side="left")
        ttk.Button(sched, text="매일 이 시간에 자동 발행 등록", command=self.schedule_on).pack(side="left", padx=6)
        ttk.Button(sched, text="예약 해제", command=self.schedule_off).pack(side="left")
        row("매일 자동 발행", sched, "Windows 작업 스케줄러 사용 (PC가 켜져 있어야 함)")
        plug = ttk.Frame(f)
        self.l_plug = ttk.Label(plug, text=self.s.skill_override_path or "내장 지침 (github-blog-notes 1.1.0)")
        self.l_plug.pack(side="left")
        ttk.Button(plug, text="플러그인 zip 불러오기", command=self.load_plugin).pack(side="left", padx=8)
        row("글쓰기 지침", plug)
        acts = ttk.Frame(f)
        ttk.Button(acts, text="설정 저장", command=self.save_settings).pack(side="left")
        ttk.Button(acts, text="네이버 로그인 (최초 1회)", command=self.naver_login).pack(side="left", padx=8)
        row("", acts)
        f.columnconfigure(1, weight=1)

    def save_settings(self, quiet=False):
        s = self.s
        s.anthropic_api_key = self.v_key.get().strip()
        s.github_token = self.v_gh.get().strip()
        s.model = self.v_model.get().strip() or "claude-opus-5-5"
        s.effort = self.v_effort.get()
        s.blog_id = self.v_blog.get().strip() or "ihitihit"
        cats = [c.strip() for c in self.t_cats.get("1.0", "end").splitlines() if c.strip()]
        s.categories = cats or s.categories
        mp = {}
        for line in self.t_map.get("1.0", "end").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                if k.strip() and v.strip():
                    mp[k.strip()] = v.strip()
        s.naver_category_map = mp
        s.browser_channel = self.v_chan.get()
        s.auto_publish = self.v_auto.get()
        s.save()
        self.cat_box.config(values=["무작위"] + s.categories)
        if not quiet:
            messagebox.showinfo("저장", "설정을 저장했습니다.")

    def load_plugin(self):
        p = filedialog.askopenfilename(title="github-blog-notes 플러그인 zip 또는 SKILL.md",
                                       filetypes=[("플러그인", "*.zip *.md"), ("모든 파일", "*.*")])
        if not p:
            return
        try:
            out = import_plugin(p)
            self.s.skill_override_path = str(out)
            self.s.save()
            self.l_plug.config(text=str(out))
            messagebox.showinfo("불러오기", "새 글쓰기 지침을 적용했습니다.")
        except Exception as e:
            messagebox.showerror("불러오기 실패", str(e))

    def naver_login(self):
        self.save_settings(quiet=True)

        def work():
            from core.naver_publisher import NaverPublisher
            with NaverPublisher(self.s, self.log) as nv:
                ok = nv.login_interactive()
                if ok:
                    nv.page.goto(f"https://blog.naver.com/{self.s.blog_id}")
                    nv.page.wait_for_timeout(3000)
            if not ok:
                raise RuntimeError("로그인을 확인하지 못했습니다.")
        self._run("네이버 로그인 대기 중...", work)

    def schedule_on(self):
        self.save_settings(quiet=True)
        t = self.v_time.get().strip()
        exe = sys.executable if getattr(sys, "frozen", False) else f'{sys.executable}" "{Path(__file__).resolve()}'
        cmd = ["schtasks", "/Create", "/F", "/SC", "DAILY", "/TN", TASK_NAME, "/ST", t, "/TR", f'"{exe}" --auto']
        try:
            out = subprocess.run(cmd, capture_output=True, text=True)
            if out.returncode:
                raise RuntimeError(out.stderr or out.stdout)
            messagebox.showinfo("예약", f"매일 {t}에 새 글 한 편을 준비해 발행하도록 등록했습니다.\n기록: {app_dir() / 'auto.log'}")
        except Exception as e:
            messagebox.showerror("예약 실패", str(e))

    def schedule_off(self):
        out = subprocess.run(["schtasks", "/Delete", "/F", "/TN", TASK_NAME], capture_output=True, text=True)
        messagebox.showinfo("예약 해제", "해제했습니다." if out.returncode == 0 else (out.stderr or "등록된 예약이 없습니다."))


def run_selftest(out_dir: str):
    """빌드 확인용: 이미지 생성과 브라우저(Edge) 실행이 exe 안에서 되는지 점검한다."""
    import tempfile
    from core import images
    from core.config import resource_path
    d = Path(out_dir or tempfile.mkdtemp())
    d.mkdir(parents=True, exist_ok=True)
    assert "깃허브 발굴노트" in resource_path("SKILL.md").read_text(encoding="utf-8")
    images.install_infographic("자체 점검", [{"title": "하나", "detail": "둘"}], "https://github.com", d / "install.png")
    images.comparison_image({"title": "비교", "columns": ["A", "B"], "rows": [{"feature": "x", "values": ["1", "2"]}]},
                            "https://github.com", d / "compare.png")
    shot = images.page_screenshot("https://github.com/jihoojihoo1502-art/today-github", d / "shot.png", "msedge")
    assert shot and shot.exists(), "Edge 캡처 실패"
    (d / "selftest.txt").write_text("OK", encoding="utf-8")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        try:
            run_selftest(sys.argv[-1] if len(sys.argv) > 2 else "")
        except Exception:
            (app_dir() / "selftest-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            if len(sys.argv) > 2:
                Path(sys.argv[-1]).mkdir(parents=True, exist_ok=True)
                (Path(sys.argv[-1]) / "selftest-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            sys.exit(1)
    elif "--auto" in sys.argv:
        run_auto()
    else:
        App().mainloop()
