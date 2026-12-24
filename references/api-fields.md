# 抖音 aweme/detail API 字段参考

`GET https://www.douyin.com/aweme/v1/web/aweme/detail/`

必须带 `x-secsdk-web-signature`。下面列的是实际用得上的字段。

## 顶层

| 字段 | 类型 | 说明 |
|---|---|---|
| `aweme_id` | string | 视频 ID |
| `desc` | string | 视频文案(标题),`caption` 与之相同 |
| `chapter_abstract` | string | **官方摘要**,一整段文字。⚠️ 不是每个视频都有 |
| `chapter_list` | array | **官方章节要点**,见下 |
| `chapter_data` | object | 内部元数据,一般不用 |
| `statistics` | object | 互动数据,见下 |
| `author` | object | 作者信息,见下 |
| `video` | object | 视频与音频,见下 |
| `images` | array | 图集图片。**长度 > 0 就是图集视频,不是视频** |
| `text_extra` | array | 话题标签,每项 `{hashtag_name, type}` |
| `music` | object | BGM 信息 |
| `is_subtitled` | int | `0` = 无官方字幕轨(要靠 ASR),`1` = 有 |
| `is_aigc_media` | bool | 是否 AI 生成内容 |
| `suggest_words` | object | 相关搜索。⚠️ **是对象不是数组**,取值 `.suggest_words[].words[].word` |
| `seo_info` | object | 基本为空 |
| `video_text` | array | 基本为空 |
| `create_time` | int | Unix 时间戳(秒) |

## `chapter_list[]` — 官方章节要点 ★

| 字段 | 类型 | 说明 |
|---|---|---|
| `desc` | string | 章节名,如「平板支撑」 |
| `detail` | string | 该章节说明,如「激活肚子,标准收紧30秒。」 |
| `timestamp` | int | 起始时间,**毫秒** |
| `url` | string | 该章节的封面图 URL,可交给视觉模型 |

⚠️ `chapter_list` 在**顶层**,不在 `video` 里。摘要字段是 `chapter_abstract`。

## `statistics`

| 字段 | 说明 |
|---|---|
| `digg_count` | 点赞 |
| `comment_count` | 评论 |
| `collect_count` | 收藏 |
| `share_count` | 转发 |
| `play_count` | 播放(常为 0) |

## `author`

| 字段 | 说明 |
|---|---|
| `nickname` | 作者昵称 |
| `sec_uid` | 安全 ID(查作者作品列表用) |
| `uid` | 用户 ID |
| `signature` | 简介 |
| `avatar_thumb.url_list[0]` | 头像 |

## `video`

| 字段 | 说明 |
|---|---|
| `duration` | 时长,**毫秒** |
| `width` / `height` | 分辨率 |
| `ratio` | 宽高比 |
| `play_addr.url_list[0]` | **真实 mp4 地址**(带时效签名,约 1 小时) |
| `download_addr.url_list[0]` | 带水印的下载地址 |
| `bit_rate[]` | 清晰度档位,每项 `{gear_name, bit_rate, play_addr}` |
| `cover.url_list[0]` | 封面图 |
| `origin_cover.url_list[0]` | 原始封面 |
| `dynamic_cover.url_list[0]` | 动态封面 |
| `is_long_video` | 是否长视频 |
| `is_h265` | 是否 H.265 |

## 下载视频

```bash
curl -sL --max-time 180 -o out.mp4 \
  -A 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/126.0' \
  -H 'Referer: https://www.douyin.com/' \
  '<play_addr.url_list[0]>'
```

**必须带桌面 UA + `Referer`**,否则可能拿到空文件或被拒。

## 其他端点(需要完整登录态,curl 直连会返回空)

| 端点 | 用途 |
|---|---|
| `/aweme/v1/web/comment/list/` | 评论列表(`aweme_id`, `cursor`, `count`) |
| `/aweme/v1/web/aweme/post/` | 作者作品列表(`sec_user_id`, `max_cursor`, `count`) |
| `/aweme/v1/web/general/search/single/` | 搜索(`keyword`, `offset`, `count`) |
| `/aweme/v1/web/hot/search/list/` | 热榜 |

需要评论、搜索、热榜、直播这些能力,用
[Evil0ctal/Douyin_TikTok_Download_API](https://github.com/Evil0ctal/Douyin_TikTok_Download_API)(MCP,10 个工具)
或 [jiji262/douyin-downloader](https://github.com/jiji262/douyin-downloader)(CLI)。
本项目只保证 `aweme/detail` 免登录可用。
