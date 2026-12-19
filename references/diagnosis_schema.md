# 诊断数据结构规范 (`diagnosis_schema.md`)

`scripts/render_report.py` 接收一份标准 JSON 文件（UTF-8 编码），即可自动生成高颜值、离线可用、打印友好的交互式 HTML 学习指导报告。

## 富文本公式约定（离线零乱码）

JSON 中支持在题干、解析、公式中使用安全、轻量的 HTML 标签以保证离线/打印 100% 精准渲染：
- 上下标：`x<sup>2</sup>`、`Fe(OH)<sub>3</sub>`、`SO<sub>4</sub><sup>2−</sup>`、`v<sub>0</sub>`
- 常用数学/化学符号：直接用 Unicode（`≥`、`≤`、`≠`、`∈`、`∉`、`⊆`、`⊊`、`∪`、`∩`、`∅`、`√`、`π`、`Δ`、`∞`、`→`、`↑`、`↓`、`×`、`·`、`±`）
- 行内代码/化学条件式：`<span class="eq">...</span>`、分式 `<span class="frac"><span>分子</span><span>分母</span></span>`、反应条件 `<span class="rxn-arrow"><span>△</span><span>═</span></span>`
- 重点高亮：`<mark class="err">...</mark>`（标红学生错点）、`<mark class="ok">...</mark>`（标绿关键得分点）

---

## 顶层 JSON 结构

