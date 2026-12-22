#!/usr/bin/env python3
"""
诊断数据一致性校验脚本 (validate_diagnosis.py)
在 render_report.py 渲染 HTML/PDF 之前强制检查 diagnosis.json：
- ERROR（阻断渲染）：必填项缺失、总分/主客观分/考点分/错因失分加不平、
  知识点 status 与得分率矛盾、非法枚举值、越界分数等。
- WARNING（提示不阻断）：SVG XML 语法或 viewBox 缺失、错题精讲缺少
  diagnosis_confidence、存在 unreadable_items 存疑项、残留模板占位符等。
"""

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Tuple


VALID_MODES = {"exam_suite", "mistake_collection"}
VALID_PRIORITIES = {"P0", "P1", "P2"}
VALID_CONFIDENCES = {"verified", "direct_observation", "inferred"}
VALID_STATUSES = {"mastered", "consolidate", "critical"}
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
# “2 周收回 38 分”“直接提分 20+ 分”这类没有数据依据的提分承诺
GAIN_PROMISE = re.compile(r"(收回|抢回|挽回|多拿|提分)[^，。；！\d]{0,8}\d+[^，。；！]{0,8}分|\d+\s*分[^，。；！]{0,6}可收回")


def expected_status_from_rate(rate: float) -> str:
    if rate >= 0.85 - TOL:
        return "mastered"
    if rate >= 0.60 - TOL:
        return "consolidate"
    return "critical"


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
    multi_cause_overlap = bool(meta.get("multi_cause_overlap", False))

    subjects = data.get("subjects")
    if not isinstance(subjects, list) or not subjects:
        errors.append("subjects 字段必须为非空数组")
        subjects = []

    subject_ids = set()
    total_lost_points = 0.0
    has_any_scored_subject = False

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

        _check_svg(subj.get("dependency_graph_svg"), f"subjects[{sname}].dependency_graph_svg", warnings)

        score = subj.get("score")
        full_score = subj.get("full_score")

        estimated = subj.get("score_estimated")
        if estimated is not None and not isinstance(estimated, bool):
            errors.append(f"{sname}: score_estimated 必须是 true/false，当前值: {estimated!r}")
        if re.search("估|推算", str(subj.get("score_type") or "")) and estimated is not True:
            warnings.append(f"{sname}: score_type 表明含估分，但未设 score_estimated: true，封面会把它显示成确定分数")

        if mode == "exam_suite":
            if not _is_num(score) or not _is_num(full_score) or full_score <= 0:
                errors.append(f"exam_suite 模式下 {sname} 必须提供合法 score 与 full_score(>0)，当前 score={score!r}, full_score={full_score!r}")
            else:
                has_any_scored_subject = True
                if score < -TOL or score > full_score + TOL:
                    errors.append(f"{sname}: score ({score}) 超出合法范围 [0, {full_score}]")
                total_lost_points += max(0.0, float(full_score) - float(score))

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
            kstatus = kp.get("status")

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
                        if kstatus is not None:
                            if kstatus not in VALID_STATUSES:
                                errors.append(f"{sname}·{topic}: status({kstatus!r}) 非法，应为 {sorted(VALID_STATUSES)}")
                            else:
                                exp = expected_status_from_rate(float(ke) / float(kt))
                                if kstatus != exp:
                                    errors.append(
                                        f"{sname}·{topic}: status={kstatus!r} 与得分率 {ke}/{kt} ({ke/kt*100:.1f}%) 矛盾，应为 {exp!r}"
                                    )
                elif kstatus is not None and kstatus not in VALID_STATUSES:
                    errors.append(f"{sname}·{topic}: status({kstatus!r}) 非法，应为 {sorted(VALID_STATUSES)}")
            elif kstatus is not None and kstatus not in VALID_STATUSES:
                errors.append(f"{sname}·{topic}: status({kstatus!r}) 非法，应为 {sorted(VALID_STATUSES)}")

        if mode == "exam_suite" and kp_has_scores and _is_num(full_score) and _is_num(score):
            if abs(kp_total_sum - float(full_score)) > TOL:
                msg = f"{sname}: 知识点满分合计 {kp_total_sum:g} ≠ 学科满分 {full_score:g} (差额 {kp_total_sum - full_score:+g})"
                (warnings if kp_overlap_allowed else errors).append(msg)
            if abs(kp_earned_sum - float(score)) > TOL:
                msg = f"{sname}: 知识点得分合计 {kp_earned_sum:g} ≠ 学科得分 {score:g} (差额 {kp_earned_sum - score:+g})"
                (warnings if kp_overlap_allowed else errors).append(msg)

    # 检查错因归因加总
    taxonomy = data.get("error_taxonomy", [])
    if taxonomy:
        if not isinstance(taxonomy, list):
            errors.append("error_taxonomy 必须是数组")
        else:
            has_lost = any(_is_num(x.get("lost_points")) and x.get("lost_points") > 0 for x in taxonomy if isinstance(x, dict))
            if mode == "exam_suite" and has_any_scored_subject and has_lost:
                lost_sum = sum(float(x.get("lost_points") or 0) for x in taxonomy if isinstance(x, dict))
                if abs(lost_sum - total_lost_points) > TOL:
                    msg = (
                        f"error_taxonomy 失分合计 {lost_sum:g} ≠ 各科总失分 {total_lost_points:g} "
                        f"(差额 {lost_sum - total_lost_points:+g})"
                    )
                    (warnings if multi_cause_overlap else errors).append(msg)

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
        prio = w.get("priority")
        if prio not in VALID_PRIORITIES:
            errors.append(f"walkthrough {label}: priority={prio!r} 非法，应为 {sorted(VALID_PRIORITIES)}")

        conf = w.get("diagnosis_confidence")
        if conf is None or conf == "":
            missing_conf.append(str(label))
        elif conf not in VALID_CONFIDENCES:
            errors.append(
                f"walkthrough {label}: diagnosis_confidence={conf!r} 非法，应为 {sorted(VALID_CONFIDENCES)}"
            )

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
        warnings.append("executive_summary.estimated_quick_gain 已停用，封面改为自动汇总 P0 题组失分，请删除该字段")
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
