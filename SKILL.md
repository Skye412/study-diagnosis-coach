---
name: study-diagnosis-coach
description: >-
  Analyze student exam papers, answer sheets, homework files, or mistake collections
  (PDF, scanned images, DOCX, or text) and produce a visually rich, verification-backed
  study diagnosis and tutoring guide complete with knowledge-point heatmaps (or mistake
  frequency views), error-cause charts, subject-specific pedagogical diagrams (SVG),
  step-by-step error walkthroughs with back-calculation confidence badges, unreadable-item
  review alerts, high-yield cheatsheets, targeted practice problems, and an actionable
  study plan in interactive HTML and printable PDF formats. Use this skill whenever the
  user uploads or references test papers, completed exercises, answer cards, or error sets
  and asks for grading, mistake analysis, knowledge summaries, visual study guides, or
  tutoring advice.
---

# Study Diagnosis Coach (学情诊断与可视化提分指导 Skill)

本 Skill 用于将学生做题资料（扫描试卷 + 答题卡 PDF、拍照作业、错题图片集、Word/文本错题本等），转化为一份**经过代码验算、诚实标注存疑项、图文并茂、可打印复用**的个性化学习指导报告（同时交付离线可用交互式 HTML 与打印级 A4 PDF）。

## 前置环境与依赖

运行本 Skill 前，请确保当前环境满足以下条件：

- **Python 3.9+**
- **Python 依赖**（位于仓库根目录 [requirements.txt](./requirements.txt)）：
  ```bash
  pip install -r <skill_dir>/requirements.txt
  ```
  包含：`PyMuPDF`（PDF 解析与渲染）、`Pillow`（图像处理与分栏切片）、`python-docx`（DOCX 文本与表格读取，OMML 公式通过标准库 XML 解析）。
- **可选 PDF 导出依赖**：本机需安装 **Microsoft Edge** 或 **Google Chrome**（[export_pdf.py](./scripts/export_pdf.py) 通过无头模式导出 A4 PDF；若未安装，仍可输出离线 HTML 由浏览器手动打印）。

---

## 核心铁律（必须严格遵守）

1. **视觉先切后读（High-Res Slicing First）**：凡扫描版/拍照版 PDF 或宽幅双栏/三栏试卷，**严禁直接看整页低清缩略图**！必须先运行预处理脚本去白边、分栏高清切片，并对客观题涂卡区、公式上下标、实验刻度、手写关键步做局部放大核对。
2. **标准答案代码验算（Answer Verification-First）**：凡涉及数学推导、方程/不等式求解、集合区间与整数解计数、物理计算/逐差法、化学计量计算，**必须编写并运行 Python 脚本独立验算**标准答案与临界端点，杜绝心算失误或“教错学生”。
3. **错因反推闭环（Error-Hypothesis Back-Calculation）**：不仅要验算标准答案，还必须对每道有作答结果的错题执行**错因反推验证**——按推测的错误路径用代码重算一遍，**只有重算结果与学生所写错误答案完全一致**，才能标注 `diagnosis_confidence: "verified"`；若无法复现（或无草稿/仅涂卡无法确定心算路径），严禁把猜测写成定论，必须标注 `diagnosis_confidence: "inferred"` 并在剖析文案中显式注明“【推测】”；若属直观事实（如空白、未配平、漏写条件、明确选错概念项或错式本身已直接写出），标注 `diagnosis_confidence: "direct_observation"`。
4. **存疑不硬猜（Uncertainty Escalation）**：遇到字迹潦草模糊、反光遮挡、涂卡深浅难辨、题干被裁断或试卷缺页时，先尝试 `--crop` 二次放大确认；若仍无法确信，**严禁硬猜编造**，必须在 JSON 顶层 `unreadable_items` 中登记详情与局部截图路径，对应作答栏标注 `[无法辨认]`，并在报告顶部集中呈现待人工复核清单。
5. **区分“考场原答”与“考后订正”**：若资料同时包含试卷与答题卡（或试卷上有红笔订正），默认以**答题卡/考场原始作答**作为诊断与失分分析基准，同时可注明学生考后已自主订正的部分。
6. **图表服务于理解 + 离线自包含交付**：报告应为高频失分核心题配备**学科专用教学图解 SVG**（见 [visual_guide_patterns.md](./references/visual_guide_patterns.md)），生成的 HTML 报告完全离线可用，不依赖外网 CDN。

---

## 端到端 7 步工作流

### 第 1 步：盘点输入与智能预处理

