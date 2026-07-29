"""
bilitui-lite - Bilibili searcher & downloader CLI (stdlib only)
No pip install required. Uses urllib, not httpx/rich/yt-dlp.
"""

import argparse
import base64
import hashlib
import json
import math
import random
import re
import string
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

API_BASE = "https://api.bilibili.com"

_wbi_mixin_key = None
_wbi_mixin_ts = 0

MIXIN_KEY_ENC_TAB = [46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
                     27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
                     37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
                     22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52]

# ── ANSI helpers ──────────────────────────────────────────────────

class C:
    R = "\033[91m"; G = "\033[92m"; Y = "\033[93m"; B = "\033[94m"
    C = "\033[96m"; D = "\033[2m"; N = "\033[0m"; BOLD = "\033[1m"

def c(s, color=""):
    return f"{color}{s}{C.N}" if color else s

def println(*args, **kw):
    print(*args, **kw)

def eprintln(*args, **kw):
    print(*args, file=sys.stderr, **kw)

# ── HTTP ───────────────────────────────────────────────────────────

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36",
    "Referer": "https://www.bilibili.com",
    "Cookie": "buvid3=local; DedeUserID=1",
}

def api_get(path, params=None):
    url = f"{API_BASE}{path}"
    if params:
        qs = urllib.parse.urlencode(params)
        url += "?" + qs
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
    except Exception as e:
        eprintln(c('[HTTP/JSON 失败]', C.R), e)
        return None
    code = data.get("code")
    if code != 0:
        msg = data.get("message", "unknown")
        eprintln(c('[API error]', C.R), f"({path}) code={code}: {msg}")
        return None
    return data.get("data") or data.get("result")

# ── WBI signing ────────────────────────────────────────────────────

def ensure_wbi_keys():
    global _wbi_mixin_key, _wbi_mixin_ts
    now = time.time()
    if _wbi_mixin_key and now - _wbi_mixin_ts < 3600:
        return _wbi_mixin_key
    try:
        req = urllib.request.Request(f"{API_BASE}/x/web-interface/nav", headers=HEADERS)
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode())
        img = (body.get("data") or {}).get("wbi_img") or body.get("wbi_img")
        if not img:
            return None
        img_key = img.get("img_url", "").rsplit("/", 1)[-1].rsplit(".", 1)[0]
        sub_key = img.get("sub_url", "").rsplit("/", 1)[-1].rsplit(".", 1)[0]
        if not img_key or not sub_key:
            return None
        raw_key = img_key + sub_key
        _wbi_mixin_key = "".join(raw_key[i] for i in MIXIN_KEY_ENC_TAB[:32])
        _wbi_mixin_ts = now
        return _wbi_mixin_key
    except Exception as e:
        eprintln(c('[WBI key 获取失败]', C.R), e)
        return None


def sign_wbi(params):
    mixin_key = ensure_wbi_keys()
    if not mixin_key:
        return params
    params["wts"] = int(time.time())
    sorted_params = sorted(params.items())
    query = urllib.parse.urlencode(sorted_params)
    params["w_rid"] = hashlib.md5((query + mixin_key).encode()).hexdigest()
    return params

# ── Search ─────────────────────────────────────────────────────────

def search_videos(keyword, page=1):
    params = {"search_type": "video", "keyword": keyword, "page": page}
    try:
        data = api_get("/x/web-interface/wbi/search/type", sign_wbi(dict(params)))
        if data:
            return _extract_video_search(data, page)
    except Exception:
        pass
    return {"items": [], "num_pages": 0, "page": page}


def _extract_video_search(data, page=1):
    result = data.get("result", [])
    if isinstance(result, list) and result and isinstance(result[0], list):
        result = result[0]
    items = []
    for r in result:
        rtype = r.get("type", "")
        if rtype != "video":
            continue
        items.append({
            "aid": r.get("aid", 0),
            "bvid": r.get("bvid", ""),
            "title": r.get("title", "").replace("<em>", "").replace("</em>", "").replace("<em class=\"keyword\">", ""),
            "author": r.get("author", ""),
            "duration": r.get("duration", 0),
            "play": r.get("play", 0),
        })
    return {"items": items, "num_pages": data.get("numPages", 0), "page": page}


