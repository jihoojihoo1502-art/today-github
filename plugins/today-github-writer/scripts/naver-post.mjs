#!/usr/bin/env node
// 네이버 블로그 자동 발행 스크립트 (Playwright)
//
//   node naver-post.mjs login                 # 브라우저 창이 열리면 직접 네이버에 로그인 (처음 한 번)
//   node naver-post.mjs post <글.txt> [--dry-run] [--headed]
//   node naver-post.mjs today                 # git pull 후 한국 시간 오늘 글(naver/YYYY-MM-DD-*.txt)을 발행 (매일 예약용)
//   node naver-post.mjs schedule [HH:MM]      # 이 PC에 매일 'today' 실행을 예약 (기본 10:30, 윈도우/맥/리눅스)
//
// 글.txt 형식: 첫 줄 = 제목, 마지막 '#' 줄 = 태그, 나머지 = 본문
// 설정: 저장소 루트의 naver/config.json  { "blog_id": "...", "category": "...", "visibility": "public" }
// 로그인 세션: ~/.today-github/naver-profile (비밀번호는 저장하지 않고, 브라우저 쿠키만 남습니다)

import { chromium } from "playwright";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const PROFILE = process.env.NAVER_PROFILE_DIR || path.join(os.homedir(), ".today-github", "naver-profile");
const SHOTS = path.join(os.homedir(), ".today-github", "screenshots");
const args = process.argv.slice(2);
const cmd = args[0];
const flag = (f) => args.includes(f);

function die(msg, code = 1) {
  console.error(`✗ ${msg}`);
  process.exit(code);
}

function findConfig(start) {
  let dir = path.resolve(start);
  while (true) {
    const p = path.join(dir, "naver", "config.json");
    if (fs.existsSync(p)) return JSON.parse(fs.readFileSync(p, "utf8"));
    const up = path.dirname(dir);
    if (up === dir) return null;
    dir = up;
  }
}

