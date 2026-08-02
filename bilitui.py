import sys
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path
import readchar
import colorama
from bilitui_cli import (
    search_videos,
    search_media,
    get_recommend,
    fetch_videos,
    format_duration,
    parse_id,
    parse_duration,
    get_playurl,
    api_get,
    get_season,
    console,
)

colorama.init()

banner = """

########################
#                      #
#        BILITUI       #
#                      #
########################
方向键选择 | Enter确认 | q退出"""


def clean():
    th = shutil.get_terminal_size().lines
    top = th // 4
    print("\033[H\033[J", end="")
    print("\n" * top, end="")
    print(banner)
    print(f"  {Path.cwd()}")


def _dw(s):
    return sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in s)

def _pad(s, w):
    s = str(s)
    if _dw(s) <= w:
        return s + ' ' * (w - _dw(s))
    r = []
    d = 0
    for c in s:
        cw = 2 if unicodedata.east_asian_width(c) in 'WF' else 1
        if d + cw > w - 1:
            break
        r.append(c)
        d += cw
    return ''.join(r) + '…'

def _fmt_line(author, duration, title):
    tw = shutil.get_terminal_size().columns - 2
    aw = 18
    dw = 10
    sep = " │ "
    sep_len = 3
    title_w = tw - aw - dw - sep_len * 2
    parts = [_pad(author, aw), _pad(duration, dw), _pad(title, title_w)]
    return sep.join(parts)

_time_re = re.compile(r'out_time=(\d+):(\d+):(\d+)\.(\d+)')

def _progress_bar(pct, w=20):
    filled = int(pct * w)
    bar = "█" * filled + "░" * (w - filled)
    return f"[{bar}] {pct * 100:.1f}%"

def _fetch_cid(item):
    bvid = item.get("bvid", "")
    aid = item.get("aid", 0)
    cid = item.get("cid", 0)
    dur = parse_duration(item.get("duration", 0))
    if not cid:
        vinfo = api_get("/x/web-interface/view", {"bvid": bvid} if bvid else {"aid": aid})
        if not vinfo:
            return None, 0
        cid = vinfo.get("cid", 0)
        bvid = bvid or vinfo.get("bvid", "")
        aid = vinfo.get("aid", aid)
        if not dur:
            dur = parse_duration(vinfo.get("duration", 0))
    if not bvid or not cid:
        return None, 0
    return {"bvid": bvid, "aid": aid, "cid": cid, "duration": dur}, dur

def download_video(item):
    info, duration = _fetch_cid(item)
    if not info:
        console.print("[red]获取视频信息失败[/]")
        return
    bvid, cid = info["bvid"], info["cid"]
    title = item.get("title", "") or item.get("long_title", "") or bvid
    pl = get_playurl(bvid, cid)
    if not pl:
        console.print("[red]获取播放地址失败[/]")
        return

    safe = re.sub(r'[\\/:*?"<>|]', '', title)[:80]
    out = Path(f"{safe}.mp4")
    ua = "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36"
    ref = "https://www.bilibili.com"
    hdr = f"Referer: {ref}\r\nUser-Agent: {ua}\r\n"

    dash = pl.get("dash")
    if dash:
        v = (dash.get("video") or [{}])[0]
        a = (dash.get("audio") or [{}])[0]
        vurl = v.get("baseUrl") or v.get("base_url", "")
        aurl = a.get("baseUrl") or a.get("base_url", "")
        if not vurl or not aurl:
            console.print("[red]DASH 数据异常[/]"); return
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-progress", "pipe:1",
               "-headers", hdr, "-i", vurl, "-headers", hdr, "-i", aurl,
               "-c", "copy", str(out)]
    else:
        durls = pl.get("durl", [])
        if not durls:
            console.print("[red]无可用视频流[/]"); return
        url = durls[0].get("url", "")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-progress", "pipe:1",
               "-headers", hdr, "-i", url, "-c", "copy", str(out)]

    console.print(f"[green]下载: {safe}.mp4[/]")
    sys.stdout.write("  " + _progress_bar(0) + "\n")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace")
    pct = 0.0
    for line in proc.stdout:
        m = _time_re.search(line)
        if m and duration > 0:
            h, mi, s, ms = map(float, m.groups())
            cur = h * 3600 + mi * 60 + s + ms / 1000000
            pct = min(cur / duration, 1.0)
            sys.stdout.write(f"\033[F\033[K  {_progress_bar(pct)}\n")
            sys.stdout.flush()
    proc.wait()
    sys.stdout.write(f"\033[F\033[K  {_progress_bar(1.0)}\n")
    if proc.returncode == 0:
        console.print(f"[green]完成: {out}[/]")
    else:
        console.print(f"[red]下载失败[/]")