def search_media(keyword, page=1):
    params = {"search_type": "media_bangumi", "keyword": keyword, "page": page}
    try:
        data = api_get("/x/web-interface/wbi/search/type", sign_wbi(dict(params)))
        if data:
            return _extract_search(data, page)
    except Exception:
        pass
    return {"items": [], "num_pages": 0, "page": page}


def _extract_search(data, page=1):
    result = data.get("result", [])
    if isinstance(result, list) and result and isinstance(result[0], list):
        result = result[0]
    items = []
    for r in result:
        rtype = r.get("type", "")
        if rtype not in ("media_bangumi", "media_ft", ""):
            continue
        badge = r.get("badge", "") or ""
        if not badge and r.get("badges"):
            badge = r["badges"][0].get("text", "")
        items.append({
            "season_id": r.get("season_id"),
            "media_id": r.get("media_id"),
            "title": r.get("title", "").replace("<em>", "").replace("</em>", ""),
            "desc": r.get("desc", "").strip() or "暂无简介",
            "index_show": r.get("index_show", ""),
            "badge": badge,
        })
    return {"items": items, "num_pages": data.get("numPages", 0), "page": page}

# ── Recommendations ────────────────────────────────────────────────

def get_recommend(page=1, num=30):
    params = sign_wbi({
        "fresh_idx": random.randint(1, 999999), "ps": num,
        "feed_version": "V1", "fresh_type": 4, "plat": "1",
        "x_num": "3", "y_num": "4",
    })
    data = api_get("/x/web-interface/wbi/index/top/feed/rcmd", params)
    if not data:
        return {"items": [], "page": page}
    items = []
    for r in data.get("item", []):
        if r.get("business_info") and r["business_info"].get("is_ad"):
            continue
        owner = r.get("owner", {})
        stat = r.get("stat", {})
        reason = r.get("rcmd_reason", {}) or {}
        items.append({
            "aid": r.get("id", 0),
            "bvid": r.get("bvid", ""),
            "title": r.get("title", ""),
            "author": owner.get("name", ""),
            "duration": r.get("duration", 0),
            "play": stat.get("view", 0),
            "danmaku": stat.get("danmaku", 0),
            "reason": reason.get("content", ""),
        })
    return {"items": items, "page": page}

# ── Season / Series / Fav / Single ─────────────────────────────────

def get_season(season_id, media_id=None):
    for endpoint in ("/pgc/view/pc/season", "/pgc/view/web/season"):
        params = {}
        if season_id:
            params["season_id"] = season_id
        elif media_id:
            params["media_id"] = media_id
        try:
            data = api_get(endpoint, params)
            if data:
                return _parse_season(data)
        except Exception:
            continue
    return None


def _parse_season(data):
    episodes = data.get("episodes", []) or data.get("ep_list", []) or []
    eps = []
    for ep in episodes:
        eps.append(_parse_ep(ep))
    for sec in data.get("section", []):
        for ep in sec.get("episodes", []):
            eps.append(_parse_ep(ep))
    return {
        "season_id": data.get("season_id"),
        "title": data.get("season_title", "") or data.get("title", "") or data.get("series_title", ""),
        "evaluate": (data.get("evaluate") or "").strip() or "暂无简介",
        "ep_count": len(eps),
        "episodes": eps,
    }


def _parse_ep(ep):
    badge = ""
    bi = ep.get("badge_info") or {}
    badge = bi.get("text", "")
    return {
        "title": ep.get("title", ""),
        "long_title": ep.get("long_title", "") or ep.get("subtitle", ""),
        "aid": ep.get("aid", 0),
        "bvid": ep.get("bvid", ""),
        "cid": ep.get("cid", 0),
        "ep_id": ep.get("id") or ep.get("ep_id", 0),
        "duration": ep.get("duration", 0),
        "badge": badge,
        "pub_time": ep.get("pub_time", 0),
    }


