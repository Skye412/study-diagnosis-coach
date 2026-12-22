#!/usr/bin/env python3
"""
诊断数据一致性校验脚本 (validate_diagnosis.py)
在 render_report.py 渲染 HTML/PDF 之前强制检查 diagnosis.json：
- ERROR（阻断渲染）：必填项缺失、总分/主客观分/考点分加不平、非法枚举值、
  越界分数、推测性错因没有写明“推测”、有错题没讲解、巩固题没有答案等。
- WARNING（提示不阻断）：文字或条数超出上限、SVG 语法或 viewBox 缺失、
  缺少 diagnosis_confidence、存在 unreadable_items、残留模板占位符等。
"""

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Tuple


VALID_MODES = {"exam_suite", "mistake_collection"}
VALID_CONFIDENCES = {"verified", "direct_observation", "inferred"}
VALID_UNREADABLE_TYPES = {
    "blurred_handwriting",
    "faded_omr",
    "cropped_text",
    "missing_page",
}
PLACEHOLDER_HINTS = [
    "<报告主标题>",
    "<学生代称",
    "<学科名，如",
    "<按反推验证后的错因剖析>",
    "<唯一ID>",
]
TOL = 1e-6
# 超出上限就该删减，免得学生读不下去
MAX_CHARS = {"headline": 40, "key_point": 30, "overall_comment": 80, "diagnosis_html": 180, "solution_html": 600}
MAX_ITEMS = {"approach": 4, "variants": 3, "examples": 2}
VALID_QUESTION_STATUS = {"right", "partial", "wrong"}
RETIRED_KEYS = ("cheatsheets", "error_taxonomy", "priorities", "practice_set", "study_plan")


