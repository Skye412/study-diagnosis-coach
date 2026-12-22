#!/usr/bin/env python3
"""
学情报告渲染脚本 (render_report.py)
读取 diagnosis.json，套用 assets/report_template.html 生成离线可用的单文件 HTML。
结构：总览（各科放一起）→ 每科单独一页（能力图、错题、巩固题）→ 巩固题答案。
"""

import argparse
import html
import json
import math
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from validate_diagnosis import validate as validate_diagnosis  # noqa: E402

STATUS_MARK = {"right": "", "partial": "◐", "wrong": "✗"}
LEVEL_NAME = {"wrong": "要重点补", "partial": "还不稳", "right": "掌握了"}
MAX_FOCUS = 3  # 总览里点出失分最多的几组错题
STATUS_NAME = {"right": "做对", "partial": "部分得分", "wrong": "没得分"}
# 科目颜色：文字色、图形色、浅底色
COLORS = {
    "sky": ("#3a6f9b", "#93c4ea", "#eaf4fc"),
    "teal": ("#34736a", "#93d0c6", "#e8f6f3"),
    "violet": ("#6c619f", "#bbb1e2", "#f1effa"),
    "peach": ("#985633", "#f3b995", "#fdf1e8"),
    "rose": ("#97506f", "#e9afc6", "#fcf0f4"),
    "olive": ("#586f33", "#bdd196", "#f2f7e8"),
}
# 模板风格，以及各科依次使用的颜色；版式差异写在 report_template.html
STYLES = {
    "sky": ("sky", "peach", "teal", "violet", "rose", "olive"),
    "sun": ("peach", "teal", "sky", "rose", "olive", "violet"),
    "grass": ("teal", "sky", "olive", "peach", "violet", "rose"),
    "blossom": ("rose", "violet", "sky", "peach", "teal", "olive"),
}


def esc(text: Any) -> str:
    return html.escape("" if text is None else str(text), quote=True)


def _is_scored(data: Dict) -> bool:
    return data.get("mode") != "mistake_collection" and any(s.get("full_score") for s in data.get("subjects", []))


def _lost(w: Dict) -> float:
    return (w["score_full"] - (w.get("score_earned") or 0)) if w.get("score_full") else 0


def _color(data: Dict, subject_id: Any) -> str:
    ids = [s.get("id") for s in data.get("subjects", [])]
    n = ids.index(subject_id) % len(COLORS) + 1 if subject_id in ids else 1
    return f'style="--c:var(--c{n});--f:var(--f{n});--t:var(--t{n})"'


def _palette_css(style: str) -> str:
    return " ".join(
        "--c{0}:{1}; --f{0}:{2}; --t{0}:{3};".format(n, *COLORS[name]) for n, name in enumerate(STYLES[style], 1)
    )