def get_series(series_id):
    data = api_get("/x/series/archives", {"series_id": series_id, "pn": 1, "ps": 100})
    if data:
        archives = data.get("archives", [])
        eps = []
        for a in archives:
            eps.append({
                "aid": a.get("aid", 0),
                "bvid": a.get("bvid", ""),
                "title": a.get("title", ""),
                "duration": a.get("duration", 0),
            })
        return {
            "title": data.get("series_name") or data.get("name", ""),
            "ep_count": data.get("total", len(eps)),
            "episodes": eps,
        }
    data = api_get("/x/space/fav/season/list", {"season_id": series_id, "pn": 1, "ps": 100})
    if not data:
        return None
    medias = data.get("medias", [])
    eps = []
    for m in medias:
        eps.append({
            "aid": m.get("id", 0),
            "bvid": m.get("bvid", ""),
            "title": m.get("title", ""),
            "duration": m.get("duration", 0),
        })
    info = data.get("info", {})
    return {
        "title": info.get("title", "") or f"UGC Season {series_id}",
        "ep_count": info.get("media_count", len(eps)),
        "episodes": eps,
    }


def get_fav(media_id):
    episodes = []
    for pn in range(1, 20):
        data = api_get("/x/v3/fav/resource/list", {
            "media_id": media_id, "pn": pn, "ps": 20,
        })
        if not data or not data.get("medias"):
            break
        for m in data["medias"]:
            episodes.append({
                "aid": m.get("id") or m.get("aid", 0),
                "bvid": m.get("bvid", ""),
                "title": m.get("title", ""),
                "duration": m.get("duration", 0),
            })
        if not data.get("has_more"):
            break
    return {
        "title": (data or {}).get("info", {}).get("title", ""),
        "ep_count": len(episodes),
        "episodes": episodes,
    }


def get_single_video(bvid_or_av):
    if bvid_or_av.startswith("av"):
        data = api_get("/x/web-interface/view", {"aid": bvid_or_av[2:]})
    else:
        data = api_get("/x/web-interface/view", {"bvid": bvid_or_av})
    if not data:
        return None
    aid = data.get("aid", 0)
    bvid = data.get("bvid", "")

    pages = data.get("pages", [])
    if len(pages) > 1:
        eps = []
        for p in pages:
            eps.append({
                "aid": aid, "bvid": bvid, "cid": p.get("cid", 0),
                "page": p.get("page", 1), "title": p.get("part", ""),
                "duration": p.get("duration", 0),
            })
        return {"title": data.get("title", ""), "ep_count": len(eps), "episodes": eps, "multi_pages": True}

    ugc = data.get("ugc_season")
    series_id = ugc.get("id") if ugc else None
    series_title = ugc.get("title", "") if ugc else None

    return {"title": data.get("title", ""), "series_id": series_id, "series_title": series_title,
            "ep_count": 1, "episodes": [{
        "aid": aid, "bvid": bvid, "cid": data.get("cid", 0),
        "title": data.get("title", ""), "duration": data.get("duration", 0),
    }]}


def fetch_videos(ident):
    kind, vid = ident
    if kind == "season":
        return get_season(vid)
    if kind == "season_md":
        s = get_season(None, vid)
        if s:
            return s
        return get_season(vid)
    if kind == "series":
        return get_series(vid)
    if kind == "fav":
        return get_fav(vid)
    if kind == "single":
        return get_single_video(vid)
    sid2 = parse_id(vid)
    if sid2[0] != "raw":
        return fetch_videos(sid2)
    return None

# ── Formatting helpers ─────────────────────────────────────────────

def parse_duration(v):
    if isinstance(v, (int, float)):
        return int(v)
    if isinstance(v, str) and ':' in v:
        parts = v.split(':')
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    return int(v) if v else 0


def format_duration(seconds):
    seconds = parse_duration(seconds)
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def parse_id(value):
    m = re.search(r'ss(\d+)', value)
    if m:
        return ("season", m.group(1))
    m = re.search(r'md(\d+)', value)
    if m:
        return ("season_md", m.group(1))
    m = re.search(r'series[/:]?(\d+)', value)
    if m:
        return ("series", m.group(1))
    m = re.search(r'pl[/:]?(\d+)', value)
    if m:
        return ("series", m.group(1))
    m = re.search(r'ml(\d+)', value)
    if m:
        return ("fav", m.group(1))
    m = re.search(r'[Bb][Vv]1[a-zA-Z0-9]{9,10}', value)
    if m:
        return ("single", m.group())
    m = re.search(r'av(\d+)', value, re.IGNORECASE)
    if m:
        return ("single", f"av{m.group(1)}")
    return ("raw", value)


def fmt_num(n):
    if n >= 10000:
        return f"{n/10000:.1f}万"
    return str(n)

