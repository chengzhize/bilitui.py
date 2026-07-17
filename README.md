# bilitui — Bilibili 搜索 & 下载 CLI 工具

bilitui 是一个命令行（CLI）工具，用于在终端中搜索 Bilibili 番剧/视频、查看剧集列表、获取 BV 号，以及调用 `yt-dlp` 或 `ffmpeg` 下载视频。支持番剧（Season）、UP 主合集（Series）、收藏夹（Favorites）、多 P 视频及单个视频。

---

## 功能特性

- **搜索** — 搜索番剧/影视（media_bangumi）或普通视频（video）
- **查看剧集列表** — 输入 `ss`、`md`、`series`、`ml`、`BV`、`av` 等 ID，展示所有剧集
- **获取 BV 号** — 一键输出合集/收藏夹中所有视频的 BV 号和 aid
- **下载** — 支持 `yt-dlp`（优先）或 `ffmpeg` 下载，可指定集数范围和输出目录
- **观看** — 调用 `mpv` 直接播放指定剧集

---

## 安装

### 依赖

- Python >= 3.8
- [httpx](https://www.python-httpx.org/)
- [rich](https://github.com/Textualize/rich)
- （可选）[yt-dlp](https://github.com/yt-dlp/yt-dlp) — 推荐下载器，功能更完善
- （可选）[ffmpeg](https://ffmpeg.org/) — yt-dlp 不可用时的备选下载器
- （可选）[mpv](https://mpv.io/) — 用于 `watch` 命令播放视频

### 安装步骤

```bash
# 1. 克隆或下载本仓库
git clone <repo_url> && cd bilitui

# 2. 安装 Python 依赖
pip install -r requirements.txt

# 3. （推荐）安装 yt-dlp，以获得更好的下载体验
pip install yt-dlp

# 4. （可选）确保 ffmpeg 和 mpv 在 PATH 中
#     Windows: winget install ffmpeg mpv
#     macOS:   brew install ffmpeg mpv
#     Linux:   sudo apt install ffmpeg mpv
```

---

## 用法

```
bilitui <command> [options]
```

### 命令概览

| 命令              | 说明                         |
| ----------------- | ---------------------------- |
| `search`          | 搜索番剧或视频               |
| `info` / `season` | 查看剧集/合集详细信息        |
| `bv`              | 输出所有 BV 号               |
| `download`        | 下载剧集                     |
| `watch`           | 用 mpv 播放指定剧集          |

### 支持的 ID 类型

| 格式                | 类型             | 示例                     |
| ------------------- | ---------------- | ------------------------ |
| `ss12345`           | 番剧/影视 Season | `bilitui info ss45678`   |
| `md12345`           | 番剧/影视 Media  | `bilitui info md12345`   |
| `series/12345`      | UP 主合集        | `bilitui info series/12345` |
| `pl12345`           | UP 主合集        | `bilitui info pl12345`   |
| `ml12345`           | 收藏夹           | `bilitui info ml12345`   |
| `BV1xx...` / `av12345` | 单个视频     | `bilitui info BV1xx...`  |
| `bilibili.com/...`  | 完整 URL         | `bilitui download <URL>` |

---

## 详细命令说明

### `search` — 搜索

```bash
# 搜索番剧/影视（默认）
bilitui search 咒术回战

# 搜索普通视频
bilitui search -v 测试
bilitui search --video 测试
```

### `info` — 查看剧集列表

```bash
# 番剧
bilitui info ss45678

# UP 主合集
bilitui info series/12345

# 收藏夹
bilitui info ml12345

# 单个视频（含分P信息和所属合集）
bilitui info BV1xx...
bilitui info av12345
```

### `bv` — 输出 BV 号

```bash
bilitui bv ss45678
# 输出格式:
# BV1xx...  av123456  #1  第1集标题
# BV1yy...  av123457  #2  第2集标题
```

### `download` — 下载

```bash
# 下载全部
bilitui download ss45678

# 下载指定范围（第 1~12 集）
bilitui download ss45678 --ep 1-12

# 下载到指定目录
bilitui download ss45678 --dir ./ani

# 直接下载 B 站链接
bilitui download https://www.bilibili.com/video/BV1xx...

# 快捷方式
bilitui download BV1xx...
```

#### 下载方式优先级

1. **yt-dlp** — 如已安装 `yt-dlp`，自动使用 yt-dlp 下载，支持自动选择最佳画质、合并音视频
2. **ffmpeg** — 无 yt-dlp 时，通过 B 站 API 获取视频流 URL，调用 ffmpeg 下载并合并

### `watch` — 播放

```bash
# 播放第 1 集
bilitui watch ss45678

# 播放第 3 集
bilitui watch ss45678 --ep 3
```

> 需要 `mpv` 已安装且在 PATH 中。

---

## 输出示例

### 搜索番剧

```
┌─────────────────────────── 番剧搜索: 咒术回战 ───────────────────────────┐
│  # │ 标题                                 │ 信息               │ season_id │
├────┼──────────────────────────────────────┼────────────────────┼───────────┤
│  1 │ 咒术回战 第2期 🟢                    │ 全23话             │ 12345     │
│  2 │ 咒术回战                             │ 全24话             │ 12346     │
└────────────────────────────────────────────────────────────────────────────┘
```

### 查看剧集列表

```
╔══════════════════════════════════════════════════╗
║              咒术回战 第2期 (ss12345)            ║
╚══════════════════════════════════════════════════╝
┌─────────────────────────── 共 23 个视频 ───────────────────────────┐
│  #   │ 标题              │  时长    │    aid    │     bvid        │
├──────┼───────────────────┼──────────┼───────────┼─────────────────┤
│    1 │ 怀玉 ①            │  23:45   │  1234567  │ BV1xx...        │
│    2 │ 怀玉 ②            │  23:50   │  1234568  │ BV1yy...        │
│  ... │ ...               │  ...     │  ...      │ ...             │
└────────────────────────────────────────────────────────────────────┘
```

---

## 示例场景

```bash
# 场景 1: 搜索并下载番剧
bilitui search 无职转生
bilitui info ss78901
bilitui download ss78901 --ep 1-12 --dir ./无职转生

# 场景 2: 查看 UP 主合集并获取 BV 号
bilitui info series/54321
bilitui bv series/54321 > bv_list.txt

# 场景 3: 直接下载并播放
bilitui download https://www.bilibili.com/video/BV1xx...
bilitui watch BV1xx...
```

---

## 文件结构

```
bilitui/
├── bilitui.py          # 主程序
├── requirements.txt    # Python 依赖
├── test_search.py      # B 站搜索 API 测试脚本
├── temp_test.py        # 临时测试脚本
└── README.md           # 本文件
```

---

## 技术细节

### API 调用

- 使用 Bilibili 官方 API，经过 WBI 签名（`w_rid` / `wts`）验证
- 支持新旧两套 API 路径，自动 fallback
- 番剧数据使用 `/pgc/view/pc/season` 和 `/pgc/view/web/season`

### WBI 签名

工具自动从 B 站导航接口获取 img_key 和 sub_key，通过 B 站定义的混排表（MIXIN_KEY_ENC_TAB）计算 mixin_key，然后对请求参数进行 MD5 签名。WBI key 缓存 1 小时。

### 多 P 视频

自动检测视频的分 P 信息（`pages` 字段），以多集形式展示和下载，每 P 对应一集。

### UGC 合集

自动检测视频所属的 UGC 合集（`ugc_season` 字段），展示整个合集的剧集列表，并给出下载命令提示。

---

## 常见问题

**Q: 下载时报 "HTTP/JSON 失败"？**
A: 检查网络连接，或 B 站 API 可能临时不可用。可稍后重试。

**Q: 提示 "需要安装 you-get"？**
A: 这是旧版提示。建议安装 yt-dlp：
```bash
pip install yt-dlp
```

**Q: 下载的视频没有声音？**
A: 使用 yt-dlp 时，本工具指定了 `bv*[ext=mp4]+ba[ext=m4a]` 格式，会自动合并最佳视频和音频流。如果仍无声音，检查 ffmpeg 是否正确安装。

**Q: 如何下载最高画质？**
A: yt-dlp 会自动选择最佳可用画质。如需指定，可直接用 yt-dlp 命令：
```bash
yt-dlp -f bestvideo+bestaudio https://www.bilibili.com/video/BV1xx...
```

---

## License

MIT