def play_video(item):
    info, _ = _fetch_cid(item)
    if not info:
        console.print("[red]获取视频信息失败[/]")
        return
    bvid, cid = info["bvid"], info["cid"]
    title = item.get("title", "") or item.get("long_title", "") or bvid
    pl = get_playurl(bvid, cid, qn=80)
    if not pl:
        console.print("[red]获取播放地址失败[/]")
        return
    ua = "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36"
    ref = "https://www.bilibili.com"
    hdr = f"Referer: {ref}\r\nUser-Agent: {ua}\r\n"
    durls = pl.get("durl", [])
    if durls:
        url = durls[0].get("url", "")
        if url:
            console.print(f"[green]播放: {title}[/]")
            subprocess.run(["ffplay", "-hide_banner", "-volume", "100",
                            "-headers", hdr, url],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
    dash = pl.get("dash")
    if dash:
        videos = dash.get("video") or []
        audios = dash.get("audio") or []
        if not videos or not audios:
            console.print("[red]DASH 数据异常[/]"); return
        vurl = (videos[0].get("baseUrl") or videos[0].get("base_url", ""))
        aurl = (audios[0].get("baseUrl") or audios[0].get("base_url", ""))
        if vurl and aurl:
            conn = ["-reconnect", "1", "-reconnect_at_eof", "1",
                    "-reconnect_streamed", "1", "-reconnect_delay_max", "30"]
            console.print(f"[green]播放: {title}[/]")
            ffmpeg = subprocess.Popen(
                ["ffmpeg", "-y", "-loglevel", "error", "-re", *conn,
                 "-headers", hdr, "-i", vurl, *conn, "-headers", hdr, "-i", aurl,
                 "-c", "copy", "-f", "matroska", "-"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            subprocess.run(["ffplay", "-hide_banner", "-volume", "100", "-infbuf",
                            "-i", "pipe:0"],
                           stdin=ffmpeg.stdout,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            ffmpeg.stdout.close()
            ffmpeg.terminate()
            return
    console.print("[red]无可用播放流[/]")

def _download_episodes(episodes, start=1):
    for i, ep in enumerate(episodes, start):
        label = ep.get("long_title") or ep.get("title", f"P{i}")
        console.print(f"[green][{i}/{len(episodes)+start-1}] {label}[/]")
        download_video(ep)

def _browse_episodes(episodes, title=""):
    ep_choices = []
    for i, ep in enumerate(episodes, 1):
        ep_title = ep.get("long_title") or ep.get("title", f"第{i}集")
        duration = format_duration(ep.get("duration", 0))
        badge = f" [{ep.get('badge', '')}]" if ep.get("badge") else ""
        ep_choices.append((f"{i}. {ep_title}{badge} ({duration})", ep))
    all_label = f"下载全部 ({len(episodes)}集)"
    menu = [all_label] + [c[0] for c in ep_choices]

    def _download_selected(indices):
        selected = []
        for i in sorted(indices):
            if i > 0:
                selected.append(ep_choices[i - 1][1])
        if selected:
            _download_episodes(selected, start=min(i for i in indices if i > 0))
        else:
            _download_episodes(episodes)

    while True:
        result = makechoice(f"共 {len(episodes)} 集，空格多选，选择操作或集数：", menu)
        if isinstance(result, list):
            _download_selected(result)
            input("\n按回车继续...")
            continue
        if result is None:
            return
        if result == 0:
            _download_episodes(episodes)
            input("\n按回车继续...")
            continue
        ep = ep_choices[result - 1][1]
        ep_lines = [
            f"[剧集] {ep.get('long_title') or ep.get('title', '无标题')}",
            f"BV号: {ep.get('bvid', '')}",
            f"AV号: {ep.get('aid', 0)}",
            f"CID: {ep.get('cid', 0)}",
            f"时长: {format_duration(ep.get('duration', 0))}",
        ]
        if ep.get("badge"):
            ep_lines.append(f"标签: {ep['badge']}")
        ep_lines.append("")
        action = makechoice("\n".join(ep_lines), ["下载", "播放", "返回"])
        if action is None:
            continue
        match action:
            case 0:
                download_video(ep)
                input("\n按回车继续...")
            case 1:
                play_video(ep)
                input("\n按回车继续...")
            case 2:
                continue

def makechoice(text, choices, on_scroll_end=None):
    """交互式选择菜单，返回选中项的索引；空格多选时返回索引列表
    choices: 字符串列表或(显示文本, 数据)元组列表
    on_scroll_end: 可选回调，到达末尾时加载更多选项，返回新选项列表或None
    """
    c = 0
    sel = set()
    is_tuple = bool(choices and isinstance(choices[0], tuple))
    displays = [ch[0] if is_tuple else ch for ch in choices]

    while True:
        clean()
        print(text)

        th = shutil.get_terminal_size().lines
        max_items = th - th // 4 - 9
        if max_items < 3:
            max_items = 3

        nc = len(displays)
        if nc <= max_items:
            start, end = 0, nc
        else:
            half = max_items // 2
            start = c - half
            end = start + max_items
            if start < 0:
                start, end = 0, max_items
            elif end > nc:
                end = nc
                start = nc - max_items

        for i in range(start, end):
            prefix = "> " if i == c else "  "
            mark = "[x]" if i in sel else "[ ]"
            display = displays[i]
            tw = shutil.get_terminal_size().columns
            overhead = len(prefix) + len(mark) + 1
            max_dw = tw - overhead
            if _dw(display) >= tw - overhead:
                display = _pad(display, max_dw - 1)
            if i == c and i in sel:
                line = colorama.Style.BRIGHT + colorama.Fore.CYAN
            elif i == c:
                line = colorama.Style.BRIGHT + colorama.Fore.YELLOW
            elif i in sel:
                line = colorama.Fore.CYAN
            else:
                line = colorama.Style.DIM
            print(f"{line}{prefix}{mark} {display}{colorama.Style.RESET_ALL}")

        if start > 0:
            print("  ↑")
        if end < nc:
            print("  ↓")

        key = readchar.readkey()

        if key == "\x00H" or key == "\x1b[A":  # 上
            c = (c - 1) % nc if nc > 0 else 0
        elif key == "\x00P" or key == "\x1b[B":  # 下
            if c == nc - 1 and on_scroll_end:
                more = on_scroll_end()
                if more:
                    for m in more:
                        if is_tuple:
                            choices.append(m)
                            displays.append(m[0])
                        else:
                            choices.append(m)
                            displays.append(m)
                    c = c + 1
                else:
                    c = 0 if nc > 0 else 0
            else:
                c = (c + 1) % nc if nc > 0 else 0
        elif key == " ":  # 空格切换选中
            sel.symmetric_difference_update({c})
        elif key == "\r" or key == "\n" or key == "\x00M":  # 回车确认
            if sel:
                return sorted(sel)
            return c
        elif key == "\x00K" or key == "\x1b[D":  # 左 返回上级
            return None
        elif key == "q" or key == "\x1b":  # q 或 ESC 返回上级
            return None


def show_item_detail(item, item_type="video"):
    """显示单个条目的详细信息，并提供下载/播放选择"""
    while True:
        lines = [f"[标题] {item.get('title', '无标题')}"]
        if item_type == "video" or item_type == "recommend":
            lines.append(f"UP主: {item.get('author', '未知')}")
            lines.append(f"时长: {format_duration(item.get('duration', 0))}")
            lines.append(f"播放量: {item.get('play', 0)}")
            lines.append(f"BV号: {item.get('bvid', '')}")
            lines.append(f"AV号: {item.get('aid', 0)}")
            if item_type == "recommend" and item.get("reason"):
                lines.append(f"推荐理由: {item['reason']}")
            lines.append("")

            bvid = item.get("bvid", "")
            full = fetch_videos(("single", bvid)) if bvid else None
            multi = full and full.get("multi_pages") and len(full.get("episodes", [])) > 1

            if multi:
                ep = full["episodes"]
                idx = makechoice("\n".join(lines), [f"下载全部 ({len(ep)}P)", "浏览P列表", "播放", "返回"])
                if idx is None:
                    return
                match idx:
                    case 0:
                        _download_episodes(ep)
                        input("\n按回车继续...")
                    case 1:
                        _browse_episodes(ep)
                    case 2:
                        play_video(item)
                        input("\n按回车继续...")
                    case 3:
                        return
            else:
                idx = makechoice("\n".join(lines), ["下载", "播放", "返回"])
                if idx is None:
                    return
                match idx:
                    case 0:
                        download_video(item)
                        input("\n按回车继续...")
                    case 1:
                        play_video(item)
                        input("\n按回车继续...")
                    case 2:
                        return
        elif item_type == "media":
            lines.append(f"季/媒体ID: {item.get('season_id')}")
            lines.append(f"简介: {item.get('desc', '暂无')}")
            lines.append(f"剧集信息: {item.get('index_show', '')}")
            if item.get("badge"):
                lines.append(f"标签: {item['badge']}")
            lines.append("")
            sid = item.get("season_id")
            idx = makechoice("\n".join(lines), ["下载全集", "浏览剧集", "返回"])
            if idx is None:
                return
            match idx:
                case 0:
                    season = get_season(sid) if sid else None
                    if season and season.get("episodes"):
                        _download_episodes(season["episodes"])
                    else:
                        console.print("[red]获取剧集列表失败[/]")
                    input("\n按回车继续...")
                case 1:
                    season = get_season(sid) if sid else None
                    if season and season.get("episodes"):
                        _browse_episodes(season["episodes"])
                    else:
                        console.print("[red]获取剧集列表失败[/]")
                        input("\n按回车继续...")
                case 2:
                    return


def search_anime():
    """搜索番剧，使用选择器浏览（无限翻页）"""
    keyword = input("\n请输入番剧关键词: ").strip()
    if not keyword:
        return
    page = 1
    num_pages = 0

    def load_page(p):
        r = search_media(keyword, page=p)
        return r["items"], r.get("num_pages", 0)

    items, num_pages = load_page(1)
    if not items:
        console.print("[yellow]未找到匹配番剧[/]")
        input("\n按回车返回菜单...")
        return

    # 构造选项列表，显示标题+标签+集数信息
    choices = []
    for item in items:
        title = item.get("title", "无标题")
        badge = f" [{item['badge']}]" if item.get("badge") else ""
        idx = item.get("index_show", "")
        display = f"{title}{badge} {idx}".strip()
        choices.append((display, item))

    def load_more():
        nonlocal page, num_pages
        if page >= num_pages:
            return None
        page += 1
        items, num_pages = load_page(page)
        if not items:
            return None
        more = []
        for item in items:
            title = item.get("title", "无标题")
            badge = f" [{item['badge']}]" if item.get("badge") else ""
            idx = item.get("index_show", "")
            display = f"{title}{badge} {idx}".strip()
            more.append((display, item))
        return more

    while True:
        idx = makechoice("选择番剧查看详情（↓到底自动加载更多）：", choices, on_scroll_end=load_more)
        if idx is None:
            return
        selected_item = choices[idx][1]
        show_item_detail(selected_item, item_type="media")


def search_video():
    """搜索普通视频，使用选择器浏览（无限翻页）"""
    keyword = input("\n请输入视频关键词: ").strip()
    if not keyword:
        return
    page = 1
    num_pages = 0

    def load_page(p):
        r = search_videos(keyword, page=p)
        return r["items"], r.get("num_pages", 0)

    items, num_pages = load_page(1)
    if not items:
        console.print("[yellow]未找到匹配视频[/]")
        input("\n按回车返回菜单...")
        return

    choices = []
    for item in items:
        title = item.get("title", "无标题")
        author = item.get("author", "")
        duration = format_duration(item.get("duration", 0))
        display = _fmt_line(author, duration, title)
        choices.append((display, item))

    def load_more():
        nonlocal page, num_pages
        if page >= num_pages:
            return None
        page += 1
        items, num_pages = load_page(page)
        if not items:
            return None
        more = []
        for item in items:
            title = item.get("title", "无标题")
            author = item.get("author", "")
            duration = format_duration(item.get("duration", 0))
            display = _fmt_line(author, duration, title)
            more.append((display, item))
        return more

    while True:
        idx = makechoice("选择视频查看详情（↓到底自动加载更多）：", choices, on_scroll_end=load_more)
        if idx is None:
            return
        selected_item = choices[idx][1]
        show_item_detail(selected_item, item_type="video")


def show_recommend():
    """获取推荐视频，使用选择器浏览（无限翻页）"""
    page = 1

    def load_page(p):
        r = get_recommend(page=p, num=30)
        return r["items"]

    items = load_page(1)
    if not items:
        console.print("[yellow]未获取到推荐视频[/]")
        input("\n按回车返回菜单...")
        return

    choices = []
    for item in items:
        title = item.get("title", "无标题")
        author = item.get("author", "")
        duration = format_duration(item.get("duration", 0))
        reason = item.get("reason", "")
        display = _fmt_line(author, duration, title)
        choices.append((display, item))

    def load_more():
        nonlocal page
        page += 1
        items = load_page(page)
        if not items:
            return None
        more = []
        for item in items:
            title = item.get("title", "无标题")
            author = item.get("author", "")
            duration = format_duration(item.get("duration", 0))
            reason = item.get("reason", "")
            display = _fmt_line(author, duration, title)
            more.append((display, item))
        return more

    while True:
        idx = makechoice("选择推荐视频查看详情（↓到底自动加载更多）：", choices, on_scroll_end=load_more)
        if idx is None:
            return
        selected_item = choices[idx][1]
        show_item_detail(selected_item, item_type="recommend")


def show_info():
    """输入标识查看剧集/合集信息，使用选择器浏览每一集"""
    ident = input("\n请输入 ss/系列/收藏夹/BV 标识: ").strip()
    if not ident:
        return
    parsed = parse_id(ident)
    info = fetch_videos(parsed)
    if not info:
        console.print("[red]获取信息失败，请检查标识是否正确[/]")
        input("\n按回车返回菜单...")
        return

    # 如果是单视频且带合集，尝试展开合集
    if parsed[0] == "single" and info.get("series_id"):
        series_info = fetch_videos(("series", str(info["series_id"])))
        if series_info:
            info = series_info

    episodes = info.get("episodes", [])
    if not episodes:
        console.print("[yellow]没有剧集[/]")
        input("\n按回车返回菜单...")
        return

    _browse_episodes(episodes, info.get("title", ""))


def main():
    while True:
        clean()
        choice = makechoice(
            "选择功能：",
            ["搜番剧", "搜视频", "推荐视频", "查看剧集/合集信息"],
        )
        if choice is None:
            break
        match choice:
            case 0:
                search_anime()
            case 1:
                search_video()
            case 2:
                show_recommend()
            case 3:
                show_info()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n用户中断，退出。")
        sys.exit(0)