#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
compare_report.py — 知网 AIGC 报告降重前后对比分析器

读取降重前文本（报告"原文内容"提取，可为节选）与降重后 docx 正文，
按【段落】对齐后量化改写手法、检查事实保真，输出结构化 JSON 与可读 Markdown。

为什么按段落而非按句对齐：
  降重的核心手法是"合句"（把多个短句用逗号并成长句），按句做贪心匹配时
  一个 after 长句会被多个 before 短句争抢，导致字数/句号统计失真。段落边界
  在降重前后通常保留，按段落对齐才能正确反映"字数基本不变、句号骤降"的规律。

用法:
  python3 compare_report.py --before before.txt --after after.docx \
      [--report "AI特征值：72.5% AI特征字符数：5380 总字符数：7421"] \
      [--threshold 0.2] [--out ./compare_out]

输入建议：before.txt 用【空行】分隔段落（prepare_report.py 可自动从报告生成）。
依赖: python-docx。
"""

import argparse
import difflib
import json
import os
import re
import sys

try:
    import docx
except ImportError:
    sys.exit("需要 python-docx：pip install python-docx")

# ─── 手法词表（来自 references/techniques.md，可按需扩充）──────────────

SYNONYM_PAIRS = [
    ("采用", "运用"), ("调查显示", "发现"), ("据此提出", "并提出"),
    ("据此", "并"), ("可为", "可以为"), ("缺乏", "缺少"),
    ("不足", "不够"), ("集中在", "出在"), ("形成", "而生"),
    ("塑造", "形塑"), ("物理", "物化"), ("视角", "角度"),
    ("揭示", "说明"), ("构建", "建立"), ("开展", "进行"),
    ("显著", "明显"), ("有效触球时间", "触球时间"),
]
FILLER_WORDS = ["之所", "之", "又", "就", "着", "进行", "是否", "以来", "之后", "并"]
PREP_PAIRS = [
    ("从", "由"), ("移向", "移至"), ("扩展到", "扩容至"),
    ("与", "同"), ("并列", "一道"), ("且", "也"),
]
COLLOQUIAL = ["说白了", "搞定", "踩坑", "崩了", "绝绝子", "离谱", "破防", "这事儿", "真的能打"]

CN = lambda ch: "\u4e00" <= ch <= "\u9fff"


# ─── 文本读取与分块 ────────────────────────────────────────────────────

def read_before(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_after_blocks(path):
    doc = docx.Document(path)
    return [p.text.strip() for p in doc.paragraphs if p.text.strip()]


def cn_chars(text):
    return "".join(ch for ch in text if CN(ch))


def split_blocks(text):
    """按空行切段；若无空行则每行一段；都没有则整篇一段。"""
    text = re.sub(r"[ \t]+", "", text)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if cn_chars(b)]
    if len(blocks) <= 1:
        blocks = [l.strip() for l in text.split("\n") if cn_chars(l)]
    return blocks or [text]


# ─── 段落对齐 ──────────────────────────────────────────────────────────

def align_blocks(before_blocks, after_blocks, threshold=0.2):
    """
    对 before 每段在 after 中找最相似段（贪心，after 段不重复）。
    加长度约束：候选段长度比须在 0.5~2.0，避免长段被错配给短段
    （报告原文为全文时，此约束显著降低误配）。
    """
    pairs = []
    used = set()
    for b in before_blocks:
        bkey = cn_chars(b)
        blen = len(bkey)
        if blen < 4:
            continue
        best_i, best_r = -1, 0.0
        for i, a in enumerate(after_blocks):
            if i in used:
                continue
            akey = cn_chars(a)
            alen = len(akey)
            if alen == 0 or not (0.5 <= alen / blen <= 2.0):
                continue
            r = difflib.SequenceMatcher(None, bkey, akey).ratio()
            if r > best_r:
                best_r, best_i = r, i
        if best_i >= 0 and best_r >= threshold:
            pairs.append((b, after_blocks[best_i], round(best_r, 3)))
            used.add(best_i)
    return pairs


# ─── 量化 ──────────────────────────────────────────────────────────────

def stats(text):
    return {
        "chars": len(cn_chars(text)),
        "periods": text.count("。"),
        "commas": text.count("，") + text.count("、"),
        "dunhao": text.count("、"),
        "comma_only": text.count("，"),
    }


def parse_report_meta(text):
    meta = {}
    if not text:
        return meta
    for key, pat in [
        ("report_ai_rate", r"AI特征值[：:]\s*([\d.]+)\s*%"),
        ("report_ai_chars", r"AI特征字符数[：:]\s*(\d+)"),
        ("report_total_chars", r"总字符数[：:]\s*(\d+)"),
    ]:
        m = re.search(pat, text)
        if m:
            meta[key] = m.group(1) + "%" if key.endswith("rate") else int(m.group(1))
    return meta


def extract_fact_tokens(before):
    """只提取语义 token：年份、编号（如Ⅱ-189）、带单位的数字。排除表格纯小数。"""
    tokens = []
    for m in re.finditer(r"(?:19|20)\d{2}|[A-Za-zⅡⅢⅣⅤ]{1,3}[－\-]?\d{1,4}|\d+(?:\.\d+)?\s*(?:%|年|月|日|人|个|次|分|小时|h|min|℃|元|万|亿)", before):
        t = re.sub(r"\s+", "", m.group(0))
        if len(t) >= 2:
            tokens.append(t)
    return list(dict.fromkeys(tokens))


def detect_techniques(before, after, after_full):
    tech = {}
    bp, ap = before.count("。"), after.count("。")
    bc, ac = before.count("，") + before.count("、"), after.count("，") + after.count("、")
    tech["resegmentation"] = {
        "detected": ap < bp and ac >= bc * 0.8,
        "evidence": f"配对区句号 {bp}→{ap}，逗号/顿号 {bc}→{ac}",
        "period_before": bp, "period_after": ap,
        "comma_before": bc, "comma_after": ac,
    }
    syn = [f"{o}→{n}" for o, n in SYNONYM_PAIRS if o in before and n in after]
    tech["synonym_replacement"] = {"count": len(syn), "pairs": syn}

    filler = []
    for w in FILLER_WORDS:
        diff = after.count(w) - before.count(w)
        if diff >= 2 and len(w) >= 2:
            filler.append(f"{w}(+{diff})")
    tech["filler_addition"] = {"count": len(filler), "words": filler}

    prep = [f"{o}→{n}" for o, n in PREP_PAIRS if o in before and n in after]
    tech["preposition_swap"] = {"count": len(prep), "pairs": prep}

    tokens = extract_fact_tokens(before)
    # 比对时忽略空白：降重后常出现 "Ⅱ - 189" 这类排版空格，不应判为事实丢失
    after_compact = re.sub(r"\s+", "", after_full)
    missing = [t for t in tokens if re.sub(r"\s+", "", t) not in after_compact]
    tech["fact_preserved"] = {
        "ok": len(missing) == 0,
        "token_count": len(tokens),
        "missing": missing,
        "tokens": tokens,
    }
    return tech


def make_verdict(sb, sa, tech, colloq):
    chg = (sa["chars"] - sb["chars"]) / sb["chars"] * 100 if sb["chars"] else 0
    char_ok = abs(chg) <= 5
    period_dropped = tech["resegmentation"]["period_after"] < tech["resegmentation"]["period_before"]
    facts_ok = tech["fact_preserved"]["ok"]
    register_ok = len(colloq) == 0
    checks = {
        "char_within_5pct": char_ok,
        "period_dropped": period_dropped,
        "facts_preserved": facts_ok,
        "domain_register_ok": register_ok,
    }
    passed = sum(checks.values())
    # 字数偏差过大 → 对齐很可能失真（报告全文 vs 节选、段落错配），不下硬结论
    alignment_suspect = abs(chg) > 20
    if alignment_suspect:
        overall = "对齐存疑"
    elif passed == 4 and period_dropped:
        overall = "到位"
    elif passed >= 3:
        overall = "部分到位"
    else:
        overall = "需再处理"
    return {"checks": checks, "char_change_pct": round(chg, 1),
            "alignment_suspect": alignment_suspect, "overall": overall}


def make_suggestions(verdict, tech, colloq):
    out = []
    c = verdict["checks"]
    if verdict.get("alignment_suspect"):
        out.append("字数偏差超过 20%，对齐可能失真：报告'原文内容'常含全节/重复段落，请人工截取要对比的对应段落，"
                   "写入 before.txt（空行分段）后重跑。手法识别结果仍可参考，但字数/句号量化不可信。")
        return out
    if not c["period_dropped"]:
        out.append("句号未下降：句法重组不足，交回路线 A 第二轮节奏工程（短句并长句，句长 CV ≈0.45）。")
    if not c["char_within_5pct"]:
        out.append("字数变化超过 ±5%：核查是否增删内容（并确认 before/after 段落是否成对），禁止编造或漏改。")
    if not c["facts_preserved"]:
        out.append(f"事实未保真：{tech['fact_preserved']['missing']} 缺失，立即还原（受保护片段锁定）。")
    if not c["domain_register_ok"]:
        out.append(f"语体过度口语化：命中 {colloq}，按 09-style-register.md 回退书面语。")
    if tech["synonym_replacement"]["count"] == 0 and verdict["overall"] != "到位":
        out.append("未检出系统性词汇替换：交回路线 A 第一轮词级替换 / 路线 B 的 L1。")
    if verdict["overall"] == "到位":
        out.append("各项门禁通过，无需再处理，可交付。")
    return out


# ─── 报告渲染 ──────────────────────────────────────────────────────────

def render_markdown(result):
    m, s, t, v = result["meta"], result["summary"], result["techniques"], result["verdict"]
    L = ["# AIGC 降重前后对比复核报告\n", "## 一、总体指标\n"]
    if m.get("report_ai_rate"):
        L.append(f"- 报告 AI 特征值：**{m['report_ai_rate']}**（AI 字符 {m.get('report_ai_chars','?')} / 总字符 {m.get('report_total_chars','?')}）")
    L.append(f"- 对齐段落：{result['aligned_count']} 组（阈值 {result['threshold']}）")
    L.append(f"- 配对区字数：{s['chars']} → {s['after_chars']}（{v['char_change_pct']:+.1f}%）")
    L.append(f"- 配对区句号：{s['periods']} → {s['after_periods']}")
    L.append(f"- 配对区逗号/顿号：{s['comma_before']} → {s['comma_after']}（其中顿号 {s['dunhao']} → {s['after_dunhao']}）\n")

    L.append("## 二、手法识别\n")
    L.append(f"1. **断句重组**：{'命中' if t['resegmentation']['detected'] else '未明显命中'} — {t['resegmentation']['evidence']}")
    L.append(f"2. **同义替换**：{t['synonym_replacement']['count']} 组 — " + ("、".join(t["synonym_replacement"]["pairs"]) or "未检出"))
    L.append(f"3. **虚词增补**：{t['filler_addition']['count']} 类 — " + ("、".join(t["filler_addition"]["words"]) or "未检出"))
    L.append(f"4. **介词连词替换**：{t['preposition_swap']['count']} 组 — " + ("、".join(t["preposition_swap"]["pairs"]) or "未检出"))
    fact = f"检查 {t['fact_preserved']['token_count']} 个 token"
    if t["fact_preserved"]["missing"]:
        fact += f"，缺失：{t['fact_preserved']['missing']}"
    L.append(f"5. **事实保真**：{'通过' if t['fact_preserved']['ok'] else '失败'} — {fact}\n")

    L.append("## 三、门禁判定\n")
    ck = v["checks"]
    mark = lambda b: "通过" if b else "未通过"
    for label, key in [("字数 ±5%", "char_within_5pct"), ("句号下降", "period_dropped"),
                       ("事实保真", "facts_preserved"), ("语体守门", "domain_register_ok")]:
        L.append(f"- {label}：{mark(ck[key])}")
    L.append(f"\n**总体判定：{v['overall']}**\n")

    L.append("## 四、段落改写样例（前 5 组）\n")
    for i, (b, a, r) in enumerate(result["pairs_sample"], 1):
        L.append(f"**{i}. [相似度 {r}]**")
        L.append(f"- 前：{b[:80]}")
        L.append(f"- 后：{a[:80]}\n")

    L.append("## 五、再处理建议\n")
    for i, sug in enumerate(result["suggestions"], 1):
        L.append(f"{i}. {sug}")
    return "\n".join(L)


# ─── 主流程 ────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description="知网 AIGC 降重前后对比分析")
    ap.add_argument("--before", required=True, help="降重前文本 txt（空行分段）")
    ap.add_argument("--after", required=True, help="降重后 docx")
    ap.add_argument("--report", default="", help="报告指标摘要文本（可选）")
    ap.add_argument("--threshold", type=float, default=0.2, help="段落对齐相似度阈值")
    ap.add_argument("--out", default="./compare_out", help="输出目录")
    args = ap.parse_args()

    before = read_before(args.before)
    after_blocks = read_after_blocks(args.after)
    after_full = "\n".join(after_blocks)
    if not cn_chars(before):
        sys.exit("降重前文本为空")
    if not cn_chars(after_full):
        sys.exit("降重后 docx 正文为空")

    before_blocks = split_blocks(before)
    pairs = align_blocks(before_blocks, after_blocks, args.threshold)
    if not pairs:
        sys.exit("未找到对齐段落：请确认 before/after 是同一篇论文，或降低 --threshold")

    b_aligned = "\n".join(p[0] for p in pairs)
    a_aligned = "\n".join(p[1] for p in pairs)
    sb, sa = stats(b_aligned), stats(a_aligned)

    tech = detect_techniques(b_aligned, a_aligned, after_full)
    colloq = [w for w in COLLOQUIAL if w in after_full]
    verdict = make_verdict(sb, sa, tech, colloq)
    suggestions = make_suggestions(verdict, tech, colloq)

    result = {
        "meta": {"before_source": args.before, "after_source": args.after, **parse_report_meta(args.report)},
        "summary": {
            **sb,
            "comma_before": sb["commas"],
            "after_chars": sa["chars"],
            "after_periods": sa["periods"],
            "comma_after": sa["commas"],
            "after_dunhao": sa["dunhao"],
        },
        "aligned_count": len(pairs),
        "threshold": args.threshold,
        "pairs_sample": [(b, a, r) for b, a, r in pairs[:5]],
        "techniques": tech,
        "verdict": verdict,
        "colloquial_hits": colloq,
        "suggestions": suggestions,
    }

    os.makedirs(args.out, exist_ok=True)
    json_path = os.path.join(args.out, "report.json")
    md_path = os.path.join(args.out, "report.md")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(render_markdown(result))

    print(f"已输出：{json_path}\n        {md_path}")
    print(f"\n对齐 {len(pairs)} 段 | 判定：{verdict['overall']} | 字数 {verdict['char_change_pct']:+.1f}% | 句号 {sb['periods']}→{sa['periods']}")


if __name__ == "__main__":
    main()