```json
{
  "mode": "exam_suite",
  "meta": {
    "title": "2026-2027学年第一学期期中数理化综合学情诊断与提分指导",
    "subtitle": "全卷逐题复盘 · 知识点热力矩阵 · 错因画像 · 学科原理图解 · 14天提分路线",
    "student_name": "林同学",
    "grade_class": "高一（1）班",
    "school": "示范高级中学",
    "exam_name": "高一年级素养训练（数理化）",
    "date": "2026-11-26",
    "score_note": "化学为精确批改分；物理与数学客观题及已批大题为精确分，未批主观题按高考采分点精细估分。"
  },
  "executive_summary": {
    "headline": "数学基础扎实但卡在动参压轴，化学规范表达失血严重，物理急需打通运动学建模与考场节奏",
    "overall_comment": "2-4句高密度专家总评（可含 HTML 强调）",
    "highlights": [
      { "type": "strength", "title": "优势基石", "detail": "..." },
      { "type": "quick_win", "title": "最快提分点", "detail": "..." },
      { "type": "risk", "title": "核心短板预警", "detail": "..." }
    ],
    "estimated_quick_gain": "+38 ~ +52 分（2周内可稳定收回）"
  },
  "subjects": [
    {
      "id": "math",
      "name": "数学",
      "color": "#2563eb",
      "score": 116,
      "full_score": 150,
      "score_type": "估分（客观精确+主观采分）",
      "objective_score": 52,
      "objective_full": 58,
      "subjective_score": 64,
      "subjective_full": 92,
      "mistake_count": 5,
      "total_questions": 19,
      "summary": "一句精炼学科定位",
      "strengths": ["单选题40/40满分", "基础集合与二次函数解答题全对"],
      "weaknesses": ["含参二次不等式分类讨论断层", "动态区间端点计算与整数解计数"],
      "knowledge_points": [
        {
          "module": "集合与常用逻辑用语",
          "topic": "集合概念与基本运算",
          "earned": 29,
          "total": 29,
          "questions": ["1", "2", "9", "11", "12", "15"],
          "status": "mastered",
          "note": "基础极稳，对称差等新定义题亦能全对"
        }
      ],
      "dependency_graph_svg": "<svg ...>...</svg>"
    }
  ],
  "error_taxonomy": [
    {
      "code": "concept",
      "name": "概念混淆/边界不清",
      "lost_points": 22,
      "count": 8,
      "color": "#ef4444",
      "typical_examples": ["化学Q8胶体电中性", "物理Q13位移当弧长"],
      "remedy": "建立正误对照卡片，每次做题前默念定义关键词"
    }
  ],
  "walkthroughs": [
    {
      "id": "phys-15",
      "subject_id": "physics",
      "subject_name": "物理",
      "question_no": "第15题",
      "priority": "P0",
      "score_earned": 3,
      "score_full": 19,
      "knowledge_tags": ["追及相遇问题", "刹车陷阱", "v-t图像面积法"],
      "error_type": "模型缺失与动态过程漏判",
      "problem_html": "原题完整表述（支持 HTML 富文本）",
      "student_answer_html": "学生答题卡原答还原，用 <mark class='err'> 标出错点",
      "diagnosis_html": "精准诊脉：指出哪一步思维拐歪 + 失分原因",
      "solution_html": "规范满分步骤（带采分点标注）",
      "model_card": {
        "title": "追及相遇与刹车问题·三步通法",
        "steps": ["第一步：先算刹车停下时间 t停 = v0/a", "第二步：画 v-t 图找共速临界点", "第三步：比面积差与初始间距 x0"],
        "mnemonic": "追及先找共速点，刹车先算停下时；v-t 面积定距离，临界相撞看端点。"
      },
      "diagram_caption": "图解：AB两车 v-t 图像面积差直观展示最大距离与追上过程",
      "diagram_svg": "<svg viewBox='0 0 560 230' ...>...</svg>"
    }
  ],
  "cheatsheets": [
    {
      "subject_id": "chemistry",
      "subject_name": "化学",
      "title": "高一期中核心易错避坑速查卡",
      "subtitle": "考前5分钟必背 · 直接挽回18+分",
      "cards": [
        {
          "heading": "一字之差·高频概念正误对照表",
          "type": "compare_table",
          "headers": ["易混说法（学生常误）", "正误", "科学正解与记忆锚点"],
          "rows": [
            ["碘化银胶体带正电荷", "✗ 错", "胶体粒子(胶粒)带正电，整个胶体分散系呈电中性"]
          ]
        },
        {
          "heading": "必考方程式规范书写清单",
          "type": "formula_list",
          "items": [
            { "label": "熔融 NaHSO4 电离", "formula": "NaHSO<sub>4</sub>(熔融) = Na<sup>+</sup> + HSO<sub>4</sub><sup>−</sup>", "tip": "必须注明“(熔融)”，不可拆出 H+" }
          ]
        }
      ]
    }
  ],
  "practice_set": [
    {
      "id": "prac-1",
      "subject_id": "physics",
      "subject_name": "物理",
      "target_weakness": "对应物理第13题：圆周运动位移矢量 vs 路程弧长",
      "difficulty": "基础巩固",
      "question_html": "变式题题干...",
      "hint": "提示：先在纸上标出起点和终点，连接有向线段求弦长！",
      "answer_html": "详细参考答案与解析..."
    }
  ],
  "study_plan": {
    "duration": "14天精准提分冲刺计划",
    "exam_strategy": [
      { "title": "物理考场节奏重塑", "detail": "选择+实验控制在30分钟内，大题先保基础式步骤分，绝不留大题空白..." }
    ],
    "phases": [
      {
        "phase": "第 1-4 天｜止血抢分期（预计 +20分）",
        "goal": "扫清化学规范硬伤与物理/数学低级失误",
        "tasks": [
          { "day": "Day 1-2", "subject": "化学", "action": "默写本报告化学速查卡全部方程式与离子方程式2遍...", "metric": "零漏条件、零未约简" }
        ]
      }
    ]
  }
}
```

## 散装错题模式 (`mode: "mistake_collection"`) 适配说明

当输入只是零散错题（无整卷总分）时：
- `subjects[*].score` 与 `full_score` 可设为 `null`；
- 填写 `subjects[*].mistake_count`（该科错题数）与 `knowledge_points[*].error_count`（各考点错题频次），`render_report.py` 会自动把总分仪表盘切换为**错题频次分布与薄弱考点权重图表**，其余模块（错因归因、逐题精讲、SVG 教学图解、速查卡、变式训练、复习计划）完全通用。
