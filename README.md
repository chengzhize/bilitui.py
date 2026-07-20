# bilitui

Bilibili 搜索 & 下载 CLI 工具。在终端中搜索番剧/视频、查看剧集列表、获取 BV 号，使用 `yt-dlp` 或 `ffmpeg` 下载。

## 安装

```bash
pip install httpx rich
pip install yt-dlp          # 推荐下载器
# ffmpeg 和 mpv 可选，需在 PATH 中
```

## 用法

```
bilitui <command> [options]
```

| 命令 | 说明 |
|------|------|
| `search` | 搜索番剧或视频 |
| `recommend` | 获取视频推荐 |
| `info` | 查看剧集/合集详细信息 |
| `bv` | 输出所有 BV 号 |
| `download` | 下载剧集 |
| `watch` | 用 mpv 播放 |

### 搜索

```bash
bilitui search 咒术回战           # 搜索番剧
bilitui search -v 测试            # 搜索普通视频
bilitui search 咒术回战 -p 2      # 翻页
```

### 查看信息

```bash
bilitui info ss45678             # 番剧
bilitui info series/12345        # UP 主合集
bilitui info ml12345             # 收藏夹
bilitui info BV1xx...            # 单个视频（含分P和所属合集）
```

### 推荐

```bash
bilitui recommend                 # 获取推荐视频
bilitui recommend -p 2            # 翻页
bilitui recommend -n 10           # 每页 10 条
```

### 下载

```bash
bilitui download ss45678                  # 下载全部
bilitui download ss45678 --ep 1-12        # 指定集数
bilitui download ss45678 --dir ./ani      # 指定目录
bilitui download BV1xx...                 # 直接下载视频
bilitui download https://www.bilibili.com/video/BV1xx...
```

### 其他

```bash
bilitui bv ss45678                # 输出 BV 号列表
bilitui watch ss45678 --ep 3      # 用 mpv 播放第 3 集
```

### 支持的 ID 类型

| 格式 | 类型 | 示例 |
|------|------|------|
| `ss12345` | 番剧 Season | `bilitui info ss45678` |
| `md12345` | 番剧 Media | `bilitui info md12345` |
| `series/12345` / `pl12345` | UP 主合集 | `bilitui info series/12345` |
| `ml12345` | 收藏夹 | `bilitui info ml12345` |
| `BV1xx...` / `av12345` | 单个视频 | `bilitui info BV1xx...` |
| `bilibili.com/...` | 完整 URL | `bilitui download <URL>` |

## 下载方式优先级

1. **yt-dlp** — 自动选择最佳画质，合并音视频
2. **ffmpeg** — 通过 B 站 API 获取视频流，下载并合并

## 技术细节

- 使用 Bilibili 官方 API，经 WBI 签名（`w_rid` / `wts`）验证
- 支持新旧两套 API 路径，自动 fallback
- 番剧数据使用 `/pgc/view/pc/season` 和 `/pgc/view/web/season`
- WBI key 缓存 1 小时
- 自动检测多 P 视频和 UGC 合集

## License

GNU General Public License v3
