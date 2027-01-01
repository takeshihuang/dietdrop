"""圖片和掃描檔：用 macOS 內建的 Vision 辨識文字。"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from .i18n import OCR_LANGUAGES, current_lang, t
from .tools import progress


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
MAX_OCR_PAGES = 100


def ocr_available() -> bool:
    try:
        import ocrmac  # type: ignore  # noqa: F401
    except Exception:
        return False
    return True


def ocr_image(path: Path) -> str:
    from ocrmac import ocrmac  # type: ignore

    rows = ocrmac.OCR(str(path), language_preference=OCR_LANGUAGES[current_lang()]).recognize()
    return "\n".join(str(row[0]).strip() for row in rows if str(row[0]).strip())


def image_to_markdown(source: Path) -> tuple[str, str]:
    """回傳 (Markdown, 類型)。只取圖片裡的文字；看畫面這件事直接把原圖交給 AI 比較準。"""
    text = ""
    if ocr_available():
        progress(t("辨識圖片文字", "Reading text in the image"))
        with tempfile.TemporaryDirectory() as tmp:
            try:
                text = ocr_image(_as_jpeg(source, Path(tmp)))
            except Exception:
                text = ""
    note = t(
        "> 這份只有圖片裡的文字。要分析畫面、顏色或設計，請直接看 `source/` 裡的原圖。",
        "> This only contains text found in the image. To analyze the picture, colors or design, open the original in `source/`.",
    )
    if not text:
        return note + "\n\n" + t("沒有讀到文字。", "No text was found."), "image_not_read"
    return f"{note}\n\n{text}", "image"


def ocr_pdf(source: Path) -> str:
    """掃描版 PDF：一頁一頁轉成圖再辨識。缺套件就回傳空字串。"""
    if not ocr_available():
        return ""
    try:
        import pypdfium2  # type: ignore
    except Exception:
        return ""
    pages: list[str] = []
    document = pypdfium2.PdfDocument(str(source))
    try:
        total = min(len(document), MAX_OCR_PAGES)
        with tempfile.TemporaryDirectory() as tmp:
            for index in range(total):
                progress(t(f"辨識掃描頁 {index + 1}/{total}", f"Reading scanned page {index + 1}/{total}"), (index + 1) / total * 100)
                picture = Path(tmp) / f"page-{index + 1}.png"
                document[index].render(scale=2).to_pil().save(picture)
                text = ocr_image(picture)
                if text:
                    pages.append(t(f"## 第 {index + 1} 頁", f"## Page {index + 1}") + f"\n\n{text}")
        if pages and len(document) > total:
            pages.append(t(f"> 只辨識了前 {total} 頁，全文共 {len(document)} 頁。", f"> Only the first {total} of {len(document)} pages were read."))
    finally:
        document.close()
    return "\n\n".join(pages)


def _as_jpeg(source: Path, folder: Path) -> Path:
    """HEIC 之類的格式先轉 JPEG，順便縮到 2400px；轉不動就用原圖。"""
    target = folder / "image.jpg"
    try:
        result = subprocess.run(
            ["/usr/bin/sips", "-s", "format", "jpeg", "-Z", "2400", str(source), "--out", str(target)],
            capture_output=True,
            check=False,
        )
    except FileNotFoundError:
        return source
    return target if result.returncode == 0 and target.exists() else source