# ── Pretty table (stdlib) ──────────────────────────────────────────

def print_table(columns, rows, title="", col_colors=None):
    col_widths = []
    for i, col in enumerate(columns):
        max_w = len(col)
        for row in rows:
            val = str(row[i]) if i < len(row) else ""
            max_w = max(max_w, len(val))
        col_widths.append(max_w)

    sep = " │ "
    top = "┌─" + "─┬─".join("─" * w for w in col_widths) + "─┐"
    mid = "├─" + "─┼─".join("─" * w for w in col_widths) + "─┤"
    bot = "└─" + "─┴─".join("─" * w for w in col_widths) + "─┘"

    if title:
        println()
        println(c(title, C.BOLD))
    println(c(top, C.D))
    parts = [c(col.ljust(col_widths[i]), C.C) for i, col in enumerate(columns)]
    println(c("│ ", C.D) + sep.join(parts) + c(" │", C.D))
    println(c(mid, C.D))
    for row in rows:
        parts = []
        for i, val in enumerate(row):
            w = col_widths[i]
            s = str(val).ljust(w)
            if col_colors and i in col_colors:
                s = c(s, col_colors[i])
            parts.append(s)
        println(c("│ ", C.D) + sep.join(parts) + c(" │", C.D))
    println(c(bot, C.D))

# ── Commands ───────────────────────────────────────────────────────

def cmd_search(args):
    keyword = " ".join(args.keyword)
    page = getattr(args, "page", 1)
    if args.video:
        result = search_videos(keyword, page)
        items = result["items"]
        num_pages = result["num_pages"]
        if not items:
            println(c('[未找到匹配视频]', C.Y))
            return
        title = "视频搜索: " + keyword
        if num_pages:
            title += f" (第 {page}/{num_pages} 页)"
        cols = ["#", "标题", "UP主", "时长", "bvid"]
        rows = [(str(i), item["title"][:40], item["author"],
                 format_duration(item["duration"]), item["bvid"])
                for i, item in enumerate(items, 1)]
        print_table(cols, rows, title)
        bv = items[0]["bvid"]
        println(c(f'下载: bilitui download {bv}  批量: bilitui download {bv} --jobs 4', C.D))
        if page < num_pages:
            msg = f'使用 -p {page + 1} 查看下一页'
            println(c(msg, C.D))
        return
    result = search_media(keyword, page)
    items = result["items"]
    num_pages = result["num_pages"]
    if not items:
        println(c('[未找到匹配番剧]', C.Y))
        return
    title = "番剧搜索: " + keyword
    if num_pages:
        title += f" (第 {page}/{num_pages} 页)"
    cols = ["#", "标题", "信息", "season_id"]
    rows = []
    for i, item in enumerate(items, 1):
        badge = f"[{item['badge']}]" if item.get("badge") else ""
        rows.append((str(i), f"{item['title']} {badge}", item["index_show"], str(item["season_id"])))
    print_table(cols, rows, title)
    ss = items[0]["season_id"]
    println(c(f'查看剧集: bilitui info ss{ss}  下载全部: bilitui download ss{ss}  指定范围: bilitui download ss{ss} --ep 1-12', C.D))
    if page < num_pages:
        msg = f'使用 -p {page + 1} 查看下一页'
        println(c(msg, C.D))


def cmd_recommend(args):
    page = getattr(args, "page", 1)
    num = getattr(args, "num", 30)
    result = get_recommend(page, num)
    items = result["items"]
    if not items:
        println(c('[未获取到推荐视频]', C.Y))
        return
    title = f"视频推荐 (第 {page} 页)"
    cols = ["#", "标题", "UP主", "时长", "播放", "bvid", "理由"]
    rows = [(str(i), item["title"][:40], item["author"],
             format_duration(item["duration"]), fmt_num(item["play"]),
             item["bvid"], item["reason"])
            for i, item in enumerate(items, 1)]
    print_table(cols, rows, title)
    bv = items[0]["bvid"]
    println(c(f'下载: bilitui download {bv}  多集并行: bilitui download {bv} --jobs 4', C.D))
    msg = f'使用 -p {page + 1} 查看下一页 (共 {len(items)} 条)'
    println(c(msg, C.D))


