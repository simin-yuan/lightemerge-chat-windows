# LightEmerge 判断 · PC 本地离线对话判断

把一段聊天记录贴进来，离线告诉你三件事：**这句话的真正意思 · 你该怎么办 · 是不是骗子话术**。

- **零 API Key**：判断全在本机 CPU 上跑，0.8B 小模型，不需要显卡、不需要联网、不需要任何账号。
- **不上传**：除首次下载权重，运行期不发任何网络请求。聊天内容留在你的机器上。
- **看得见的不确定**：最高概率低于 45% 时，界面直接标「拿不准」，不装确定。

这是 LightEmerge 的开源桌面端 v0.1。判断内核（LightEmerge-Decide 0.8B）在
[simin-yuan/lightemerge-decide](https://github.com/simin-yuan/lightemerge-decide)，
不装任何东西也能在线试：[魔搭在线 Demo](https://www.modelscope.cn/studios/ySimon/LightEmerge-Decide-08B-Demo)。

## 现在能做到什么（实测，不是宣称）

13 条中文对话实测：8 条是开发时调过的，5 条是全新没见过的。

| 项 | 结果 | 说明 |
| --- | --- | --- |
| 三卡全对 | **8 / 13** | 旧题 4/8，全新 4/5；同一份代码跑三次，逐条结果完全一致 |
| 意图判断 | **10–11 / 13** | 6 分类：推进正事 / 试探诉求 / 情感倾诉 / 轻松闲聊 / 施压推脱 / 异常套路风险 |
| 建议动作 | 8–9 / 13 | 由意图类别的常量表推出；意图错，动作跟着错 |
| 诈骗红灯 | **12 / 13** | 唯一漏报：冒充快递客服要求加微信处理 |
| 速度 | 热态 **3.7–10.7 秒/条** | CPU fp32，独跑条件；首条含模型加载 24–31 秒 |
| 内存 | 约 3 GB | 0.8B fp32 权重估算，v0.2 目标压到 1–1.5 GB |

速度这条要补一句：上面是**只有它在跑**时测的。同一台机器上再开一个模型进程，单条会掉到
11–83 秒（实测 13 条时两个进程抢 CPU）。这不是 bug，是 CPU 推理的常态，v0.2 的量化提速就冲这个。

**刻意不做的事**：不给绿/黄/红灯。判「这句话有多需要小心」需要模型理解风险等级，实测它在那个
是非题上的概率全挤在 0.35–0.51，等于抛硬币——画三色是假精确。红灯只在识别出骗子话术时亮。

## 现在做不到什么（请先看完再决定要不要用）

1. **情绪语气分不清**：「这已经是第三次了，你自己看着办吧」被判成「试探诉求」，概率 0.32–0.44。
   注意它**不是时对时错**：同一份代码重复跑，逐条结论一模一样（贪心解码，没有随机性）。
   它错得很稳定，这才是麻烦的地方——改判据能让这四条变对，同时把另外几条弄错。
2. **防骗只认几种话术**：要验证码、催转账、点链接、装软件。冒充快递/客服「加微信处理」这类认不出来。
   **别把它当安全软件**。
3. **只判单条**：不看历史上下文，多人对话不区分说话人。
4. **热键我没能用机器验证**：`RegisterHotKey` 返回成功、两个热键都被本程序占住（再注册会失败），
   但我这边注入的按键送不进交互桌面，所以「按下真的会弹卡片」这一段，需要你真人按一次确认。
5. **OCR 只在自造的截图上验过**：把悬浮卡片截屏再 OCR 能逐字读回；真实微信聊天区的字号、
   气泡底色、滚动位置都没试过，取舍是先把链路跑通，再拿真窗口调。
6. **窗口定位靠类名 + 标题**：微信 3.x 类名 `WeChatMainWndForPC`、4.x 试 `WeixinMainWnd`，
   都对不上时退回「标题含微信/WeChat 的可见大窗口」。多开或改过窗口标题会找不到。

## 快速开始

```bat
git clone https://github.com/simin-yuan/lightemerge-chat-windows
cd lightemerge-chat-windows
pip install -r requirements-lite.txt
```

权重（约 1.6 GB）放到 `models/lightemerge-decide-0.8b/`，该目录下需要有 `config.json` 和
`model.safetensors`。国内推荐用魔搭：

```bat
pip install modelscope
modelscope download --model ySimon/LightEmerge-Decide-0.8B --local_dir models/lightemerge-decide-0.8b
```

海外网络也可以从 Hugging Face 取同一个权重：

```bat
pip install huggingface_hub
huggingface-cli download simin-yuan/LightEmerge-Decide-0.8B --local-dir models/lightemerge-decide-0.8b
```

然后双击 `一键启动.bat`，或者 `python lite_window.py`。

权重放别处也可以，设环境变量 `LE_MODEL_DIR` 指向那个目录。

## 托盘版（v0.2 新增）

```bat
python lightemerge_tray.py
```

常驻托盘，三个入口：

- **Ctrl+Alt+J**：读剪贴板 → 判断（在微信里选中消息 `Ctrl+C` 即可）
- **Ctrl+Alt+K**：抓微信窗口右侧聊天区 → 离线 OCR → 判断（需要 `pip install rapidocr-onnxruntime`）
- 托盘菜单：打开主窗 / 改关系口径（恋人、领导、客户…）/ 退出

判断结果贴在你的微信窗口右边，9 秒自动收起。**判不准时不硬给动作**：把握不到 45% 就显示
「先别急着回话，看清楚再说」，而不是照抄一个可能是错的建议。

实现上只用 PySide6 + Win32 只读接口（`FindWindow` 拿窗口矩形、`RegisterHotKey` 注册热键），
**不注入进程、不读内存、不 Hook 微信**，也没有任何 GPL 组件。

首次运行会问一次要不要下载模型（约 1.4 GB），内置流式下载 + sha256 校验，失败自动换镜像
（huggingface.co → hf-mirror.com）。下完就一直离线。

打包绿色版：

```bat
pip install pyinstaller
pyinstaller lightemerge.spec -y
```

产物在 `dist/LightEmerge判断/`，双击里面的 exe。权重不进包，首次启动自己下。
图标位在 `assets/logo.ico`，换掉同名文件即可。

## 用法

- 窗口里粘贴聊天记录，点「判断」；
- 或者勾着「自动跟随剪贴板」，在微信里选中消息 `Ctrl+C`，窗口自己出结果；
- 命令行验收：`python tools/verify_1pass.py`（13 条测试，零 key 跑完，会打印每条的意图/动作/耗时）。

## 目录

```
lite_window.py            主窗口（PySide6，不需要 key）
lightemerge_tray.py       托盘版入口（v0.2）
app/tray_app.py           托盘 + 菜单 + 首次下载引导
app/overlay.py            贴边悬浮卡片（低置信度改口）
app/engine.py             推理线程（UI 不阻塞）
app/hotkey.py             全局热键（独立 Win32 消息线程）
app/win32_utils.py        只读窗口定位：类名 + 标题兜底
app/weights_dl.py         权重自动下载 + sha256 校验 + 换镜像
app/ocr.py                离线 OCR（rapidocr / Windows OCR）
core/local_client.py      本地模型调用：一次前向出结论
core/questions_lite.py    意图 6 分类的题干与判据
core/lite_adapter.py      意图 → 动作 → 红灯（六行常量表，无关键词规则）
core/weights.py           找权重（LE_MODEL_DIR > models/）
core/promptfmt.py         对话 → 模型输入
tools/verify_1pass.py     13 条验收脚本
docs/验收-2pass.md         这一版为什么长这样：完整实验记录与失败路径
```

## 为什么长这样

这份代码里没有任何「看到某个词就改结论」的规则。早期版本用过词表，能把测试集从 3/8 拉到 7/8，
但那是贴着测试句子打的补丁，第九句就穿帮——而且它把错误藏起来了，用户看到的「准确」是假的。
现在的做法是：模型判什么就显示什么，判不准就标「拿不准」，判错就让它错在明面上。

v0.2 的两条路：**量化提速**（目标 1–3 秒 / 1 GB 内）与 **贴微信悬浮窗**（截图 OCR + 贴边）。

企业定制（自带行业对话数据微调、内网部署、私有判据）：开一个 Issue 说明场景即可。

## 协议

本仓的**代码**以 MIT 协议开源，见 `LICENSE`；**模型权重**是 Apache-2.0，条款见模型仓。上游致谢与第三方组件许可见 `NOTICE`。

本仓不包含任何 GPL 组件（早期上游版本用的 PySide6-Fluent-Widgets 已不在本仓依赖里），
界面只依赖 PySide6（LGPLv3，动态链接）。

## 上游

结构源自 [jev-chat/jev-chat-windows](https://github.com/jev-chat/jev-chat-windows)（MIT），
判断题目的思路源自 [jev-chat/jev-chat-jarvis](https://github.com/jev-chat/jev-chat-jarvis)。
本仓的本地引擎、题干、验收脚本是独立实现，与之无运行期依赖。
