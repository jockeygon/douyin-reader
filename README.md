# douyin-reader

**零依赖**读抖音分享链接,拿到视频的章节要点、摘要、统计,并可下载视频、做语音转写。

不需要浏览器、不需要 Playwright、不需要登录态、不需要 Docker、不需要数据库。
只用 Python 标准库 + curl。

> English version: [README.en.md](README.en.md)

```bash
python3 scripts/douyin_reader.py "复制打开抖音，看看XXX的作品... https://v.douyin.com/xxxxxxx/"
```

```
================================================================
标题: 肚子大的男生，试试这几个动作#健身 #自律 #腹肌
作者: 硬核健身
时长: 75.4 秒   画质: 1920x1080
点赞 7410 · 评论 127 · 收藏 9630 · 转发 1666
话题: #健身 #自律 #腹肌
================================================================

💡 摘要: 男生瘦肚子的正确顺序包括平板支撑、死虫式、臀桥、登山跑、侧桥和拉伸。
        按照这个顺序,每周练习三次,隔天进行,半个月后可看到效果。

📋 章节要点(8 段,抖音官方生成):
  [   1.0s] 引言
  [   9.0s] 平板支撑 — 激活肚子,标准收紧30秒。
  [  16.0s] 死虫式 — 锻炼腹横肌,20次。
  [  23.5s] 臀桥 — 改善骨盆前倾,20个。
  [  36.0s] 登山跑 — 拉高心率,30秒。
  [  46.0s] 侧桥 — 雕刻人鱼线,每边20秒。
  [  55.5s] 拉伸 — 避免腰部僵硬,1分钟。
  [  70.0s] 训练频率 — 一周三次,隔天练。

🔗 https://www.douyin.com/video/<video_id>
```

---

## 为什么不需要浏览器

抖音的 `aweme/detail` 端点被 **ArgusSecurityPlugin** 保护,缺签名时直接返回:

```
403 Blocked by ArgusSecurityPlugin Uifid Not Found
```

绕过方式是补一个 `x-secsdk-web-signature` 查询参数。它的算法是:

```
query = URLSearchParams(除签名外的所有参数).toString()
sig   = md5(f"{uifid}_{timestamp}_{SALT}_{query}").hexdigest()
SALT  = "A96D855A08C0A9707F8BEF0D9A527E4E"
```

**签名是纯函数 —— 无 nonce、无会话状态。** 同一秒内两次调用签名字节完全相同。

`uifid` 来自访客 cookie(`UIFID_TEMP`),**首次访问 `https://www.douyin.com/` 就会下发,
不需要登录**。

算法逆向自字节跳动 `@byted/secsdk-strategy` v1.0.40 的 `runtime_bundler_34.js`
(`project-id="34"`,由 `www.douyin.com` 加载)。SALT 是该项目特有的字符串表项,
其他字节产品加载不同 bundle 时 SALT 不同。

---

## 独家能力:抖音官方章节要点

抖音会为很多视频**自己生成**结构化章节,放在 `aweme_detail.chapter_list`:

```json
{
  "desc": "平板支撑",
  "detail": "激活肚子,标准收紧30秒。",
  "timestamp": 9000,
  "url": "https://...该章节的封面图..."
}
```

顶层还有 `chapter_abstract` —— 一整段文字摘要。

**这是抖音官方生成的,零识别误差**,比 ASR 转写**更准、更快**。
`chapter_list[].url` 是每章封面图,可以交给视觉模型看图补细节。

> 实测:随机抽取的 12 条视频里,4 条带章节要点,8 条没有。
> **没有章节要点时**用 `--transcribe` 走 ASR 兜底。

---

## 安装

```bash
git clone https://github.com/jockeygon/douyin-reader.git
cd douyin-reader
```

无依赖。只需要 Python 3.8+ 和 `curl`。

### ASR 转写(可选)

```bash
# ffmpeg 抽音轨
brew install ffmpeg

# faster-whisper
pip install faster-whisper

# 国内网络需要镜像
export HF_ENDPOINT=https://hf-mirror.com
```

---

## 用法

```bash
# 基本用法:整段分享文案直接丢进去
python3 scripts/douyin_reader.py "2.87 复制打开抖音,看看【XXX的作品】... https://v.douyin.com/xxxxxxx/"

# JSON 输出(给程序消费)
python3 scripts/douyin_reader.py --json "https://v.douyin.com/xxxxxxx/"

# 下载视频
python3 scripts/douyin_reader.py --download out.mp4 "https://v.douyin.com/xxxxxxx/"

# 下载 + ASR 转写
python3 scripts/douyin_reader.py --transcribe "https://v.douyin.com/xxxxxxx/"

# 换更大的 whisper 模型
python3 scripts/douyin_reader.py --transcribe --model medium "https://v.douyin.com/xxxxxxx/"
```

### 作为 Claude Code / Codex 等 Agent 的 Skill

```
douyin-reader/
├── SKILL.md          # Agent 会读的操作说明
├── scripts/
│   └── douyin_reader.py
└── references/
    └── api-fields.md # 完整 API 字段说明
```

`SKILL.md` 遵循 [Agent Skills](https://agentskills.io/specification) 规范
(YAML frontmatter + Markdown 正文),Claude Code / Codex / Cursor / OpenCode 都能识别。
也可以直接当作普通脚本用,不强依赖 skill 机制。

---

## 实测数据

测试环境:macOS 27.3 / Python 3.14.9 / 2026-12-21

| 项目 | 结果 |
|---|---|
| 详情接口(12 个真实视频,健身/编程/体育/新闻) | **12/12 成功** |
| 同一视频连续 8 次调用 | **8/8 成功**,未触发限流 |
| 全新访客身份(无登录 cookie) | **成功** |
| 视频下载 | ✅ 13.4 MB / 75.4 秒 / 1920x1080 |
| 章节要点 | 12 条中 4 条有,8 条无 |
| 端到端耗时 | 单条 < 1 秒 |

### 已知边界

- **只有 `aweme/detail` 免登录可用。** 评论、作者作品列表、搜索等端点
  用 curl 直连会返回空 —— 它们需要完整登录态或额外参数。
- 视频 URL 带时效签名(约 1 小时后失效),要长期保存请用 `--download`。
- SALT 是 `douyin_web` 项目的,抖音换 bundle 版本时可能需要更新。
- 章节要点不是每个视频都有。

---

## 和现成方案怎么选

| 方案 | 适合 | 部署成本 |
|---|---|---|
| **本项目** | 「贴个链接就出内容」,脚本 / Agent / 轻量工具 | **零依赖** |
| [`Evil0ctal/Douyin_TikTok_Download_API`](https://github.com/Evil0ctal/Douyin_TikTok_Download_API) ⭐22k | 需要评论/搜索/热榜/直播/批量,以及 MCP 接入 | Docker + PostgreSQL + Redis |
| [`jiji262/douyin-downloader`](https://github.com/jiji262/douyin-downloader) ⭐13k | 热榜、搜索、直播录制、本地转写 | `uv tool install` |
| [`JoeanAmier/TikTokDownloader`](https://github.com/JoeanAmier/TikTokDownloader) ⭐18k | 桌面 GUI / 表格导出 / 批量 | 桌面应用 |

**不重复造轮子:** 本项目只做「零依赖拿详情 + 章节要点」这一件事,其余能力建议用上面那些。
两个项目可以一起用 —— 本项目出内容,它们出评论和搜索。

---

## 声明

仅供技术研究与个人学习使用。请遵守抖音的服务条款,不要用于批量抓取、
商业用途或侵犯他人版权。抓取到的内容版权属于原作者。

## License

MIT
