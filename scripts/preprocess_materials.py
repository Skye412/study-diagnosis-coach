#!/usr/bin/env python3
"""
通用学习资料预处理脚本 (preprocess_materials.py)
支持输入: PDF (扫描版/文本版/混合版), 图片 (PNG/JPG/WEBP), DOCX, TXT/MD, 或包含上述文件的目录。
核心能力:
1. 智能识别 PDF 页面类型 (扫描图像 vs 可提取文本)，对扫描页优先无损提取原图或高 DPI 渲染。
2. 自动裁去扫描大片白边，根据纵横比与竖向栏缝特征自动识别 1/2/3 栏并高清切片（含三栏答题卡自动检测）。
3. 支持对单/多 PDF 及任意照片执行归一化局部放大裁剪 (--crop)，格式支持:
   - 'page:x1,y1,x2,y2[:label]'（仅单 PDF 或单图片时可用）
   - 'file.pdf#page:x1,y1,x2,y2[:label]'（多 PDF 指定文件与页码）
   - 'photo.jpg:x1,y1,x2,y2[:label]'（指定照片局部放大）
   参数非法或目标未匹配时明确报错，绝不静默忽略。
4. 解析 Word (.docx) 中的文本、表格、OMML 原生公式对象（转为可读 LaTeX 风格 $...$）并提取嵌入图片/OLE 媒体提醒。
5. 输出结构化 manifest.json，方便 Agent 规划审题顺序。
"""

import argparse
import json
import sys
import zipfile
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def _require_core_deps():
    missing = []
    try:
        import fitz  # noqa: F401
    except ImportError:
        missing.append("PyMuPDF")
    try:
        from PIL import Image, ImageOps  # noqa: F401
    except ImportError:
        missing.append("Pillow")
    if missing:
        req = Path(__file__).resolve().parent.parent / "requirements.txt"
        print(
            f"[ERROR] 缺少必要 Python 依赖: {', '.join(missing)}。\n"
            f"请先执行: pip install -r \"{req}\"",
            file=sys.stderr,
        )
        sys.exit(2)


_require_core_deps()

import fitz  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
VECTOR_MEDIA_EXTS = {".wmf", ".emf"}
TEXT_EXTS = {".txt", ".md", ".markdown"}

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
V_NS = "urn:schemas-microsoft-com:vml"
W = f"{{{W_NS}}}"
M = f"{{{M_NS}}}"
R = f"{{{R_NS}}}"
A = f"{{{A_NS}}}"
V = f"{{{V_NS}}}"


def parse_page_columns(spec: Optional[str]) -> Dict[int, int]:
    """解析类似 '1-10:2,11-12:3' 的分栏覆盖规则 (1-based 页码)。"""
    result: Dict[int, int] = {}
    if not spec:
        return result
    for part in spec.split(","):
        part = part.strip()
        if not part or ":" not in part:
            continue
        range_str, col_str = part.split(":", 1)
        cols = int(col_str.strip())
        if "-" in range_str:
            a, b = range_str.split("-", 1)
            for p in range(int(a.strip()), int(b.strip()) + 1):
                result[p] = cols
        else:
            result[int(range_str.strip())] = cols
    return result


def auto_crop_whitespace(img: Image.Image, threshold: int = 248, margin_px: int = 12) -> Image.Image:
    """裁去纯白/近纯白外边距（如扫描件嵌在竖版 A4/Letter 页里的上下大片白边）。"""
    gray = img.convert("L")
    w, h = gray.size
    scale = min(1.0, 1200.0 / max(w, h))
    small = gray.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)
    mask = small.point(lambda p: 255 if p < threshold else 0)
    bbox = mask.getbbox()
    if not bbox:
        return img
    x0, y0, x1, y1 = bbox
    inv = 1.0 / scale
    rx0 = max(0, int(x0 * inv) - margin_px)
    ry0 = max(0, int(y0 * inv) - margin_px)
    rx1 = min(w, int(x1 * inv) + margin_px)
    ry1 = min(h, int(y1 * inv) + margin_px)
    if (rx1 - rx0) < w * 0.2 or (ry1 - ry0) < h * 0.2:
        return img
    return img.crop((rx0, ry0, rx1, ry1))


