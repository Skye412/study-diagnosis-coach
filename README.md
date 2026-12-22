# Study Diagnosis Coach · 学情诊断与可视化提分指导 Skill

一个面向 AI Agent（支持 Antigravity、Claude Code、Cursor、Codex 等遵循 `SKILL.md` 规范的代理框架）的教育辅导 Skill。

发给 Agent 一份**扫描试卷 + 答题卡 PDF、拍照作业、错题图片集或含 OMML 公式的 DOCX 文档**，它会切片读题、验算答案、反推错因，交付一份学生和家长都读得下去的**离线 HTML 报告**与 **A4 PDF**：先看各科总览，再分学科看每道错题为什么错、怎么做、同类题怎么想，并附巩固题和答案。

---

## 核心特性

- **智能预处理 (`scripts/preprocess_materials.py`)**
  - 支持扫描/文本 PDF、拍照图片、DOCX、TXT/MD；缺依赖时打印友好安装提示；
  - 根据纵横比与竖向栏缝特征自动识别 **1 / 2 / 3 栏**（含三栏答题卡自动检测，无需每次手动写 `--page-columns`）；
  - `--crop` 支持**单/多 PDF 及任意照片**局部放大（非法坐标、歧义或目标不存在时明确报错，绝不静默跳过）；
  - 解析 Word `.docx` 原生 **OMML 公式对象**（转为 `$...$` 形式），提取嵌入图片并对旧版 `.wmf`/`.emf` OLE 公式发出人工核对警告。
- **双轮验算与存疑不硬猜**
  - 不仅用 Python 验算标准答案，还强制执行**错因反推验证**（按假设错径重算，精确复现才标 `verified`，直观可见标 `direct_observation`，缺乏草稿或未复现标 `inferred` 并注明“【推测】”）；
  - 模糊涂改、反光遮挡或裁切缺字登记进 `unreadable_items`，在总览里列出**待核对清单**，严禁硬猜编造。
- **渲染前强制数据校验 (`scripts/validate_diagnosis.py`)**
  - 自动拦截总分/主客观分/考点分加不平、越界分数与非法枚举；
  - 自动检查内联 SVG XML 合法性及 `viewBox`、未声明置信度与残留占位符；文字或条数超出上限时提示删减。
- **双模式自适应（零假数据）**
  - **整卷/套卷模式 (`exam_suite`)**：总分、各科得分和最该补的知识点。
  - **散装错题模式 (`mistake_collection`)**：自动改为各科错题数和出错最多的考点，不编造掌握率。
- **离线自包含交互 HTML + 打印级 A4 PDF (`scripts/render_report.py`, `scripts/export_pdf.py`)**
  - 总览含每题对错、知识点掌握和丢分原因；每科单独一页，附能力雷达图；点题号直接跳到讲解；
  - 每组错题先给一句要点，总览点出最该先弄懂的三组；
  - 网页右上角可直接导出 PDF；
  - 四套淡色风格（晴空、暖阳、青草、花信），每次生成自动换一套；
  - 讲解全部平铺，网页和打印内容一致，巩固题答案放在最后。

---

## 适用范围与实测状态

- **已端到端实测通过**：
  - 高一数理化合订扫描卷（双栏试卷 + 自动识别三栏答题卡，`exam_suite` 模式，含 PDF 导出与反推验算）；
  - 高一/高二 7 份跨年级物理/化学/数学横竖混合扫描 PDF（`--columns auto` 自动 1/2 栏识别）；
  - 跨年级散装错题照片集（高二化学 + 高二物理 + 高一密集手写数学，`mistake_collection` 模式、照片 `--crop` 与 `unreadable_items` 人工复核清单）；
  - 自动化单元测试 `tests/test_skill.py`（17 项全通过）。
- **尚未实测 / 已知边界**：
  - 文科（语/英/政/史/地）已在 `references/` 中提供错因与 SVG 图解范式，但**尚待真实文科手写卷端到端实测校准**；
  - 部分扫描件若未写入 PDF `/Rotate` 元数据且物理图像呈 90° 横置，目前脚本不会自动 OCR 旋转，需先旋转图像再切片；
  - 旧版 MathType OLE (`.wmf`/`.emf`) 图片公式仅提取与预警，不做矢量转 LaTeX。

