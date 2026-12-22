#!/usr/bin/env python3
"""
HTML 指导报告导出打印级 PDF 并生成视觉验收截图工具 (export_pdf.py)
自动探测系统 Microsoft Edge / Google Chrome，以 headless 模式导出 A4 PDF，
并可选使用 PyMuPDF 渲染每页预览 PNG，供 Agent 做出版级排版自检。
"""

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional


def find_browser() -> Optional[str]:
    candidates = [
        shutil.which("msedge"),
        shutil.which("chrome"),
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return str(c)
    return None


def _wait_for_pdf(path: Path, timeout: float = 30.0) -> bool:
    """Windows 上 Edge 会先返回、几秒后才写完 PDF，必须等到文件结尾标记出现。"""
    deadline = time.monotonic() + timeout
    while True:
        try:
            if b"%%EOF" in path.read_bytes()[-1024:]:
                return True
        except OSError:
            pass
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.2)


def export_pdf(html_path: Path, pdf_path: Path, preview_dir: Optional[Path] = None, dpi: int = 135):
    browser = find_browser()
    if not browser:
        print("[ERROR] 未找到 Edge 或 Chrome 浏览器，无法自动导出 PDF。请在浏览器中打开 HTML 手动打印导出。", file=sys.stderr)
        sys.exit(2)

    html_uri = html_path.resolve().as_uri()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    # 先导出到临时文件，成功后再替换，避免把上次的旧 PDF 误当成本次结果
    tmp_pdf = pdf_path.resolve().with_name(f"{pdf_path.stem}.{os.getpid()}.tmp.pdf")

    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--run-all-compositor-stages-before-draw",
        "--virtual-time-budget=3000",
        "--no-pdf-header-footer",
        f"--print-to-pdf={tmp_pdf}",
        html_uri,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0 or not _wait_for_pdf(tmp_pdf):
        # 回退旧版 --headless
        cmd[1] = "--headless"
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if proc.returncode != 0 or not _wait_for_pdf(tmp_pdf):
            tmp_pdf.unlink(missing_ok=True)
            print(f"[ERROR] PDF 导出失败:\n{proc.stderr}", file=sys.stderr)
            sys.exit(1)

    os.replace(tmp_pdf, pdf_path)
    print(f"[OK] Exported PDF -> {pdf_path} ({pdf_path.stat().st_size:,} bytes)")

    if preview_dir:
        try:
            import fitz
        except ImportError:
            req = Path(__file__).resolve().parent.parent / "requirements.txt"
            print(
                f"[ERROR] 生成预览图需要 PyMuPDF，请先执行: pip install -r \"{req}\"",
                file=sys.stderr,
            )
            sys.exit(2)

        preview_dir.mkdir(parents=True, exist_ok=True)
        doc = fitz.open(str(pdf_path))
        print(f"[OK] PDF total pages: {len(doc)}")
        for i, page in enumerate(doc, start=1):
            pix = page.get_pixmap(dpi=dpi)
            img_path = preview_dir / f"page_{i:02d}.png"
            pix.save(str(img_path))
        print(f"[OK] Rendered {len(doc)} preview PNG(s) -> {preview_dir}")


def main():
    parser = argparse.ArgumentParser(description="将离线 HTML 指导报告导出为 A4 PDF 并生成验收预览图")
    parser.add_argument("input_html", help="输入 HTML 文件路径")
    parser.add_argument("-o", "--output", required=True, help="输出 PDF 文件路径")
    parser.add_argument("--preview-dir", default="", help="可选：渲染 PDF 预览图的目录")
    parser.add_argument("--dpi", type=int, default=135, help="预览图 DPI (默认 135)")
    args = parser.parse_args()

    export_pdf(
        Path(args.input_html),
        Path(args.output),
        preview_dir=Path(args.preview_dir) if args.preview_dir else None,
        dpi=args.dpi,
    )


if __name__ == "__main__":
    main()