def resize_max_side(img: Image.Image, max_side: int) -> Image.Image:
    w, h = img.size
    longest = max(w, h)
    if longest <= max_side:
        return img
    ratio = max_side / float(longest)
    return img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)


def _column_ink_profile(img: Image.Image) -> List[float]:
    """计算图像中部区域每列的自适应墨水比例（兼容灰暗扫描纸与纯白底）。"""
    w, h = img.size
    nw = 600
    nh = max(100, int(h * nw / float(max(1, w))))
    gray = img.convert("L").resize((nw, nh), Image.BILINEAR)
    y0, y1 = int(nh * 0.16), int(nh * 0.88)
    px = gray.load()
    # 取 85 分位亮度估计纸张背景色，避免整页阴影影响阈值
    samples = [px[x, y] for y in range(y0, y1, 4) for x in range(0, nw, 4)]
    samples.sort()
    bg = samples[int(len(samples) * 0.85)] if samples else 245
    thr = max(60, bg - 35)
    denom = float(max(1, y1 - y0))
    return [sum(1 for y in range(y0, y1) if px[x, y] < thr) / denom for x in range(nw)]


def _band_gutter_stats(col_ink: List[float], left: float, right: float, low_thr: float = 0.035) -> Tuple[float, int]:
    nw = len(col_ink)
    xa, xb = int(nw * left), int(nw * right)
    seg = col_ink[xa:xb]
    if len(seg) < 3:
        return (1.0, 0)
    min_sm = min(sum(seg[i : i + 3]) / 3.0 for i in range(len(seg) - 2))
    run = best = 0
    for v in seg:
        if v < low_thr:
            run += 1
            if run > best:
                best = run
        else:
            run = 0
    return (min_sm, best)


def infer_columns(img: Image.Image, mode: str) -> int:
    """
    自动判断分栏数 (1/2/3):
    - 竖版或接近正方形 (aspect < 1.18): 1 栏;
    - 宽幅页: 检测 1/3 (0.28~0.39) 与 2/3 (0.61~0.72) 两处是否同时存在清晰栏缝，
      且中栏 (0.42~0.58) 确实包含内容前景，避免把双栏扫描页误判成三栏。
    """
    if mode in ("1", "2", "3"):
        return int(mode)
    w, h = img.size
    aspect = w / float(max(1, h))
    if aspect < 1.18:
        return 1

    col_ink = _column_ink_profile(img)
    nw = len(col_ink)
    b1_min, b1_run = _band_gutter_stats(col_ink, 0.28, 0.39)
    b2_min, b2_run = _band_gutter_stats(col_ink, 0.61, 0.72)
    mid_seg = col_ink[int(nw * 0.42) : int(nw * 0.58)]
    mid_has_content = max(mid_seg) >= 0.08 if mid_seg else False
    left_has_content = max(col_ink[int(nw * 0.05) : int(nw * 0.27)]) >= 0.08
    right_has_content = max(col_ink[int(nw * 0.73) : int(nw * 0.95)]) >= 0.08

    if (
        b1_min <= 0.015
        and b2_min <= 0.015
        and b1_run >= 8
        and b2_run >= 8
        and left_has_content
        and mid_has_content
        and right_has_content
    ):
        return 3
    return 2


def split_columns(img: Image.Image, cols: int, overlap_ratio: float = 0.025) -> List[Image.Image]:
    if cols <= 1:
        return [img]
    w, h = img.size
    step = w / float(cols)
    overlap = int(w * overlap_ratio)
    slices: List[Image.Image] = []
    for i in range(cols):
        x0 = max(0, int(round(i * step)) - (overlap if i > 0 else 0))
        x1 = min(w, int(round((i + 1) * step)) + (overlap if i < cols - 1 else 0))
        slices.append(img.crop((x0, 0, x1, h)))
    return slices


def extract_pdf_page_image(doc: fitz.Document, page: fitz.Page, dpi: int) -> Image.Image:
    """
    如果是单图纯扫描页，直接无损提取嵌入原图（避免二次重采样与留白浪费）；
    否则按指定 DPI 渲染整页并裁白边。
    """
    txt = page.get_text().strip()
    imgs = page.get_images(full=True)
    if len(txt) < 30 and len(imgs) == 1:
        xref = imgs[0][0]
        base = doc.extract_image(xref)
        raw_img = Image.open(BytesIO(base["image"]))
        raw_img = ImageOps.exif_transpose(raw_img).convert("RGB")
        if page.rotation:
            raw_img = raw_img.rotate(-page.rotation, expand=True)
        return auto_crop_whitespace(raw_img)

    pix = page.get_pixmap(dpi=dpi)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    return auto_crop_whitespace(img)