---

## 效果预览（脱敏示例：高一期中数理化综合诊断）

完整演示文件：[examples/demo_report.html](./examples/demo_report.html) ｜ [examples/demo_report.pdf](./examples/demo_report.pdf) ｜ [examples/demo_diagnosis.json](./examples/demo_diagnosis.json)

| 总览：得分、每题对错、知识点、丢分原因 | 学科页：能力图和错题讲解 |
| :---: | :---: |
| ![第一页](./examples/screenshots/01_summary.png) | ![错题](./examples/screenshots/02_mistake.png) |

四套风格：

![四套风格](./examples/screenshots/03_styles.png)

---

## 目录结构

```text
study-diagnosis-coach/
├── SKILL.md                         # Skill 主规范（前置依赖、7步工作流、铁律与实测边界）
├── assets/
│   └── report_template.html         # 报告模板（网页与 A4 打印共用）
├── scripts/
│   ├── preprocess_materials.py      # PDF(自动1/2/3栏)/照片(--crop)/DOCX(OMML公式)预处理
│   ├── validate_diagnosis.py        # 渲染前数据一致性与 SVG XML 校验器
│   ├── render_report.py             # 校验并生成 HTML 报告
│   └── export_pdf.py                # 无头 Edge/Chrome 导出打印级 PDF 与验收预览图
├── references/
│   ├── diagnosis_schema.md          # 纯抽象占位符 JSON Schema 与枚举约束
│   ├── error_taxonomy.md            # 文理通用 8 维错因体系与反推验证规范
│   └── visual_guide_patterns.md     # 理/文多学科教学原理 SVG 图解范式
├── tests/
│   └── test_skill.py                # 纯合成数据自动化自测套件（17 tests）
├── examples/
│   ├── demo_diagnosis.json          # 脱敏示例数据（含 diagnosis_confidence 与 back_calc_note）
│   ├── demo_report.html             # 脱敏 HTML 报告
│   ├── demo_report.pdf              # 脱敏 PDF 报告
│   └── screenshots/                 # 报告预览截图
└── requirements.txt                 # Python 依赖清单
```

---

## 快速安装与使用

### 1. 环境依赖

- Python 3.9+
- 安装依赖：
  ```bash
  pip install -r requirements.txt
  ```
- 如需自动导出 PDF，系统需安装 Microsoft Edge 或 Google Chrome。

### 2. 运行自动化自测

```bash
python tests/test_skill.py
```

### 3. 安装为 Agent Skill

```bash
# 项目级安装（推荐）
git clone https://github.com/Skye412/study-diagnosis-coach.git .agents/skills/study-diagnosis-coach

# 全局安装示例（Antigravity）
git clone https://github.com/Skye412/study-diagnosis-coach.git ~/.gemini/config/skills/study-diagnosis-coach
```

### 4. 脚本命令行独立调用

```bash
# 1) 预处理（自动识别 1/2/3 栏；支持单 PDF、多 PDF#页码、照片局部放大）
python scripts/preprocess_materials.py "exam.pdf" -o "./prep" --columns auto --crop "exam.pdf#5:0.01,0.40,0.48,0.62:omr"
python scripts/preprocess_materials.py "./photos" -o "./prep" --crop "photo_01.jpg:0.1,0.2,0.9,0.6:q3"

# 2) 校验 diagnosis.json 一致性
python scripts/validate_diagnosis.py "examples/demo_diagnosis.json"

# 3) 渲染离线交互式 HTML 报告（默认自动先执行校验）
python scripts/render_report.py "examples/demo_diagnosis.json" -o "./report.html"

# 4) 导出打印级 A4 PDF 并生成逐页预览 PNG
python scripts/export_pdf.py "./report.html" -o "./report.pdf" --preview-dir "./pdf_check"
```

---

## License

[MIT](./LICENSE)
