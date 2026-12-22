#!/usr/bin/env python3
"""
study-diagnosis-coach 自动化自测套件 (tests/test_skill.py)
全部使用纯合成数据（零隐私、零外网依赖），可直接运行:
    python tests/test_skill.py
"""

import json
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import export_pdf as ep  # noqa: E402
import preprocess_materials as pm  # noqa: E402
import render_report as rr  # noqa: E402
import validate_diagnosis as vd  # noqa: E402


def _make_valid_exam_suite():
    return {
        "mode": "exam_suite",
        "meta": {
            "title": "合成整卷测试报告",
            "subtitle": "仅用于自动化测试",
            "student_name": "测试生",
            "grade_class": "高一（1）班",
            "school": "示例中学",
            "exam_name": "单元测试",
            "date": "2026-01-01",
            "score_note": "全部为合成数据",
        },
        "executive_summary": {
            "headline": "合成测试结论",
            "overall_comment": "验证校验器与渲染器。",
        },
        "subjects": [
            {
                "id": "math",
                "name": "数学",
                "color": "#2563eb",
                "score": 80,
                "full_score": 100,
                "objective_score": 30,
                "objective_full": 40,
                "subjective_score": 50,
                "subjective_full": 60,
                "mistake_count": 2,
                "questions": [{"no": "1", "status": "right"}, {"no": "2", "status": "wrong"}],
                "knowledge_points": [
                    {"module": "代数", "topic": "集合", "earned": 45, "total": 50, "questions": ["1"]},
                    {"module": "代数", "topic": "不等式", "earned": 35, "total": 50, "questions": ["2"]},
                ],
            }
        ],
        "walkthroughs": [
            {
                "id": "m-2",
                "subject_id": "math",
                "subject_name": "数学",
                "question_no": "第2题",
                "topic": "不等式",
                "key_point": "移项要变号",
                "questions": ["2"],
                "approach": ["先移项"],
                "variants": ["换成小于号"],
                "examples": [{"type": "填空题", "question_html": "解 x &gt; 3", "answer_html": "(3, +∞)"}],
                "answers": [{"q": "2", "yours": "", "correct": "x &gt; 2"}],
                "score_earned": 0,
                "score_full": 20,
                "knowledge_tags": ["不等式"],
                "error_type": "概念混淆",
                "diagnosis_confidence": "verified",
                "back_calc_note": "按 x<2 代入得 2x=4，与学生答案一致",
                "problem_html": "测试题干",
                "diagnosis_html": "反推已确认",
                "solution_html": "标准解答",
                "diagram_svg": '<svg viewBox="0 0 200 80" xmlns="http://www.w3.org/2000/svg"><rect x="10" y="10" width="50" height="30"/></svg>',
            }
        ],
    }


def _make_mistake_collection():
    return {
        "mode": "mistake_collection",
        "meta": {
            "title": "散装错题测试",
            "student_name": "匿名",
            "date": "2026-01-02",
        },
        "unreadable_items": [
            {
                "location": "照片2 第5题",
                "type": "blurred_handwriting",
                "snippet": "草稿右下角指数模糊难辨",
                "impact": "暂不计入错因统计，待人工核对",
                "crop_ref": "crops/photo2_q5.png",
            }
        ],
        "executive_summary": {
            "headline": "三科零散错题聚类",
            "overall_comment": "验证零散错题模式渲染效果。",
        },
        "subjects": [
            {
                "id": "math",
                "name": "数学",
                "color": "#2563eb",
                "mistake_count": 3,
                "knowledge_points": [
                    {"module": "函数", "topic": "导数单调性", "error_count": 3, "questions": ["1", "2", "3"], "note": "高频"}
                ],
            },
            {
                "id": "physics",
                "name": "物理",
                "color": "#7c3aed",
                "mistake_count": 2,
                "knowledge_points": [
                    {"module": "电磁", "topic": "洛伦兹力", "error_count": 2, "questions": ["4", "5"], "note": "需画轨迹"}
                ],
            },
            {
                "id": "chinese",
                "name": "语文",
                "color": "#0d9488",
                "mistake_count": 1,
                "knowledge_points": [
                    {"module": "阅读", "topic": "主旨概括", "error_count": 1, "questions": ["6"], "note": "单题"}
                ],
            },
        ],
        "walkthroughs": [
            {
                "id": "c-6",
                "subject_id": "chinese",
                "subject_name": "语文",
                "question_no": "第6题",
                "topic": "段落作用",
                "key_point": "内容和结构都要答",
                "questions": ["6"],
                "approach": ["先内容后结构"],
                "examples": [{"type": "解答题", "question_html": "概括第 2 段作用", "answer_html": "承上启下"}],
                "answers": [{"q": "6", "yours": "只写内容", "correct": "内容和结构都写"}],
                "error_type": "概念混淆",
                "diagnosis_confidence": "inferred",
                "problem_html": "概括段落作用",
                "diagnosis_html": "【推测】可能忽略答题框架",
                "solution_html": "内容+结构双重作答",
            }
        ],
    }