def process_pdf(
    pdf_path: Path,
    out_dir: Path,
    dpi: int,
    max_side: int,
    col_mode: str,
    page_col_overrides: Dict[int, int],
) -> Dict:
    doc = fitz.open(str(pdf_path))
    full_dir = out_dir / "full_pages"
    slice_dir = out_dir / "slices"
    text_dir = out_dir / "extracted_text"
    full_dir.mkdir(parents=True, exist_ok=True)
    slice_dir.mkdir(parents=True, exist_ok=True)
    text_dir.mkdir(parents=True, exist_ok=True)

    pages_meta = []
    all_text_chunks = []

    for idx, page in enumerate(doc):
        page_num = idx + 1
        text = page.get_text("text").strip()
        is_scanned = len(text) < 50

        if text:
            all_text_chunks.append(f"=== Page {page_num} ===\n{text}")

        img = extract_pdf_page_image(doc, page, dpi=dpi)
        full_img = resize_max_side(img, max_side=max(max_side, 1800))
        full_path = full_dir / f"{pdf_path.stem}_p{page_num:02d}.jpg"
        full_img.save(full_path, quality=92)

        cols = page_col_overrides.get(page_num, infer_columns(img, col_mode))
        slice_paths = []
        if cols > 1:
            slices = split_columns(img, cols=cols)
            for c_idx, sl in enumerate(slices, start=1):
                sl_resized = resize_max_side(sl, max_side=max_side)
                sl_path = slice_dir / f"{pdf_path.stem}_p{page_num:02d}_c{c_idx}of{cols}.jpg"
                sl_resized.save(sl_path, quality=93)
                slice_paths.append(str(sl_path))
        else:
            sl_resized = resize_max_side(img, max_side=max_side)
            sl_path = slice_dir / f"{pdf_path.stem}_p{page_num:02d}_c1of1.jpg"
            sl_resized.save(sl_path, quality=93)
            slice_paths.append(str(sl_path))

        pages_meta.append(
            {
                "page": page_num,
                "is_scanned": is_scanned,
                "text_length": len(text),
                "orig_size": [img.width, img.height],
                "columns": cols,
                "full_image": str(full_path),
                "slices": slice_paths,
            }
        )

    text_file = None
    if all_text_chunks:
        text_path = text_dir / f"{pdf_path.stem}.txt"
        text_path.write_text("\n\n".join(all_text_chunks), encoding="utf-8")
        text_file = str(text_path)

    return {
        "source": str(pdf_path),
        "type": "pdf",
        "page_count": len(doc),
        "text_file": text_file,
        "pages": pages_meta,
    }


def _load_clean_image(img_path: Path) -> Image.Image:
    img = Image.open(img_path)
    img = ImageOps.exif_transpose(img).convert("RGB")
    return auto_crop_whitespace(img)


def process_image(
    img_path: Path, out_dir: Path, max_side: int, col_mode: str
) -> Dict:
    slice_dir = out_dir / "slices"
    slice_dir.mkdir(parents=True, exist_ok=True)
    img = _load_clean_image(img_path)
    cols = infer_columns(img, col_mode)
    slice_paths = []
    for c_idx, sl in enumerate(split_columns(img, cols=cols), start=1):
        sl_resized = resize_max_side(sl, max_side=max_side)
        sl_path = slice_dir / f"{img_path.stem}_c{c_idx}of{cols}.jpg"
        sl_resized.save(sl_path, quality=93)
        slice_paths.append(str(sl_path))
    return {
        "source": str(img_path),
        "type": "image",
        "orig_size": [img.width, img.height],
        "columns": cols,
        "slices": slice_paths,
    }


