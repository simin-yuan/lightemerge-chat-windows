<div align="center">

# LightEmerge 判断

**把一段微信聊天贴进来，离线告诉你：这句话到底什么意思、你该怎么回、是不是骗子话术。**

不联网 · 不要 API Key · 不上传聊天 · 0.8B 小模型跑在自己的 CPU 上

[![License: MIT](https://img.shields.io/badge/License-MIT-2b6cb0.svg)](LICENSE)
[![Release](https://img.shields.io/badge/release-v0.4.1-2f855a.svg)](../../releases)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-4a5568.svg)](#快速开始)
[![100% Offline](https://img.shields.io/badge/runtime-100%25%20offline-2f855a.svg)](#隐私)
[![Zero API Key](https://img.shields.io/badge/API%20key-none-c05621.svg)](#隐私)

<img src="assets/logo_256.png" width="112" alt="LightEmerge 图标">

<img src="docs/screenshot-card.png" width="360" alt="真实运行时的悬浮卡片">

<sub>真实运行截图（不是设计稿）：贴在你的微信窗口右侧，9 秒自动收起</sub>

### [⬇ 下载 v0.4.1（Windows，138 MB，解压即用）](../../releases/latest)

</div>

---

## 它解决什么问题

微信里对方发来一句「这已经是第三次了，你自己看着办吧」——你不知道该道歉、该解释，还是该冷静一下。

大模型能回答，但要联网、要上传聊天记录、要按次付钱、还得先想清楚怎么问。这个工具把这一步做成**一键**：
选中消息 `Ctrl+C`，按 `Ctrl+Alt+J`，旁边弹一张卡：

- **真正意思**：试探诉求（把握 42%）
- **该怎么做**：先别急着回话，看清楚再说
- **有没有诈**：疑似索要验证码 → 先别转账、别给验证码

## 和别的做法比

| | 云端判断服务 | 截图问豆包 / ChatGPT | **LightEmerge 判断** |
| --- | --- | --- | --- |
| 聊天记录去哪 | 上传到对方服务器 | 上传到对方服务器 | **留在本机，运行期零网络** |
| 要不要 Key / 账号 | 要，还要充值 | 要登录 | **都不要** |
| 单次成本 | 按 token 计费 | 免费额度 + 排队 | **0 元，随便问** |
| 延迟 | 1–3 秒（取决于网络） | 3–15 秒（取决于排队） | **约 1 秒**（本机 CPU 固定） |
| 断网能不能用 | 不能 | 不能 | **能** |
| 判断口径 | 各家黑箱 | 每次回答都不一样 | 固定提示词 + 确定性解码，**同一句话永远同一个结论** |
| 说不准的时候 | 照样给你一个肯定句 | 照样给你一个肯定句 | **标「判不准」，不给假动作** |

## 三步用起来

1. **下载**：[Releases](../../releases) 里下最新的 `LightEmerge-v0.4.1-windows-x64.zip`（138 MB，含运行时、llama.cpp 和离线 OCR，不用装 Python）。
2. **解压双击**：解压后进 `LightEmerge判断/`，双击 `LightEmerge判断.exe`，托盘出现图标。
3. **第一次会下载模型**（约 803 MB 的 Q8_0 量化版，国内镜像优先，右下角有进度），下完就一直离线。
   想要更小更快的 Q4_K_M（539 MB）或未量化的原精度（1.5 GB），托盘右键 → 运行模式里切。

然后什么都不用做：**打开 PC 微信、让它在最前面，来了新消息它自己会判**（默认开）。
不想要自动的，托盘右键取消勾选「自动跟随微信」，就退回手动：选中消息 `Ctrl+C` → `Ctrl+Alt+J`。

### v0.4.1 改了什么（2026-11-28）

- **默认吸附在微信右侧外缘**（sidebar）。卡片贴在微信窗口右边，一个像素都不压住聊天区——
  也就不会被 OCR 读到自己。想换回「紧贴最新消息下方」：托盘右键 → 显示位置 → 内联。
- **认微信 4.0**：新版客户端进程名从 `WeChat.exe` 变成 `Weixin.exe`，窗口类也不同，现在两代都认。
- **长消息不再 400**：超长剪贴板内容按窗口截断后判断，不再整段塞给后端。
- **单实例锁**：重复双击只唤起已有的那个，不会开出两个托盘图标抢同一份配置。
- **读数更直白**：卡片改成浅色纸面，顶部标出「刚读到」的原文，下面给 Top-2 意图和各自的概率。

## 打开微信就自动判（v0.4.1）

托盘里默认勾着「自动跟随微信（前台才看）」。它做三件事，每件都为了不打扰你：

1. **只在你正在看微信时工作。** 微信不是前台窗口就完全不截屏——后台刷视频号、群公告滚动，一律不管。
2. **先比缩略图，不直接 OCR。** 每 2 秒把聊天区缩成 160×90 灰度比一次（约 1 毫秒），
   平均差低于阈值就当没新消息，一步 OCR 都不做。真的变了才 OCR。
3. **变了还要复看一次。** 等 0.5 秒再截一帧，两帧都变才算新消息——否则滚动手感、输入法候选、
   表情动画都会触发判断，截在半条消息上判出来的东西本来就是错的。

命中之后：本地 OCR → Q8_0 判断（约 1 秒）→ 右侧卡片自己刷新。全程不联网、不读微信内存、不注入。
判断之后有 4 秒冷却，连续来消息也不会把你刷屏。

想停就托盘右键取消勾选，立刻生效；`Ctrl+Alt+J` / `Ctrl+Alt+K` 两个手动入口一直在。

> 想自己改代码 / 用 Python 跑：`pip install -r requirements-lite.txt` 后 `python lightemerge_tray.py`，详见[源码运行](#源码运行)。

## 隐私

- 运行期**不发任何网络请求**（首次下载权重那一次除外，之后断网照常用）。
- 不读微信进程、不注入、不 Hook、不截图上传；取微信窗口文字用的是**本机离线 OCR**（RapidOCR）。
- 唯一的网络动作：首次下载模型（可从日志确认）。下载源三路自动回退：**魔搭国内直连 → hf-mirror → Hugging Face**，每个文件都按内置 sha256 清单逐位校验，校验不过就换下一个源。
- 判断全在 CPU：0.8B 模型，默认 Q8_0 峰值内存 **1.5 GB**。
- 「自动跟随」只读屏幕像素：不截屏上传、不读微信进程内存、不注入不 Hook；微信不在前台时一次都不截。

## 实测到什么程度（不是宣称）

13 条中文对话，8 条开发时调过、5 条全新没见过。同一份代码重复跑，逐条结果完全一致（贪心解码）。

| 项 | Q8_0（默认） | Q4_K_M（极速） | fp32（原精度） |
| --- | --- | --- | --- |
| 13 题判定与 fp32 一致 | **13 / 13** | 9 / 13 | — |
| 最大置信度偏差 Δp | **0.028** | 0.204 | 0 |
| 单条耗时（均） | **1.03 秒** | 0.72 秒 | 4.6 秒 |
| 内存峰值 | 1.5 GB | 0.9 GB | 3.2 GB |
| 磁盘 | 774 MB | 510 MB | 1435 MB |

「判定一致」是按同一读数口径逐题比 argmax 和 p，不是只看对错数；Q4_K_M 在 4 道 p≈0.30 的边界题上会翻面，所以它只作极速备选。

其他路线的实测结论（动态 int8、ONNX、跳过词表投影）连同失败原因都在
[`docs/量化-实测.md`](docs/量化-实测.md)：**int8 更慢更占内存还掉分，ONNX 在 16 GB 机器上没跑完，
CPU 上 4.5 秒是这套架构的地板**——因为 `causal_conv1d` / `flash-linear-attention` 的加速内核是 GPU 专用。

自行复核：`python tools/verify_1pass.py`（零 key，打印每条的意图/动作/耗时）。

## 它做不到什么（先看完再决定用不用）

1. **情绪语气经常判歪**：「这已经是第三次了」被判成「试探诉求」，把握只有 0.32–0.44。
   注意它**错得很稳定**——不是随机翻车，是这套判据的系统偏差，所以也不会自己变好。
2. **防骗只认几种话术**：要验证码、催转账、点链接、装软件。冒充快递「加微信处理」这类认不出。**别当安全软件用。**
3. **只判单条**：不看上下文，多人对话不区分谁说的。
4. **热键我没能用机器自测**：代码里注册成功、两个组合都被占住，但我这边注入的按键送不进交互桌面——
   「按下去真会弹卡片」这一段需要你真人按一次。热键若被别的软件占用，右键菜单里每一项也能点。
5. **OCR 只在自造截图和悬浮卡片上验过**，真实微信字号/气泡底色/滚动位置还没调。
   「自动跟随」的触发阈值（缩略图平均差 2.0/255）也只在合成图上标定过，
   真机上如果出现「不动也判」或「有新消息不判」，就是这条阈值要调——日志里能看到每次触发的字数。
6. **窗口定位靠类名 + 标题**：微信 3.x `WeChatMainWndForPC`、4.x `WeixinMainWnd`，都对不上时退回「标题含微信的可见大窗口」；多开或改过标题会找不到。

## 快速开始

### 源码运行

```bat
git clone https://github.com/simin-yuan/lightemerge-chat-windows
cd lightemerge-chat-windows
pip install -r requirements-lite.txt
python lightemerge_tray.py
```

首次启动会问要不要下载权重（默认 **803 MB**：`le-Q8_0.gguf` + tokenizer 几个小文件）。
实测：魔搭直连 1.5 GB 全量权重 162 秒下完（约 9.5 MB/s），10 个文件 sha256 与 HF 逐位一致。
也可以手动放：标准模式目录里要有 `le-Q8_0.gguf` + `config.json`；极速模式要 `le-Q4_K_M.gguf`。
（完整版的「原精度 fp32」还要 `model.safetensors`——轻装包不含 torch，这一档不存在。）
或者设 `LE_MODEL_DIR` 指过去。

```bat
:: 国内
pip install modelscope
modelscope download --model ySimon/LightEmerge-Decide-0.8B --local_dir models/lightemerge-decide-0.8b

:: 海外
pip install huggingface_hub
huggingface-cli download simin-yuan/LightEmerge-Decide-0.8B --local-dir models/lightemerge-decide-0.8b
```

只要窗口不要托盘：`python lite_window.py`（或双击 `一键启动.bat`）。

### 托盘版怎么用

| 入口 | 作用 |
| --- | --- |
| `Ctrl+Alt+J` | 判剪贴板里的聊天 |
| `Ctrl+Alt+K` | 截微信窗口右侧 → 离线 OCR → 判 |
| 右键托盘 → 立即判断剪贴板 | 热键被占用时的等价入口 |
| 右键托盘 → 截屏判断当前微信 | 同上 |
| 右键托盘 → 自动跟随微信 | 勾上=微信前台时自动判（默认）；取消=只留手动入口 |
| 右键托盘 → 运行模式 | 标准 Q8_0（1.0 s / 1.5 GB，默认，判定与 fp32 逐题一致）↔ 极速 Q4_K_M（0.7 s / 0.9 GB，边界题可能变）｜完整版另有原精度 fp32（4.6 s / 3.2 GB） |
| 右键托盘 → 改关系口径 | 恋人 / 家人 / 同事 / 领导 / 客户 / 朋友 / 自定义 |
| 右键托盘 → 打开模型目录 / 查看日志 | 排查问题用 |

日志：`%LOCALAPPDATA%\LightEmerge\lightemerge.log`
自检：`LightEmerge判断.exe --selftest`（不开界面跑一条固定样例，打印结论后退出）

## 打包

```bat
pip install pyinstaller
python scripts/fetch_llama.py     :: 取 llama.cpp 运行库（47 MB，不入库）
pyinstaller lightemerge-lite.spec --noconfirm --clean   :: 轻装版（138 MB，只带 GGUF + OCR）
pyinstaller lightemerge.spec --noconfirm --clean        :: 完整版（多 378 MB torch，多一档 fp32）
python scripts/slim.py            :: 减脂：删掉 QML/PDF/视频编解码等用不到的大件
python scripts/zip_release.py v0.4.1
```

CI 也能出包：Actions → **Release** → Run workflow → 填版本号，15 分钟左右产出一个 draft Release。

## 为什么默认换成 GGUF Q8_0

`llama.cpp` 认这套架构。三档量化在同一批 13 题、同一读数口径下量出来的结果：

| 量化 | 磁盘 | 单条（4 线程） | 判定与 fp32 一致 | 最大 Δp |
| --- | --- | --- | --- | --- |
| Q4_K_M | 510 MB | 0.72 秒 | 9 / 13 | 0.204 |
| Q6_K | 601 MB | ~0.9 秒 | 12 / 13 | 0.072 |
| **Q8_0** | **774 MB** | **1.03 秒** | **13 / 13** | **0.028** |

Q4_K_M 的体积最诱人，但 4 道 p≈0.30 的边界题（职场施压 / 家人血压 / 领导派活 / 假快递）会翻面——
同一份权重、只换量化档就换答案，说明那几题站在边界上。Q8_0 把判定守住，代价是 264 MB 和 0.3 秒。
默认取「判定不变」的那档，Q4_K_M 留给愿意用速度换边界稳定性的人。

> 早前一版实测曾写下「Q4_K_M 与 fp32 逐题零差异」，那是按 one-hot 字母 argmax 读的，
> 不含分布；改用 logprobs 读数后差异就显出来了。这条更正留在这里，免得下次又被当成结论复用。

自己转的话（在 llama.cpp 仓库里）：

```bash
python convert_hf_to_gguf.py <权重目录> --outtype f16 --outfile le-f16.gguf
llama-quantize le-f16.gguf le-Q8_0.gguf Q8_0
# 把 le-Q8_0.gguf 放进权重目录
python scripts/fetch_llama.py     # 取 llama-server 运行库
```

全部实测数字与推导见 [docs/量化-实测.md](docs/量化-实测.md)。
