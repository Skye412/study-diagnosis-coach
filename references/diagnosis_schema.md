# 诊断数据结构规范 (`diagnosis_schema.md`)

`scripts/render_report.py` 接收一份标准 UTF-8 JSON 文件，渲染前默认调用 `scripts/validate_diagnosis.py` 进行一致性校验，确保无加总矛盾、无假掌握率、无非法枚举值后，输出完全离线可用的单文件交互式 HTML 报告。

> [!IMPORTANT]
> 本文件仅使用**纯抽象占位符**说明字段格式。生成报告时必须严格依据当前输入的真实材料填值，严禁照抄任何示例占位符、旧报告数据或虚构成绩。

## 富文本公式约定（离线零乱码）

JSON 中的题干、解析、公式字段支持安全、轻量的 HTML 片段：
- 上下标：`x<sup>2</sup>`、`H<sub>2</sub>O`、`SO<sub>4</sub><sup>2−</sup>`、`v<sub>0</sub>`
- 常用数学/逻辑/化学符号：直接使用 Unicode（`≥`、`≤`、`≠`、`∈`、`∉`、`⊆`、`⊊`、`∪`、`∩`、`∅`、`√`、`π`、`Δ`、`∞`、`→`、`↑`、`↓`、`×`、`·`、`±`）
- 行内表达式：`<span class="eq">...</span>`、分式 `<span class="frac"><span>分子</span><span>分母</span></span>`、反应箭头 `<span class="rxn-arrow"><span>条件</span><span>══</span></span>`
- 学生错处：`<mark class="err">...</mark>`（红字）。其余内容不加粗、不加色

---

## 写法要求

读者是刚考完的学生和家长，报告要让他们看得下去：

- 总览各科放一起，回答三件事：考得怎么样、哪些会、哪些不会。后面每科单独一页，互不混在一起。
- 每组错题按固定顺序写：为什么错 → 详解（画图更清楚就画图）→ 这类题怎么想 → 常见变式 → 1～2 道巩固题。巩固题答案统一放在报告最后。
- `key_point` 是每组错题的精华：只留一句，学生不看别的也能带走。失分最多的三组会自动列在总览。
- 同一件事只写一遍。
- 用短句和平常的说法，不用“失血”“告急”“秒杀”这类词，不用表情符号，少用感叹号。
- 不写提分承诺（如“2 周收回 30 分”）。
- 配色、得分图和卡片样式由模板统一处理，数据里只写内容，不写样式。
- 字数和条数以校验脚本的提示为上限，超出就删减。

---

## 顶层 JSON 结构（`exam_suite` 整卷模式）