# ---------------------------------------------------------------------------
# Word (.docx) 文本 + 表格 + OMML 公式对象 + 嵌入媒体/OLE 提取
# ---------------------------------------------------------------------------
def _omml_child_text(parent: ET.Element, tag_local: str) -> str:
    el = parent.find(f"{M}{tag_local}")
    return omml_to_text(el) if el is not None else ""


def omml_to_text(node: ET.Element) -> str:
    """将常见 OOXML Math (OMML) 节点递归转换为可读的 LaTeX 风格表达式。"""
    tag = node.tag
    if tag == f"{M}t":
        return node.text or ""
    if tag == f"{M}f":
        num = _omml_child_text(node, "num")
        den = _omml_child_text(node, "den")
        return f"\\frac{{{num}}}{{{den}}}"
    if tag == f"{M}sSup":
        e = _omml_child_text(node, "e")
        sup = _omml_child_text(node, "sup")
        return f"{e}^{{{sup}}}"
    if tag == f"{M}sSub":
        e = _omml_child_text(node, "e")
        sub = _omml_child_text(node, "sub")
        return f"{e}_{{{sub}}}"
    if tag == f"{M}sSubSup":
        e = _omml_child_text(node, "e")
        sub = _omml_child_text(node, "sub")
        sup = _omml_child_text(node, "sup")
        return f"{e}_{{{sub}}}^{{{sup}}}"
    if tag == f"{M}rad":
        deg = _omml_child_text(node, "deg")
        e = _omml_child_text(node, "e")
        return f"\\sqrt[{deg}]{{{e}}}" if deg.strip() else f"\\sqrt{{{e}}}"
    if tag == f"{M}nary":
        pr = node.find(f"{M}naryPr")
        chr_el = pr.find(f"{M}chr") if pr is not None else None
        op = chr_el.attrib.get(f"{M}val", "∑") if chr_el is not None else "∑"
        sub = _omml_child_text(node, "sub")
        sup = _omml_child_text(node, "sup")
        e = _omml_child_text(node, "e")
        parts = op
        if sub:
            parts += f"_{{{sub}}}"
        if sup:
            parts += f"^{{{sup}}}"
        return f"{parts} {e}".strip()
    if tag == f"{M}d":
        pr = node.find(f"{M}dPr")
        beg = "("
        end = ")"
        if pr is not None:
            b_el = pr.find(f"{M}begChr")
            e_el = pr.find(f"{M}endChr")
            if b_el is not None:
                beg = b_el.attrib.get(f"{M}val", beg)
            if e_el is not None:
                end = e_el.attrib.get(f"{M}val", end)
        inner = ",".join(omml_to_text(c) for c in node.findall(f"{M}e"))
        return f"{beg}{inner}{end}"
    if tag == f"{M}m":
        rows = []
        for mr in node.findall(f"{M}mr"):
            cells = [omml_to_text(mc) for mc in mr.findall(f"{M}e")]
            rows.append(" & ".join(cells))
        return "[" + "; ".join(rows) + "]"
    if tag in (f"{M}acc", f"{M}bar"):
        e = _omml_child_text(node, "e")
        return f"\\bar{{{e}}}" if tag == f"{M}bar" else e
    if tag == f"{M}r":
        return "".join(omml_to_text(c) for c in node if c.tag == f"{M}t")
    if tag in (f"{M}oMathPr", f"{M}fPr", f"{M}sSupPr", f"{M}sSubPr", f"{M}sSubSupPr", f"{M}radPr", f"{M}dPr", f"{M}naryPr", f"{M}ctrlPr"):
        return ""
    return "".join(omml_to_text(c) for c in node)


