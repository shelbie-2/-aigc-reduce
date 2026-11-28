#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
prepare_report.py — 从知网 AIGC 报告提取的 markdown 中整理出干净的降重前原文

workbuddy-pdf 提取报告后，文本含页码、章节标题、片段指标、检测服务等噪声，
且中文被 PDF 硬换行切断。本脚本清洗这些噪声、拼接断行、按段落输出，
供 compare_report.py 作为 --before 输入。

用法:
  # 先用 workbuddy-pdf 提取报告
  workbuddy-pdf <报告.pdf> report.md -f md -q
  # 再整理
  python3 prepare_report.py --md report.md --out before.txt

输出 before.txt 用【空行】分隔段落，每段是一个被检测的原文块。
"""

import argparse
import re
import sys

CN = lambda ch: "\u4e00" <= ch <= "\u9fff"

# 噪声行：页码、服务名、URL、片段指标、章节标题编号等
NOISE_PATTERNS = [
    r"^\s*<!--.*?-->\s*$",
    r"^\s*[—\-–]\s*\d+\s*[—\-–]\s*$",
    r"^\s*\d+\s*$",
    r"cx\.cnki\.net",
    r"知网个人AIGC检测服务",
    r"AIGC检测",
    r"^原文内容$",
    r"^片段指标列表$",
    r"^分段检测结果$",
    r"^序号\b",
    r"片段\d+",
    r"显著\s*\d", r"疑似\s*\d",
    r"^AI特征值",
    r"^\d+\.\d+%\s*\(\d+\)",
    r"\d+\.\d+%$",           # 行尾的片段占比，如 ...20.3%
    r"\d+\.\d+%\s*\d",       # 片段占比混在数字中
    r"^支持中、英文内容检测",
    r"^\d+\s+[\d.]+%\s+\d+/\d+",
]


def is_noise(line):
    for p in NOISE_PATTERNS:
        if re.search(p, line):
            return True
    return False


# 段落起始标志：摘要/关键词/引言/章节编号/一二三级标题
HEADING_PATTERNS = [
    r"^【摘要】", r"^摘要$", r"^关键词", r"^Abstract", r"^Key",
    r"^引言$", r"^绪论$", r"^前言$", r"^结论$", r"^结语$", r"^致谢$",
    r"^[一二三四五六七八九十]+、", r"^（[一二三四五六七八九十]+）",
    r"^\d+(\.\d+)+\s", r"^\d+\s",
]


def is_heading(line):
    for p in HEADING_PATTERNS:
        if re.match(p, line):
            return True
    return False


def clean_and_join(lines):
    """
    清理噪声并按'章节标题'分段，段内拼接 PDF 硬换行。
    噪声行直接丢弃（不 flush），只有标题行才开启新段——避免把硬换行误判为段界。
    """
    out = []
    buf = ""
    for raw in lines:
        line = raw.strip()
        if not line or is_noise(line):
            continue
        if is_heading(line):
            if buf:
                out.append(buf)
            buf = line
        else:
            buf += line  # 硬换行，直接接到当前段
    if buf:
        out.append(buf)
    return out


def main():
    ap = argparse.ArgumentParser(description="从知网报告 markdown 整理降重前原文")
    ap.add_argument("--md", required=True, help="workbuddy-pdf 提取的报告 markdown")
    ap.add_argument("--out", default="before.txt", help="输出 before 文本路径")
    args = ap.parse_args()

    with open(args.md, encoding="utf-8") as f:
        text = f.read()

    # 只取"原文内容"之后的部分（跳过报告头、指标、分布图）
    idx = text.find("原文内容")
    if idx < 0:
        sys.exit("未找到'原文内容'标题，请确认是 AIGC 全文报告")
    body = text[idx + len("原文内容"):]

    lines = body.split("\n")
    paragraphs = clean_and_join(lines)

    # 过滤掉过短或几乎无中文的块
    paragraphs = [p for p in paragraphs if len("".join(c for c in p if CN(c))) >= 8]

    if not paragraphs:
        sys.exit("未提取到有效原文段落")

    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n\n".join(paragraphs))

    total = sum(len(p) for p in paragraphs)
    print(f"已输出 {args.out}：{len(paragraphs)} 段，约 {total} 字")
    print("提示：请人工抽查段落边界；报告常只含被标注的节选，非全文。")


if __name__ == "__main__":
    main()
