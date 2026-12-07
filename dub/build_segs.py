import json, re

D = r"C:\MamboVoice\dub"
segs = json.load(open(D + r"\segments_large.json", encoding="utf-8"))

FIX = [
    ("章节栏图", "章节蓝图"),
    ("西纲", "细纲"),
    ("提示次工程", "提示词工程"),
    ("可以全游", "可以全自动"),
    ("这个网站把这个网站", "这个网站"),
    ("分为小说配置", "分为小说配置"),
]

SPLIT_PUNCT = "。！？；：，、"


def fix(t):
    for a, b in FIX:
        t = t.replace(a, b)
    # 半角标点转全角，便于引擎按句停顿
    for a, b in [(",", "，"), (".", "。"), ("!", "！"), ("?", "？"), (";", "；"), (":", "：")]:
        t = t.replace(a, b)
    t = re.sub(r"[ \t]+", "", t)
    return t


def split_long(seg, maxdur=9.0):
    """按标点把过长的段落切成若干句，时间按字数比例分配。"""
    t = fix(seg["text"])
    span = seg["end"] - seg["start"]
    if span <= maxdur:
        return [{"start": seg["start"], "end": seg["end"], "text": t}]

    parts = re.findall(r"[^%s]+[%s]?" % (SPLIT_PUNCT, SPLIT_PUNCT), t)
    parts = [p.strip() for p in parts if p.strip()]
    # 合并过短的片段
    merged = []
    for p in parts:
        if merged and len(merged[-1]) < 8:
            merged[-1] += p
        else:
            merged.append(p)
    if len(merged) < 2:
        return [{"start": seg["start"], "end": seg["end"], "text": t}]

    counts = [len(p) for p in merged]
    total = sum(counts)
    out, cursor = [], seg["start"]
    for p, c in zip(merged, counts):
        d = span * c / total
        out.append({"start": round(cursor, 3), "end": round(cursor + d, 3), "text": p})
        cursor += d
    return out


final = []
for s in segs:
    final.extend(split_long(s))

# 清理：去掉空白、过短碎片，相邻同段落微调
final = [x for x in final if len(re.sub(r"[^\w]", "", x["text"])) >= 2]

json.dump(final, open(D + r"\segments_fixed.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

print("total segs:", len(final))
est = 0
for i, x in enumerate(final, 1):
    span = x["end"] - x["start"]
    est += span
    print("%02d [%6.2f %5.2fs] %s" % (i, x["start"], span, x["text"]))
print("speech span total: %.1fs" % est)