# “2 周收回 38 分”“直接提分 20+ 分”这类没有数据依据的提分承诺
GAIN_PROMISE = re.compile(r"(收回|抢回|挽回|多拿|提分)[^，。；！\d]{0,8}\d+[^，。；！]{0,8}分|\d+\s*分[^，。；！]{0,6}可收回")


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _iter_strings(node: Any, path: str = ""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _iter_strings(v, f"{path}.{k}" if path else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _iter_strings(v, f"{path}[{i}]")
    elif isinstance(node, str):
        yield path, re.sub(r"<[^>]*>", "", node)


def _check_svg(svg_text: Any, label: str, warnings: List[str]) -> None:
    if not svg_text:
        return
    if not isinstance(svg_text, str):
        warnings.append(f"{label}: SVG 字段不是字符串类型")
        return
    stripped = svg_text.strip()
    if not stripped.startswith("<svg"):
        warnings.append(f"{label}: SVG 未以 <svg 开头")
        return
    try:
        root = ET.fromstring(stripped)
    except ET.ParseError as exc:
        warnings.append(f"{label}: SVG XML 语法非法 ({exc})")
        return
    if "viewBox" not in root.attrib and "viewbox" not in root.attrib:
        warnings.append(f"{label}: SVG 缺少 viewBox 属性，打印或缩放可能裁切")


def validate(data: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    if not isinstance(data, dict):
        return (["顶层 JSON 必须是对象 (dict)"], [])

    mode = data.get("mode")
    if mode not in VALID_MODES:
        errors.append(f"mode 必须是 {sorted(VALID_MODES)} 之一，当前值: {mode!r}")

    meta = data.get("meta")
    if not isinstance(meta, dict) or not meta:
        errors.append("meta 字段缺失或为空")
        meta = {}

    kp_overlap_allowed = bool(meta.get("kp_overlap_allowed", False))

    subjects = data.get("subjects")
    if not isinstance(subjects, list) or not subjects:
        errors.append("subjects 字段必须为非空数组")
        subjects = []

    subject_ids = set()

    for idx, subj in enumerate(subjects):
        if not isinstance(subj, dict):
            errors.append(f"subjects[{idx}] 必须是对象")
            continue
        sid = subj.get("id")
        sname = subj.get("name", f"subjects[{idx}]")
        if not sid or not isinstance(sid, str):
            errors.append(f"subjects[{idx}] ({sname}) 缺少合法字符串 id")
        elif sid in subject_ids:
            errors.append(f"subjects[{idx}] id 重复: {sid!r}")
        else:
            subject_ids.add(sid)

        score = subj.get("score")
        full_score = subj.get("full_score")

        estimated = subj.get("score_estimated")
        if estimated is not None and not isinstance(estimated, bool):
            errors.append(f"{sname}: score_estimated 必须是 true/false，当前值: {estimated!r}")
        if re.search("估|推算", str(subj.get("score_type") or "")) and estimated is not True:
            warnings.append(f"{sname}: score_type 表明含估分，但未设 score_estimated: true，报告会把它显示成确定分数")

        if mode == "exam_suite":
            if not _is_num(score) or not _is_num(full_score) or full_score <= 0:
                errors.append(f"exam_suite 模式下 {sname} 必须提供合法 score 与 full_score(>0)，当前 score={score!r}, full_score={full_score!r}")
            else:
                if score < -TOL or score > full_score + TOL:
                    errors.append(f"{sname}: score ({score}) 超出合法范围 [0, {full_score}]")

                obj_s = subj.get("objective_score")
                obj_f = subj.get("objective_full")
                sub_s = subj.get("subjective_score")
                sub_f = subj.get("subjective_full")
                if any(v is not None for v in (obj_s, obj_f, sub_s, sub_f)):
                    if not all(_is_num(v) for v in (obj_s, obj_f, sub_s, sub_f)):
                        errors.append(f"{sname}: 客观/主观分数与满分必须成套提供且均为数字")
                    else:
                        if abs((obj_s + sub_s) - score) > TOL:
                            errors.append(
                                f"{sname}: objective_score({obj_s}) + subjective_score({sub_s}) = {obj_s + sub_s} ≠ score({score})"
                            )
                        if abs((obj_f + sub_f) - full_score) > TOL:
                            errors.append(
                                f"{sname}: objective_full({obj_f}) + subjective_full({sub_f}) = {obj_f + sub_f} ≠ full_score({full_score})"
                            )

        # 检查知识点
        kps = subj.get("knowledge_points", [])
        if kps and not isinstance(kps, list):
            errors.append(f"{sname}.knowledge_points 必须是数组")
            kps = []

        kp_total_sum = 0.0
        kp_earned_sum = 0.0
        kp_has_scores = False
        for kidx, kp in enumerate(kps):
            if not isinstance(kp, dict):
                errors.append(f"{sname}.knowledge_points[{kidx}] 必须是对象")
                continue
            topic = kp.get("topic", f"kp[{kidx}]")
            kt = kp.get("total")
            ke = kp.get("earned")

            if kt is not None or ke is not None:
                if _is_num(kt) and kt > 0:
                    kp_has_scores = True
                    if not _is_num(ke):
                        errors.append(f"{sname}·{topic}: 填了 total({kt}) 但 earned({ke!r}) 不是数字")
                    else:
                        if ke < -TOL or ke > kt + TOL:
                            errors.append(f"{sname}·{topic}: earned({ke}) 超出 [0, {kt}]")
                        kp_total_sum += float(kt)
                        kp_earned_sum += float(ke)

        if mode == "exam_suite" and kp_has_scores and _is_num(full_score) and _is_num(score):
            if abs(kp_total_sum - float(full_score)) > TOL:
                msg = f"{sname}: 知识点满分合计 {kp_total_sum:g} ≠ 学科满分 {full_score:g} (差额 {kp_total_sum - full_score:+g})"
                (warnings if kp_overlap_allowed else errors).append(msg)
            if abs(kp_earned_sum - float(score)) > TOL:
                msg = f"{sname}: 知识点得分合计 {kp_earned_sum:g} ≠ 学科得分 {score:g} (差额 {kp_earned_sum - score:+g})"
                (warnings if kp_overlap_allowed else errors).append(msg)

    # 检查 walkthroughs
    walkthroughs = data.get("walkthroughs", [])
    if not isinstance(walkthroughs, list):
        errors.append("walkthroughs 必须是数组")
        walkthroughs = []

    missing_conf = []
    for widx, w in enumerate(walkthroughs):
        if not isinstance(w, dict):
            errors.append(f"walkthroughs[{widx}] 必须是对象")
            continue
        label = w.get("id") or w.get("question_no") or f"walkthroughs[{widx}]"
        wsid = w.get("subject_id")
        if wsid not in subject_ids:
            errors.append(f"walkthrough {label}: subject_id={wsid!r} 未在 subjects 中定义")
        for field in ("id", "question_no", "topic", "key_point", "questions", "diagnosis_html", "solution_html", "approach", "examples"):
            if not w.get(field):
                errors.append(f"walkthrough {label}: 缺少 {field}")
        if not w.get("answers"):
            errors.append(f"walkthrough {label}: 缺少 answers（逐题写明学生答案和正确答案）")

        conf = w.get("diagnosis_confidence")
        if conf is None or conf == "":
            missing_conf.append(str(label))
        elif conf not in VALID_CONFIDENCES:
            errors.append(
                f"walkthrough {label}: diagnosis_confidence={conf!r} 非法，应为 {sorted(VALID_CONFIDENCES)}"
            )

        if conf == "inferred" and "推测" not in str(w.get("diagnosis_html")):
            errors.append(f"walkthrough {label}: 错因属于推测，diagnosis_html 中必须写明“推测”")

        wf = w.get("score_full")
        we = w.get("score_earned")
        if wf is not None:
            if not _is_num(wf) or wf <= 0:
                errors.append(f"walkthrough {label}: score_full({wf!r}) 必须为正数")
            elif not _is_num(we) or we < -TOL or we > wf + TOL:
                errors.append(f"walkthrough {label}: score_earned({we!r}) 超出 [0, {wf}]")

        _check_svg(w.get("diagram_svg"), f"walkthrough[{label}].diagram_svg", warnings)

    if missing_conf:
        warnings.append(
            f"以下 {len(missing_conf)} 道精讲题未声明 diagnosis_confidence（建议补标 verified/direct_observation/inferred）: "
            + "、".join(missing_conf[:8])
        )

    # 每道没拿满分的题都要有讲解，巩固题都要有答案
    for subj in subjects:
        if not isinstance(subj, dict):
            continue
        covered = {str(q) for w in walkthroughs if isinstance(w, dict) and w.get("subject_id") == subj.get("id") for q in w.get("questions") or []}
        known = set()
        for q in subj.get("questions") or []:
            no, status = str(q.get("no")), q.get("status")
            known.add(no)
            if status not in VALID_QUESTION_STATUS:
                errors.append(f"{subj.get('name')} 第 {no} 题: status={status!r} 非法，应为 {sorted(VALID_QUESTION_STATUS)}")
            elif status == "right" and no in covered:
                errors.append(f"{subj.get('name')} 第 {no} 题标为做对，却出现在错题讲解里")
            elif status != "right" and no not in covered:
                errors.append(f"{subj.get('name')} 第 {no} 题没拿满分，但没有错题讲解")
        if known and covered - known:
            errors.append(f"{subj.get('name')}: 错题讲解中的题号 {sorted(covered - known)} 不在 questions 里")
        if mode == "exam_suite" and not known:
            errors.append(f"{subj.get('name')}: 缺少 questions（每道题的对错）")
    for w in walkthroughs:
        if not isinstance(w, dict):
            continue
        label = w.get("id")
        for eidx, e in enumerate(w.get("examples") or [], 1):
            if not e.get("question_html") or not e.get("answer_html"):
                errors.append(f"walkthrough {label}: 第 {eidx} 道巩固题缺少题目或答案")
        for name, limit in MAX_ITEMS.items():
            if len(w.get(name) or []) > limit:
                warnings.append(f"walkthrough {label}: {name} 有 {len(w[name])} 条，建议不超过 {limit} 条")

    # 丢分原因合计应等于总失分
    causes = data.get("loss_causes") or []
    if mode == "exam_suite" and causes:
        lost = sum(c.get("lost_points") or 0 for c in causes)
        total = sum(
            x["full_score"] - x["score"] for x in subjects if isinstance(x, dict) and _is_num(x.get("full_score")) and _is_num(x.get("score"))
        )
        if abs(lost - total) > TOL:
            errors.append(f"loss_causes 失分合计 {lost:g} ≠ 各科总失分 {total:g}")

    # 检查篇幅
    for spath, text in _iter_strings(data):
        limit = MAX_CHARS.get(spath.rsplit(".", 1)[-1])
        if limit and len(text) > limit:
            warnings.append(f"{spath} 有 {len(text)} 字，建议不超过 {limit} 字")
    for key in RETIRED_KEYS:
        if key in data:
            warnings.append(f"{key} 已停用，报告不再显示，请删除")

    # 检查 unreadable_items
    unreadable = data.get("unreadable_items", [])
    if unreadable:
        if not isinstance(unreadable, list):
            errors.append("unreadable_items 必须是数组")
        else:
            for uidx, item in enumerate(unreadable):
                if not isinstance(item, dict):
                    errors.append(f"unreadable_items[{uidx}] 必须是对象")
                    continue
                if not item.get("location") or not item.get("snippet"):
                    errors.append(f"unreadable_items[{uidx}] 缺少必填字段 location 或 snippet")
                utype = item.get("type")
                if utype is not None and utype not in VALID_UNREADABLE_TYPES:
                    warnings.append(
                        f"unreadable_items[{uidx}].type={utype!r} 非标准枚举，建议为 {sorted(VALID_UNREADABLE_TYPES)}"
                    )
            warnings.append(f"报告包含 {len(unreadable)} 处 [无法辨认/存疑] 项，交付时请提醒人工复核。")

    # 检查没有依据的提分承诺
    if (data.get("executive_summary") or {}).get("estimated_quick_gain"):
        warnings.append("executive_summary.estimated_quick_gain 已停用，请删除该字段")
    for spath, text in _iter_strings(data):
        hit = GAIN_PROMISE.search(text)
        if hit and not spath.endswith("estimated_quick_gain"):
            warnings.append(f"{spath}: 疑似没有依据的提分承诺 {hit.group(0)!r}，请改为陈述已失分数或删除")

    # 检查模板占位符残留
    raw_text = json.dumps(data, ensure_ascii=False)
    for ph in PLACEHOLDER_HINTS:
        if ph in raw_text:
            warnings.append(f"检测到疑似未替换的模板占位符: {ph!r}")

    return errors, warnings


def main() -> None:
    parser = argparse.ArgumentParser(description="校验 diagnosis.json 数据一致性与规范性")
    parser.add_argument("input_json", help="待校验的 diagnosis.json 路径")
    args = parser.parse_args()

    path = Path(args.input_json)
    if not path.exists():
        print(f"[ERROR] 文件不存在: {path}", file=sys.stderr)
        sys.exit(2)

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[ERROR] JSON 解析失败: {exc}", file=sys.stderr)
        sys.exit(2)

    errors, warnings = validate(data)

    for w in warnings:
        print(f"[WARN]  {w}")
    for e in errors:
        print(f"[ERROR] {e}", file=sys.stderr)

    if errors:
        print(f"\n[FAIL] 校验未通过: {len(errors)} 个错误, {len(warnings)} 个警告", file=sys.stderr)
        sys.exit(1)

    print(f"[OK] 校验通过: 0 个错误, {len(warnings)} 个警告 ({path})")


if __name__ == "__main__":
    main()
