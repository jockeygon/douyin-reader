#!/usr/bin/env python3
"""
抖音分享链接 → 视频内容提取器(零依赖,无需浏览器、无需登录态)

用法:
    python3 douyin_reader.py "<整段抖音分享文案>"
    python3 douyin_reader.py --json "<url>"
    python3 douyin_reader.py --transcribe "<url>"     # 额外跑 ASR

输出:
    标题 / 作者 / 时长 / 互动数据 / 章节要点(官方生成) / 摘要
    有 play_addr 时同时给出可下载的视频地址

原理:
    抖音 aweme/detail 端点受 ArgusSecurityPlugin 保护,需要
    x-secsdk-web-signature 参数。签名是纯函数:
        sig = md5(f"{uifid}_{timestamp}_{SALT}_{query}")
    无 nonce、无会话状态。

依赖:
    仅标准库。需要 ASR 时另装 ffmpeg + faster-whisper(见 --transcribe)。
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse

__version__ = "1.0.0"

# douyin_web 项目的 salt —— 来自字节 @byted/secsdk-strategy v1.0.40
# 的 runtime_bundler_34.js。换 salt 需要重新逆向。
SALT = "A96D855A08C0A9707F8BEF0D9A527E4E"

UA_DESKTOP = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
UA_MOBILE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)

UIFID_COOKIE_NAMES = ("uifid", "uifid_temp", "uifidtemp", "UIFID", "UIFID_TEMP", "UIFIDTEMP")


# ──────────────────────────── 工具函数 ────────────────────────────

def js_encode(pairs):
    """模拟 JavaScript URLSearchParams.toString() —— 编码必须与浏览器完全一致。"""
    return "&".join(
        f"{urllib.parse.quote(str(k), safe='')}={urllib.parse.quote(str(v), safe='')}"
        for k, v in pairs
    )


def extract_url(text: str) -> str:
    """从分享文案里抠出第一个 http(s) 链接。"""
    import re
    m = re.search(r"https?://[^\s，,。、）)】]+", text)
    if not m:
        raise SystemExit("❌ 没找到链接")
    return m.group(0).rstrip(".,，。)")


def curl(url, ua=UA_DESKTOP, headers=None, cookie_jar=None, timeout=25):
    cmd = ["curl", "-s", "--max-time", str(timeout), "-A", ua]
    for h in headers or []:
        cmd += ["-H", h]
    if cookie_jar:
        cmd += ["-b", cookie_jar]
    cmd.append(url)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 15).stdout


def resolve_video_id(url: str) -> str:
    """短链 → aweme_id。必须用 iPhone UA,桌面 UA 会被重定向到验证页。"""
    out = subprocess.run(
        ["curl", "-sIL", "--max-time", "20", "-A", UA_MOBILE, url],
        capture_output=True, text=True, timeout=40,
    ).stdout
    import re
    locs = re.findall(r"(?im)^location:\s*(\S+)", out)
    for cand in (locs[-1] if locs else "", url):
        m = re.search(r"/(?:share/)?video/(\d+)", cand)
        if m:
            return m.group(1)
    return ""


def load_cookies(path):
    cookies = {}
    try:
        with open(path) as fh:
            for line in fh:
                if line.startswith("#") or not line.strip():
                    continue
                parts = line.split("\t")
                if len(parts) >= 7:
                    cookies[parts[5]] = parts[6].strip()
    except OSError:
        pass
    return cookies


def ensure_uifid(cookie_jar):
    """访问抖音首页拿访客身份 cookie。**不需要登录。**"""
    subprocess.run(
        ["curl", "-sIL", "--max-time", "20", "-A", UA_DESKTOP,
         "-c", cookie_jar, "https://www.douyin.com/"],
        capture_output=True, timeout=40,
    )
    cookies = load_cookies(cookie_jar)
    for name in UIFID_COOKIE_NAMES:
        if cookies.get(name):
            return cookies[name], cookies
    return None, cookies


def signed_get(endpoint, extra, cookie_jar, timeout=25):
    """带 x-secsdk-web-signature 的 GET。"""
    uifid, cookies = ensure_uifid(cookie_jar)
    retry_delays = (5, 15, 30)
    for attempt, delay in enumerate(retry_delays, 1):
        if uifid:
            break
        print(
            f"⚠️  拿不到 uifid cookie,{delay}s 后进行第 {attempt} 次重试",
            file=sys.stderr,
        )
        time.sleep(delay)
        # 清掉旧的 cookie jar,确保重试时重新向抖音首页获取 cookie
        if cookie_jar:
            try:
                os.remove(cookie_jar)
            except OSError:
                pass
        uifid, cookies = ensure_uifid(cookie_jar)
    if not uifid:
        raise RuntimeError(
            "拿不到 uifid cookie —— 网络抖动(重试 3 次仍失败,累计等待 50 秒);"
            "此时尚未进入签名校验阶段,不能判定为签名可能失效"
        )

    params = {
        "device_platform": "webapp", "aid": "6383", "channel": "channel_pc_web",
        "update_version_code": "170400", "pc_client_type": "1", "version_code": "170400",
        "cookie_enabled": "true", "screen_width": "1920", "screen_height": "1080",
        "browser_language": "zh-CN", "browser_platform": "MacIntel",
        "browser_name": "Chrome", "browser_version": "126.0.0.0",
        "language": "zh-CN", "platform": "PC",
    }
    params.update(extra)
    if cookies.get("s_v_web_id"):
        params["verifyFp"] = cookies["s_v_web_id"]

    stamp = str(int(time.time()))
    params["uifid"] = uifid
    params["timestamp"] = stamp
    query = js_encode(list(params.items()))
    sig = hashlib.md5(f"{uifid}_{stamp}_{SALT}_{query}".encode()).hexdigest()

    url = f"https://www.douyin.com{endpoint}?{query}&x-secsdk-web-signature={sig}"
    body = curl(url, headers=[
        "Referer: https://www.douyin.com/",
        f"x-secsdk-web-expire:{int(time.time()) * 1000}",
    ], cookie_jar=cookie_jar, timeout=timeout)
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        raise RuntimeError(f"响应不是 JSON: {body[:200]}")


# ──────────────────────────── 主流程 ────────────────────────────

def fetch_detail(video_id, cookie_jar):
    data = signed_get("/aweme/v1/web/aweme/detail/", {
        "aweme_id": video_id,
        "request_source": "600",
        "origin_type": "video_page",
    }, cookie_jar)
    aweme = data.get("aweme_detail")
    if not aweme:
        raise RuntimeError(f"没拿到 aweme_detail: {str(data)[:200]}")
    return aweme


def normalize(aweme):
    chapters = sorted(aweme.get("chapter_list") or [], key=lambda c: c.get("timestamp", 0))
    stats = aweme.get("statistics") or {}
    video = aweme.get("video") or {}
    play = (video.get("play_addr") or {}).get("url_list") or []
    return {
        "id": aweme.get("aweme_id"),
        "title": aweme.get("desc") or aweme.get("caption") or "",
        "author": (aweme.get("author") or {}).get("nickname") or "",
        "duration_ms": video.get("duration"),
        "resolution": f"{video.get('width')}x{video.get('height')}",
        "abstract": aweme.get("chapter_abstract") or "",
        "chapters": [
            {"t_ms": c.get("timestamp"), "name": c.get("desc"), "detail": c.get("detail"),
             "cover": c.get("url")}
            for c in chapters
        ],
        "stats": {
            "like": stats.get("digg_count"), "comment": stats.get("comment_count"),
            "collect": stats.get("collect_count"), "share": stats.get("share_count"),
        },
        "tags": [t.get("hashtag_name") for t in (aweme.get("text_extra") or [])],
        "is_image_album": len(aweme.get("images") or []) > 0,
        "image_count": len(aweme.get("images") or []),
        "has_official_subtitles": bool(aweme.get("is_subtitled")),
        "is_aigc": bool(aweme.get("is_aigc_media")),
        "play_url": play[0] if play else None,
        "url": f"https://www.douyin.com/video/{aweme.get('aweme_id')}",
    }


def print_report(d):
    print("=" * 64)
    print(f"标题: {d['title']}")
    print(f"作者: {d['author']}")
    if d["duration_ms"]:
        print(f"时长: {d['duration_ms'] / 1000:.1f} 秒   画质: {d['resolution']}")
    s = d["stats"]
    print(f"点赞 {s['like']} · 评论 {s['comment']} · 收藏 {s['collect']} · 转发 {s['share']}")
    if d["is_image_album"]:
        print(f"⚠️  图集视频({d['image_count']} 张图),不是视频")
    if d["tags"]:
        print(f"话题: {' '.join('#' + t for t in d['tags'] if t)}")
    print("=" * 64)

    if d["abstract"]:
        print(f"\n💡 摘要: {d['abstract']}")

    if d["chapters"]:
        print(f"\n📋 章节要点({len(d['chapters'])} 段,抖音官方生成):")
        for c in d["chapters"]:
            detail = f" — {c['detail']}" if c.get("detail") else ""
            print(f"  [{c['t_ms'] / 1000:6.1f}s] {c['name']}{detail}")
    else:
        print("\n⚠️  该视频无章节要点,可用 --transcribe 走 ASR 转写")

    print(f"\n🔗 {d['url']}")
    if d["play_url"]:
        print(f"⬇️  视频直链: {d['play_url'][:110]}...")


def download_video(play_url, out_path):
    subprocess.run(
        ["curl", "-sL", "--max-time", "180", "-o", out_path,
         "-A", UA_DESKTOP, "-H", "Referer: https://www.douyin.com/", play_url],
        capture_output=True, timeout=200,
    )
    return out_path


def transcribe(video_path, model_name="small"):
    """ASR 兜底。需 ffmpeg + faster-whisper。"""
    wav = os.path.splitext(video_path)[0] + ".wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", video_path, "-vn", "-ac", "1", "-ar", "16000",
         "-c:a", "pcm_s16le", wav],
        capture_output=True, timeout=180,
    )
    code = f'''
import os
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
from faster_whisper import WhisperModel
m = WhisperModel("{model_name}", device="cpu", compute_type="int8")
segs, _ = m.transcribe("{wav}", language="zh", vad_filter=True)
for s in segs:
    print(f"[{{s.start:6.1f}}] {{s.text.strip()}}")
'''
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=1800)
    return r.stdout.strip() or ("ASR 失败: " + r.stderr.strip()[:300])


def main():
    ap = argparse.ArgumentParser(description="读抖音分享链接")
    ap.add_argument("text", help="整段分享文案或 URL")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--transcribe", action="store_true", help="额外下载视频并 ASR 转写")
    ap.add_argument("--download", help="下载视频到指定路径")
    ap.add_argument("--model", default="small", help="whisper 模型名")
    args = ap.parse_args()

    url = extract_url(args.text)
    vid = resolve_video_id(url)
    if not vid:
        raise SystemExit(f"❌ 解析不出 video_id: {url}")

    cookie_jar = os.path.join(tempfile.gettempdir(), "douyin_reader_cookies.txt")
    aweme = fetch_detail(vid, cookie_jar)
    d = normalize(aweme)

    if args.json:
        print(json.dumps(d, ensure_ascii=False, indent=2))
    else:
        print(f"🔗 {url}")
        print(f"🎬 video_id: {vid}\n")
        print_report(d)

    if args.download:
        path = download_video(d["play_url"], args.download)
        size = os.path.getsize(path) / 1024 / 1024
        print(f"\n⬇️  已下载: {path} ({size:.1f} MB)")

    if args.transcribe:
        if not d["play_url"]:
            print("❌ 拿不到 play_addr")
            return
        tmp = os.path.join(tempfile.gettempdir(), f"dy_{vid}.mp4")
        download_video(d["play_url"], tmp)
        print("\n🎙️  ASR 转写:")
        print(transcribe(tmp, args.model))


if __name__ == "__main__":
    main()