def cmd_info(args):
    ident = parse_id(args.id)
    info = fetch_videos(ident)
    if not info:
        println(c('[获取信息失败]', C.R))
        return
    sid = info.get("series_id")
    if sid and ident[0] == "single":
        series = get_series(sid)
        if series:
            series["series_id"] = sid
            info = series
    subtitle = info.get("title", "")
    if info.get("series_id"):
        sname = info.get("series_title") or subtitle
        subtitle = f"{sname} ({info['series_id']})"
    println()
    println(c(f"\u2550\u2550 {subtitle} \u2550\u2550", C.BOLD))
    if info.get("series_id"):
        sname = info.get("series_title") or ""
        cnt = info.get("ep_count", 1)
        sid = info["series_id"]
        println(c(f'合集 {sid}: \u300c{sname}\u300d共 {cnt} 集', C.C))
        println(c(f'  下载整部合集: bilitui download series/{sid}', C.C))
        println()
    title = f"共 {info['ep_count']} 个视频"
    cols = ["#", "标题", "时长", "aid", "bvid"]
    rows = []
    for i, ep in enumerate(info["episodes"], 1):
        badge = f" [{ep.get('badge', '')}]" if ep.get("badge") else ""
        t = (ep.get("long_title") or ep.get("title", "")) + badge
        rows.append((str(i), t, format_duration(ep["duration"]), str(ep["aid"]), ep.get("bvid", "")))
    print_table(cols, rows, title)
    hint_src = sid or args.id
    ep_count = info.get("ep_count", 0)
    is_multi_p = info.get("multi_pages", False)
    first_bv = info["episodes"][0].get("bvid", "") if info.get("episodes") else ""
    hints = [f'下载全部: bilitui download {hint_src}']
    if is_multi_p:
        hints.append(f'指定单P: bilitui download {hint_src} --ep 1')
        hints.append(f'多P并行: bilitui download {hint_src} --jobs 4')
    elif ep_count > 1:
        hints.append(f'指定范围: bilitui download {hint_src} --ep 1-3')
        hints.append(f'多集并行: bilitui download {hint_src} --jobs 4')
        if first_bv:
            hints.append(f'下载单集: bilitui download {first_bv}')
    else:
        if first_bv:
            hints.append(f'下载单集: bilitui download {first_bv}')
    println()
    println(c(' | '.join(hints), C.D))


def cmd_bv(args):
    ident = parse_id(args.id)
    info = fetch_videos(ident)
    if not info:
        println(c('[获取信息失败]', C.R))
        return
    println()
    print(c(info['title'], C.BOLD), "BV 列表:")
    println()
    for i, ep in enumerate(info["episodes"], 1):
        bvid = ep.get("bvid", "")
        title = ep.get("long_title") or ep.get("title", "")
        println(f"{bvid}  av{ep['aid']}  #{i}  {title}")


def cmd_download(args):
    if re.search(r'bilibili\.com', args.target):
        m = re.search(r'(BV[0-9A-Za-z]+)', args.target)
        if m:
            println(c('下载: ' + args.target, C.G))
            download_bili(0, m.group(1), args.dir or ".")
        return
    ident = parse_id(args.target)
    info = fetch_videos(ident)
    if not info:
        println(c('[获取信息失败]', C.R))
        return
    episodes = info["episodes"]
    if args.range:
        parts = args.range.split("-")
        start = int(parts[0]) - 1
        end = int(parts[1]) if len(parts) > 1 else start
        episodes = episodes[start:end]
    is_multi = info.get("multi_pages", False)
    jobs = getattr(args, "jobs", 1)
    if jobs > 1 and len(episodes) > 1:
        _dl_lock = threading.Lock()
        def _dl_one(idx_ep):
            idx, ep = idx_ep
            title = ep.get("title", "") or f"P{idx}"
            with _dl_lock:
                println(c(f'下载 #{idx} {title}', C.G))
            download_bili(ep.get("aid", 0), ep.get("bvid", ""), args.dir or ".", title,
                          ep.get("cid", 0), ep.get("page", "") if is_multi else "")
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            list(pool.map(_dl_one, enumerate(episodes, 1)))
    else:
        for idx, ep in enumerate(episodes, 1):
            title = ep.get("title", "") or f"P{idx}"
            println(c(f'下载 #{idx} {title}', C.G))
            download_bili(ep.get("aid", 0), ep.get("bvid", ""), args.dir or ".", title,
                          ep.get("cid", 0), ep.get("page", "") if is_multi else "")


