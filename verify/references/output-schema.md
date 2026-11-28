# 对比脚本输出字段说明

`scripts/compare_report.py` 产出两个文件：`report.json`（结构化）与 `report.md`（可读）。

## report.json 结构

```json
{
  "meta": {
    "before_source": "报告原文路径",
    "after_source": "降重后docx路径",
    "report_ai_rate": "72.5%",
    "report_ai_chars": 5380,
    "report_total_chars": 7421
  },
  "summary": {
    "before_chars": 238,
    "after_chars": 243,
    "char_change_pct": 2.1,
    "before_periods": 7,
    "after_periods": 2,
    "before_commas": 9,
    "after_commas": 8,
    "before_avg_sentence_len": 34.0,
    "after_avg_sentence_len": 121.5,
    "sentence_cv_before": 0.42,
    "sentence_cv_after": 0.61
  },
  "techniques": {
    "resegmentation": {"detected": true, "evidence": "句号 7→2"},
    "synonym_replacement": {"count": 8, "pairs": ["采用→运用", "..."]},
    "filler_addition": {"count": 12, "words": ["之所", "之", "进行", "..."]},
    "preposition_swap": {"count": 5, "pairs": ["从→由", "..."]},
    "fact_preserved": {"ok": true, "tokens": ["2021", "Ⅱ-189", "..."]}
  },
  "verdict": {
    "char_within_5pct": true,
    "period_dropped": true,
    "facts_preserved": true,
    "domain_register_ok": true,
    "overall": "到位 / 部分到位 / 需再处理"
  },
  "suggestions": ["..."]
}
```

## 字段含义

- **char_change_pct**：字数变化率，±5% 内健康。
- **periods / commas**：句号、逗号数量。句号下降 + 逗号上升 = 断句重组。
- **avg_sentence_len**：按句号切分的平均句长。
- **sentence_cv**：句长变异系数（标准差/均值），越高节奏越不平缓。
- **techniques**：四类手法的命中证据。
- **fact_preserved**：报告原文中的数字/年份/编号是否都出现在降重后文本中。
- **verdict**：四项门禁 + 总体判定。
- **suggestions**：指向主 agent 具体路线的再处理建议。

## 注意

- 脚本的替换/虚词词表来自 `techniques.md`，可在脚本顶部常量区扩充。
- 词表匹配是启发式的，命中数用于"有没有用这个手法"的定性判断，不追求精确计数。
- 事实保真检查用"报告原文 token 是否仍存在于降重后文本"，是保守下限；若有合法改写导致某 token 变化，人工复核确认。
