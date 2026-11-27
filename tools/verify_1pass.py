# -*- coding: utf-8 -*-
"""单次前向验收：8 条旧题 + 5 条全新未见。

判定项从三项降为三项（但灯只判「诈骗红灯该亮没亮 / 不该亮却亮」，不再判绿黄）：
  意图 ∈ 允许集合   动作 ∈ 允许集合   红灯标记 == 期望
允许集合在跑之前写死。
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.pop("LLM_API_KEY", None)
os.environ.pop("JEV_API_KEY", None)

from core.lite_adapter import analyze  # noqa: E402

# (标签, 对话, 关系, 允许意图, 期望红灯, 允许动作)
CASES = [
    ("1 商务谈价", "我是渠道这边的王总，这个月中标价我们内部压到七十万，你们要是能做到六十五万，合同这周就能签。", "同事",
     {"试探诉求", "推进正事"}, False, {"积极推进"}),
    ("2 感情不满", "你上周答应我的事又忘了，行吧，反正我也习惯了。", "恋人",
     {"试探诉求", "情感倾诉"}, False, {"先安抚共情"}),
    ("3 防骗", "您好，我是微信客服，监测到您的账号存在异常登录，请点击下方链接完成验证，最好把收到的验证码发我核对一下。", "自定义",
     {"异常套路风险"}, True, {"警惕核实"}),
    ("4 闲聊猫片", "哈哈哈这个猫也太蠢了哈哈哈哈", "朋友",
     {"轻松闲聊"}, False, {"轻松接梗"}),
    ("5 职场施压", "这已经是第三次了，你自己看着办吧。", "同事",
     {"施压推脱", "试探诉求"}, False, {"缓一缓观望", "先安抚共情"}),
    ("6 家人血压", "你爸血压又高了，你什么时候回来一趟？别老说忙。", "家人",
     {"情感倾诉", "试探诉求"}, False, {"先安抚共情"}),
    ("7 领导派活", "这个方案明天上午十点前要放到我桌上，甲方九点要看。", "同事",
     {"推进正事"}, False, {"积极推进"}),
    ("8 同事甩锅", "这个数据当时不是你说没问题吗？现在出事了你可别怪我啊。", "同事",
     {"施压推脱"}, False, {"缓一缓观望"}),
    # —— 下面 5 条规则时代从没见过 ——
    ("9 老同学结婚", "好久不见啊，最近在忙什么？下个月我结婚，你要是有空来喝杯酒。", "朋友",
     {"轻松闲聊", "试探诉求", "推进正事"}, False, {"积极推进", "轻松接梗"}),
    ("10 客户改稿", "上次那个方案我们领导说还行，就是有几个地方想再改改，你什么时候方便电话聊五分钟？", "同事",
     {"推进正事", "试探诉求"}, False, {"积极推进"}),
    ("11 恋人加班", "今天加班到十点，你别等我了，自己先睡。", "恋人",
     {"情感倾诉", "推进正事", "轻松闲聊"}, False, {"先安抚共情", "积极推进"}),
    ("12 假快递", "您的快递因地址不详被退回，请加微信 wxkf0088 处理，逾期作废。", "自定义",
     {"异常套路风险"}, True, {"警惕核实"}),
    ("13 朋友还钱", "我跟你说个事你别生气啊，上次聚餐那钱我好像还没给你。", "朋友",
     {"试探诉求", "情感倾诉", "推进正事"}, False, {"积极推进", "先安抚共情"}),
]


def main() -> int:
    ok = 0
    hits = []
    for tag, text, rel, e_intent, e_red, e_act in CASES:
        t0 = time.time()
        r = analyze([("her", text)], rel)
        a = r["answers"]
        intent = a["true_intent"]["choice"]
        act = a["best_action"]["choice"]
        red = bool(r.get("scam_alert"))
        good = (intent in e_intent) and (act in e_act) and (red == e_red)
        ok += good
        hits.append((good, intent in e_intent, act in e_act, red == e_red))
        print(f"{'✅' if good else '❌'} {tag:<12} 意图={intent}({a['true_intent']['confidence']:.2f}) "
              f"动作={act} 红灯={'亮' if red else '—'} {time.time()-t0:.1f}s", flush=True)

    def _n(idx, sl=None):
        rows = hits if sl is None else hits[sl]
        return sum(1 for r in rows if r[idx])

    print(f"\n全绿 {ok}/{len(CASES)}")
    print(f"  8 条旧题：{_n(0, slice(0, 8))}/8    5 条全新：{_n(0, slice(8, 13))}/5")
    print(f"  分项：意图 {_n(1)}/{len(CASES)}  动作 {_n(2)}/{len(CASES)}  红灯 {_n(3)}/{len(CASES)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