def cmd_watch(args):
    ident = parse_id(args.id)
    info = fetch_videos(ident)
    if not info:
        println(c('[获取信息失败]', C.R))
        return
    ep_idx = args.ep - 1 if args.ep else 0
    if ep_idx < 0 or ep_idx >= len(info["episodes"]):
        println(c('[无效编号]', C.R))
        return
    ep = info["episodes"][ep_idx]
    bvid = ep.get("bvid", "")
    url = f"https://www.bilibili.com/video/{bvid}" if bvid else f"https://www.bilibili.com/video/av{ep['aid']}"
    title = ep.get("long_title") or ep.get("title", "")
    println(c(f'播放 {title}: {url}', C.G))
    subprocess.run(["mpv", url])

# ── Download ───────────────────────────────────────────────────────

PLAYURL_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36",
    "Referer": "https://www.bilibili.com",
}


def _screen_dims():
    dims = [(1920, 1080), (1366, 768), (1536, 864), (1280, 720),
            (2560, 1440), (1440, 900), (1600, 900)]
    prefs = [18, 18, 17, 8, 7, 5, 5]
    return random.choices(dims, weights=prefs)[0]


def _dm_params():
    w, h = _screen_dims()
    rnd = math.floor(114 * random.random())
    wh = [2 * w + 2 * h + 3 * rnd, 4 * w - h + rnd, rnd]
    rnd = math.floor(514 * random.random())
    of = [3 * 10 + 2 * 0 + rnd, 4 * 10 - 4 * 0 + 2 * rnd, rnd]
    return {
        "dm_img_list": "[]",
        "dm_img_str": base64.b64encode(
            "".join(random.choices(string.printable, k=random.randint(16, 64))).encode()
        )[:-2].decode(),
        "dm_cover_img_str": base64.b64encode(
            "".join(random.choices(string.printable, k=random.randint(32, 128))).encode()
        )[:-2].decode(),
        "dm_img_inter": json.dumps({"ds": [], "wh": wh, "of": of}, separators=(",", ":")),
    }


def get_playurl(bvid, cid, qn=80):
    params = {
        "bvid": bvid, "cid": str(cid), "qn": str(qn),
        "fnver": "0", "fnval": "4048", "fourk": "1",
        "try_look": "1",
        **_dm_params(),
    }
    sign_wbi(params)
    url = f"{API_BASE}/x/player/wbi/playurl?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=PLAYURL_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
    except Exception as e:
        eprintln(c('[playurl HTTP/JSON 失败]', C.R), e)
        return None
    code = data.get("code")
    if code != 0:
        msg = data.get("message", "unknown")
        eprintln(c('[API error (playurl)]', C.R), f"code={code}: {msg}")
        return None
    return data.get("data")


def ffmpeg_download(aid, cid, out_path, bvid=""):
    if not bvid:
        vinfo = api_get("/x/web-interface/view", {"aid": aid})
        if vinfo:
            bvid = vinfo.get("bvid", "")
        if not bvid:
            return False
    pl = get_playurl(bvid, cid)
    if not pl:
        return False
    ua = "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36"
    ref = "https://www.bilibili.com"
    dash = pl.get("dash")
    if dash:
        v = (dash.get("video") or [{}])[0]
        a = (dash.get("audio") or [{}])[0]
        vurl = v.get("baseUrl") or v.get("base_url", "")
        aurl = a.get("baseUrl") or a.get("base_url", "")
        if vurl and aurl:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-stats",
                            "-headers", f"Referer: {ref}\r\nUser-Agent: {ua}\r\n",
                            "-i", vurl,
                            "-headers", f"Referer: {ref}\r\nUser-Agent: {ua}\r\n",
                            "-i", aurl, "-c", "copy", str(out_path)])
            return out_path.exists()
    durls = pl.get("durl", [])
    if durls:
        url = durls[0].get("url", "")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-stats",
                        "-headers", f"Referer: {ref}\r\nUser-Agent: {ua}\r\n",
                        "-i", url, "-c", "copy", str(out_path)])
        return out_path.exists()
    return False


