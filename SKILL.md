---
name: douyin-reader
description: "Read Douyin share links and extract video chapters, summary, stats, and transcript."
version: 1.0.0
license: MIT
metadata:
  hermes:
    tags: [douyin, video, transcription, asr, media]
---

# douyin-reader — 读抖音分享链接

粘贴一条抖音分享链接,拿到视频的**章节要点**、**摘要**、**互动数据**,可选下载视频并做语音转写。

**零依赖** —— 纯标准库 + curl。不需要浏览器、不需要 Playwright、不需要登录态。

## When to Use

- 用户发来 `v.douyin.com/xxx` 分享链接或整段抖音分享文案
- 「这个视频讲了什么」「总结一下」「里面的动作是什么」
- 需要把抖音视频内容转成文字

**不适用:** B 站 / YouTube / 小红书(用 `yt-dlp` 或对应工具)。

---

## 基本用法

```bash
# 整段分享文案直接丢进去,链接会被自动提取
python3 scripts/douyin_reader.py "2.87 复制打开抖音,看看【XXX的作品】... https://v.douyin.com/xxxxxxx/"
```

输出:标题、作者、时长、画质、点赞/评论/收藏/转发、话题、**摘要**、**章节要点**、原视频链接、视频直链。

### 其他选项

```bash
--json              # 输出 JSON,给程序消费
--download out.mp4  # 下载视频
--transcribe        # 下载 + ASR 转写(视频无章节要点时才需要)
--model medium      # 换 whisper 模型(默认 small)
```

---

## 核心机制(供二次开发)

抖音 `aweme/detail` 端点受 **ArgusSecurityPlugin** 保护,缺签名直接 403
(`Blocked by ArgusSecurityPlugin Uifid Not Found`)。绕过方式是补
`x-secsdk-web-signature` 查询参数:

```
query = URLSearchParams(除签名外的所有参数).toString()
sig   = md5(f"{uifid}_{timestamp}_{SALT}_{query}").hexdigest()
SALT  = "A96D855A08C0A9707F8BEF0D9A527E4E"
```

- **签名是纯函数** —— 无 nonce、无会话状态,同一秒内两次调用字节相同
- `uifid` 来自访客 cookie `UIFID_TEMP`,首次访问抖音首页即下发,**不需要登录**
- 参数顺序 = query 拼接顺序,改了签名就错
- 编码必须与 JavaScript `URLSearchParams.toString()` 完全一致

逆向自字节 `@byted/secsdk-strategy` v1.0.40 的 `runtime_bundler_34.js`。

---

## 优先用章节要点,别急着跑 ASR

抖音会为很多视频**自己生成**结构化章节,放在 `aweme_detail.chapter_list`:

```json
{ "desc": "平板支撑", "detail": "激活肚子,标准收紧30秒。",
  "timestamp": 9000, "url": "https://...章节封面图..." }
```

顶层还有 `chapter_abstract` —— 一整段文字摘要。

**官方生成,零识别误差,比 ASR 更准更快。**
`chapter_list[].url` 是每章封面图,可以交给视觉模型看图补细节。

实测 12 条视频里 4 条有章节、8 条没有。**没有时才用 `--transcribe`。**

完整 API 字段说明见 [references/api-fields.md](references/api-fields.md)。

---

## ASR 转写

```bash
brew install ffmpeg
pip install faster-whisper
export HF_ENDPOINT=https://hf-mirror.com   # 国内网络必须
```

`small` 模型对中文有同音错字,**输出时按上下文修正**,例如:

| ASR 输出 | 实际 |
|---|---|
| 久坐吊制骨盆前倾 | 久坐**导致**骨盆前倾 |
| 小肤自己就平一半 | **小腹**自己就平一半 |
| 肚子照样闻似不动 | 闻丝**不动**(纹丝不动) |
| 一晃就是腰在踢它稳 | 腰在**代偿** |
| 专门雕两侧仁于腺 | 两侧**人鱼线** |
| 地周三次 | **每**周三次 |

---

## 踩过的坑

- **短链解析必须用 iPhone UA** —— 桌面 UA 会被重定向到验证页
- **无 cookie 直打 API 会被 Argus 门拦** —— 必须带签名
- **`uifid` 要先访问首页拿** —— 访客身份就够
- **章节在顶层 `chapter_list`**,不在 `video` 里;摘要是 `chapter_abstract`
- **`suggest_words` 是对象**不是数组,取值走 `.suggest_words[].words[].word`
- **评论/作品/搜索端点直连返回空** —— 需完整登录态,只有 `aweme/detail` 免登录
- **视频 URL 有时效**(约 1 小时),长期保存要 `--download`
- **HuggingFace 直连超时** → `HF_ENDPOINT=https://hf-mirror.com`

## 交付检查

- [ ] 标题、作者、时长拿到
- [ ] 章节要点按时间戳排序
- [ ] 附原视频链接
- [ ] 图集视频说明是图集
- [ ] 无章节要点时说明走了 ASR
- [ ] ASR 错字已按上下文修正
