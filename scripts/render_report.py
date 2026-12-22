#!/usr/bin/env python3
"""
学习诊断与可视化提分指导报告渲染引擎 (render_report.py)
读取结构化 diagnosis.json，默认先调用 validate_diagnosis.py 校验一致性，
再自动生成高精度纯内联 SVG 统计图表，渲染为完全离线可用的单文件交互式 HTML 报告。
"""

import argparse
import html
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from validate_diagnosis import validate as validate_diagnosis  # noqa: E402


FONT_FAMILY = "'PingFang SC','Microsoft YaHei','Segoe UI',sans-serif"


def esc(text: Any) -> str:
    return html.escape("" if text is None else str(text), quote=True)


def _is_scored_mode(subjects: List[Dict], mode: str) -> bool:
    return mode != "mistake_collection" and any((s.get("full_score") or 0) > 0 for s in subjects)


def render_subject_bar_svg(subjects: List[Dict], mode: str) -> str:
    """绘制各科得分率（含客观/主观拆分）水平对比图，或散装错题模式的错题数对比图。"""
    if not subjects:
        return ""

    if not _is_scored_mode(subjects, mode):
        max_cnt = max(max((s.get("mistake_count") or 0) for s in subjects), 1)
        row_h = 48
        h = 46 + len(subjects) * row_h + 16
        w = 540
        parts = [
            f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="{FONT_FAMILY}">',
            f'<text x="14" y="24" font-size="13" font-weight="700" fill="#1e293b">各学科错题数量分布</text>',
        ]
        for i, s in enumerate(subjects):
            y = 46 + i * row_h
            cnt = s.get("mistake_count") or 0
            bar_w = int((cnt / max_cnt) * 320) if cnt > 0 else 0
            color = s.get("color", "#2563eb")
            parts.append(f'<text x="14" y="{y + 20}" font-size="13" font-weight="700" fill="#0f172a">{esc(s["name"])}</text>')
            parts.append(f'<rect x="92" y="{y + 6}" width="330" height="22" rx="6" fill="#f1f5f9"/>')
            if bar_w > 0:
                parts.append(f'<rect x="92" y="{y + 6}" width="{max(bar_w, 8)}" height="22" rx="6" fill="{esc(color)}" fill-opacity="0.88"/>')
            parts.append(f'<text x="{92 + max(bar_w, 8) + 10}" y="{y + 21}" font-size="13" font-weight="700" fill="#0f172a">{cnt} 题</text>')
        parts.append("</svg>")
        return "\n".join(parts)

    # 整卷模式：各科总得分率 + 客观/主观细分条
    w = 540
    row_h = 74
    top_pad = 36
    h = top_pad + len(subjects) * row_h + 26
    x0 = 78
    bar_max = 350

    parts = [
        f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="{FONT_FAMILY}">',
        f'<line x1="{x0 + bar_max * 0.6:.1f}" y1="22" x2="{x0 + bar_max * 0.6:.1f}" y2="{h - 22}" stroke="#f59e0b" stroke-dasharray="4 3" stroke-width="1.2"/>',
        f'<text x="{x0 + bar_max * 0.6:.1f}" y="15" text-anchor="middle" font-size="10.5" font-weight="600" fill="#d97706">60% 及格线</text>',
        f'<line x1="{x0 + bar_max * 0.8:.1f}" y1="22" x2="{x0 + bar_max * 0.8:.1f}" y2="{h - 22}" stroke="#10b981" stroke-dasharray="4 3" stroke-width="1.2"/>',
        f'<text x="{x0 + bar_max * 0.8:.1f}" y="15" text-anchor="middle" font-size="10.5" font-weight="600" fill="#059669">80% 优良线</text>',
    ]

    for i, s in enumerate(subjects):
        y = top_pad + i * row_h
        score = s.get("score") or 0
        full = s.get("full_score") or 0
        pct = (score / full) if full > 0 else 0
        color = s.get("color", "#2563eb")

        obj_s = s.get("objective_score") or 0
        obj_f = s.get("objective_full") or 0
        sub_s = s.get("subjective_score") or 0
        sub_f = s.get("subjective_full") or 0
        obj_pct = (obj_s / obj_f) if obj_f > 0 else 0
        sub_pct = (sub_s / sub_f) if sub_f > 0 else 0

        parts.append(f'<text x="12" y="{y + 20}" font-size="14" font-weight="800" fill="#0f172a">{esc(s["name"])}</text>')
        parts.append(f'<text x="12" y="{y + 38}" font-size="11" fill="#64748b">{score}/{full}分</text>')

        parts.append(f'<rect x="{x0}" y="{y + 4}" width="{bar_max}" height="20" rx="6" fill="#f1f5f9"/>')
        bw = max(6, bar_max * pct) if pct > 0 else 0
        if bw > 0:
            parts.append(f'<rect x="{x0}" y="{y + 4}" width="{bw:.1f}" height="20" rx="6" fill="{esc(color)}"/>')
        parts.append(f'<text x="{x0 + bar_max + 10}" y="{y + 19}" font-size="13.5" font-weight="800" fill="{esc(color)}">{pct * 100:.1f}%</text>')

        sub_y = y + 32
        if obj_f > 0 and sub_f > 0:
            half_w = 148
            parts.append(f'<text x="{x0}" y="{sub_y + 10}" font-size="10.5" fill="#475569">客观 {obj_s}/{obj_f} ({obj_pct*100:.0f}%)</text>')
            parts.append(f'<rect x="{x0}" y="{sub_y + 15}" width="{half_w}" height="6" rx="3" fill="#e2e8f0"/>')
            parts.append(f'<rect x="{x0}" y="{sub_y + 15}" width="{half_w * obj_pct:.1f}" height="6" rx="3" fill="#0ea5e9"/>')
            sx = x0 + half_w + 34
            sub_col = "#10b981" if sub_pct >= 0.75 else ("#f59e0b" if sub_pct >= 0.55 else "#ef4444")
            parts.append(f'<text x="{sx}" y="{sub_y + 10}" font-size="10.5" fill="#475569">主观 {sub_s}/{sub_f} ({sub_pct*100:.0f}%)</text>')
            parts.append(f'<rect x="{sx}" y="{sub_y + 15}" width="{half_w}" height="6" rx="3" fill="#e2e8f0"/>')
            parts.append(f'<rect x="{sx}" y="{sub_y + 15}" width="{half_w * sub_pct:.1f}" height="6" rx="3" fill="{sub_col}"/>')

    parts.append(f'<text x="{x0}" y="{h - 4}" font-size="10.5" fill="#94a3b8">注：主条表示整卷得分率，下方细分条对比客观题与主观题掌握落差</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def render_mistake_frequency_svg(subjects: List[Dict]) -> str:
    """散装错题模式专用：按真实 error_count 绘制高频薄弱考点水平条形图，绝不编造假掌握率。"""
    items: List[Dict[str, Any]] = []
    for s in subjects:
        color = s.get("color", "#2563eb")
        for kp in s.get("knowledge_points", []):
            cnt = kp.get("error_count") or 0
            if cnt > 0:
                items.append(
                    {
                        "label": f"{s['name']}·{kp.get('topic', '')}",
                        "count": cnt,
                        "color": color,
                    }
                )
    if not items:
        return ""

    items.sort(key=lambda x: x["count"], reverse=True)
    items = items[:8]
    max_cnt = max(x["count"] for x in items) or 1

    w = 540
    row_h = 34
    h = 40 + len(items) * row_h + 18
    lx = 198
    bar_max = 262

    parts = [
        f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="{FONT_FAMILY}">',
        '<text x="12" y="20" font-size="11.5" font-weight="700" fill="#475569">仅统计错题出现频次（无整卷分母，不计算假得分率）</text>',
    ]
    for i, it in enumerate(items):
        y = 38 + i * row_h
        lbl = it["label"]
        if len(lbl) > 13:
            lbl = lbl[:12] + "…"
        bw = max(8, (it["count"] / max_cnt) * bar_max)
        parts.append(f'<text x="{lx - 10}" y="{y + 16}" text-anchor="end" font-size="12" font-weight="700" fill="#1e293b">{esc(lbl)}</text>')
        parts.append(f'<rect x="{lx}" y="{y + 4}" width="{bar_max}" height="18" rx="5" fill="#f1f5f9"/>')
        parts.append(f'<rect x="{lx}" y="{y + 4}" width="{bw:.1f}" height="18" rx="5" fill="{esc(it["color"])}" fill-opacity="0.88"/>')
        parts.append(f'<text x="{lx + bw + 8}" y="{y + 17}" font-size="12" font-weight="700" fill="#0f172a">{it["count"]} 题</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def render_radar_or_freq_svg(subjects: List[Dict], mode: str) -> Tuple[str, str, str]:
    """
    返回 (svg_html, card_title, card_subtitle)。
    整卷模式：绘制核心知识板块掌握度雷达图（绝不填充假 50%）；
    散装错题模式或无分值数据时：切换为高频薄弱考点错题分布水平条形图。
    """
    if not _is_scored_mode(subjects, mode):
        svg = render_mistake_frequency_svg(subjects)
        return (
            svg,
            "高频薄弱考点分布",
            "按错题出现频次排序，优先攻克高频集中考点（无假百分比）",
        )

    axes: List[Dict[str, Any]] = []
    for s in subjects:
        for kp in s.get("knowledge_points", []):
            tot = kp.get("total") or 0
            if tot > 0:
                axes.append(
                    {
                        "label": f"{s['name']}·{kp['topic'][:6]}",
                        "rate": (kp.get("earned") or 0) / tot,
                        "total": tot,
                    }
                )
    if len(axes) > 6:
        chosen = []
        for s in subjects:
            kps = [kp for kp in s.get("knowledge_points", []) if (kp.get("total") or 0) > 0]
            kps.sort(key=lambda x: x.get("total", 0), reverse=True)
            for kp in kps[:2]:
                chosen.append(
                    {
                        "label": f"{s['name']}·{kp['topic'][:6]}",
                        "rate": (kp.get("earned") or 0) / kp["total"],
                        "total": kp["total"],
                    }
                )
        axes = chosen[:6]

    if len(axes) < 3:
        # 仅使用真实存在 full_score > 0 的学科，绝不编造假 50%
        axes = [
            {
                "label": s["name"],
                "rate": (s.get("score") or 0) / s["full_score"],
            }
            for s in subjects
            if (s.get("full_score") or 0) > 0
        ]

    n = len(axes)
    if n < 3:
        return ("", "", "")

    w, h = 540, 315
    cx, cy, r_max = 270, 146, 84
    parts = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="{FONT_FAMILY}">']

    for lvl in [0.25, 0.5, 0.75, 1.0]:
        pts = []
        for i in range(n):
            ang = -math.pi / 2 + 2 * math.pi * i / n
            pts.append(f"{cx + r_max * lvl * math.cos(ang):.1f},{cy + r_max * lvl * math.sin(ang):.1f}")
        stroke = "#cbd5e1" if lvl < 1.0 else "#94a3b8"
        parts.append(f'<polygon points="{" ".join(pts)}" fill="none" stroke="{stroke}" stroke-width="1"/>')
        parts.append(f'<text x="{cx + 4}" y="{cy - r_max * lvl + 4:.1f}" font-size="9.5" fill="#94a3b8">{int(lvl*100)}%</text>')

    ref_pts = []
    for i in range(n):
        ang = -math.pi / 2 + 2 * math.pi * i / n
        ref_pts.append(f"{cx + r_max * 0.8 * math.cos(ang):.1f},{cy + r_max * 0.8 * math.sin(ang):.1f}")
    parts.append(f'<polygon points="{" ".join(ref_pts)}" fill="none" stroke="#10b981" stroke-dasharray="4 3" stroke-width="1.2"/>')

    data_pts = []
    dot_nodes = []
    for i, ax in enumerate(axes):
        ang = -math.pi / 2 + 2 * math.pi * i / n
        ex = cx + r_max * math.cos(ang)
        ey = cy + r_max * math.sin(ang)
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="#e2e8f0" stroke-width="1"/>')

        rate = max(0.0, min(1.0, ax["rate"]))
        dx = cx + r_max * rate * math.cos(ang)
        dy = cy + r_max * rate * math.sin(ang)
        data_pts.append(f"{dx:.1f},{dy:.1f}")
        dot_col = "#059669" if rate >= 0.8 else ("#d97706" if rate >= 0.55 else "#dc2626")
        dot_nodes.append((dx, dy, dot_col, f"{rate*100:.0f}%"))

        lx = cx + (r_max + 22) * math.cos(ang)
        ly = cy + (r_max + 20) * math.sin(ang)
        anchor = "middle"
        if math.cos(ang) > 0.25:
            anchor = "start"
            lx += 6
        elif math.cos(ang) < -0.25:
            anchor = "end"
            lx -= 6
        if math.sin(ang) < -0.7:
            ly = cy - r_max - 24
        elif math.sin(ang) > 0.7:
            ly = cy + r_max + 18
        parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="11.5" font-weight="700" fill="#1e293b">{esc(ax["label"])}</text>')
        parts.append(f'<text x="{lx:.1f}" y="{ly + 14:.1f}" text-anchor="{anchor}" font-size="10.5" font-weight="700" fill="{dot_col}">{rate*100:.0f}%</text>')

    parts.append(f'<polygon points="{" ".join(data_pts)}" fill="#2563eb" fill-opacity="0.2" stroke="#2563eb" stroke-width="2.2"/>')
    for dx, dy, col, _ in dot_nodes:
        parts.append(f'<circle cx="{dx:.1f}" cy="{dy:.1f}" r="4.2" fill="{col}" stroke="#fff" stroke-width="1.5"/>')

    parts.append('<rect x="128" y="294" width="12" height="8" rx="2" fill="#2563eb" fill-opacity="0.35" stroke="#2563eb"/>')
    parts.append('<text x="146" y="302" font-size="10.5" fill="#475569">当前核心模块掌握率</text>')
    parts.append('<line x1="286" y1="298" x2="306" y2="298" stroke="#10b981" stroke-dasharray="4 3" stroke-width="1.5"/>')
    parts.append('<text x="312" y="302" font-size="10.5" fill="#059669">80% 优良目标线</text>')
    parts.append("</svg>")
    return (
        "\n".join(parts),
        "核心知识板块掌握度雷达图",
        "绿色虚线为 80% 优良基准线，凹陷处即核心提分靶点",
    )


def render_error_donut_and_pareto_svg(taxonomy: List[Dict]) -> Tuple[str, bool]:
    """绘制失分/错因归因环形图 + 帕累托条形组合图。返回 (svg, has_points)。"""
    if not taxonomy:
        return ("", False)
    has_points = any((x.get("lost_points") or 0) > 0 for x in taxonomy)
    metric_key = "lost_points" if has_points else "count"
    items = sorted(taxonomy, key=lambda x: (x.get(metric_key) or 0), reverse=True)
    total = sum((x.get(metric_key) or 0) for x in items) or 1

    w, h = 1040, max(240, 44 + len(items) * 38)
    parts = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="{FONT_FAMILY}">']

    cx, cy, r_out, r_in = 148, h / 2, 86, 52
    start_ang = -math.pi / 2
    for item in items:
        val = item.get(metric_key) or 0
        if val <= 0:
            continue
        sweep = 2 * math.pi * (val / total)
        end_ang = start_ang + sweep
        large_arc = 1 if sweep > math.pi else 0
        x1, y1 = cx + r_out * math.cos(start_ang), cy + r_out * math.sin(start_ang)
        x2, y2 = cx + r_out * math.cos(end_ang), cy + r_out * math.sin(end_ang)
        xi1, yi1 = cx + r_in * math.cos(end_ang), cy + r_in * math.sin(end_ang)
        xi2, yi2 = cx + r_in * math.cos(start_ang), cy + r_in * math.sin(start_ang)
        d = (
            f"M {x1:.2f} {y1:.2f} A {r_out} {r_out} 0 {large_arc} 1 {x2:.2f} {y2:.2f} "
            f"L {xi1:.2f} {yi1:.2f} A {r_in} {r_in} 0 {large_arc} 0 {xi2:.2f} {yi2:.2f} Z"
        )
        col = item.get("color", "#2563eb")
        parts.append(f'<path d="{d}" fill="{esc(col)}" stroke="#fff" stroke-width="1.8"/>')
        start_ang = end_ang

    center_label = "累计失分归因(分)" if has_points else "累计错因归因(次)"
    parts.append(f'<text x="{cx}" y="{cy - 4}" text-anchor="middle" font-size="22" font-weight="800" fill="#0f172a">{total:g}</text>')
    parts.append(f'<text x="{cx}" y="{cy + 16}" text-anchor="middle" font-size="11.5" fill="#64748b">{center_label}</text>')

    rx = 305
    max_val = max((x.get(metric_key) or 0) for x in items) or 1
    bar_w_max = 460
    cum = 0
    for idx, item in enumerate(items):
        y = 30 + idx * 38
        val = item.get(metric_key) or 0
        cnt = item.get("count") or 0
        cum += val
        pct = val / total * 100
        cum_pct = cum / total * 100
        bw = max(6, (val / max_val) * bar_w_max) if val > 0 else 0
        col = item.get("color", "#2563eb")

        parts.append(f'<circle cx="{rx}" cy="{y + 11}" r="5" fill="{esc(col)}"/>')
        parts.append(f'<text x="{rx + 14}" y="{y + 15}" font-size="13" font-weight="700" fill="#0f172a">{esc(item["name"])}</text>')
        bx = rx + 185
        parts.append(f'<rect x="{bx}" y="{y + 1}" width="{bar_w_max}" height="20" rx="5" fill="#f1f5f9"/>')
        if bw > 0:
            parts.append(f'<rect x="{bx}" y="{y + 1}" width="{bw:.1f}" height="20" rx="5" fill="{esc(col)}" fill-opacity="0.88"/>')

        if has_points:
            label_txt = f"-{val:g}分 ({pct:.1f}%) · {cnt}处"
        else:
            label_txt = f"{val:g}次 ({pct:.1f}%)"
        parts.append(
            f'<text x="{bx + bar_w_max + 12}" y="{y + 15}" font-size="12.5" font-weight="700" fill="#1e293b">{label_txt}</text>'
        )
        if bw > 76:
            parts.append(
                f'<text x="{bx + bw - 8:.1f}" y="{y + 15}" text-anchor="end" font-size="10.5" font-weight="600" fill="#fff">累计 {cum_pct:.0f}%</text>'
            )

    parts.append("</svg>")
    return ("\n".join(parts), has_points)


def build_hero(data: Dict) -> str:
    meta = data.get("meta", {})
    subjects = data.get("subjects", [])
    mode = data.get("mode", "exam_suite")

    kpi_cards = []
    if _is_scored_mode(subjects, mode):
        tot_score = sum((s.get("score") or 0) for s in subjects)
        tot_full = sum((s.get("full_score") or 0) for s in subjects) or 1
        tot_pct = tot_score / tot_full * 100
        approx = "约 " if any(s.get("score_estimated") for s in subjects) else ""
        kpi_cards.append(
            f'''<div class="kpi-card" style="--accent:#1d4ed8;">
              <div class="kpi-label">综合总分 / 得分率</div>
              <div class="kpi-value">{approx}{tot_score:g} <small>/ {tot_full:g} 分</small></div>
              <div class="kpi-sub">整体得分率 <strong>{tot_pct:.1f}%</strong> · 共 {len(subjects)} 科</div>
            </div>'''
        )
        for s in subjects:
            sc = s.get("score") or 0
            fl = s.get("full_score") or 0
            pct = (sc / fl * 100) if fl > 0 else 0
            s_approx = "约 " if s.get("score_estimated") else ""
            kpi_cards.append(
                f'''<div class="kpi-card" style="--accent:{esc(s.get('color', '#2563eb'))};">
                  <div class="kpi-label">{esc(s['name'])} · {esc(s.get('score_type', '得分'))}</div>
                  <div class="kpi-value">{s_approx}{sc:g} <small>/ {fl:g} 分</small></div>
                  <div class="kpi-sub">得分率 <strong>{pct:.1f}%</strong> · 失分题 {s.get('mistake_count', 0)} 道</div>
                </div>'''
            )
    else:
        tot_err = sum((s.get("mistake_count") or 0) for s in subjects)
        kpi_cards.append(
            f'''<div class="kpi-card" style="--accent:#dc2626;">
              <div class="kpi-label">本次收录错题总数</div>
              <div class="kpi-value">{tot_err} <small>道</small></div>
              <div class="kpi-sub">涵盖 {len(subjects)} 个学科专题（无整卷分母）</div>
            </div>'''
        )
        for s in subjects:
            kpi_cards.append(
                f'''<div class="kpi-card" style="--accent:{esc(s.get('color', '#2563eb'))};">
                  <div class="kpi-label">{esc(s['name'])} · 错题分布</div>
                  <div class="kpi-value">{s.get('mistake_count', 0)} <small>道</small></div>
                  <div class="kpi-sub">考点 {len(s.get('knowledge_points', []))} 项</div>
                </div>'''
            )

    unreadable_cnt = len(data.get("unreadable_items") or [])
    if unreadable_cnt > 0:
        kpi_cards.append(
            f'''<div class="kpi-card" style="--accent:#d97706;">
              <div class="kpi-label">待人工复核存疑项</div>
              <div class="kpi-value" style="color:#d97706;">{unreadable_cnt} <small>处</small></div>
              <div class="kpi-sub">字迹模糊/涂卡难辨/缺页已标记</div>
            </div>'''
        )

    # 只陈述 P0 题组已发生的失分，由数据直接汇总，不展示手填的提分承诺
    p0_items = [
        w for w in data.get("walkthroughs") or []
        if w.get("priority") == "P0" and w.get("score_full")
    ]
    p0_lost = sum(w["score_full"] - (w.get("score_earned") or 0) for w in p0_items)
    if p0_lost > 0:
        kpi_cards.append(
            f'''<div class="kpi-card" style="--accent:#059669;">
              <div class="kpi-label">P0 题组合计失分</div>
              <div class="kpi-value" style="color:#059669;">{p0_lost:g} <small>分</small></div>
              <div class="kpi-sub">共 {len(p0_items)} 组，优先攻克</div>
            </div>'''
        )

    score_note_html = (
        f'<div class="score-note">📌 <strong>评分与验算说明：</strong>{esc(meta["score_note"])}</div>'
        if meta.get("score_note")
        else ""
    )

    return f'''
    <header class="hero">
      <div class="hero-top">
        <div>
          <span class="hero-badge">STUDY DIAGNOSIS REPORT · 深度学情诊断与提分指导</span>
          <h1>{esc(meta.get("title", "个性化学习诊断与提分指导报告"))}</h1>
          <p class="hero-sub">{esc(meta.get("subtitle", ""))}</p>
        </div>
        <div class="student-meta">
          <span>学生姓名：</span><strong>{esc(meta.get("student_name", "—"))}</strong>
          <span>年级班级：</span><strong>{esc(meta.get("grade_class", "—"))}</strong>
          <span>所在学校：</span><strong>{esc(meta.get("school", "—"))}</strong>
          <span>评估日期：</span><strong>{esc(meta.get("date", "—"))}</strong>
        </div>
      </div>
      <div class="kpi-grid">{"".join(kpi_cards)}</div>
      {score_note_html}
    </header>'''


def build_unreadable_section(data: Dict) -> str:
    items = data.get("unreadable_items") or []
    if not items:
        return ""
    type_labels = {
        "blurred_handwriting": "字迹模糊",
        "faded_omr": "涂卡难辨",
        "cropped_text": "题干/选项截断",
        "missing_page": "缺页/遮挡",
    }
    rows = []
    for it in items:
        tlabel = type_labels.get(it.get("type", ""), it.get("type") or "存疑")
        crop_info = f'<br/><span style="font-size:11.5px;color:#64748b;">参考图：{esc(it["crop_ref"])}</span>' if it.get("crop_ref") else ""
        rows.append(
            f'''<tr>
              <td style="font-weight:700;white-space:nowrap;">{esc(it.get("location", "—"))}</td>
              <td style="white-space:nowrap;"><span class="badge badge-conf-inferred">{esc(tlabel)}</span></td>
              <td>{esc(it.get("snippet", ""))}{crop_info}</td>
              <td>{esc(it.get("impact", "待人工核对原卷后确认"))}</td>
            </tr>'''
        )
    return f'''
    <section class="unreadable-banner" id="sec-unreadable">
      <div class="unreadable-head">
        <h3>⚠️ 待人工复核清单（共 {len(items)} 处无法辨认或存在存疑）</h3>
        <span>遵循“存疑不硬猜”原则：以下内容未强行臆测，请对照原卷人工确认</span>
      </div>
      <table class="unreadable-table">
        <thead>
          <tr><th style="width:16%;">位置</th><th style="width:15%;">存疑类型</th><th style="width:41%;">模糊/缺失现象描述</th><th style="width:28%;">当前处理方式</th></tr>
        </thead>
        <tbody>{"".join(rows)}</tbody>
      </table>
    </section>'''


def build_overview_section(data: Dict) -> str:
    es = data.get("executive_summary", {})
    subjects = data.get("subjects", [])
    mode = data.get("mode", "exam_suite")
    scored = _is_scored_mode(subjects, mode)

    hl_html = []
    icon_map = {"strength": "🟢", "quick_win": "⚡", "risk": "🔴"}
    for hl in es.get("highlights", []):
        t = hl.get("type", "strength")
        hl_html.append(
            f'''<div class="highlight-box {esc(t)}">
              <h4>{icon_map.get(t, "📌")} {esc(hl.get("title", ""))}</h4>
              <p>{hl.get("detail", "")}</p>
            </div>'''
        )

    bar_svg = render_subject_bar_svg(subjects, mode)
    right_svg, right_title, right_sub = render_radar_or_freq_svg(subjects, mode)

    left_title = "各科得分表现与客观/主观结构" if scored else "各科错题数量对比"
    left_sub = "识别“客观稳、主观崩”还是“基础概念断层”" if scored else "直观查看本次错题集中在哪些学科"

    if right_svg:
        charts_html = f'''
        <div class="grid-2" style="margin-bottom:16px;">
          <div class="card chart-card">
            <h3>{esc(left_title)}</h3>
            <p class="chart-sub">{esc(left_sub)}</p>
            <div class="svg-wrap">{bar_svg}</div>
          </div>
          <div class="card chart-card">
            <h3>{esc(right_title)}</h3>
            <p class="chart-sub">{esc(right_sub)}</p>
            <div class="svg-wrap">{right_svg}</div>
          </div>
        </div>'''
    else:
        charts_html = f'''
        <div class="grid-single" style="margin-bottom:16px;">
          <div class="card chart-card">
            <h3>{esc(left_title)}</h3>
            <p class="chart-sub">{esc(left_sub)}</p>
            <div class="svg-wrap">{bar_svg}</div>
          </div>
        </div>'''

    subj_cards = []
    for s in subjects:
        sc_text = f"{'约 ' if s.get('score_estimated') else ''}{s.get('score')}/{s.get('full_score')} 分" if (s.get("full_score") or 0) > 0 else f"{s.get('mistake_count', 0)} 道错题"
        str_items = "".join(f"<li><strong>优势：</strong>{x}</li>" for x in s.get("strengths", []))
        wk_items = "".join(f"<li><strong>短板：</strong>{x}</li>" for x in s.get("weaknesses", []))
        subj_cards.append(
            f'''<div class="subj-summary-card" style="--subj-color:{esc(s.get('color', '#2563eb'))};">
              <div class="subj-summary-head">
                <h4>{esc(s["name"])}</h4>
                <span class="subj-score-pill" style="color:{esc(s.get('color', '#2563eb'))};">{esc(sc_text)}</span>
              </div>
              <div style="font-size:13px;color:#334155;">{s.get("summary", "")}</div>
              <ul class="mini-list">{str_items}{wk_items}</ul>
            </div>'''
        )

    sec_title = "全局学情诊断与能力雷达" if scored else "全局错题画像与分布概览"
    return f'''
    <section class="section" id="sec-overview">
      <div class="section-header">
        <h2 class="section-title"><span class="section-num">01</span>{sec_title}</h2>
        <span class="section-desc">横向定位优势基石、最快提分抓手与短板风险</span>
      </div>
      <div class="headline-banner">
        <h3>核心诊断结论：{esc(es.get("headline", ""))}</h3>
        <p>{es.get("overall_comment", "")}</p>
      </div>
      <div class="grid-3" style="margin-bottom:16px;">{"".join(hl_html)}</div>
      {charts_html}
      <div class="grid-3">{"".join(subj_cards)}</div>
    </section>'''


def build_knowledge_section(data: Dict) -> str:
    subjects = data.get("subjects", [])
    blocks = []
    for s in subjects:
        kps = s.get("knowledge_points", [])
        has_any_total = any((kp.get("total") or 0) > 0 for kp in kps)
        max_err = max(((kp.get("error_count") or 0) for kp in kps), default=1) or 1

        cells = []
        for kp in kps:
            tot = kp.get("total") or 0
            earned = kp.get("earned") or 0
            status = kp.get("status")

            if tot > 0:
                rate = earned / tot * 100
                if not status:
                    status = "mastered" if rate >= 85 else ("consolidate" if rate >= 60 else "critical")
                rate_label = f"{rate:.0f}% ({earned:g}/{tot:g}分)"
                bar_pct = min(100.0, max(4.0, rate))
            else:
                err_cnt = kp.get("error_count") or 0
                rate_label = f"错 {err_cnt} 题" if err_cnt > 0 else "无错题记录"
                bar_pct = (err_cnt / max_err * 100.0) if err_cnt > 0 else 0.0
                if not status:
                    if err_cnt == 0:
                        status = "freq-neutral"
                    elif err_cnt >= 3 and err_cnt >= max_err * 0.7:
                        status = "critical"
                    elif err_cnt >= max_err * 0.6 and max_err >= 2:
                        status = "consolidate"
                    else:
                        status = "freq-neutral"

            q_list = "、".join(f"Q{q}" for q in kp.get("questions", []))
            cells.append(
                f'''<div class="kp-cell {esc(status)}">
                  <div class="kp-top">
                    <div>
                      <div class="kp-name">{esc(kp.get("topic", ""))}</div>
                      <div class="kp-mod">{esc(kp.get("module", ""))}</div>
                    </div>
                    <span class="kp-rate">{esc(rate_label)}</span>
                  </div>
                  <div class="kp-bar-track"><div class="kp-bar-fill" style="width:{bar_pct:.1f}%"></div></div>
                  <div class="kp-meta"><strong>涉及题号：</strong>{esc(q_list)}<br/>{kp.get("note", "")}</div>
                </div>'''
            )

        legend_txt = (
            "绿 ≥85% 掌握 · 黄 60–84% 巩固 · 红 &lt;60% 紧急修补"
            if has_any_total
            else "无分值模式：按错题频次高亮（非整卷得分率）"
        )
        dep_svg = s.get("dependency_graph_svg", "")
        dep_html = (
            f'''<div class="dep-graph-box">
              <div class="dep-graph-label">🔗 {esc(s["name"])}核心知识依赖与失分传导图谱（绿=掌握 / 黄=待巩固 / 红=关键断点）</div>
              <div class="svg-wrap">{dep_svg}</div>
            </div>'''
            if dep_svg
            else ""
        )
        blocks.append(
            f'''<div class="kp-subject-block">
              <div class="kp-subject-title" style="color:{esc(s.get('color', '#1e3a8a'))};">
                <span>◆ {esc(s["name"])}知识点{"掌握热力矩阵" if has_any_total else "错题频次分布"}</span>
                <span style="font-size:12px;font-weight:500;color:#64748b;">{legend_txt}</span>
              </div>
              <div class="kp-grid">{"".join(cells)}</div>
              {dep_html}
            </div>'''
        )

    return f'''
    <section class="section" id="sec-knowledge">
      <div class="section-header">
        <h2 class="section-title"><span class="section-num">02</span>知识点热力矩阵与知识图谱</h2>
        <span class="section-desc">整卷模式展示得分率，散装错题模式展示真实错题频次</span>
      </div>
      <div class="card">{"".join(blocks)}</div>
    </section>'''


def build_error_section(data: Dict) -> str:
    taxonomy = data.get("error_taxonomy", [])
    svg, has_points = render_error_donut_and_pareto_svg(taxonomy)
    metric_key = "lost_points" if has_points else "count"
    total = sum((x.get(metric_key) or 0) for x in taxonomy) or 1

    rows = []
    for item in sorted(taxonomy, key=lambda x: (x.get(metric_key) or 0), reverse=True):
        exs = "；".join(item.get("typical_examples", []))
        if has_points:
            impact_html = f'-{item.get("lost_points") or 0:g} 分（{item.get("count") or 0} 处）'
        else:
            cnt = item.get("count") or 0
            pct = cnt / total * 100
            impact_html = f'{cnt} 次（占 {pct:.1f}%）'
        rows.append(
            f'''<tr>
              <td><span class="dot" style="background:{esc(item.get('color', '#2563eb'))};"></span><strong>{esc(item.get("name", ""))}</strong></td>
              <td style="font-weight:700;color:{"#dc2626" if has_points else "#334155"};">{impact_html}</td>
              <td>{exs}</td>
              <td>{item.get("remedy", "")}</td>
            </tr>'''
        )

    col_title = "失分影响" if has_points else "出现频次"
    return f'''
    <section class="section" id="sec-errors">
      <div class="section-header">
        <h2 class="section-title"><span class="section-num">03</span>错因深度画像（帕累托归因）</h2>
        <span class="section-desc">告别笼统“粗心”，按二八法则锁定最核心的失分/出错病灶</span>
      </div>
      <div class="card">
        <div class="svg-wrap">{svg}</div>
        <table class="taxonomy-table">
          <thead>
            <tr>
              <th style="width:19%;">错因类型</th>
              <th style="width:15%;">{col_title}</th>
              <th style="width:34%;">典型案例</th>
              <th style="width:32%;">针对性根治方法</th>
            </tr>
          </thead>
          <tbody>{"".join(rows)}</tbody>
        </table>
      </div>
    </section>'''


def build_walkthrough_section(data: Dict) -> str:
    subjects = data.get("subjects", [])
    walkthroughs = data.get("walkthroughs", [])

    subj_btns = ['<button class="filter-btn active" data-filter-subj="all" type="button">全部学科</button>']
    for s in subjects:
        subj_btns.append(
            f'<button class="filter-btn" data-filter-subj="{esc(s["id"])}" type="button">{esc(s["name"])}</button>'
        )

    prio_btns = [
        '<button class="filter-btn active" data-filter-prio="all" type="button">全部优先级</button>',
        '<button class="filter-btn" data-filter-prio="P0" type="button">P0 紧急抢分</button>',
        '<button class="filter-btn" data-filter-prio="P1" type="button">P1 重点突破</button>',
        '<button class="filter-btn" data-filter-prio="P2" type="button">P2 拔高冲刺</button>',
    ]

    conf_meta = {
        "verified": ("badge-conf-verified", "✓ 错因已反推验证"),
        "direct_observation": ("badge-conf-direct", "📌 客观直接观测"),
        "inferred": ("badge-conf-inferred", "⚠ 错因属推测（待确认）"),
    }

    cards = []
    for w in walkthroughs:
        prio = w.get("priority", "P1")
        prio_cls = f"badge-{prio.lower()}"
        tags_html = "".join(f'<span class="badge badge-tag">{esc(t)}</span>' for t in w.get("knowledge_tags", []))
        conf = w.get("diagnosis_confidence", "")
        conf_html = ""
        if conf in conf_meta:
            ccls, clabel = conf_meta[conf]
            conf_html = f'<span class="badge {ccls}">{clabel}</span>'

        back_calc_html = (
            f'<div class="back-calc-note"><strong>🧪 反推验算依据：</strong>{esc(w["back_calc_note"])}</div>'
            if w.get("back_calc_note")
            else ""
        )

        if w.get("score_full"):
            earned = w.get("score_earned") or 0
            full = w.get("score_full")
            lost = full - earned
            score_str = f"得分 {earned:g}/{full:g}（失 {lost:g} 分）"
        else:
            score_str = f"错因：{w.get('error_type', '')}"

        diagram_html = ""
        if w.get("diagram_svg"):
            diagram_html = f'''
            <div class="diagram-box">
              <div class="svg-wrap">{w["diagram_svg"]}</div>
              <div class="diagram-caption">📐 {esc(w.get("diagram_caption", "学科原理图解"))}</div>
            </div>'''

        model_html = ""
        mc = w.get("model_card")
        if mc:
            steps_li = "".join(f"<li>{st}</li>" for st in mc.get("steps", []))
            mnem = f'<div class="mnemonic">💡 口诀：{esc(mc["mnemonic"])}</div>' if mc.get("mnemonic") else ""
            model_html = f'''
            <div class="model-box">
              <div class="model-title">🧠 升维提炼 · {esc(mc.get("title", "核心解题模型"))}</div>
              <ol class="model-steps">{steps_li}</ol>
              {mnem}
            </div>'''

        cards.append(
            f'''<article class="problem-card" data-subject="{esc(w.get('subject_id', ''))}" data-priority="{esc(prio)}">
              <div class="problem-head">
                <div class="problem-head-left">
                  <span class="badge {esc(prio_cls)}">{esc(prio)}</span>
                  <span class="badge badge-subj">{esc(w.get("subject_name", ""))}</span>
                  <span class="problem-qno">{esc(w.get("question_no", ""))}</span>
                  {conf_html}
                  {tags_html}
                </div>
                <span class="problem-score">{esc(score_str)}</span>
              </div>
              <div class="problem-body">
                <div class="problem-stem"><strong class="label">【原题还原】</strong>{w.get("problem_html", "")}</div>
                <div class="diag-grid">
                  <div class="panel-student">
                    <div class="panel-title">🔍 学生作答还原与错因诊脉（{esc(w.get("error_type", ""))}）</div>
                    <div class="panel-content">
                      <p><strong>作答还原：</strong>{w.get("student_answer_html", "")}</p>
                      <hr class="panel-divider"/>
                      <p><strong>错因剖析：</strong>{w.get("diagnosis_html", "")}</p>
                      {back_calc_html}
                    </div>
                  </div>
                  <div class="panel-solution">
                    <div class="panel-title">✅ 满分规范解析（含关键采分点）</div>
                    <div class="panel-content">{w.get("solution_html", "")}</div>
                  </div>
                </div>
                {diagram_html}
                {model_html}
              </div>
            </article>'''
        )

    return f'''
    <section class="section" id="sec-walkthrough">
      <div class="section-header">
        <h2 class="section-title"><span class="section-num">04</span>高价值错题精讲、原理图解与思维模型</h2>
        <span class="section-desc">按提分 ROI（P0 → P1 → P2）排序 · 共 <strong id="visibleProblemCount">{len(walkthroughs)}</strong> 题精讲</span>
      </div>
      <div class="filter-bar no-print">
        <span class="filter-label">学科筛选：</span>{"".join(subj_btns)}
        <span class="filter-sep"></span>
        <span class="filter-label">优先级：</span>{"".join(prio_btns)}
      </div>
      {"".join(cards)}
    </section>'''


def build_cheatsheet_section(data: Dict) -> str:
    sheets = data.get("cheatsheets", [])
    if not sheets:
        return ""
    blocks = []
    for sh in sheets:
        inner = []
        for c in sh.get("cards", []):
            inner.append(f'<div class="cheat-card-title">▸ {esc(c.get("heading", ""))}</div>')
            ctype = c.get("type", "compare_table")
            if ctype == "compare_table":
                ths = "".join(f"<th>{esc(h)}</th>" for h in c.get("headers", []))
                trs = []
                for row in c.get("rows", []):
                    tds = "".join(f"<td>{cell}</td>" for cell in row)
                    trs.append(f"<tr>{tds}</tr>")
                inner.append(f'<table class="compare-table"><thead><tr>{ths}</tr></thead><tbody>{"".join(trs)}</tbody></table>')
            elif ctype == "formula_list":
                items = []
                for it in c.get("items", []):
                    items.append(
                        f'''<div class="formula-item">
                          <div class="formula-item-label">{esc(it.get("label", ""))}</div>
                          <div class="formula-item-eq">{it.get("formula", "")}</div>
                          <div class="formula-item-tip">⚠️ {it.get("tip", "")}</div>
                        </div>'''
                    )
                inner.append(f'<div class="formula-grid">{"".join(items)}</div>')
        blocks.append(
            f'''<div class="cheat-subject">
              <div class="cheat-head">
                <h3>📑 {esc(sh.get("subject_name", ""))} · {esc(sh.get("title", ""))}</h3>
                <span>{esc(sh.get("subtitle", ""))}</span>
              </div>
              {"".join(inner)}
            </div>'''
        )

    return f'''
    <section class="section" id="sec-cheatsheet">
      <div class="section-header">
        <h2 class="section-title"><span class="section-num">05</span>易错知识点速查与考前避坑卡</h2>
        <span class="section-desc">高度浓缩本次暴露的认知盲区与规范红线，可直接打印贴书桌背诵</span>
      </div>
      {"".join(blocks)}
    </section>'''


def build_practice_section(data: Dict) -> str:
    items = data.get("practice_set", [])
    if not items:
        return ""
    cards = []
    for idx, p in enumerate(items, start=1):
        cards.append(
            f'''<div class="practice-card">
              <div class="practice-head">
                <div>
                  <span class="badge badge-subj">{esc(p.get("subject_name", ""))}</span>
                  <span class="badge badge-tag">{esc(p.get("difficulty", "精准变式"))}</span>
                  <strong style="margin-left:6px;font-size:14.5px;">变式 {idx}</strong>
                </div>
                <span style="font-size:12px;color:#64748b;">🎯 靶向：{esc(p.get("target_weakness", ""))}</span>
              </div>
              <div class="practice-q">{p.get("question_html", "")}</div>
              <div class="practice-hint">💡 破题提示：{p.get("hint", "")}</div>
              <details class="ans-box">
                <summary>点击查看参考答案与规范解析</summary>
                <div class="ans-body">{p.get("answer_html", "")}</div>
              </details>
            </div>'''
        )

    return f'''
    <section class="section" id="sec-practice">
      <div class="section-header">
        <h2 class="section-title"><span class="section-num">06</span>举一反三 · 定制靶向变式巩固训练</h2>
        <span class="section-desc">每一道变式均精准对靶本次失分模型，建议先遮盖解析独立演练</span>
      </div>
      {"".join(cards)}
    </section>'''


def build_plan_section(data: Dict) -> str:
    plan = data.get("study_plan", {})
    if not plan:
        return ""
    strat_cards = []
    for st in plan.get("exam_strategy", []):
        strat_cards.append(
            f'''<div class="strategy-item">
              <h4>🧭 {esc(st.get("title", ""))}</h4>
              <p>{st.get("detail", "")}</p>
            </div>'''
        )
    phase_cards = []
    for ph in plan.get("phases", []):
        trs = []
        for t in ph.get("tasks", []):
            trs.append(
                f'''<tr>
                  <td style="font-weight:700;white-space:nowrap;">{esc(t.get("day", ""))}</td>
                  <td style="white-space:nowrap;"><span class="badge badge-subj">{esc(t.get("subject", ""))}</span></td>
                  <td>{t.get("action", "")}</td>
                  <td style="color:#047857;font-weight:600;">{esc(t.get("metric", ""))}</td>
                </tr>'''
            )
        phase_cards.append(
            f'''<div class="phase-card">
              <div class="phase-head">
                <h4>{esc(ph.get("phase", ""))}</h4>
                <span>阶段目标：{esc(ph.get("goal", ""))}</span>
              </div>
              <table class="plan-table">
                <thead>
                  <tr><th style="width:12%;">时间</th><th style="width:10%;">学科</th><th style="width:52%;">具体可执行动作（每日 25–35 分钟）</th><th style="width:26%;">过关验收标准</th></tr>
                </thead>
                <tbody>{"".join(trs)}</tbody>
              </table>
            </div>'''
        )

    return f'''
    <section class="section" id="sec-plan">
      <div class="section-header">
        <h2 class="section-title"><span class="section-num">07</span>{esc(plan.get("duration", "分阶段提分行动计划"))}与考场策略</h2>
        <span class="section-desc">可执行、可验收的闭环提分路径</span>
      </div>
      <div class="strategy-grid">{"".join(strat_cards)}</div>
      {"".join(phase_cards)}
    </section>'''


def render(json_path: Path, template_path: Path, out_path: Path, skip_validate: bool = False):
    data = json.loads(json_path.read_text(encoding="utf-8"))

    if not skip_validate:
        errors, warnings = validate_diagnosis(data)
        for w in warnings:
            print(f"[WARN]  {w}", file=sys.stderr)
        if errors:
            for e in errors:
                print(f"[ERROR] {e}", file=sys.stderr)
            print(f"[FAIL] 渲染已中止：{len(errors)} 个数据校验错误（如需强制跳过请加 --no-validate）", file=sys.stderr)
            sys.exit(1)

    tpl = template_path.read_text(encoding="utf-8")

    replacements = {
        "{{PAGE_TITLE}}": esc(data.get("meta", {}).get("title", "学情诊断与提分指导报告")),
        "{{HERO_HTML}}": build_hero(data),
        "{{UNREADABLE_SECTION}}": build_unreadable_section(data),
        "{{OVERVIEW_SECTION}}": build_overview_section(data),
        "{{KNOWLEDGE_SECTION}}": build_knowledge_section(data),
        "{{ERROR_SECTION}}": build_error_section(data),
        "{{WALKTHROUGH_SECTION}}": build_walkthrough_section(data),
        "{{CHEATSHEET_SECTION}}": build_cheatsheet_section(data),
        "{{PRACTICE_SECTION}}": build_practice_section(data),
        "{{PLAN_SECTION}}": build_plan_section(data),
    }

    html_out = tpl
    for k, v in replacements.items():
        html_out = html_out.replace(k, v)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_out, encoding="utf-8")
    print(f"[OK] Rendered interactive HTML report -> {out_path} ({len(html_out):,} chars)")


def main():
    parser = argparse.ArgumentParser(description="将 diagnosis.json 渲染为离线交互式 HTML 指导报告")
    parser.add_argument("input_json", help="结构化诊断 JSON 文件路径")
    parser.add_argument("-o", "--output", required=True, help="输出 HTML 文件路径")
    parser.add_argument(
        "--template",
        default=str(SCRIPT_DIR.parent / "assets" / "report_template.html"),
        help="HTML 模板文件路径",
    )
    parser.add_argument(
        "--no-validate",
        action="store_true",
        help="跳过渲染前的 validate_diagnosis 数据一致性校验",
    )
    args = parser.parse_args()
    render(Path(args.input_json), Path(args.template), Path(args.output), skip_validate=args.no_validate)


if __name__ == "__main__":
    main()