def download_bili(aid, bvid, out_dir=".", title="", cid=0, page=""):
    url = f"https://www.bilibili.com/video/{bvid}" if bvid else f"https://www.bilibili.com/video/av{aid}"
    if page:
        url += f"?p={page}"

    if not cid:
        vinfo = api_get("/x/web-interface/view", {"aid": aid} if aid else {"bvid": bvid})
        if not vinfo:
            eprintln(c('[获取视频信息失败]', C.R))
            return False
        cid = vinfo.get("cid", 0)
        aid = vinfo.get("aid", aid)
        bvid = bvid or vinfo.get("bvid", "")
    safe = re.sub(r'[\\/:*?"<>|]', '', title)[:80]
    out_path = Path(out_dir) / f"{safe}.mp4"
    println(c('下载: ' + safe + '.mp4', C.G))
    ok = ffmpeg_download(aid, cid, out_path, bvid)
    if ok:
        println(c('完成: ' + str(out_path), C.G))
    else:
        eprintln(c('[下载失败]', C.R))
    return ok

# ── CLI ────────────────────────────────────────────────────────────

EPILOG = r"""
支持的类型:
  ss12345        番剧/影视 (season)
  series/12345   UP主合集 (pl12345)
  ml12345        收藏夹
  BV1xxxxxx      单个视频
  av12345        单个视频

示例:
  bilitui search 咒术回战              搜索番剧
  bilitui search -v 测试               搜索普通视频
  bilitui recommend -p 2              推荐翻页
  bilitui info ss45678                 查看番剧/合集剧集列表
  bilitui info series/12345            查看 UP 主合集
  bilitui info ml12345                 查看收藏夹
  bilitui info BV1xx...                查看单个视频
  bilitui bv ss45678                   输出所有 BV 号
  bilitui download ss45678             下载全部
  bilitui download ss45678 --ep 1-12   下载指定范围
  bilitui download ss45678 --dir ./ani 下载到指定目录
  bilitui watch ss45678 --ep 1         用 mpv 观看第 1 集
  bilitui download <URL>               直接下载指定链接
"""


def main():
    parser = argparse.ArgumentParser(
        description="bilitui-lite - Bilibili 搜索下载工具 (stdlib only, no pip required)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EPILOG,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p = subparsers.add_parser("search", help="搜索番剧/视频")
    p.add_argument("keyword", nargs="+")
    p.add_argument("-v", "--video", action="store_true", help="搜索普通视频")
    p.add_argument("-p", "--page", type=int, default=1, help="页码 (默认 1)")
    p.set_defaults(func=cmd_search)

    p = subparsers.add_parser("recommend", help="获取视频推荐")
    p.add_argument("-p", "--page", type=int, default=1, help="页码 (默认 1)")
    p.add_argument("-n", "--num", type=int, default=30, help="每页数量 (默认 30)")
    p.set_defaults(func=cmd_recommend)

    p = subparsers.add_parser("season", help="查看剧集列表 (同 info)")
    p.add_argument("id", type=str)
    p.set_defaults(func=cmd_info)

    p = subparsers.add_parser("info", help="查看剧集列表")
    p.add_argument("id", type=str, help="ss12345 / series/12345 / ml12345 / URL")
    p.set_defaults(func=cmd_info)

    p = subparsers.add_parser("download", help="下载剧集")
    p.add_argument("target", type=str)
    p.add_argument("--ep", dest="range", type=str, help="集数范围 1-12")
    p.add_argument("--dir", type=str, help="下载目录")
    p.add_argument("--jobs", type=int, default=1, help="并行下载线程数 (默认 1)")
    p.set_defaults(func=cmd_download)

    p = subparsers.add_parser("bv", help="输出所有 BV 号")
    p.add_argument("id", type=str)
    p.set_defaults(func=cmd_bv)

    p = subparsers.add_parser("watch", help="用 mpv 观看")
    p.add_argument("id", type=str)
    p.add_argument("--ep", type=int, default=1)
    p.set_defaults(func=cmd_watch)

    args = parser.parse_args()
    try:
        args.func(args)
    except urllib.error.HTTPError as e:
        eprintln(c('[网络错误]', C.R), e)
        sys.exit(1)
    except FileNotFoundError:
        eprintln(c('[ffmpeg 未找到，请安装 ffmpeg 并加入 PATH]', C.R))
        sys.exit(1)


if __name__ == "__main__":
    main()
