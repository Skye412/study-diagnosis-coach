---
name: study-diagnosis-coach
description: >-
  Analyze student exam papers, answer sheets, homework files, or mistake collections
  (PDF, scanned images, DOCX, or text) and produce a publication-grade, visually rich
  study diagnosis and tutoring guide complete with knowledge-point heatmaps, error-cause
  charts, subject-specific pedagogical diagrams (SVG), step-by-step error walkthroughs,
  high-yield cheatsheets, targeted practice problems, and an actionable study plan in
  interactive HTML and printable PDF formats. Use this skill whenever the user uploads
  or references test papers, completed exercises, answer cards, or error sets and asks
  for grading, mistake analysis, knowledge summaries, visual study guides, or tutoring advice.
---

# Study Diagnosis Coach (学情诊断与可视化提分指导 Skill)

本 Skill 用于将任意形式的学生做题资料（扫描试卷+答题卡 PDF、拍照作业、错题图片集、Word/文本错题本等），转化为一份**准确无幻觉、图文并茂、直击提分本质**的高质量个性化学习指导报告（同时交付离线可用交互式 HTML 与打印级 A4 PDF）。

## 核心铁律（必须严格遵守）

1. **视觉先切后读（High-Res Slicing First）**：凡扫描版/拍照版 PDF 或宽幅双栏/三栏试卷，**严禁直接看整页低清缩略图**！必须先运行预处理脚本去白边、分栏高清切片，并对客观题涂卡区、公式上下标、实验刻度、手写关键步做局部放大核对。
2. **代码验算优先（Verification-First）**：凡涉及数学推导、方程/不等式求解、集合区间与整数解计数、物理运动学/力学/实验逐差法计算、化学计量计算，**必须编写并运行 Python 脚本独立验算**标准答案与临界端点，杜绝一切心算失误或“教错学生”。
3. **区分“考场原答”与“考后订正”**：若资料同时包含试卷与答题卡（或试卷上有红笔订正），默认以**答题卡/考场原始作答**作为诊断与失分分析基准，同时可注明学生考后已自主订正的部分。
4. **图表服务于理解（Pedagogical Visuals, Not Decoration）**：报告不仅要包含学情统计图表（得分率对比、失分归因图、知识点热力矩阵），还必须为高频失分核心题配备**学科专用教学图解 SVG**（如物理 $v\text{-}t$ 面积图/矢量图、数学动态区间数轴/抛物线图、化学分散系尺度/微粒与流程图），真正帮学生“一眼看懂”。
5. **离线自包含交付**：生成的 HTML 报告必须完全离线可打开（不强依赖外网 CDN 即可正常显示排版、公式与所有矢量图表），并同步导出排版精美的 PDF 便于打印和转发。

---

## 端到端 7 步工作流

### 第 1 步：盘点输入与智能预处理

1. 确认用户提供的所有文件路径（支持单个/多个 PDF、图片文件夹、`.docx`、`.txt`/`.md`）。
2. 运行预处理脚本 [preprocess_materials.py](./scripts/preprocess_materials.py)：
   ```bash
   python <skill_dir>/scripts/preprocess_materials.py "<input_path>" -o "<work_dir>/prep" --columns auto
   ```
   - 若 PDF 中包含三栏答题卡（如 A3 三栏数学答题卡）或混合分栏，使用 `--page-columns "1-10:2,11-12:3"` 精确指定每页栏数。
   - 若存在填涂密集的客观题答题卡、微小图表或模糊手写区，追加 `--crop "page:x1,y1,x2,y2:label"`（归一化坐标 `0~1`）生成原图级高清局部放大图。
3. 读取 `<work_dir>/prep/manifest.json`，明确所有页面、切片和提取文本路径。

### 第 2 步：判定诊断模式与对齐跨页材料

根据材料特征确定报告模式（写入最终 JSON 的 `mode` 字段）：
- **`exam_suite`（整卷/套卷诊断模式）**：包含完整试卷（单科或多科），可统计总分、各科得分率、客观/主观结构、每个知识点的考查分值与掌握率。
- **`mistake_collection`（散装错题/专题诊断模式）**：由若干道零散错题照片或错题文档构成，无整卷满分概念；自动切换为错题频次分布、考点薄弱权重与高频错因画像。

若同时有试卷与答题卡：建立**题号映射表**，将每道题的“题干 + 配图 + 试卷草稿/红笔批改 + 答题卡最终作答”一一对齐。

### 第 3 步：逐题精读、独立解题与代码验算

按学科顺序逐页阅读高清切片：
1. 还原每一道题的题干、分值、配图条件与学生作答（含涂卡选项、填空答案、大题关键推导过程、空白情况）。
2. 编写临时 Python 验算脚本，对所有理科计算、不等式解集、边界开闭区间、有效数字位数、多选题各选项正误进行独立代码校验。
3. 核对批改分值：
   - 若已有明确红笔扣分，核验是否与逐题对错一致；
   - 若主观题未批改，按学科高考/期中采分标准给出严谨估分，并在报告中透明标明哪些是精确分、哪些是采分点估分。