def pick_style(out_dir: Path) -> str:
    """随机选一套风格，避开同目录里最近一份报告用过的。"""
    reports = sorted(out_dir.glob("*.html"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in reports:
        with p.open(encoding="utf-8", errors="ignore") as f:
            used = re.search(r'data-style="(\w+)"', f.read(300))
        if used:
            return random.choice([name for name in STYLES if name != used[1]])
    return random.choice(list(STYLES))


def _bar(rate: float) -> str:
    return f'<div class="bar"><i style="width:{max(0, min(1, rate)) * 100:.0f}%"></i></div>'


def _level(kp: Dict) -> str:
    rate = kp["earned"] / kp["total"]
    return "right" if rate >= 0.85 else "partial" if rate >= 0.6 else "wrong"


def _subject_cards(data: Dict, sid: Any) -> List[Dict]:
    """本科错题，失分多的排前面。"""
    return sorted((w for w in data.get("walkthroughs") or [] if w.get("subject_id") == sid), key=lambda w: -_lost(w))


def _ring(earned: float, full: float, estimated: bool) -> str:
    rate = earned / full * 100
    return f"""<svg class="ring" viewBox="0 0 120 120" role="img" aria-label="总分 {earned:g} / {full:g}">
        <circle cx="60" cy="60" r="51" fill="none" stroke="#fff" stroke-width="10"/>
        <circle cx="60" cy="60" r="51" fill="none" stroke="var(--ring)" stroke-width="10" stroke-linecap="round"
          pathLength="100" stroke-dasharray="{rate:.1f} 100" transform="rotate(-90 60 60)"/>
        <text x="60" y="42" font-size="11">{"总分约" if estimated else "总分"}</text>
        <text x="60" y="70" font-size="29" font-weight="700">{earned:g}</text>
        <text x="60" y="87" font-size="11">满分 {full:g}</text>
      </svg>"""


def _radar(kps: List[Dict]) -> str:
    """知识点掌握雷达图；少于 3 个知识点画不成形，返回空。"""
    n = len(kps)
    if n < 3:
        return ""
    cx, cy, radius = 190, 135, 88

    def at(i: int, rate: float):
        a = -math.pi / 2 + 2 * math.pi * i / n
        return cx + radius * rate * math.cos(a), cy + radius * rate * math.sin(a)

    def ring(rate) -> str:
        return " ".join("{:.1f},{:.1f}".format(*at(i, rate(i))) for i in range(n))

    rates = [k["earned"] / k["total"] for k in kps]
    parts = [f'<polygon points="{ring(lambda _, g=g: g)}" fill="none" stroke="var(--line)"/>' for g in (0.25, 0.5, 0.75, 1)]
    for i, k in enumerate(kps):
        x, y = at(i, 1)
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" stroke="var(--line)"/>')
        lx, ly = at(i, 1.16)
        anchor = "middle" if abs(lx - cx) < 12 else "start" if lx > cx else "end"
        parts.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="12.5" fill="var(--ink)">{esc(k["topic"])}'
            f'<tspan x="{lx:.1f}" dy="15" font-weight="700" fill="var(--c)">{rates[i] * 100:.0f}%</tspan></text>'
        )
    parts.append(f'<polygon points="{ring(lambda i: rates[i])}" fill="var(--f)" fill-opacity=".3" stroke="var(--f)" stroke-width="2.5"/>')
    parts += ['<circle cx="{:.1f}" cy="{:.1f}" r="4" fill="var(--f)"/>'.format(*at(i, rates[i])) for i in range(n)]
    return f'<svg class="radar" viewBox="0 0 380 270" role="img" aria-label="知识点掌握雷达图">{"".join(parts)}</svg>'


def _focus(data: Dict) -> str:
    """失分最多的几组错题，各用一句要点概括。"""
    names = {s.get("id"): s["name"] for s in data.get("subjects", [])}
    top = sorted((w for w in data.get("walkthroughs") or [] if _lost(w)), key=lambda w: -_lost(w))[:MAX_FOCUS]
    rows = "".join(
        f'<a class="focus" href="#{esc(w["id"])}" {_color(data, w.get("subject_id"))}>'
        f'<span><b>{esc(names.get(w.get("subject_id")))} · {esc(w.get("topic"))}</b>{esc(w.get("key_point"))}</span>'
        f'<span class="lost">失 {_lost(w):g} 分</span><span class="btn">看讲解</span></a>'
        for w in top
    )
    return f'<section class="card"><h2>先弄懂这几组</h2>{rows}</section>' if rows else ""


def _question_map(data: Dict) -> str:
    rows = []
    for s in data.get("subjects", []):
        questions = s.get("questions") or []
        if not questions:
            continue
        target = {no: w["id"] for w in reversed(_subject_cards(data, s.get("id"))) for no in w.get("questions") or []}
        cells = []
        for q in questions:
            no, status = str(q["no"]), q["status"]
            inner = f"{esc(no)}<small>{STATUS_MARK[status]}</small>"
            title = f'title="第 {esc(no)} 题 {STATUS_NAME[status]}"'
            if no in target:
                cells.append(f'<a class="cell {status}" href="#{esc(target[no])}" {title}>{inner}</a>')
            else:
                cells.append(f'<span class="cell {status}" {title}>{inner}</span>')
        right = sum(q["status"] == "right" for q in questions)
        rows.append(
            f'<div class="qrow" {_color(data, s.get("id"))}><b>{esc(s["name"])}</b><div class="cells">{"".join(cells)}</div>'
            f'<span class="count">对 {right} / {len(questions)}</span></div>'
        )
    if not rows:
        return ""
    legend = "".join(f'<span class="cell {k}">{STATUS_MARK[k]}</span>{v}' for k, v in STATUS_NAME.items())
    return f'<section class="card"><div class="card-head"><h2>每道题</h2><div class="legend">{legend}</div></div>{"".join(rows)}</section>'


def _knowledge_overview(data: Dict) -> str:
    """整卷按掌握程度分组；零散错题按学科列出错题数。"""
    groups: List[tuple] = []
    points = [(s, k) for s in data.get("subjects", []) for k in s.get("knowledge_points") or []]
    if _is_scored(data):
        points = sorted((p for p in points if p[1].get("total")), key=lambda p: p[1]["earned"] / p[1]["total"])
        for level, name in LEVEL_NAME.items():
            chips = "".join(
                f'<span class="chip" {_color(data, s.get("id"))}>{esc(k["topic"])}</span>' for s, k in points if _level(k) == level
            )
            groups.append((f'data-level="{level}"', name, chips))
    else:
        for s in data.get("subjects", []):
            kps = sorted((k for k in s.get("knowledge_points") or [] if k.get("error_count")), key=lambda k: -k["error_count"])
            chips = "".join(f'<span class="chip">{esc(k["topic"])}　错 {k["error_count"]} 题</span>' for k in kps)
            groups.append((_color(data, s.get("id")), s["name"], chips))
    rows = "".join(f'<div class="qrow topics" {attr}><b>{esc(name)}</b><div class="cells">{chips}</div></div>' for attr, name, chips in groups if chips)
    return f'<section class="card"><h2>知识点</h2>{rows}</section>' if rows else ""


def _loss_chart(data: Dict) -> str:
    causes = data.get("loss_causes") or []
    key, unit = ("lost_points", "分") if _is_scored(data) else ("count", "题")
    causes = sorted((c for c in causes if c.get(key)), key=lambda c: -c[key])
    if not causes:
        return ""
    top = causes[0][key]
    rows = "".join(
        f'<div class="cause"><span>{esc(c["name"])}</span><div class="bar"><i style="width:{c[key] / top * 100:.0f}%"></i></div><b>{c[key]:g} {unit}</b></div>'
        for c in causes
    )
    title = "分丢在哪" if unit == "分" else "错在哪"
    return f'<section class="card"><h2>{title}</h2>{rows}</section>'


def build_overview(data: Dict) -> str:
    meta = data.get("meta", {})
    summary = data.get("executive_summary") or {}
    subjects = data.get("subjects", [])
    scored = _is_scored(data)

    who = " · ".join(esc(meta[k]) for k in ("student_name", "grade_class", "school", "date") if meta.get(k) not in (None, "", "—"))
    cards = []
    for s in subjects:
        split = ""
        if scored:
            about = "约 " if s.get("score_estimated") else ""
            value = f"{about}<strong>{s.get('score') or 0:g}</strong> / {s['full_score']:g}"
            bar = _bar((s.get("score") or 0) / s["full_score"])
            for name, got, full in (
                ("客观题", s.get("objective_score"), s.get("objective_full")),
                ("主观题", s.get("subjective_score"), s.get("subjective_full")),
            ):
                if full:
                    split += f"<span>{name} {got:g}/{full:g}</span>"
        else:
            value, bar = f"错 <strong>{s.get('mistake_count') or 0}</strong> 题", ""
        cards.append(
            f'<div class="subject" {_color(data, s.get("id"))}><div class="subject-head"><b>{esc(s["name"])}</b><span>{value}</span></div>{bar}{f'<div class="split">{split}</div>' if split else ""}</div>'
        )
    ring = ""
    if scored:
        ring = _ring(
            sum(s.get("score") or 0 for s in subjects),
            sum(s.get("full_score") or 0 for s in subjects),
            any(s.get("score_estimated") for s in subjects),
        )
    good = f'<p class="good">{summary["overall_comment"]}</p>' if summary.get("overall_comment") else ""
    note = f'<p class="muted">{esc(meta["score_note"])}</p>' if meta.get("score_note") else ""
    return f"""
    <section class="panel" id="overview">
      <div class="hero">
        <div class="hero-text">
          <h1>{esc(meta.get("title", "学情报告"))}</h1>
          <p class="headline">{esc(summary.get("headline", ""))}</p>
          {good}
        </div>
        {ring}
      </div>
      <div class="subjects">{"".join(cards)}</div>
      {_focus(data)}
      {_question_map(data)}
      {_knowledge_overview(data)}
      {_loss_chart(data)}
      {build_unreadable(data)}
      <p class="muted">{who}</p>
      {note}
    </section>"""


def build_unreadable(data: Dict) -> str:
    items = data.get("unreadable_items") or []
    if not items:
        return ""
    rows = "".join(
        f"<tr><td>{esc(i.get('location'))}</td><td>{esc(i.get('snippet'))}</td><td>{esc(i.get('impact') or '待核对')}</td></tr>"
        for i in items
    )
    return f"""
    <section class="card">
      <h2>请对照原卷核对</h2>
      <table><tr><th>位置</th><th>看不清的地方</th><th>目前的处理</th></tr>{rows}</table>
    </section>"""


def _numbered_examples(subject_cards: List[Dict]) -> List[Dict]:
    """按出现顺序给本科巩固题编号，题目和答案共用同一套编号。"""
    result = []
    for w in subject_cards:
        for e in w.get("examples") or []:
            result.append({"n": len(result) + 1, "walkthrough": w, "example": e})
    return result


def _build_card(w: Dict, examples: List[Dict]) -> str:
    rows = "".join(
        f"<tr><td>{esc(a.get('q'))}</td><td>{a.get('yours') or '未作答'}</td><td>{a.get('correct', '')}</td></tr>"
        for a in w.get("answers") or []
    )
    stem = f'<h4>题目</h4><div>{w["problem_html"]}</div>' if w.get("problem_html") else ""
    diagram = f'<div class="diagram">{w["diagram_svg"]}</div>' if w.get("diagram_svg") else ""
    approach = "".join(f"<li>{esc(x)}</li>" for x in w.get("approach") or [])
    variants = "".join(f"<li>{esc(x)}</li>" for x in w.get("variants") or [])
    sid = esc(w.get("subject_id"))
    tries = "".join(
        f'<div class="try" id="q-{sid}-{e["n"]}"><h5>巩固题 {e["n"]}<small>{esc(e["example"].get("type"))}</small></h5>'
        f'<div>{e["example"].get("question_html", "")}</div><a class="btn" href="#a-{sid}-{e["n"]}">看答案</a></div>'
        for e in examples
    )
    lost = _lost(w)
    return f"""
      <article class="problem" id="{esc(w.get("id"))}">
        <div class="q-head">
          <span class="q-title">{esc(w.get("topic"))}<em>{esc(w.get("question_no"))}</em><small>{esc(w.get("key_point"))}</small></span>
          {f'<span class="lost">失 {lost:g} 分</span>' if lost else ""}
        </div>
        <div class="q-body">
          {stem}
          <table class="answers"><tr><th>题号</th><th>你的答案</th><th>正确答案</th></tr>{rows}</table>
          <h4>为什么错</h4>
          <div>{w.get("diagnosis_html", "")}</div>
          <h4>详解</h4>
          <div class="solution">{w.get("solution_html", "")}</div>
          {diagram}
          <div class="method">
            <div><h4>这类题怎么想</h4><ol>{approach}</ol></div>
            {f'<div><h4>常见变式</h4><ul>{variants}</ul></div>' if variants else ""}
          </div>
          {f'<h4>巩固练习</h4>{tries}' if tries else ""}
        </div>
      </article>"""


def _ability(subject: Dict, scored: bool) -> str:
    if not scored:
        return ""
    kps = [k for k in subject.get("knowledge_points") or [] if k.get("total")]
    if not kps:
        return ""
    bars = "".join(
        f'<div class="weak"><div>{esc(k["topic"])}<span>{k["earned"]:g}/{k["total"]:g}</span></div>{_bar(k["earned"] / k["total"])}</div>'
        for k in sorted(kps, key=lambda k: k["earned"] / k["total"])
    )
    return f'<div class="card ability">{_radar(kps)}<div class="ability-bars">{bars}</div></div>'


def _has_page(data: Dict, subject: Dict) -> bool:
    return bool(_ability(subject, _is_scored(data)) or _subject_cards(data, subject.get("id")))


def build_subjects(data: Dict) -> str:
    panels = []
    scored = _is_scored(data)
    for s in data.get("subjects", []):
        if not _has_page(data, s):
            continue
        cards = _subject_cards(data, s.get("id"))
        numbered = _numbered_examples(cards)
        body = "".join(_build_card(w, [e for e in numbered if e["walkthrough"] is w]) for w in cards)
        panels.append(
            f'<section class="panel" id="s-{esc(s.get("id"))}" {_color(data, s.get("id"))}><h2 class="subject-title">{esc(s["name"])}</h2>'
            f'{_ability(s, scored)}{f"<h3>错题</h3>{body}" if body else ""}</section>'
        )
    return "".join(panels)


def build_answers(data: Dict) -> str:
    groups = []
    for s in data.get("subjects", []):
        sid = esc(s.get("id"))
        items = "".join(
            f'<div class="answer" id="a-{sid}-{e["n"]}"><div class="answer-no"><b>巩固题 {e["n"]}</b>{esc(e["walkthrough"].get("topic"))}</div>'
            f'<div class="answer-text">{e["example"].get("answer_html", "")}</div><a class="btn" href="#q-{sid}-{e["n"]}">看题目</a></div>'
            for e in _numbered_examples(_subject_cards(data, s.get("id")))
        )
        if items:
            groups.append(f'<div class="card" {_color(data, s.get("id"))}><h2>{esc(s["name"])}</h2>{items}</div>')
    if not groups:
        return ""
    return f'<section class="panel" id="answers"><h2 class="subject-title">巩固题答案</h2>{"".join(groups)}</section>'


def build_nav(data: Dict) -> str:
    links = ['<a href="#overview">总览</a>']
    links += [f'<a href="#s-{esc(s.get("id"))}" {_color(data, s.get("id"))}>{esc(s["name"])}</a>' for s in data.get("subjects", []) if _has_page(data, s)]
    if any(w.get("examples") for w in data.get("walkthroughs") or []):
        links.append('<a href="#answers">答案</a>')
    return f'<nav>{"".join(links)}<button type="button" class="btn export">导出 PDF</button></nav>'


def render(json_path: Path, template_path: Path, out_path: Path, skip_validate: bool = False, style: str = ""):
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
    style = style or pick_style(out_path.parent)

    replacements = {
        "{{PAGE_TITLE}}": esc(data.get("meta", {}).get("title", "学情报告")),
        "{{STYLE}}": style,
        "{{PALETTE}}": _palette_css(style),
        "{{NAV}}": build_nav(data),
        "{{OVERVIEW}}": build_overview(data),
        "{{SUBJECTS}}": build_subjects(data),
        "{{ANSWERS}}": build_answers(data),
    }

    html_out = tpl
    for k, v in replacements.items():
        html_out = html_out.replace(k, v)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_out, encoding="utf-8")
    print(f"[OK] Rendered interactive HTML report -> {out_path} ({len(html_out):,} chars, style: {style})")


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
    parser.add_argument("--style", choices=list(STYLES), default="", help="指定模板风格；默认自动换一套")
    args = parser.parse_args()
    render(Path(args.input_json), Path(args.template), Path(args.output), skip_validate=args.no_validate, style=args.style)


if __name__ == "__main__":
    main()