def _make_column_image(cols: int, w: int = 1400, h: int = 960) -> Image.Image:
    """合成带明显栏缝与正文墨迹的 1/2/3 栏测试图像。"""
    if cols == 1:
        w, h = 900, 1250
    img = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    gutter = 64
    col_w = (w - gutter * (cols + 1)) // cols
    for c in range(cols):
        x0 = gutter + c * (col_w + gutter)
        x1 = x0 + col_w
        # 画若干横排黑色文字行模拟正文
        for y in range(120, h - 100, 28):
            draw.rectangle([x0 + 10, y, x1 - 10, y + 10], fill=(30, 30, 30))
    return img


def _make_omml_docx(path: Path):
    """构造最小合法含 OMML 分式/上标/根号公式的 .docx。"""
    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
    rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""
    doc_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">
  <w:body>
    <w:p>
      <w:r><w:t>求解方程：</w:t></w:r>
      <m:oMath>
        <m:f><m:num><m:sSup><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup></m:num><m:den><m:r><m:t>2</m:t></m:r></m:den></m:f>
        <m:r><m:t>+</m:t></m:r>
        <m:rad><m:e><m:r><m:t>y</m:t></m:r></m:e></m:rad>
        <m:r><m:t>=1</m:t></m:r>
      </m:oMath>
    </w:p>
  </w:body>
</w:document>"""
    with zipfile.ZipFile(str(path), "w") as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml)


class TestValidateDiagnosis(unittest.TestCase):
    def test_valid_exam_suite_passes(self):
        errors, warnings = vd.validate(_make_valid_exam_suite())
        self.assertEqual(errors, [], f"Unexpected errors: {errors}")
        self.assertEqual(warnings, [], f"Unexpected warnings: {warnings}")

    def test_catches_obj_subj_mismatch(self):
        d = _make_valid_exam_suite()
        d["subjects"][0]["objective_score"] = 35
        errors, _ = vd.validate(d)
        self.assertTrue(any("objective_score" in e for e in errors))

    def test_catches_kp_total_mismatch(self):
        d = _make_valid_exam_suite()
        d["subjects"][0]["knowledge_points"][0]["total"] = 40
        errors, _ = vd.validate(d)
        self.assertTrue(any("知识点满分合计" in e for e in errors))

    def test_catches_unmarked_guess(self):
        d = _make_valid_exam_suite()
        d["walkthroughs"][0]["diagnosis_confidence"] = "inferred"
        errors, _ = vd.validate(d)
        self.assertTrue(any("必须写明“推测”" in e for e in errors))

    def test_catches_unexplained_question_and_missing_answer(self):
        d = _make_valid_exam_suite()
        d["subjects"][0]["questions"][0]["status"] = "partial"
        d["walkthroughs"][0]["examples"][0]["answer_html"] = ""
        d["loss_causes"] = [{"name": "概念混淆", "lost_points": 12}]
        errors, _ = vd.validate(d)
        self.assertTrue(any("第 1 题没拿满分，但没有错题讲解" in e for e in errors))
        self.assertTrue(any("缺少题目或答案" in e for e in errors))
        self.assertTrue(any("loss_causes 失分合计" in e for e in errors))

    def test_warns_when_too_long(self):
        d = _make_valid_exam_suite()
        d["walkthroughs"][0]["diagnosis_html"] = "长" * 181
        d["walkthroughs"][0]["variants"] = ["a"] * 4
        errors, warnings = vd.validate(d)
        self.assertEqual(errors, [])
        self.assertTrue(any("diagnosis_html 有 181 字" in w for w in warnings))
        self.assertTrue(any("variants 有 4 条" in w for w in warnings))

    def test_warns_bad_svg_xml(self):
        d = _make_valid_exam_suite()
        d["walkthroughs"][0]["diagram_svg"] = '<svg viewBox="0 0 100 50"><text>a & b</text></svg>'
        errors, warnings = vd.validate(d)
        self.assertEqual(errors, [])
        self.assertTrue(any("XML 语法非法" in w for w in warnings))

    def test_mistake_collection_valid(self):
        errors, warnings = vd.validate(_make_mistake_collection())
        self.assertEqual(errors, [], f"Unexpected errors: {errors}")
        self.assertTrue(any("无法辨认/存疑" in w for w in warnings))


    def test_warns_overconfident_scores(self):
        d = _make_valid_exam_suite()
        d["subjects"][0]["score_type"] = "估分"
        d["executive_summary"]["overall_comment"] = "两周即可抢回 <strong>18–22 分</strong>"
        errors, warnings = vd.validate(d)
        self.assertEqual(errors, [])
        self.assertTrue(any("score_estimated" in w for w in warnings))
        self.assertTrue(any("提分承诺" in w for w in warnings))


class TestExportPdf(unittest.TestCase):
    def test_waits_for_late_pdf_and_replaces_stale_file(self):
        """浏览器先返回、稍后才写文件时，应等到新 PDF 而不是报错或沿用旧文件。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.pdf"
            out.write_bytes(b"OLD %%EOF")
            timers = []

            def fake_run(cmd, **_):
                target = next(a.split("=", 1)[1] for a in cmd if a.startswith("--print-to-pdf="))
                t = threading.Timer(0.5, lambda: Path(target).write_bytes(b"NEW %%EOF"))
                t.start()
                timers.append(t)
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with mock.patch.object(ep, "find_browser", return_value="browser"), mock.patch.object(
                ep.subprocess, "run", side_effect=fake_run
            ):
                ep.export_pdf(Path(tmp) / "r.html", out)
            for t in timers:
                t.join()
            self.assertEqual(out.read_bytes(), b"NEW %%EOF")
            self.assertEqual(len(timers), 1)