def _extract_paragraph_with_math(p_el: ET.Element, rels: Dict[str, str]) -> Tuple[str, int, List[str]]:
    """按 XML 顺序提取段落文本、OMML 公式 ($...$) 与嵌入图片/OLE 对象占位标记。"""
    parts: List[str] = []
    formula_count = 0
    media_refs: List[str] = []

    def walk_run(r_el: ET.Element):
        for child in r_el:
            if child.tag == f"{W}t":
                if child.text:
                    parts.append(child.text)
            elif child.tag == f"{W}tab":
                parts.append("\t")
            elif child.tag == f"{W}br":
                parts.append("\n")
            elif child.tag in (f"{W}drawing", f"{W}pict", f"{W}object"):
                # 提取嵌入图片或 OLE MathType 对象引用
                found = False
                for blip in child.iter(f"{A}blip"):
                    rid = blip.attrib.get(f"{R}embed") or blip.attrib.get(f"{R}link")
                    if rid and rid in rels:
                        name = Path(rels[rid]).name
                        media_refs.append(name)
                        parts.append(f"[EmbeddedMedia:{name}]")
                        found = True
                for imgdata in child.iter(f"{V}imagedata"):
                    rid = imgdata.attrib.get(f"{R}id")
                    if rid and rid in rels:
                        name = Path(rels[rid]).name
                        media_refs.append(name)
                        parts.append(f"[EmbeddedOLE:{name}]")
                        found = True
                if not found and child.tag == f"{W}object":
                    parts.append("[EmbeddedOLEObject]")

    for child in p_el:
        if child.tag == f"{W}r":
            walk_run(child)
        elif child.tag == f"{M}oMath":
            expr = omml_to_text(child).strip()
            if expr:
                parts.append(f"${expr}$")
                formula_count += 1
        elif child.tag == f"{M}oMathPara":
            for om in child.findall(f"{M}oMath"):
                expr = omml_to_text(om).strip()
                if expr:
                    parts.append(f" $${expr}$$ ")
                    formula_count += 1
        elif child.tag == f"{W}hyperlink":
            for hr in child.findall(f"{W}r"):
                walk_run(hr)

    return "".join(parts).strip(), formula_count, media_refs


def process_docx(docx_path: Path, out_dir: Path) -> Dict:
    text_dir = out_dir / "extracted_text"
    media_dir = out_dir / "docx_media" / docx_path.stem
    text_dir.mkdir(parents=True, exist_ok=True)

    lines: List[str] = []
    omml_count = 0
    extracted_imgs: List[str] = []
    vector_media: List[str] = []
    rels: Dict[str, str] = {}

    with zipfile.ZipFile(str(docx_path), "r") as zf:
        names = set(zf.namelist())
        if "word/_rels/document.xml.rels" in names:
            rels_root = ET.fromstring(zf.read("word/_rels/document.xml.rels"))
            for rel in rels_root:
                rid = rel.attrib.get("Id")
                target = rel.attrib.get("Target")
                if rid and target:
                    rels[rid] = target

        if "word/document.xml" in names:
            root = ET.fromstring(zf.read("word/document.xml"))
            body = root.find(f"{W}body")
            if body is not None:
                for child in body:
                    if child.tag == f"{W}p":
                        txt, fc, _ = _extract_paragraph_with_math(child, rels)
                        omml_count += fc
                        if txt:
                            lines.append(txt)
                    elif child.tag == f"{W}tbl":
                        lines.append("\n[Table]")
                        for tr in child.findall(f"{W}tr"):
                            row_cells = []
                            for tc in tr.findall(f"{W}tc"):
                                c_parts = []
                                for p in tc.findall(f"{W}p"):
                                    ptxt, fc, _ = _extract_paragraph_with_math(p, rels)
                                    omml_count += fc
                                    if ptxt:
                                        c_parts.append(ptxt)
                                row_cells.append(" ".join(c_parts))
                            lines.append(" | ".join(row_cells))

        for name in sorted(names):
            if name.startswith("word/media/"):
                ext = Path(name).suffix.lower()
                if ext in IMAGE_EXTS or ext in VECTOR_MEDIA_EXTS:
                    media_dir.mkdir(parents=True, exist_ok=True)
                    target = media_dir / Path(name).name
                    target.write_bytes(zf.read(name))
                    extracted_imgs.append(str(target))
                    if ext in VECTOR_MEDIA_EXTS:
                        vector_media.append(str(target))

    text_path = text_dir / f"{docx_path.stem}.txt"
    text_path.write_text("\n".join(lines), encoding="utf-8")

    if vector_media:
        print(
            f"[WARN] DOCX '{docx_path.name}' 含 {len(vector_media)} 个 WMF/EMF 矢量或 MathType OLE 公式对象，"
            f"已提取至 {media_dir}，请人工/视觉核对（必要时先另存为 PDF）。",
            file=sys.stderr,
        )

    return {
        "source": str(docx_path),
        "type": "docx",
        "text_file": str(text_path),
        "omml_formula_count": omml_count,
        "embedded_images": extracted_imgs,
        "ole_or_vector_media": vector_media,
    }


