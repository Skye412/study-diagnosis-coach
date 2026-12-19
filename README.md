# Study Diagnosis Coach · 学情诊断与可视化提分指导 Skill

一个面向 AI Agent（支持 Antigravity、Claude Code、Cursor、Codex 等遵循 `SKILL.md` 规范的代理框架）的教育辅导 Skill。

只需发给 Agent 一份**扫描试卷 + 答题卡 PDF、拍照作业、错题图片集或 DOCX/文本错题资料**，即可端到端完成高清切图审题、Python 代码验算、多维错因画像、教学原理 SVG 图解绘制，并自动交付**完全离线可用的交互式 HTML 指导报告**与**打印级 A4 PDF 复习手册**。

---

## 核心特性

- **多模态资料智能预处理 (`scripts/preprocess_materials.py`)**
  - 支持扫描/文本 PDF、多张拍照图片、DOCX、TXT/MD；
  - 自动无损提取扫描原图、去除大片白边、按 2 栏/3 栏高清切片，支持按归一化坐标局部放大涂卡区、公式上下标与实验刻度，大幅降低识图误判。
- **代码验算优先（Verification-First）**
  - 强制 Agent 使用 Python 对数学推导、含参不等式、集合整数解端点、物理运动学与逐差法等进行独立符号/数值验算，杜绝口算幻觉。
- **双模式自适应**
  - **整卷/套卷模式 (`exam_suite`)**：总分与各科得分率、客观/主观结构拆分、全考点掌握度热力矩阵。
  - **散装错题模式 (`mistake_collection`)**：自动切换为错题频次分布、薄弱考点权重与高频错因雷达。
- **统计图表 + 学科教学原理图解（纯内联 SVG，离线零乱码）**
  - 自动生成得分对比图、能力雷达图、错因帕累托环形图、知识依赖图谱；
  - 内置学科教学 SVG 范式（物理 $v\text{-}t$ 面积法/矢量轨迹、数学含参分类树/数轴滑窗、化学分散系尺度/半透膜渗析对比），彻底做到“一图讲透一类题”。
- **交互式 HTML + 一键打印级 A4 PDF**
  - 离线单文件 HTML 支持按学科、优先级（P0/P1/P2）筛选与变式答案折叠展开；
  - [export_pdf.py](./scripts/export_pdf.py) 自动调用本机 Edge/Chrome 无头导出排版精美的 A4 PDF 并输出视觉验收预览图。

---

## 效果预览（脱敏示例：高一期中数理化综合诊断）

完整演示文件见：[examples/demo_report.html](./examples/demo_report.html) ｜ [examples/demo_report.pdf](./examples/demo_report.pdf) ｜ [examples/demo_diagnosis.json](./examples/demo_diagnosis.json)

| 封面总览与核心 KPI | 各科客观/主观拆分与能力雷达图 |
| :---: | :---: |
| ![封面总览](./examples/screenshots/01_dashboard_cover.png) | ![得分与雷达图](./examples/screenshots/02_radar_and_scores.png) |

| 知识点掌握热力矩阵与依赖图谱 | 错题诊脉双栏 + 学科原理 SVG 图解 |
| :---: | :---: |
| ![知识热力图](./examples/screenshots/03_knowledge_heatmap.png) | ![数学18题图解](./examples/screenshots/04_math_diagram_walkthrough.png) |

---

## 目录结构

```text
study-diagnosis-coach/
├── SKILL.md                         # Skill 主规范（7步工作流、审题/验算/排版铁律）
├── assets/
│   └── report_template.html         # 离线交互式 + 打印级 A4 报告模板
├── scripts/
│   ├── preprocess_materials.py      # 扫描PDF/图片/DOCX预处理、分栏高清切片与局部裁剪
│   ├── render_report.py             # JSON → 纯内联SVG统计图表 + 交互式HTML渲染引擎
│   └── export_pdf.py                # 无头 Edge/Chrome 导出打印级 PDF 与验收预览图
├── references/
│   ├── diagnosis_schema.md          # 结构化诊断 JSON Schema 与富文本公式约定
│   ├── error_taxonomy.md            # 8 维标准错因分类体系与 P0/P1/P2 优先级规则
│   └── visual_guide_patterns.md     # 数理化等学科教学原理 SVG 图解设计范式
├── examples/
│   ├── demo_diagnosis.json          # 脱敏版完整结构化诊断数据示例
│   ├── demo_report.html             # 脱敏版交互式 HTML 指导报告
│   ├── demo_report.pdf              # 脱敏版 23 页打印级 PDF 指导手册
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
- 如需自动导出 PDF，系统需安装 Microsoft Edge 或 Google Chrome（无头模式调用）。

### 2. 安装为 Agent Skill

**方式 A：项目级安装（推荐，仅在目标工作区生效）**
```bash
git clone https://github.com/Skye412/study-diagnosis-coach.git .agents/skills/study-diagnosis-coach
```

**方式 B：全局安装（Antigravity / Claude Code 等按各自全局路径克隆）**
```bash
# Antigravity 全局路径示例
git clone https://github.com/Skye412/study-diagnosis-coach.git ~/.gemini/config/skills/study-diagnosis-coach
```

### 3. 直接在对话中触发

将试卷扫描 PDF、错题照片文件夹或作业文档放到工作区后，直接对 Agent 说：
> “帮我分析这份《期中数理化.pdf》，输出一份带知识点热力图、错因图表、原理图解和提分计划的学习指导报告。”

### 4. 脚本命令行独立调用

```bash
# 1) 预处理双栏/三栏扫描试卷并放大裁剪涂卡区
python scripts/preprocess_materials.py "exam.pdf" -o "./prep" --page-columns "1-10:2,11-12:3" --crop "5:0.01,0.40,0.48,0.62:omr"

# 2) 将结构化 diagnosis.json 渲染为离线交互式 HTML 报告
python scripts/render_report.py "examples/demo_diagnosis.json" -o "./report.html"

# 3) 导出打印级 A4 PDF 并生成逐页视觉验收 PNG
python scripts/export_pdf.py "./report.html" -o "./report.pdf" --preview-dir "./pdf_check"
```

---

## License

[MIT](./LICENSE)