class TestRenderReport(unittest.TestCase):
    def test_overview_then_subjects_then_answers(self):
        d = _make_valid_exam_suite()
        self.assertNotIn("约", rr.build_overview(d))
        d["subjects"][0]["score_estimated"] = True
        overview = rr.build_overview(d)
        self.assertIn("约 <strong>80</strong> / 100", overview)
        self.assertIn('<a class="cell wrong" href="#m-2"', overview)
        self.assertIn("移项要变号", overview)
        self.assertIn("导出 PDF", rr.build_nav(d))
        subjects = rr.build_subjects(d)
        self.assertIn("未作答", subjects)
        self.assertNotIn("<details", subjects + rr.build_answers(d))
        self.assertNotIn("(3, +∞)", subjects)
        self.assertIn('href="#a-math-1"', subjects)
        self.assertIn('id="a-math-1"', rr.build_answers(d))

    def test_each_report_uses_a_different_style(self):
        template = (REPO_ROOT / "assets" / "report_template.html").read_text(encoding="utf-8")
        for name in rr.STYLES:
            self.assertIn(f'[data-style="{name}"]', template)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            for name in rr.STYLES:
                (out / "a.html").write_text(f'<html data-style="{name}">', encoding="utf-8")
                self.assertNotIn(name, {rr.pick_style(out) for _ in range(30)})

    def test_mistake_collection_no_fake_50_no_neg_zero(self):
        d = _make_mistake_collection()
        with tempfile.TemporaryDirectory() as tmp:
            jp = Path(tmp) / "m.json"
            hp = Path(tmp) / "out.html"
            jp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            rr.render(jp, REPO_ROOT / "assets" / "report_template.html", hp)
            html_txt = hp.read_text(encoding="utf-8")

            self.assertNotIn("{{", html_txt)
            self.assertNotIn("失 0 分", html_txt)
            self.assertNotIn("总分", html_txt)
            self.assertIn("导数单调性　错 3 题", html_txt)
            self.assertIn('id="s-chinese"', html_txt)
            self.assertNotIn('id="s-math"', html_txt)
            self.assertIn("请对照原卷核对", html_txt)

    def test_render_blocks_invalid_data(self):
        d = _make_valid_exam_suite()
        d["subjects"][0]["score"] = 999
        with tempfile.TemporaryDirectory() as tmp:
            jp = Path(tmp) / "bad.json"
            hp = Path(tmp) / "out.html"
            jp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / "render_report.py"), str(jp), "-o", str(hp)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(hp.exists())


class TestPreprocessMaterials(unittest.TestCase):
    def test_infer_columns_1_2_3(self):
        self.assertEqual(pm.infer_columns(_make_column_image(1), "auto"), 1)
        self.assertEqual(pm.infer_columns(_make_column_image(2), "auto"), 2)
        self.assertEqual(pm.infer_columns(_make_column_image(3), "auto"), 3)

    def test_photo_crop_and_invalid_crop_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            p1 = t / "shot1.png"
            p2 = t / "shot2.png"
            _make_column_image(1).save(p1)
            _make_column_image(1).save(p2)
            out = t / "out"

            # 单照片 + page=1
            res = pm.apply_custom_crops([p1], ["1:0.1,0.1,0.5,0.5:q1"], out, dpi=150)
            self.assertEqual(len(res), 1)
            self.assertTrue(Path(res[0]).exists())

            # 多照片指定文件名
            res2 = pm.apply_custom_crops([p1, p2], ["shot2.png:0.2,0.2,0.8,0.6:q2"], out, dpi=150)
            self.assertEqual(len(res2), 1)
            self.assertTrue(Path(res2[0]).name.startswith("shot2_q2"))

            # 多照片未指明文件名 -> 明确报错不静默忽略
            with self.assertRaises(ValueError):
                pm.apply_custom_crops([p1, p2], ["1:0.1,0.1,0.5,0.5:ambig"], out, dpi=150)

            # 非法坐标 -> 明确报错
            with self.assertRaises(ValueError):
                pm.apply_custom_crops([p1], ["shot1.png:0.8,0.1,0.2,0.5:bad"], out, dpi=150)

    def test_docx_omml_formula_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            dx = t / "math.docx"
            _make_omml_docx(dx)
            info = pm.process_docx(dx, t / "out")
            self.assertEqual(info["omml_formula_count"], 1)
            txt = Path(info["text_file"]).read_text(encoding="utf-8")
            self.assertIn(r"\frac{x^{2}}{2}", txt)
            self.assertIn(r"\sqrt{y}", txt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