```json
{
  "mode": "exam_suite",
  "meta": {
    "title": "<报告标题>",
    "student_name": "<学生代称或姓名，未知填 匿名>",
    "grade_class": "<年级班级，未知填 —>",
    "school": "<可选：学校名称>",
    "exam_name": "<考试或资料名称>",
    "date": "<YYYY-MM-DD>",
    "score_note": "<一句话说明分数来源>",
    "kp_overlap_allowed": false
  },
  "unreadable_items": [
    {
      "location": "<页码/题号>",
      "type": "blurred_handwriting",
      "snippet": "<看不清的地方>",
      "impact": "<目前的处理，不硬猜>",
      "crop_ref": "<可选：局部放大图路径，供核对，不显示在报告里>"
    }
  ],
  "executive_summary": {
    "headline": "<一句话结论，40 字内>",
    "overall_comment": "<做得好的地方，要有卷面依据，80 字内>"
  },
  "loss_causes": [
    { "name": "<丢分原因，用学生听得懂的说法>", "lost_points": 0 }
  ],
  "subjects": [
    {
      "id": "<英文小写唯一标识，如 math>",
      "name": "<学科名>",
      "score": 0,
      "full_score": 100,
      "score_type": "<学校公布分 / 按卷面批改推算 / 估分>",
      "score_estimated": true,
      "objective_score": 0,
      "objective_full": 40,
      "subjective_score": 0,
      "subjective_full": 60,
      "questions": [
        { "no": "<大题号，每道题都要列>", "status": "right" }
      ],
      "knowledge_points": [
        { "topic": "<考点，用学生听得懂的叫法>", "earned": 0, "total": 0, "questions": ["1", "2"] }
      ]
    }
  ],
  "walkthroughs": [
    {
      "id": "<唯一ID>",
      "subject_id": "<须匹配 subjects[*].id>",
      "question_no": "<题号；错因相同的题合成一组>",
      "key_point": "<这组题最该记住的一句话，30 字内，能直接拿去做题>",
      "questions": ["<涉及的大题号，与 subjects[*].questions 对应>"],
      "topic": "<考点>",
      "score_earned": 0,
      "score_full": 0,
      "error_type": "<主错因，供分析，不显示在报告里>",
      "diagnosis_confidence": "verified",
      "back_calc_note": "<错因反推算式，供核对，不显示在报告里>",
      "answers": [
        { "q": "<题号或小问>", "yours": "<学生答案；空白填空字符串>", "correct": "<正确答案>" }
      ],
      "diagnosis_html": "<错在哪，180 字内；属于推测时写明“推测”>",
      "solution_html": "<详解，600 字内，每一步说明理由>",
      "approach": ["<这类题的思路，按步骤写，最多 4 条>"],
      "variants": ["<常见变式，最多 3 条>"],
      "examples": [
        { "type": "<选择题 / 填空题 / 解答题>", "question_html": "<巩固题，选项用 <ul class='options'><li>>", "answer_html": "<经代码验算的答案和关键步骤>" }
      ],
      "problem_html": "<题目。多道题时每题一段，以 <b>第 N 题：</b> 开头；选项用 <ul class='options'><li>；不写题号缩写、分值和评语>",
      "diagram_svg": "<可选：只在画图比文字更清楚时提供，须含 viewBox>"
    }
  ]
}
```

## 字段枚举与校验约束

1. **`mode`**：`"exam_suite"` 或 `"mistake_collection"`。
2. **`unreadable_items[*].type`**（可选）：`"blurred_handwriting"`（字迹模糊）、`"faded_omr"`（涂卡难辨）、`"cropped_text"`（题干/选项截断）、`"missing_page"`（缺页/遮挡）。有无法辨认的内容时必须填写。
3. **`subjects[*].questions`**：`exam_suite` 模式必填，每道大题一条，`status` 为 `"right"`（满分）、`"partial"`（部分得分）、`"wrong"`（没得分）。没拿满分的题必须有对应的错题讲解，否则校验不通过。
4. **`walkthroughs[*].diagnosis_confidence`**：
   - `"verified"`：已重算，能得到学生的错误答案；
   - `"direct_observation"`：卷面直接可见，如空白、漏写、未配平；
   - `"inferred"`：推测，`diagnosis_html` 必须写明“推测”，否则校验不通过。
5. **加总一致性**：
   - `objective_score + subjective_score == score`、`objective_full + subjective_full == full_score`；
   - 每科 `sum(kp.total) == full_score` 且 `sum(kp.earned) == score`（确有跨考点计分题时设 `meta.kp_overlap_allowed: true`）。
   - `loss_causes` 的 `lost_points` 合计等于各科总失分。
6. **`score_estimated`**：只有学校公布或老师批出总分时才填 `false`；由卷面扣分推算、含任何估分时填 `true`，报告显示为“约 N”。
7. **错因口径一致**：同一道题的错因在 `loss_causes`、`walkthroughs` 和 SVG 文字中必须一致。校验脚本查不出文字矛盾，须人工核对。

## 散装错题模式 (`mode: "mistake_collection"`)

输入只是零散错题、没有整卷总分时：
- 不填 `score`、`full_score`、`objective_*`、`subjective_*`，改填 `subjects[*].mistake_count`；
- `knowledge_points[*]` 填 `error_count`，不填 `total`/`earned`，不编造掌握率；
- `loss_causes[*]` 填 `count`，不填 `lost_points`。