# ---------------------------------------------------------------------------
# 局部高清放大裁剪（支持单/多 PDF 及任意照片，出错明确报错不静默忽略）
# ---------------------------------------------------------------------------
def _parse_coords(coord_str: str, spec: str) -> List[float]:
    try:
        coords = [float(v.strip()) for v in coord_str.split(",")]
    except ValueError as exc:
        raise ValueError(f"--crop 坐标格式非法: {spec!r}") from exc
    if len(coords) != 4:
        raise ValueError(f"--crop 需要 4 个归一化坐标 x1,y1,x2,y2: {spec!r}")
    x1, y1, x2, y2 = coords
    if not (0.0 <= x1 < x2 <= 1.0 and 0.0 <= y1 < y2 <= 1.0):
        raise ValueError(f"--crop 归一化坐标须满足 0 <= x1 < x2 <= 1 且 0 <= y1 < y2 <= 1: {spec!r}")
    return coords


def _find_file(files: List[Path], token: str) -> Optional[Path]:
    token_l = token.lower()
    for f in files:
        if f.name.lower() == token_l or f.stem.lower() == token_l:
            return f
    return None


def apply_custom_crops(files: List[Path], crops: List[str], out_dir: Path, dpi: int) -> List[str]:
    """
    支持三种 --crop 语法:
    1) 'page:x1,y1,x2,y2[:label]' — 仅当只有 1 个 PDF 或（无 PDF 且只有 1 张图片）时可用
    2) 'file.pdf#page:x1,y1,x2,y2[:label]' — 按文件名/stem 指定任意 PDF 与页码
    3) 'photo.jpg:x1,y1,x2,y2[:label]' — 按文件名/stem 指定任意图片
    """
    crop_dir = out_dir / "crops"
    crop_dir.mkdir(parents=True, exist_ok=True)

    pdf_files = [f for f in files if f.suffix.lower() == ".pdf"]
    img_files = [f for f in files if f.suffix.lower() in IMAGE_EXTS]
    pdf_cache: Dict[Path, fitz.Document] = {}
    outputs: List[str] = []

    try:
        for idx, spec in enumerate(crops, start=1):
            parts = spec.split(":")
            if len(parts) < 2:
                raise ValueError(f"--crop 参数格式错误（应为 target:x1,y1,x2,y2[:label]）: {spec!r}")
            target_tok = parts[0].strip()
            coords = _parse_coords(parts[1], spec)
            label = parts[2].strip() if len(parts) > 2 and parts[2].strip() else f"roi{idx}"

            if "#" in target_tok:
                name_tok, page_tok = target_tok.rsplit("#", 1)
                matched = _find_file(pdf_files, name_tok.strip())
                if matched is None:
                    raise ValueError(f"--crop 未找到目标 PDF '{name_tok}' (spec: {spec!r})")
                page_num = int(page_tok.strip())
                is_pdf = True
            elif target_tok.isdigit():
                page_num = int(target_tok)
                if len(pdf_files) == 1:
                    matched = pdf_files[0]
                    is_pdf = True
                elif not pdf_files and len(img_files) == 1:
                    if page_num != 1:
                        raise ValueError(f"--crop 图片仅支持 page=1，收到 page={page_num} (spec: {spec!r})")
                    matched = img_files[0]
                    is_pdf = False
                else:
                    raise ValueError(
                        f"--crop 目标 '{target_tok}' 存在歧义或无可用文件（当前 PDF={len(pdf_files)}, 图片={len(img_files)}）。"
                        f"请使用 '文件名#页码:x1,y1,x2,y2:label' 或 '图片名:x1,y1,x2,y2:label'。"
                    )
            else:
                matched = _find_file(img_files, target_tok)
                if matched is None:
                    matched_pdf = _find_file(pdf_files, target_tok)
                    if matched_pdf is not None:
                        raise ValueError(
                            f"--crop 目标 '{target_tok}' 是 PDF，请通过 '文件名#页码' 指定页码 (spec: {spec!r})"
                        )
                    raise ValueError(f"--crop 未找到匹配的图片文件 '{target_tok}' (spec: {spec!r})")
                page_num = 1
                is_pdf = False

            if is_pdf:
                doc = pdf_cache.setdefault(matched, fitz.open(str(matched)))
                if page_num < 1 or page_num > len(doc):
                    raise ValueError(
                        f"--crop 页码越界: {matched.name} 共 {len(doc)} 页，收到第 {page_num} 页 (spec: {spec!r})"
                    )
                img = extract_pdf_page_image(doc, doc[page_num - 1], dpi=dpi)
                out_name = f"{matched.stem}_p{page_num:02d}_{label}.png"
            else:
                img = _load_clean_image(matched)
                out_name = f"{matched.stem}_{label}.png"

            w, h = img.size
            box = (
                int(round(coords[0] * w)),
                int(round(coords[1] * h)),
                int(round(coords[2] * w)),
                int(round(coords[3] * h)),
            )
            cropped = img.crop(box)
            out_path = crop_dir / out_name
            cropped.save(out_path)
            outputs.append(str(out_path))
    finally:
        for doc in pdf_cache.values():
            doc.close()

    return outputs