### 第 4 步：多维学情建模与错因归因

查阅错因标准参考 [error_taxonomy.md](./references/error_taxonomy.md)，完成深度诊断：
1. **细粒度知识点映射**：为每一道题（含做对题与错题）标注一级模块与二级考点，汇总各考点总分、得分、掌握率与状态（`mastered` ≥85% / `consolidate` 60–84% / `critical` <60%）。
2. **8 维错因归因**：为每道失分题标注主错因（如概念混淆、模型缺失、分类讨论不全、计算/换算失误、规范表达扣分、审题漏条件、时间分配不足等），精准指出学生在**哪一步思维拐歪**。
3. **提分优先级排序（ROI 视角）**：
   - `P0`（紧急抢分）：高频基础/规范/核心通法，短期投入即可稳定拿分；
   - `P1`（重点突破）：中高档核心模型（如含参不等式、追及相遇、实验逐差法）；
   - `P2`（拔高冲刺）：压轴综合或小众易错细节。
4. **提炼跨题/跨科深层画像**：找出贯穿多道题的共性思维习惯与考场节奏特征，切忌泛泛而谈“要细心”。

### 第 5 步：设计学科专属教学图解（SVG）与知识速查体系

查阅图解规范参考 [visual_guide_patterns.md](./references/visual_guide_patterns.md)，为高价值错题与核心薄弱模块设计**干净、精确、带中文标注的内联 SVG 教学图解**：
- 数学：数轴动态区间滑动图、二次函数开口与根分布示意图、含参不等式分类决策树；
- 物理：$v\text{-}t$ 图像面积差（追及/刹车）、圆周运动路程弧线 vs 位移弦长矢量图、匀减速逆向时间轴；
- 化学：分散系粒子尺度对比轴（溶液/胶体/浊液与滤纸/半透膜孔径对比）、物质分类/电解质判定树、离子推断/反应迷宫路径图。
- 同步准备每个学科的**易错速查卡片（Cheatsheets）**、**举一反三定制变式题（含折叠答案）**与**可执行分阶段提分计划**。

### 第 6 步：组装结构化 JSON 并渲染 HTML + PDF 报告

1. 严格按照数据结构规范 [diagnosis_schema.md](./references/diagnosis_schema.md) 写出完整 `<work_dir>/diagnosis.json`。
2. 运行报告渲染脚本 [render_report.py](./scripts/render_report.py) 生成完全离线可用的交互式单文件 HTML 报告：
   ```bash
   python <skill_dir>/scripts/render_report.py "<work_dir>/diagnosis.json" -o "<output_dir>/<报告名>.html"
   ```
   渲染器会自动生成各科/各模块统计图表 SVG（得分对比、错因构成、热力矩阵、知识依赖图谱）并注入模板 [report_template.html](./assets/report_template.html)。
3. 运行 PDF 导出脚本 [export_pdf.py](./scripts/export_pdf.py) 自动生成打印级 A4 PDF 及首末关键页预览图：
   ```bash
   python <skill_dir>/scripts/export_pdf.py "<output_dir>/<报告名>.html" -o "<output_dir>/<报告名>.pdf" --preview-dir "<work_dir>/pdf_check"
   ```

### 第 7 步：出版级视觉验收与交付

1. 查看 `pdf_check` 中的关键页截图，重点核查：
   - 所有统计图与教学 SVG 是否坐标清晰、无文字重叠或越界裁切；
   - 数学公式、化学上下标、表格列宽是否整齐清晰；
   - 分页是否自然，有无大块孤立空白或标题孤悬页尾。
2. 如发现任何排版或数值瑕疵，立即修正 JSON / 模板后重新渲染导出。
3. 向用户交付 HTML 与 PDF 文件链接，并用简洁结构化的语言提炼最核心的 3~5 条提分结论与行动抓手。

---

## 配套文件索引

- 预处理脚本：[scripts/preprocess_materials.py](./scripts/preprocess_materials.py)
- 报告渲染引擎：[scripts/render_report.py](./scripts/render_report.py)
- PDF 导出与验收工具：[scripts/export_pdf.py](./scripts/export_pdf.py)
- HTML 报告模板：[assets/report_template.html](./assets/report_template.html)
- 诊断 JSON Schema：[references/diagnosis_schema.md](./references/diagnosis_schema.md)
- 错因分类体系：[references/error_taxonomy.md](./references/error_taxonomy.md)
- 学科教学图解 SVG 规范：[references/visual_guide_patterns.md](./references/visual_guide_patterns.md)
