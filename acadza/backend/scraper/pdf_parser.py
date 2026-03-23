import fitz  # PyMuPDF
from pathlib import Path
from pydantic import BaseModel

from config import settings
from utils.logger import get_logger

logger = get_logger(__name__)


class ExtractedImage(BaseModel):
    image_id: str
    chapter_id: str
    page_number: int
    image_path: str       # Relative path: {chapter_id}/{filename}
    width: int
    height: int
    caption: str = ""


class PageContent(BaseModel):
    page_number: int
    text: str
    image_ids: list[str]


class ChapterRaw(BaseModel):
    chapter_id: str
    page_count: int
    pages: list[PageContent]
    images: list[ExtractedImage]
    full_text: str          # All pages joined with PAGE BREAK markers
    toc_text: str           # First 3 pages only — sent to structurer


def parse_pdf(pdf_path: Path, chapter_id: str) -> ChapterRaw:
    """
    Extract all text and images from an NCERT PDF using PyMuPDF.
    Images are saved to storage/images/{chapter_id}/.
    Returns a ChapterRaw with structured per-page data.
    """
    images_dir = Path(settings.IMAGES_PATH) / chapter_id
    images_dir.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(str(pdf_path))
    pages: list[PageContent] = []
    all_images: list[ExtractedImage] = []
    image_counter = 0

    for page_num in range(len(doc)):
        page = doc[page_num]

        # Extract text (sorted reading order)
        text = page.get_text("text", sort=True).strip()

        # Extract images
        page_image_ids: list[str] = []
        image_list = page.get_images(full=True)

        for img_info in image_list:
            xref = img_info[0]
            try:
                base_image = doc.extract_image(xref)
            except Exception as e:
                logger.warning(f"Failed to extract image xref={xref}: {e}")
                continue

            w, h = base_image.get("width", 0), base_image.get("height", 0)
            if w < 50 or h < 50:
                continue  # Skip tiny decorative images

            image_counter += 1
            image_id = f"{chapter_id}_p{page_num + 1}_img{image_counter}"
            ext = base_image.get("ext", "png")
            img_filename = f"{image_id}.{ext}"
            img_abs_path = images_dir / img_filename

            img_abs_path.write_bytes(base_image["image"])

            img_record = ExtractedImage(
                image_id=image_id,
                chapter_id=chapter_id,
                page_number=page_num + 1,
                image_path=f"{chapter_id}/{img_filename}",
                width=w,
                height=h,
            )
            all_images.append(img_record)
            page_image_ids.append(image_id)

        pages.append(PageContent(
            page_number=page_num + 1,
            text=text,
            image_ids=page_image_ids,
        ))

    doc.close()

    full_text = "\n\n--- PAGE BREAK ---\n\n".join(
        f"[Page {p.page_number}]\n{p.text}" for p in pages
    )
    # ToC is typically in the first 3 pages
    toc_text = "\n\n".join(p.text for p in pages[:3])

    logger.info(
        f"Parsed PDF: {chapter_id} — "
        f"{len(pages)} pages, {len(all_images)} images"
    )

    return ChapterRaw(
        chapter_id=chapter_id,
        page_count=len(pages),
        pages=pages,
        images=all_images,
        full_text=full_text,
        toc_text=toc_text,
    )