def collect_inputs(input_paths: List[str]) -> List[Path]:
    files: List[Path] = []
    for raw in input_paths:
        p = Path(raw)
        if p.is_dir():
            for child in sorted(p.iterdir()):
                if child.is_file() and (
                    child.suffix.lower() in IMAGE_EXTS
                    or child.suffix.lower() in TEXT_EXTS
                    or child.suffix.lower() in {".pdf", ".docx"}
                ):
                    files.append(child)
        elif p.is_file():
            files.append(p)
        else:
            print(f"[WARN] Path not found: {p}", file=sys.stderr)
    return files


def main():
    parser = argparse.ArgumentParser(description="学习资料/试卷/错题预处理工具")
    parser.add_argument("inputs", nargs="+", help="输入文件或文件夹路径 (PDF/图片/DOCX/TXT)")
    parser.add_argument("-o", "--output", required=True, help="预处理输出目录")
    parser.add_argument("--dpi", type=int, default=200, help="非单图扫描 PDF 页面渲染 DPI (默认 200)")
    parser.add_argument("--max-side", type=int, default=2200, help="切片输出最大边长像素 (默认 2200)")
    parser.add_argument(
        "--columns",
        default="auto",
        choices=["auto", "1", "2", "3"],
        help="分栏模式 (默认 auto: 自动识别 1/2/3 栏含三栏答题卡)",
    )
    parser.add_argument(
        "--page-columns",
        default="",
        help="按页码覆盖分栏数，例如 '1-10:2,11-12:3'",
    )
    parser.add_argument(
        "--crop",
        action="append",
        default=[],
        help="局部高清放大裁剪：'page:x1,y1,x2,y2[:label]' | 'file.pdf#page:...' | 'photo.jpg:...'",
    )
    args = parser.parse_args()

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = collect_inputs(args.inputs)
    if not files:
        print("[ERROR] 未找到任何可处理的输入文件。", file=sys.stderr)
        sys.exit(2)

    page_col_overrides = parse_page_columns(args.page_columns)
    manifest: Dict = {"inputs": [], "custom_crops": []}

    for f in files:
        ext = f.suffix.lower()
        if ext == ".pdf":
            manifest["inputs"].append(
                process_pdf(
                    f,
                    out_dir=out_dir,
                    dpi=args.dpi,
                    max_side=args.max_side,
                    col_mode=args.columns,
                    page_col_overrides=page_col_overrides,
                )
            )
        elif ext in IMAGE_EXTS:
            manifest["inputs"].append(
                process_image(f, out_dir=out_dir, max_side=args.max_side, col_mode=args.columns)
            )
        elif ext == ".docx":
            manifest["inputs"].append(process_docx(f, out_dir=out_dir))
        elif ext in TEXT_EXTS:
            manifest["inputs"].append({"source": str(f), "type": "text", "text_file": str(f)})

    if args.crop:
        try:
            manifest["custom_crops"] = apply_custom_crops(files, args.crop, out_dir=out_dir, dpi=args.dpi)
        except Exception as exc:
            print(f"[ERROR] {exc}", file=sys.stderr)
            sys.exit(1)

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Preprocessed {len(files)} file(s). Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
