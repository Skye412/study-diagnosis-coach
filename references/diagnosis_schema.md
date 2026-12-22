# 诊断数据结构规范 (`diagnosis_schema.md`)

`scripts/render_report.py` 接收一份标准 UTF-8 JSON 文件，渲染前默认调用 `scripts/validate_diagnosis.py` 进行一致性校验，确保无加总矛盾、无假掌握率、无非法枚举值后，输出完全离线可用的单文件交互式 HTML 报告。

> [!IMPORTANT]
> 本文件仅使用**纯抽象占位符**说明字段格式。生成报告时必须严格依据当前输入的真实材料填值，严禁照抄任何示例占位符、旧报告数据或虚构成绩。

## 富文本公式约定（离线零乱码）

JSON 中的题干、解析、公式字段支持安全、轻量的 HTML 片段：
- 上下标：`x<sup>2</sup>`、`H<sub>2</sub>O`、`SO<sub>4</sub><sup>2−</sup>`、`v<sub>0</sub>`
- 常用数学/逻辑/化学符号：直接使用 Unicode（`≥`、`≤`、`≠`、`∈`、`∉`、`⊆`、`⊊`、`∪`、`∩`、`∅`、`√`、`π`、`Δ`、`∞`、`→`、`↑`、`↓`、`×`、`·`、`±`）
- 行内表达式：`<span class="eq">...</span>`、分式 `<span class="frac"><span>分子</span><span>分母</span></span>`、反应箭头 `<span class="rxn-arrow"><span>条件</span><span>══</span></span>`
- 重点高亮：`<mark class="err">...</mark>`（标红错点）、`<mark class="ok">...</mark>`（标绿得分点）

---

## 顶层 JSON 结构（`exam_suite` 整卷模式）

```json
{
  "mode": "exam_suite",
  "meta": {
    "title": "<报告主标题>",
    "subtitle": "<报告副标题>",
    "student_name": "<学生代称或姓名，未知填 匿名>",
    "grade_class": "<年级班级，未知填 —>",
    "school": "<学校名称，可选，未知填 —>",
    "exam_name": "<考试或资料名称>",
    "date": "<YYYY-MM-DD>",
    "score_note": "<说明分数来源：学校公布分、卷面批改推算、答案核对或估分>",
    "kp_overlap_allowed": false,
    "multi_cause_overlap": false
  },
  "unreadable_items": [
    {
      "location": "<页码/题号>",
      "type": "blurred_handwriting",
      "snippet": "<看不清的具体现象描述>",
      "impact": "<当前处理方式，例如：暂按未作答或待人工复核处理，不硬猜>",
      "crop_ref": "<可选：局部放大图文件名或路径>"
    }
  ],
  "executive_summary": {
    "headline": "<一句话核心诊断结论>",
    "overall_comment": "<2-4句总评，可含 HTML 强调标签>",
    "highlights": [
      { "type": "strength", "title": "<优势亮点标题>", "detail": "<具体证据说明>" },
      { "type": "quick_win", "title": "<最快提分点标题>", "detail": "<已失分数与依据，不承诺能提多少分>" },
      { "type": "risk", "title": "<核心风险标题>", "detail": "<薄弱点与影响>" }
    ]
  },
  "subjects": [
    {
      "id": "<英文小写唯一标识，如 math>",
      "name": "<学科名，如 数学/语文/物理>",
      "color": "#2563eb",
      "score": 0,
      "full_score": 100,
      "score_type": "<学校公布分 / 按卷面批改推算 / 估分>",
      "score_estimated": true,
      "objective_score": 0,
      "objective_full": 40,
      "subjective_score": 0,
      "subjective_full": 60,
      "mistake_count": 0,
      "total_questions": 0,
      "summary": "<一句学科定位>",
      "strengths": ["<优势条目1>"],
      "weaknesses": ["<短板条目1>"],
      "knowledge_points": [
        {
          "module": "<一级模块>",
          "topic": "<二级考点>",
          "earned": 0,
          "total": 0,
          "questions": ["1", "2"],
          "status": "mastered",
          "note": "<考点表现简评>"
        }
      ],
      "dependency_graph_svg": "<可选：合法内联 SVG 字符串，须含 viewBox>"
    }
  ],
  "error_taxonomy": [
    {
      "code": "<error_taxonomy.md 中定义的编码>",
      "name": "<错因名称>",
      "lost_points": 0,
      "count": 0,
      "color": "#dc2626",
      "typical_examples": ["<典型错例简要描述>"],
      "remedy": "<可执行的干预训练法>"
    }
  ],
  "walkthroughs": [
    {
      "id": "<唯一ID>",
      "subject_id": "<须匹配 subjects[*].id>",
      "subject_name": "<学科名>",
      "question_no": "<题号或题组>",
      "priority": "P0",
      "score_earned": 0,
      "score_full": 0,
      "knowledge_tags": ["<标签1>", "<标签2>"],
      "error_type": "<主错因名称>",
      "diagnosis_confidence": "verified",
      "back_calc_note": "<可选：错因反推验算式，说明如何复现学生错误答案>",
      "problem_html": "<原题完整还原，看不清处标 [无法辨认]>",
      "student_answer_html": "<学生作答还原，错点用 <mark class='err'> 标出>",
      "diagnosis_html": "<精准剖析；若 diagnosis_confidence 为 inferred 须显式注明【推测】>",
      "solution_html": "<规范满分步骤与采分点>",
      "model_card": {
        "title": "<解题模型名称>",
        "steps": ["<步骤1>", "<步骤2>"],
        "mnemonic": "<可选：记忆口诀>"
      },
      "diagram_caption": "<可选：图解说明>",
      "diagram_svg": "<可选：合法内联 SVG，须含 viewBox>"
    }
  ],
  "cheatsheets": [
    {
      "subject_id": "<学科id>",
      "subject_name": "<学科名>",
      "title": "<速查卡标题>",
      "subtitle": "<副标题>",
      "cards": [
        {
          "heading": "<卡片小标题>",
          "type": "compare_table",
          "headers": ["<列1>", "<列2>", "<列3>"],
          "rows": [["<内容1>", "<内容2>", "<内容3>"]]
        },
        {
          "heading": "<公式或规范清单标题>",
          "type": "formula_list",
          "items": [
            { "label": "<条目名>", "formula": "<核心公式或规范句式>", "tip": "<避坑提示>" }
          ]
        }
      ]
    }
  ],
  "practice_set": [
    {
      "id": "<唯一ID>",
      "subject_id": "<学科id>",
      "subject_name": "<学科名>",
      "target_weakness": "<靶向对应原题与知识点>",
      "difficulty": "<基础巩固 / 核心突破 / 拔高拓展>",
      "question_html": "<变式题题干>",
      "hint": "<破题提示>",
      "answer_html": "<经核验的参考答案与解析>"
    }
  ],
  "study_plan": {
    "duration": "<计划周期标题>",
    "exam_strategy": [
      { "title": "<策略标题>", "detail": "<具体做法>" }
    ],
    "phases": [
      {
        "phase": "<阶段标题>",
        "goal": "<阶段目标>",
        "tasks": [
          { "day": "<时间>", "subject": "<学科>", "action": "<可执行动作>", "metric": "<验收标准>" }
        ]
      }
    ]
  }
}
```