1. 确认用户提供的所有文件路径（支持单个/多个 PDF、图片文件夹、`.docx`、`.txt`/`.md`）。
2. 运行预处理脚本 [preprocess_materials.py](./scripts/preprocess_materials.py)：
   ```bash
   python <skill_dir>/scripts/preprocess_materials.py "<input_path>" -o "<work_dir>/prep" --columns auto
   ```
   - `--columns auto` 会根据页面纵横比与竖向栏缝自动识别 1 栏、2 栏与 3 栏答题卡；如遇特殊装订阴影导致识别偏差，可用 `--page-columns "1-10:2,11-12:3"` 人工覆盖。
   - 若存在密集涂卡区、微小图表或模糊手写区，追加 `--crop` 生成原图级高清局部放大图（支持单 PDF、多 PDF 与照片）：
     - 单 PDF 或单图片：`--crop "5:0.01,0.40,0.48,0.62:omr"`
     - 多 PDF 指定文件与页码：`--crop "exam_a.pdf#5:0.01,0.40,0.48,0.62:omr"`
     - 照片文件：`--crop "photo_01.jpg:0.10,0.20,0.90,0.55:q3_handwriting"`
   - `.docx` 输入会自动提取 OMML 公式对象（以 `$...$` 形式保留分式、上下标、根号等）并记录嵌入媒体（含 `.wmf`/`.emf` OLE 公式图提醒）。
3. 读取 `<work_dir>/prep/manifest.json`，明确所有页面、切片、分栏结果、公式数和异常提醒。

### 第 2 步：判定诊断模式与对齐跨页材料

根据材料特征确定报告模式（写入最终 JSON 的 `mode` 字段）：
- **`exam_suite`（整卷/套卷诊断模式）**：包含完整试卷（单科或多科），可统计总分、各科得分率、客观/主观结构、每个知识点的考查分值与掌握率。
- **`mistake_collection`（散装错题/专题诊断模式）**：由若干道零散错题照片或错题文档构成，无整卷满分概念；自动切换为错题频次分布、高频薄弱考点条形图与错因频次表（不编造假掌握率、不显示 `-0 分`）。

若同时有试卷与答题卡：建立**题号映射表**，将每道题的“题干 + 配图 + 试卷草稿/红笔批改 + 答题卡最终作答”一一对齐。

### 第 3 步：逐题精读、验算与存疑升级

按学科顺序逐页阅读高清切片：
1. 还原每一道题的题干、分值、配图条件与学生作答。对无法确认的涂卡/字迹/残缺题干先用 `--crop` 放大核对；仍无法确信的立即记入 `unreadable_items` 并标 `[无法辨认]`。
2. 编写临时 Python 验算脚本，对所有可计算题进行两轮校验：
   - **正向验算**：验证标准答案、边界开闭、有效数字与多选选项；
   - **错因反推**：按假设错误路径重算，核实是否精确得出学生的错误答案，据此填 `diagnosis_confidence`（`"verified"` / `"direct_observation"` / `"inferred"`）与 `back_calc_note`。
3. 核对批改分值：若已有红笔扣分，核验一致性；若主观题未批改，按采分标准严谨估分，并在 `meta.score_note` 中写明分数来源。只有学校公布或老师批出总分才算确定分数，其余一律设 `score_estimated: true`；红笔痕迹可能是学生自己订正，不得直接当作老师批改分。全文不写没有依据的提分承诺。

### 第 4 步：多维学情建模与错因归因

查阅错因标准参考 [error_taxonomy.md](./references/error_taxonomy.md)，完成诊断：
1. **细粒度知识点映射**：
   - `exam_suite` 模式：为所有题（含做对题与错题）标注模块与二级考点，确保分值加总与学科总分一致（若存在跨考点重叠题，显式声明 `meta.kp_overlap_allowed: true`）。
   - `mistake_collection` 模式：按错题出现频次填 `error_count`，不填 `total`/`earned`。
2. **8 维通用错因归因**：覆盖理科与文科，为每道失分题标注主错因（可辅以次错因），拒绝笼统归因“粗心”。若跨科/多因重复计入失分，显式声明 `meta.multi_cause_overlap: true`。
3. **提分优先级排序（ROI 视角）**：`P0`（紧急抢分）/ `P1`（核心突破）/ `P2`（拔高冲刺）。
4. **提炼跨题/跨科深层画像**：找出贯穿多道题的共性思维习惯与考场节奏特征。

### 第 5 步：设计学科专属教学图解（SVG）与知识速查体系

查阅图解规范参考 [visual_guide_patterns.md](./references/visual_guide_patterns.md)，为高价值错题与核心薄弱模块设计**干净、精确、带中文标注的内联 SVG 教学图解**（涵盖数理化、语英、史政地通用范式）。同步准备速查卡（`cheatsheets`）、靶向变式巩固题（`practice_set`，同样须验证答案）与分阶段提分计划（`study_plan`）。

