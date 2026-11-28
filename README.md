# aigc-deepl

> 中文学术论文 AIGC 降重 **Agent Skill** —— 一个入口、一次输入、一步输出。把论文丢进来，它自动诊断、判断场景、选策略、改写、自检、迭代，直接给出降重结果。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Skill](https://img.shields.io/badge/Skill-Agent%20Workflow-orange)]()

## 它怎么工作

这不是三个 skill 的拼盘，而是**一个 skill 内部的 agent 流水线**。`SKILL.md` 是唯一入口，定义了六步工作流：

```
输入解析（论文文本 / .docx / 检测报告）
   ↓
Step 0  适用性检查 + 受保护片段预检（引用/公式/数据/术语/引语）
   ↓
Step 1  跑扫描脚本量化诊断（9 维痕迹 / 16 项自查）
   ↓
Step 2  路线决策：看输入形态、场景约束、学科 → 自动选一条路线
   ↓
Step 3  执行改写（A 守语体 / B 口语化 / C 标红精修，三选一不混用）
   ↓
Step 4  统一硬门禁自检（事实保真、语体守门、模板残留、句长方差）
   ↓
Step 5  复测对比 → 输出结果 → 未达标则迭代（最多 3 轮）
   ↓
Step 6  报告回检闭环 ← verify/ 模块（用户提供知网报告时必做）
        解析报告 → 段落对齐 → 量化手法 → 判定 → 交回路线再处理
```

用户不需要知道内部有三条路线，也不需要手动选——决策层按场景自动择一，并一句话告知选择理由。

**Step 6 的 `verify/` 回检模块**从两篇真实知网报告（傣族蜡条舞 72.5%、延庆足球课程 30.1%）的降重前后对比中提炼，把"降重效果"变成可量化结论：字数 ±5%、句号骤降、事实保真、语体守门四项门禁 + 同义替换/虚词增补/介词替换/断句重组四类手法识别。详见 [`verify/SKILL.md`](./verify/SKILL.md)。

## 三条可插拔策略

三条路线的方法论不同，agent 按场景选一条用到底，绝不混用：

| 路线 | 策略 | 触发场景 | 对口语化 |
|------|------|---------|---------|
| **A · 守学术语体**（默认） | 三轮协议：去痕迹→注入书面特征→Anti-AI 审计 | 学位论文、期刊投稿、强调人审 | 明确禁止 |
| **B · 分学科口语化** | L1/L2/L3 分级 + 学科例句库 | 要求降到很低、接受口语风格 | 主动主张（止于书面口语词级别） |
| **C · 知网标红精修** | 5 种语言模式识别 + 定点改写 | 有检测报告、只改红/疑似段 | 克制，保留学术连接词 |

默认走 A（最安全）。B、C 只在场景明确时启用。三者共用一个硬底座：不编造事实、不 AI 全量重写、守学术语体底线、受保护片段全程锁定。

## 核心知识沉淀

三条路线的经验被提炼成 `references/`，agent 按需加载，主 `SKILL.md` 保持精简：

| 文件 | 内容 |
|------|------|
| `01-detection-model.md` | 检测器原理、知网 5 种语言模式、11 类 AI 痕迹、改写有效性数据 |
| `02-route-academic.md` | 路线 A 三轮协议完整细则 + 改写示范 |
| `03-route-colloquial.md` | 路线 B 分级流程、学科判定、自查清单 |
| `04-route-cnki-red.md` | 路线 C 交互式/批量流程、5 项自检、硬约束 |
| `05-protected-spans.md` | 五类禁改片段与预检清单 |
| `06-replacement-tables.md` | 替换表、AI 高频词、口语化负面清单 |
| `07-domain-stem.md` / `08-domain-humanities.md` | 学科信号词、术语保护、对照例句库 |
| `09-style-register.md` | 学术语体正向标准、三级对照、语体守门 |
| `10-dedup-general-rules.md` | 口语化路线的通用高频词/套话/口语映射规则 |

## 安装

把本 skill 目录复制到目标 agent 的 skills 目录：

```bash
git clone <your-repo-url> aigc-deepl

# Claude Code
cp -R aigc-deepl ~/.claude/skills/aigc-deepl
# WorkBuddy（用户级，跨项目）
cp -R aigc-deepl ~/.workbuddy/skills/aigc-deepl
# WorkBuddy（项目级，随仓库共享）
cp -R aigc-deepl <project>/.workbuddy/skills/aigc-deepl
# Codex
cp -R aigc-deepl ~/.agents/skills/aigc-deepl
```

安装后，提到"降 AI 味""降 AIGC 率""知网标红""AI 率高""降重"等关键词会自动触发。`assets/openai.yaml` 提供 Codex UI 元数据，Claude Code / WorkBuddy 可忽略。

## 工具脚本

处理 `.docx` 需先装依赖：`pip install -r requirements.txt`

```bash
python3 scripts/aigc_scan.py paper.txt            # 9 维诊断（纯标准库）
python3 scripts/l4_check.py paper.docx            # 16 项自查报告
python3 scripts/l5_iterative.py in.docx out.docx  # 自动迭代降重
python3 scripts/test_aigc_scan.py                 # 扫描器单测
```

## 适用与边界

- 仅适用于**中文学术论文**（学位论文、期刊投稿、学术报告），不适用于自媒体/营销/小说。
- 定位是帮**本来是人写的论文**降低被误判风险，不是代写工具，也不用于学术不端。
- 跨检测器结果差异大（同篇知网 35%、万方 12% 属正常），不追求单一平台降到极低数值。
- 低于 10% 通常意味着语体已不像论文，agent 会劝退并说明，而非盲目追数字。
- 任何路线都不得编造原文没有的事实、数据、文献，不得破坏专业术语和引用编号。

## License

MIT —— 详见 [LICENSE](./LICENSE)。知识方法论综合了 Wikipedia "Signs of AI writing"、humanizer、shuorenhua 及多篇检测器原理研究的思路。