## 字段枚举与校验约束

1. **`mode`**：`"exam_suite"` 或 `"mistake_collection"`。
2. **`unreadable_items[*].type`**（可选）：`"blurred_handwriting"`（字迹模糊）、`"faded_omr"`（涂卡难辨）、`"cropped_text"`（题干/选项截断）、`"missing_page"`（缺页/遮挡）。存在无法辨认内容时**必须填写**，无存疑项时可省略或设为空数组 `[]`。
3. **`walkthroughs[*].priority`**：`"P0"` | `"P1"` | `"P2"`。
4. **`walkthroughs[*].diagnosis_confidence`**：
   - `"verified"`：已通过 Python 反推重算（或逐步比对），精确复现学生的错误答案/错误表达式；
   - `"direct_observation"`：客观直接可见的事实（如空白、漏写条件、方程式未配平、概念直选错误、题面已写出错式）；
   - `"inferred"`：缺少草稿支撑或无法唯一复现的推测性判断，报告将渲染琥珀色警示徽章，文案须写明“【推测】”。
5. **`subjects[*].knowledge_points[*].status`**（仅在有 `total > 0` 时强校验）：
   - `earned / total >= 0.85` → `"mastered"`
   - `0.60 <= earned / total < 0.85` → `"consolidate"`
   - `earned / total < 0.60` → `"critical"`
6. **加总一致性**：
   - `exam_suite` 模式下：`objective_score + subjective_score == score`、`objective_full + subjective_full == full_score`；
   - 默认要求每科 `sum(kp.total) == full_score` 且 `sum(kp.earned) == score`（若确有跨考点计分题，显式设 `meta.kp_overlap_allowed: true` 将其降级为 warning）；
   - 默认要求 `error_taxonomy` 的 `sum(lost_points) == sum(full_score - score)`（若允许一题多因叠加统计，显式设 `meta.multi_cause_overlap: true`）。

7. **分数口径**：
   - `subjects[*].score_estimated`：只有学校公布或老师批出总分时才填 `false`；由卷面扣分推算、含任何估分时填 `true`，封面显示为“约 N 分”。
   - 不写提分承诺（如“2 周收回 30 分”）。封面的“P0 题组合计失分”由脚本按 `walkthroughs` 自动汇总，无需填写。
8. **错因口径一致**：同一道题的错因在 `walkthroughs`、`error_taxonomy.typical_examples`、`weaknesses`、`knowledge_points.note`、`knowledge_tags`、速查卡和 SVG 文字中必须一致；详解为 `inferred` 的，汇总处同样写明“【推测】”。校验脚本查不出这类文字矛盾，须人工逐处核对。

## 散装错题模式 (`mode: "mistake_collection"`) 适配说明

当输入只是零散错题照片/文档（无整卷总分概念）时：
- `subjects[*].score`、`full_score`、`objective_*`、`subjective_*` 设为 `null` 或省略，填写 `subjects[*].mistake_count`；
- `subjects[*].knowledge_points[*]` 填写 `error_count`（该考点错题频次），**不要填假 `total`/`earned`**，`render_report.py` 会自动切换为「高频薄弱考点错题分布水平条形图」，不会生成假 50% 雷达图，也不会把无分值考点一律标红；
- `error_taxonomy[*]` 仅需填写 `count`（不填 `lost_points` 或设为 `null`），渲染引擎自动切换为「错因出现频次」展示，不显示 `-0 分`。