function parsePost(file) {
  const lines = fs.readFileSync(file, "utf8").replace(/\r/g, "").split("\n");
  while (lines.length && !lines[lines.length - 1].trim()) lines.pop();
  const title = lines.shift().trim();
  let tags = [];
  if (lines.length && lines[lines.length - 1].trim().startsWith("#")) {
    tags = lines.pop().trim().split(/\s+/).map((t) => t.replace(/^#/, "")).filter(Boolean);
  }
  while (lines.length && !lines[0].trim()) lines.shift();
  return { title, tags, body: lines };
}

async function launch(headed) {
  fs.mkdirSync(PROFILE, { recursive: true });
  const opts = { headless: !headed, viewport: { width: 1280, height: 900 }, locale: "ko-KR" };
  try {
    // 설치된 크롬이 있으면 그것을 씁니다 (사람이 쓰는 브라우저와 더 비슷해 차단 위험이 적음)
    return await chromium.launchPersistentContext(PROFILE, { ...opts, channel: "chrome" });
  } catch {
    return await chromium.launchPersistentContext(PROFILE, opts);
  }
}

async function shot(page, name) {
  fs.mkdirSync(SHOTS, { recursive: true });
  const p = path.join(SHOTS, `${new Date().toISOString().replace(/[:.]/g, "-")}-${name}.png`);
  await page.screenshot({ path: p, fullPage: false }).catch(() => {});
  return p;
}

async function isLoggedIn(page) {
  await page.goto("https://section.blog.naver.com/BlogHome.naver", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);
  const cookies = await page.context().cookies("https://naver.com");
  return cookies.some((c) => c.name === "NID_AUT");
}

async function login() {
  const ctx = await launch(true);
  const page = ctx.pages()[0] || (await ctx.newPage());
  await page.goto("https://nid.naver.com/nidlogin.login?url=https%3A%2F%2Fblog.naver.com");
  console.log("브라우저 창에서 네이버에 직접 로그인해 주세요. ('로그인 상태 유지'를 켜 두면 오래 유지돼요)");
  console.log("로그인이 끝나면 자동으로 감지해서 창을 닫습니다. (최대 5분)");
  const until = Date.now() + 5 * 60 * 1000;
  while (Date.now() < until) {
    const cookies = await ctx.cookies("https://naver.com");
    if (cookies.some((c) => c.name === "NID_AUT")) {
      console.log("✓ 로그인 세션을 저장했어요:", PROFILE);
      await page.waitForTimeout(1500);
      await ctx.close();
      return;
    }
    await page.waitForTimeout(2000);
  }
  await ctx.close();
  die("5분 안에 로그인이 확인되지 않았어요. 다시 실행해 주세요.");
}

// 편집기는 페이지 자체 또는 mainFrame iframe 안에 있을 수 있음
async function editorFrame(page) {
  for (let i = 0; i < 30; i++) {
    for (const f of page.frames()) {
      if (await f.locator(".se-documentTitle, .se-title-text").count().catch(() => 0)) return f;
    }
    await page.waitForTimeout(1000);
  }
  return null;
}

async function clickIfVisible(loc) {
  if (await loc.first().isVisible().catch(() => false)) {
    await loc.first().click().catch(() => {});
    return true;
  }
  return false;
}

async function post(file) {
  if (!file || !fs.existsSync(file)) die(`글 파일을 찾을 수 없어요: ${file}`);
  const cfg = findConfig(path.dirname(file)) || findConfig(process.cwd());
  if (!cfg?.blog_id) die("naver/config.json 에 blog_id 가 없어요.");
  const { title, tags, body } = parsePost(file);
  const dry = flag("--dry-run");

  const ctx = await launch(flag("--headed"));
  const page = ctx.pages()[0] || (await ctx.newPage());
  try {
    if (!(await isLoggedIn(page))) die("네이버 로그인 세션이 없거나 만료됐어요. 먼저 `login`을 실행해 주세요.", 2);

    // 같은 제목이 이미 있으면 올리지 않음 (하루 한 편, 중복 방지)
    await page.goto(`https://blog.naver.com/PostList.naver?blogId=${cfg.blog_id}&from=postList&categoryNo=0`, { waitUntil: "domcontentloaded" });
    await page.waitForTimeout(2000);
    const listText = (await Promise.all(page.frames().map((f) => f.locator("body").innerText().catch(() => "")))).join("\n");
    if (listText.includes(title)) {
      console.log("• 같은 제목의 글이 이미 있어서 올리지 않았어요:", title);
      return;
    }

    await page.goto(`https://blog.naver.com/${cfg.blog_id}?Redirect=Write`, { waitUntil: "domcontentloaded" });
    if (/nidlogin|captcha/i.test(page.url())) die(`로그인이나 보안 확인이 필요해요. 스크린샷: ${await shot(page, "login")}`, 2);

    const ed = await editorFrame(page);
    if (!ed) die(`글쓰기 화면을 찾지 못했어요. 스크린샷: ${await shot(page, "no-editor")}`);

    // 임시저장 글 불러오기 팝업 → 취소, 도움말 패널 → 닫기
    await clickIfVisible(ed.locator(".se-popup-button-cancel"));
    await clickIfVisible(ed.locator(".se-help-panel-close-button"));

    // 제목
    await ed.locator(".se-documentTitle .se-text-paragraph, .se-title-text .se-text-paragraph").first().click();
    await page.keyboard.type(title, { delay: 15 });

    // 본문
    await ed.locator(".se-component.se-text .se-text-paragraph, .se-section-text .se-text-paragraph").first().click();
    for (const line of body) {
      if (line) await page.keyboard.type(line, { delay: 5 });
      await page.keyboard.press("Enter");
    }

    if (dry) {
      console.log("• --dry-run: 발행하지 않고 멈췄어요. 스크린샷:", await shot(page, "dry-run"));
      return;
    }

    // 발행 설정 열기
    const publishBtn = ed.locator('button[class*="publish_btn"], button:has-text("발행")').first();
    await publishBtn.click();
    await page.waitForTimeout(1500);

    // 카테고리
    if (cfg.category) {
      if (await clickIfVisible(ed.locator('button[class*="selectbox_button"]'))) {
        await page.waitForTimeout(500);
        await clickIfVisible(ed.locator(`[class*="option_list"] >> text="${cfg.category}"`));
      }
    }
    // 태그
    const tagInput = ed.locator('#tag-input, input[placeholder*="태그"]').first();
    if (await tagInput.isVisible().catch(() => false)) {
      for (const t of tags.slice(0, 30)) {
        await tagInput.click();
        await page.keyboard.type(t, { delay: 10 });
        await page.keyboard.press("Enter");
      }
    }
    // 공개 설정
    if (cfg.visibility === "public") await clickIfVisible(ed.locator('label:has-text("전체공개")'));

    // 최종 발행
    const confirm = ed.locator('button[class*="confirm_btn"], [class*="layer_btn_area"] button:has-text("발행")').last();
    await confirm.click();
    await page.waitForURL(/blog\.naver\.com\/.+\/\d+|logNo=\d+/, { timeout: 20000 }).catch(() => {});
    const url = page.url();
    const m = url.match(/logNo=(\d+)/) || url.match(/\/(\d{6,})/);
    if (!m) die(`발행 결과를 확인하지 못했어요. 블로그에서 직접 확인해 주세요. 스크린샷: ${await shot(page, "unknown")}`, 3);
    const postUrl = `https://blog.naver.com/${cfg.blog_id}/${m[1]}`;
    console.log("✓ 발행했어요:", postUrl);

    // 기록
    const logFile = path.join(path.dirname(file), "published.json");
    const log = fs.existsSync(logFile) ? JSON.parse(fs.readFileSync(logFile, "utf8")) : [];
    log.push({ date: path.basename(file).slice(0, 10), title, url: postUrl });
    fs.writeFileSync(logFile, JSON.stringify(log, null, 2) + "\n");
  } catch (e) {
    die(`${e.message}\n스크린샷: ${await shot(page, "error")}`);
  } finally {
    await ctx.close();
  }
}

// 저장소 루트: TODAY_GITHUB_DIR > 현재 폴더 > 스크립트 위치 기준으로 naver/config.json 이 있는 곳
function repoRoot() {
  const cands = [process.env.TODAY_GITHUB_DIR, process.cwd(), path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..")];
  for (const c of cands) if (c && fs.existsSync(path.join(c, "naver", "config.json"))) return path.resolve(c);
  die("today-github 저장소 폴더를 찾지 못했어요. 저장소 폴더에서 실행하거나 TODAY_GITHUB_DIR 을 지정해 주세요.");
}

function kstDate() {
  return new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
}

async function today() {
  const root = repoRoot();
  console.log(`[${new Date().toISOString()}] 오늘 글 발행 시작 (${root})`);
  try {
    execFileSync("git", ["-C", root, "pull", "--ff-only", "--quiet"], { stdio: "inherit" });
  } catch {
    console.error("• git pull 에 실패했어요. 가지고 있는 파일로 계속합니다.");
  }
  const date = kstDate();
  const dir = path.join(root, "naver");
  const logFile = path.join(dir, "published.json");
  const log = fs.existsSync(logFile) ? JSON.parse(fs.readFileSync(logFile, "utf8")) : [];
  if (log.some((x) => x.date === date)) {
    console.log(`• ${date} 글은 이미 발행했어요.`);
    return;
  }
  const files = fs.readdirSync(dir).filter((f) => f.startsWith(date + "-") && f.endsWith(".txt"));
  if (!files.length) die(`${date} 네이버용 글이 아직 없어요 (깃허브에 오늘 글이 올라왔는지 확인해 주세요).`, 4);
  await post(path.join(dir, files[0]));
}

function schedule(time = "10:30") {
  if (!/^\d{1,2}:\d{2}$/.test(time)) die("시간은 10:30 처럼 적어 주세요.");
  const [hh, mm] = time.split(":").map(Number);
  const root = repoRoot();
  const node = process.execPath;
  const script = fileURLToPath(import.meta.url);
  const logDir = path.join(os.homedir(), ".today-github");
  fs.mkdirSync(logDir, { recursive: true });
  const logPath = path.join(logDir, "naver-daily.log");
  const name = "today-github-naver";

  if (process.platform === "win32") {
    const runner = path.join(logDir, "naver-daily.cmd");
    fs.writeFileSync(runner, `@echo off\r\ncd /d "${root}"\r\n"${node}" "${script}" today >> "${logPath}" 2>&1\r\n`);
    execFileSync("schtasks", ["/Create", "/F", "/SC", "DAILY", "/ST", `${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}`, "/TN", name, "/TR", `"${runner}"`], { stdio: "inherit" });
  } else if (process.platform === "darwin") {
    const plist = path.join(os.homedir(), "Library", "LaunchAgents", `com.${name}.plist`);
    fs.mkdirSync(path.dirname(plist), { recursive: true });
    fs.writeFileSync(plist, `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.${name}</string>
  <key>ProgramArguments</key><array><string>${node}</string><string>${script}</string><string>today</string></array>
  <key>WorkingDirectory</key><string>${root}</string>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>${hh}</integer><key>Minute</key><integer>${mm}</integer></dict>
  <key>StandardOutPath</key><string>${logPath}</string>
  <key>StandardErrorPath</key><string>${logPath}</string>
</dict></plist>
`);
    try { execFileSync("launchctl", ["unload", plist], { stdio: "ignore" }); } catch {}
    execFileSync("launchctl", ["load", plist], { stdio: "inherit" });
  } else {
    const line = `${mm} ${hh} * * * cd "${root}" && "${node}" "${script}" today >> "${logPath}" 2>&1 # ${name}`;
    let cur = "";
    try { cur = execFileSync("crontab", ["-l"], { encoding: "utf8" }); } catch {}
    const rest = cur.split("\n").filter((l) => l.trim() && !l.includes(`# ${name}`));
    execFileSync("crontab", ["-"], { input: [...rest, line, ""].join("\n") });
  }
  console.log(`✓ 이 PC에서 매일 ${time}에 네이버 발행을 예약했어요. (PC가 켜져 있어야 해요)`);
  console.log(`  기록: ${logPath}`);
  console.log("  PC 시계가 한국 시간이 아니면 시각을 맞춰서 다시 예약해 주세요.");
}

if (cmd === "login") await login();
else if (cmd === "post") await post(args[1]);
else if (cmd === "today") await today();
else if (cmd === "schedule") schedule(args[1]);
else {
  console.log("사용법:\n  node naver-post.mjs login\n  node naver-post.mjs post <naver/글.txt> [--dry-run] [--headed]\n  node naver-post.mjs today\n  node naver-post.mjs schedule [HH:MM]");
  process.exit(cmd ? 1 : 0);
}