### 第 6 步：组装 JSON、数据校验并渲染 HTML + PDF 报告

1. 严格按照数据结构规范 [diagnosis_schema.md](./references/diagnosis_schema.md) 写出 `<work_dir>/diagnosis.json`（注意：严禁把任何旧报告中的姓名、学校、成绩或题目抄入新报告）。修改某题错因后，须同步错因汇总、短板、考点备注、标签、速查卡和 SVG 文字，推测性错因在汇总处也标“【推测】”。
2. **强制执行渲染前数据校验**：运行 [validate_diagnosis.py](./scripts/validate_diagnosis.py)：
   ```bash
   python <skill_dir>/scripts/validate_diagnosis.py "<work_dir>/diagnosis.json"
   ```
   若存在任何 `ERROR`（总分加不平、考点得分矛盾、`status` 与得分率冲突、非法字段值、缺必填项），**必须先修复数据再渲染**。
3. 运行报告渲染脚本 [render_report.py](./scripts/render_report.py)（默认自动先调用 `validate_diagnosis`）：
   ```bash
   python <skill_dir>/scripts/render_report.py "<work_dir>/diagnosis.json" -o "<output_dir>/<报告名>.html"
   ```
4. 运行 PDF 导出脚本 [export_pdf.py](./scripts/export_pdf.py) 导出 A4 PDF 并生成预览图：
   ```bash
   python <skill_dir>/scripts/export_pdf.py "<output_dir>/<报告名>.html" -o "<output_dir>/<报告名>.pdf" --preview-dir "<work_dir>/pdf_check"
   ```

### 第 7 步：出版级视觉验收与交付

1. 查看 `pdf_check` 中的关键页截图，核查：统计图与教学 SVG 是否无文字重叠或越界裁切；公式、上下标、表格列宽是否整齐；分页是否自然无孤悬标题；顶部人工复核清单（如有）是否醒目完整。
2. 修正瑕疵后重新渲染导出。
3. 向用户交付 HTML 与 PDF 文件链接，提炼核心提分结论、待人工确认存疑项与行动抓手。

---

## 适用范围与实测状态

- **已端到端实测通过**：
  - 高一数理化合订扫描卷（双栏试卷 + **自动识别三栏答题卡**，`exam_suite` 整卷模式，含 22 页 PDF 导出与反推验算）；
  - 高一/高二多学科横竖混合扫描 PDF（7 份跨年级物理/化学/数学样本，`--columns auto` 自动 1/2 栏识别全准确）；
  - 跨年级散装错题照片集（高二化学 + 高二物理 + 高一密集手写数学，`mistake_collection` 模式、照片 `--crop` 放大、`unreadable_items` 人工复核清单、零假 50%、零 `-0 分`）；
  - 合成自动化单元测试（`tests/test_skill.py` 14 项全通过，覆盖校验器拦截、渲染模式切换、1/2/3 栏识别、照片/歧义 `--crop` 与 OMML Word 公式解析）。
- **尚未实测 / 已知边界**：
  - **文科（语文、英语、政治、历史、地理）**：已在 `references/` 中补充通用错因与 SVG 图解范式，但尚待真实文科手写试卷端到端实测校准；
  - **无旋转元数据的横置扫描件**：部分手机扫描 App 生成的页面物理图像呈 90° 横置且未写入 PDF `/Rotate` 字段，当前脚本不会自动 OCR 判定方向，遇此类页需先旋转矫正后再切片；
  - **极度密集涂改与旧版 OLE 公式**：红蓝黑三色笔高度叠加或严重遮挡处依赖 `--crop` + `unreadable_items` 人工复核；Word 中的旧版 MathType OLE (`.wmf`/`.emf`) 图片公式会提取并预警，但不做矢量 OCR 转 LaTeX。

---

## 配套文件索引

- 预处理脚本：[scripts/preprocess_materials.py](./scripts/preprocess_materials.py)
- 数据校验脚本：[scripts/validate_diagnosis.py](./scripts/validate_diagnosis.py)
- 报告渲染引擎：[scripts/render_report.py](./scripts/render_report.py)
- PDF 导出与验收工具：[scripts/export_pdf.py](./scripts/export_pdf.py)
- HTML 报告模板：[assets/report_template.html](./assets/report_template.html)
- 诊断 JSON Schema：[references/diagnosis_schema.md](./references/diagnosis_schema.md)
- 通用错因分类与反推规范：[references/error_taxonomy.md](./references/error_taxonomy.md)
- 多学科教学图解 SVG 规范：[references/visual_guide_patterns.md](./references/visual_guide_patterns.md)
