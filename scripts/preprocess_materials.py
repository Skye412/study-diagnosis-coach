#!/usr/bin/env python3
"""
通用学习资料预处理脚本 (preprocess_materials.py)
支持输入: PDF (扫描版/文本版/混合版), 图片 (PNG/JPG/WEBP), DOCX, TXT/MD, 或包含上述文件的目录。
核心能力:
1. 智能识别 PDF 页面类型 (扫描图像 vs 可提取文本)，对扫描页优先无损提取原图或高 DPI 渲染。
2. 自动裁去扫描大片白边，根据纵横比与页面特征执行高清分栏切片 (1/2/3 栏)，显著提升多模态视觉识图与手写涂卡识别准确率。
3. 支持任意页码与归一化矩形区域 (--crop page:x1,y1,x2,y2) 的局部高清放大，用于二次核对选择题涂卡、公式上下标、纸带刻度等精细细节。
4. 输出结构化 manifest.json，方便 Agent 规划审题顺序。
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import fitz  # PyMuPDF
from PIL import Image, ImageOps


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
TEXT_EXTS = {".txt", ".md", ".markdown"}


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
    # 小图加速找包围盒
    w, h = gray.size
    scale = min(1.0, 1200.0 / max(w, h))
    small = gray.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)
    # 小于 threshold 的视为前景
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
    # 如果裁切面积太小(误判)，保持原图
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


def infer_columns(img: Image.Image, mode: str) -> int:
    if mode in ("1", "2", "3"):
        return int(mode)
    w, h = img.size
    aspect = w / float(max(1, h))
    if aspect >= 1.22:
        # 宽幅试卷默认 2 栏；若是极宽三栏答题卡可通过垂直边框/显式参数覆盖
        return 2
    return 1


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
        from io import BytesIO

        raw_img = Image.open(BytesIO(base["image"]))
        raw_img = ImageOps.exif_transpose(raw_img).convert("RGB")
        # 若 PDF 页面有显式旋转角度，保持一致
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


def process_image(
    img_path: Path, out_dir: Path, max_side: int, col_mode: str
) -> Dict:
    slice_dir = out_dir / "slices"
    slice_dir.mkdir(parents=True, exist_ok=True)
    img = Image.open(img_path)
    img = ImageOps.exif_transpose(img).convert("RGB")
    img = auto_crop_whitespace(img)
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


def process_docx(docx_path: Path, out_dir: Path) -> Dict:
    import docx  # python-docx
    import zipfile

    text_dir = out_dir / "extracted_text"
    media_dir = out_dir / "docx_media" / docx_path.stem
    text_dir.mkdir(parents=True, exist_ok=True)

    d = docx.Document(str(docx_path))
    lines = [p.text for p in d.paragraphs if p.text.strip()]
    for tbl in d.tables:
        lines.append("\n[Table]")
        for row in tbl.rows:
            lines.append(" | ".join(c.text.strip().replace("\n", " ") for c in row.cells))

    text_path = text_dir / f"{docx_path.stem}.txt"
    text_path.write_text("\n".join(lines), encoding="utf-8")

    extracted_imgs = []
    with zipfile.ZipFile(str(docx_path), "r") as zf:
        for name in zf.namelist():
            if name.startswith("word/media/") and Path(name).suffix.lower() in IMAGE_EXTS:
                media_dir.mkdir(parents=True, exist_ok=True)
                target = media_dir / Path(name).name
                target.write_bytes(zf.read(name))
                extracted_imgs.append(str(target))

    return {
        "source": str(docx_path),
        "type": "docx",
        "text_file": str(text_path),
        "embedded_images": extracted_imgs,
    }


def do_custom_crops(pdf_path: Path, crops: List[str], out_dir: Path, dpi: int) -> List[str]:
    """
    局部高清放大裁剪，格式: 'page:x1,y1,x2,y2[:label]' (归一化坐标 0.0~1.0)。
    用于二次高清核对涂卡选项、手写笔迹、化学上下标、实验刻度等。
    """
    crop_dir = out_dir / "crops"
    crop_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(pdf_path))
    outputs = []
    for idx, spec in enumerate(crops, start=1):
        parts = spec.split(":")
        page_num = int(parts[0])
        coords = [float(v) for v in parts[1].split(",")]
        label = parts[2] if len(parts) > 2 else f"roi{idx}"
        if len(coords) != 4:
            raise ValueError(f"Invalid crop coords: {spec}")
        page = doc[page_num - 1]
        img = extract_pdf_page_image(doc, page, dpi=dpi)
        w, h = img.size
        box = (
            max(0, int(coords[0] * w)),
            max(0, int(coords[1] * h)),
            min(w, int(coords[2] * w)),
            min(h, int(coords[3] * h)),
        )
        cropped = img.crop(box)
        out_path = crop_dir / f"{pdf_path.stem}_p{page_num:02d}_{label}.png"
        cropped.save(out_path)
        outputs.append(str(out_path))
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
        help="分栏模式 (默认 auto: 宽幅自动分 2 栏)",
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
        help="针对首个 PDF 执行归一化局部放大裁剪，格式 'page:x1,y1,x2,y2[:label]'，可多次传入",
    )
    args = parser.parse_args()

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = collect_inputs(args.inputs)
    page_col_overrides = parse_page_columns(args.page_columns)

    manifest = {"inputs": [], "custom_crops": []}

    first_pdf: Optional[Path] = None
    for f in files:
        ext = f.suffix.lower()
        if ext == ".pdf":
            if first_pdf is None:
                first_pdf = f
            info = process_pdf(
                f,
                out_dir=out_dir,
                dpi=args.dpi,
                max_side=args.max_side,
                col_mode=args.columns,
                page_col_overrides=page_col_overrides,
            )
            manifest["inputs"].append(info)
        elif ext in IMAGE_EXTS:
            manifest["inputs"].append(process_image(f, out_dir=out_dir, max_side=args.max_side, col_mode=args.columns))
        elif ext == ".docx":
            manifest["inputs"].append(process_docx(f, out_dir=out_dir))
        elif ext in TEXT_EXTS:
            manifest["inputs"].append({"source": str(f), "type": "text", "text_file": str(f)})

    if args.crop and first_pdf is not None:
        manifest["custom_crops"] = do_custom_crops(first_pdf, args.crop, out_dir=out_dir, dpi=args.dpi)

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Preprocessed {len(files)} file(s). Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
