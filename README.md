<div align="center">

# LightEmerge 判断

**把一段微信聊天贴进来，离线告诉你：这句话到底什么意思、你该怎么回、是不是骗子话术。**

不联网 · 不要 API Key · 不上传聊天 · 0.8B 小模型跑在自己的 CPU 上

[![License: MIT](https://img.shields.io/badge/License-MIT-2b6cb0.svg)](LICENSE)
[![Release](https://img.shields.io/badge/release-v0.2.0-2f855a.svg)](../../releases)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-4a5568.svg)](#快速开始)
[![100% Offline](https://img.shields.io/badge/runtime-100%25%20offline-2f855a.svg)](#隐私)
[![Zero API Key](https://img.shields.io/badge/API%20key-none-c05621.svg)](#隐私)

<img src="docs/screenshot-card.png" width="360" alt="真实运行时的悬浮卡片">

<sub>真实运行截图（不是设计稿）：贴在你的微信窗口右侧，9 秒自动收起</sub>

### [⬇ 下载 v0.2.0（Windows，262 MB，解压即用）](../../releases/latest)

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
| 延迟 | 1–3 秒（取决于网络） | 3–15 秒（取决于排队） | 4.6 秒（本机 CPU 固定） |
| 断网能不能用 | 不能 | 不能 | **能** |
| 判断口径 | 各家黑箱 | 每次回答都不一样 | 固定提示词 + 确定性解码，**同一句话永远同一个结论** |
| 说不准的时候 | 照样给你一个肯定句 | 照样给你一个肯定句 | **标「判不准」，不给假动作** |

## 三步用起来

1. **下载**：[Releases](../../releases) 里下 `LightEmerge-v0.2.0-windows-x64.zip`（约 260 MB，含运行时，不用装 Python）。
2. **解压双击**：解压后进 `LightEmerge判断/`，双击 `LightEmerge判断.exe`，托盘出现图标。
3. **第一次会下载模型**（约 1.4 GB，国内镜像优先，右下角有进度），下完就一直离线。

然后：微信里选中消息 → `Ctrl+C` → `Ctrl+Alt+J`。

> 想自己改代码 / 用 Python 跑：`pip install -r requirements-lite.txt` 后 `python lightemerge_tray.py`，详见[源码运行](#源码运行)。

## 隐私

- 运行期**不发任何网络请求**（首次下载权重那一次除外，之后断网照常用）。
- 不读微信进程、不注入、不 Hook、不截图上传；取微信窗口文字用的是**本机离线 OCR**（RapidOCR）。
- 唯一的网络动作：首次下载模型（可从日志确认）。下载源三路自动回退：**魔搭国内直连 → hf-mirror → Hugging Face**，每个文件都按内置 sha256 清单逐位校验，校验不过就换下一个源。
- 判断全在 CPU：0.8B 模型，内存约 3.2 GB（fp32）/ 2.0 GB（bf16）。

## 实测到什么程度（不是宣称）

13 条中文对话，8 条开发时调过、5 条全新没见过。同一份代码重复跑，逐条结果完全一致（贪心解码）。

| 项 | fp32（默认） | bf16（省内存） |
| --- | --- | --- |
| 三卡全对 | **8 / 13** | 8 / 13（完全一致） |
| 意图判断 | 10 / 13 | 10 / 13 |
| 建议动作 | 9 / 13 | 9 / 13 |
| 诈骗红灯 | 12 / 13 | 12 / 13 |
| 单条耗时（均） | **4.6 秒**（2.5–7.7） | 17.5 秒 |
| 内存峰值 | 3.2 GB | **2.0 GB** |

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
6. **窗口定位靠类名 + 标题**：微信 3.x `WeChatMainWndForPC`、4.x `WeixinMainWnd`，都对不上时退回「标题含微信的可见大窗口」；多开或改过标题会找不到。

## 快速开始

### 源码运行

```bat
git clone https://github.com/simin-yuan/lightemerge-chat-windows
cd lightemerge-chat-windows
pip install -r requirements-lite.txt
python lightemerge_tray.py
```

首次启动会问要不要下载权重（约 1.4 GB）。也可以手动放：目录里要有 `config.json` + `model.safetensors`，
实测：魔搭直连 1.5 GB 权重 162 秒下完（约 9.5 MB/s），10 个文件 sha256 与 HF 逐位一致。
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
| 右键托盘 → 运行模式 | fp32 极速（4.6 s / 3.2 GB）↔ bf16 省内存（17.5 s / 2.0 GB） |
| 右键托盘 → 改关系口径 | 恋人 / 家人 / 同事 / 领导 / 客户 / 朋友 / 自定义 |
| 右键托盘 → 打开模型目录 / 查看日志 | 排查问题用 |

日志：`%LOCALAPPDATA%\LightEmerge\lightemerge.log`
自检：`LightEmerge判断.exe --selftest`（不开界面跑一条固定样例，打印结论后退出）

## 打包

```bat
pip install pyinstaller
pyinstaller lightemerge.spec -y
python scripts/slim.py           :: 减脂：删掉 QML/PDF/视频编解码等用不到的大件
python scripts/zip_release.py v0.2.0
```

CI 也能出包：Actions → **Release** → Run workflow → 填版本号，15 分钟左右产出一个 draft Release。

## 可选：GGUF 后端（实验，默认不开）

`llama.cpp` 的转换脚本已经认得这套架构。实测 Q4_K_M 权重 510 MB、峰值内存 918 MB、
单条 0.5 s（12 线程）／1.9 s（4 线程），13 道边界题的得分与 fp32 相同。

**但默认仍是 fp32**：12 线程下有几道 p≈0.3 的临界题答案会翻面（4 线程不翻）。
同一份权重量出两种答案，说明那几题就站在边界上，量化会把它变成随机。

想试的话：

```bash
# 1) 转成 GGUF（在 llama.cpp 仓库里）
python convert_hf_to_gguf.py <权重目录> --outtype f16 --outfile le-f16.gguf
llama-quantize le-f16.gguf le-Q4_K_M.gguf Q4_K_M
# 2) 把 le-Q4_K_M.gguf 放进权重目录，llama-server 放到任何位置
set LE_ENGINE=gguf
set LE_LLAMA_SERVER=C:\path\to\llama-server.exe
```

全部实测数字与推导见 [docs/量化-实测.md](docs/量化-实测.md)。

## 目录

```
lite_window.py            主窗口（PySide6）
lightemerge_tray.py       托盘入口；带 --selftest
app/tray_app.py           托盘 + 菜单 + 状态气泡 + 首次下载引导
app/overlay.py            贴边悬浮卡片（低置信度改口）
app/engine.py             推理线程（UI 不阻塞，可切 dtype）
app/hotkey.py             全局热键（独立 Win32 消息线程）
app/win32_utils.py        只读窗口定位：类名 + 标题兜底
app/weights_dl.py         权重下载：魔搭优先 → hf-mirror → HF 三路回退，内置 sha256 清单逐文件校验
app/ocr.py                离线 OCR（RapidOCR / Windows OCR）
core/local_client.py      本地模型调用：一次前向出结论
core/questions_lite.py    意图 6 分类的题干与判据
core/lite_adapter.py      意图 → 动作 → 红灯（常量表，无关键词规则）
core/weights.py           找权重（LE_MODEL_DIR > models/）
core/promptfmt.py         对话 → 模型输入
tools/verify_1pass.py     13 条验收脚本
scripts/slim.py           打包减脂（每一项都写明为什么能删）
scripts/zip_release.py    出 release zip
docs/量化-实测.md          四条提速路线的实测与失败原因
docs/验收-2pass.md         这一版为什么长这样（完整实验记录）
CHANGELOG.md              版本变更
```

## 为什么长这样

代码里没有任何「看到某个词就改结论」的规则。早期版本用过词表，能把测试集从 3/8 拉到 7/8，
但那是贴着测试句子打的补丁，第九句就穿帮——而且它把错误藏起来了，用户看到的「准确」是假的。

现在的做法：模型判什么就显示什么，判不准就标「判不准」并停止给建议，判错就让它错在明面上。

本仓**不含任何 GPL 组件**（早期上游用的 `PySide6-Fluent-Widgets` 已剔除），界面只依赖 PySide6（LGPLv3，动态链接）。

## 相关

- 判断内核（模型 + 训练与评测）：[simin-yuan/lightemerge-decide](https://github.com/simin-yuan/lightemerge-decide)
- 在线试（不用装）：[魔搭 Demo](https://www.modelscope.cn/studios/ySimon/LightEmerge-Decide-08B-Demo)
- 结构源自 [jev-chat/jev-chat-windows](https://github.com/jev-chat/jev-chat-windows)（MIT），判断题思路源自 [jev-chat/jev-chat-jarvis](https://github.com/jev-chat/jev-chat-jarvis)；
  本地引擎、题干、验收脚本是本仓独立实现，与之无运行期依赖。

**企业定制**（自带行业对话数据微调、内网部署、私有判据）：开个 Issue 写清场景即可。

## 协议

代码 MIT（见 `LICENSE`）；模型权重 Apache-2.0（见模型仓）；第三方组件许可见 `NOTICE`。

---

## English (short)

**LightEmerge Judge** — a Windows tray app that reads a WeChat message and tells you, offline, what it probably means,
what to do next, and whether it smells like a scam. A 0.8B model runs on your own CPU; no API key, no upload,
no network at runtime (the only download is the model itself, once, ~1.4 GB).

- Hotkeys: `Ctrl+Alt+J` (clipboard) · `Ctrl+Alt+K` (screenshot the WeChat window, offline OCR).
  Every hotkey also has a tray-menu equivalent, so a hotkey clash never bricks the app.
- Measured on a 13-case Chinese chat set: 8/13 fully correct, 4.6 s per call, 3.2 GB RAM (fp32);
  bf16 cuts RAM to 2.0 GB but takes 17.5 s. Numbers and failure modes: [`docs/量化-实测.md`](docs/量化-实测.md).
- It is honest about uncertainty: below 45% confidence it says "can't tell" instead of guessing.
- Known limits: tone/intent is often wrong on ambiguous messages (consistently wrong, not randomly);
  scam detection only covers a few patterns — do not use it as a security tool.
- MIT, no GPL components. Enterprise customisation (domain fine-tuning, intranet deployment): open an issue.
