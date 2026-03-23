import fitz  # PyMuPDF
import pdfplumber
import re
from pathlib import Path
from pydantic import BaseModel
from typing import Optional

from config import settings
from utils.logger import get_logger

logger = get_logger(__name__)


class ExtractedImage(BaseModel):
    """Image extracted from PDF with metadata for VLM processing."""
    image_id: str
    chapter_id: str
    page_number: int
    image_path: str       # Relative path: {chapter_id}/{filename}
    width: int
    height: int
    image_type: str = "unknown"  # "diagram" | "photo" | "chart" | "table" | "decorative"
    has_text_overlay: bool = False  # True if image likely contains text labels
    caption: str = ""
    description: str = ""  # Filled by VLM analysis
    diagram_labels: dict = {}  # Filled by VLM analysis


class PageContent(BaseModel):
    """Single page content with metadata for token optimization."""
    page_number: int
    text: str                    # Clean text (headers/footers removed)
    word_count: int
    image_ids: list[str]
    has_table: bool = False
    has_formulas: bool = False
    needs_vlm_review: bool = False  # True if page needs image analysis
    tables_markdown: str = ""    # Extracted tables in markdown format


class ChapterRaw(BaseModel):
    """Complete chapter extracted from PDF with metadata."""
    chapter_id: str
    class_num: int
    subject: str
    chapter_num: int
    page_count: int
    pages: list[PageContent]
    images: list[ExtractedImage]
    full_text: str          # All pages joined with PAGE BREAK markers
    toc_text: str           # First 3 pages only — sent to structurer
    extraction_summary: dict = {}  # Stats for debugging and cost tracking


def detect_image_type(image_width: int, image_height: int, surrounding_text: str = "") -> str:
    """
    Heuristic to classify image type without VLM.
    This helps filter decorative images locally to save API calls.

    Rules:
    - Large images spanning page width → diagram/photo
    - Tall narrow images → photo
    - Square medium images → chart/graph
    - Small images in line with text → decorative
    """
    # Large images are likely diagrams or photos
    if image_width > 400 and image_height > 200:
        # Check surrounding text for figure references
        text_lower = surrounding_text.lower()
        if any(term in text_lower for term in ["fig.", "figure", "diagram", "schematic"]):
            return "diagram"
        return "photo"

    # Tall narrow images are likely photos
    if image_height > image_width * 1.5:
        return "photo"

    # Wide short images could be charts or timelines
    if image_width > image_height * 2:
        return "chart"

    # Square medium images are likely charts or illustrations
    if 0.7 < image_width / image_height < 1.4:
        if image_width > 200:
            return "chart"
        return "decorative"

    # Small images in line with text are decorative
    if image_height < 30 or image_width < 30:
        return "decorative"

    return "diagram"  # Default to diagram for educational content


def detect_page_layout(fitz_page) -> int:
    """
    Detect if page has multiple columns by analyzing text block positions.

    Returns:
        Number of columns detected (1 or 2)
    """
    blocks = fitz_page.get_text("dict")["blocks"]

    # Filter to text blocks only (type 0)
    text_blocks = [b for b in blocks if b.get("type") == 0]

    if len(text_blocks) < 10:  # Not enough data
        return 1

    # Collect x-start coordinates of all text blocks
    x_starts = []
    page_width = fitz_page.rect.width
    page_height = fitz_page.rect.height

    for block in text_blocks:
        bbox = block.get("bbox", [])
        if len(bbox) >= 4:
            x_start = bbox[0]
            y_pos = bbox[1]
            # Only consider blocks in main content area (not headers/footers)
            if 0.1 * page_height < y_pos < 0.9 * page_height:
                x_starts.append(x_start)

    if len(x_starts) < 10:
        return 1

    # Sort x-coordinates
    x_starts.sort()

    # Find gaps between consecutive x-coordinates
    gaps = []
    for i in range(len(x_starts) - 1):
        gap = x_starts[i + 1] - x_starts[i]
        # Only count significant gaps (more than 50 points = ~0.7 inch)
        if gap > 50:
            gaps.append((gap, x_starts[i], x_starts[i + 1]))

    # If there's a consistent large gap around the middle, it's likely 2-column
    if gaps:
        # Find the most common gap position
        max_gap = max(gaps, key=lambda x: x[0])
        if max_gap[0] > 100:  # Gap larger than 100 points
            # Check if this gap divides the page roughly in half
            mid_point = page_width / 2
            if abs((max_gap[1] + max_gap[2]) / 2 - mid_point) < page_width * 0.2:
                return 2

    return 1


def extract_column_text(fitz_page, num_columns: int) -> str:
    """
    Extract text respecting column column layout.

    Args:
        fitz_page: PyMuPDF page object
        num_columns: Number of columns detected

    Returns:
        Text extracted in correct reading order
    """
    if num_columns == 1:
        # Single column - use standard extraction
        return fitz_page.get_text("text", sort=True)

    # Two columns - extract left column first, then right column
    page_width = fitz_page.rect.width
    page_height = fitz_page.rect.height

    # Define column rectangles (with small overlap to catch straddling text)
    margin = page_width * 0.05  # 5% margin on sides
    gutter = page_width * 0.05  # 5% gutter in middle
    mid_point = page_width / 2

    left_rect = (margin, page_height * 0.1, mid_point - gutter / 2, page_height * 0.9)
    right_rect = (mid_point + gutter / 2, page_height * 0.1, page_width - margin, page_height * 0.9)

    # Extract text from each column
    left_text = fitz_page.get_text("text", clip=fitz.Rect(left_rect))
    right_text = fitz_page.get_text("text", clip=fitz.Rect(right_rect))

    # Combine: left column first, then right column
    combined = []
    if left_text.strip():
        combined.append(left_text.strip())
    if right_text.strip():
        combined.append(right_text.strip())

    return "\n\n".join(combined)


def find_caption_for_image(fitz_page, image_rect, page_text: str) -> str:
    """
    Find caption text near an image.

    Args:
        fitz_page: PyMuPDF page object
        image_rect: Bounding rectangle of the image (x0, y0, x1, y1)
        page_text: Full page text for context

    Returns:
        Caption text if found, empty string otherwise
    """
    # Search below image for caption patterns
    caption_y_start = image_rect[3]  # Bottom of image
    caption_rect = (
        image_rect[0],
        caption_y_start,
        image_rect[2],
        min(caption_y_start + 60, fitz_page.rect.height * 0.9)  # Max 60 points below
    )

    # Extract text in caption area
    caption_text = fitz_page.get_text("text", clip=fitz.Rect(caption_rect))

    # Also check full width below image (captions often span page width)
    full_caption_rect = (
        0,
        caption_y_start,
        fitz_page.rect.width,
        min(caption_y_start + 60, fitz_page.rect.height * 0.9)
    )
    full_caption_text = fitz_page.get_text("text", clip=fitz.Rect(full_caption_rect))

    # Use whichever has more content
    search_text = full_caption_text if len(full_caption_text) > len(caption_text) else caption_text

    # Match caption patterns (English and Hindi)
    patterns = [
        r"Fig\.\s*\d+\.?\d*:?\s*([^\n]+)",
        r"Figure\s*\d+\.?\d*:?\s*([^\n]+)",
        r"fig\.\s*\d+\.?\d*:?\s*([^\n]+)",
        r"चित्र\s*\d+\.?\d*:?\s*([^\n]+)",
        r"Photo\s*:\s*([^\n]+)",
        r"Source\s*:\s*([^\n]+)",
    ]

    for pattern in patterns:
        match = re.search(pattern, search_text, re.IGNORECASE)
        if match:
            caption = match.group(1).strip()
            # Clean up trailing punctuation
            if caption.endswith(('.', ':', ';')):
                caption = caption[:-1].strip()
            return caption

    # If no pattern match, check if text looks like a caption (short, below image)
    lines = search_text.strip().split('\n')
    for line in lines:
        line = line.strip()
        if 10 < len(line) < 200 and not line.upper() == line:  # Reasonable caption length
            # Check if it starts with common caption words
            lower_line = line.lower()
            if any(lower_line.startswith(w) for w in ["fig", "figure", "photo", "image", "चित्र"]):
                return line

    return ""


def needs_text_overlay_detection(image_width: int, image_height: int, surrounding_text: str) -> bool:
    """
    Detect if image likely has text labels that need VLM extraction.

    Heuristics:
    - Caption mentions "Figure", "Diagram", "Fig.", "Labelled"
    - Surrounding text references labels (A, B, C or (i), (ii))
    - Image is large enough to contain readable text
    """
    # Small images unlikely to have readable text
    if image_width < 100 or image_height < 100:
        return False

    caption_lower = surrounding_text.lower()

    # Check for figure/diagram references
    if any(term in caption_lower for term in ["fig.", "figure", "diagram", "labelled", "labeled", "schematic"]):
        return True

    # Check for multi-part labels typical in diagrams
    if re.search(r'\([ivx]+\)|\b[a-z]\)|\(a\)|\(b\)|\(c\)|\(d\)', caption_lower):
        return True

    # Check for typical diagram descriptions
    if any(term in caption_lower for term in ["shows", "illustrates", "depicts", "structure of", "process of"]):
        return True

    return False


def extract_tables_from_page(pdfplumber_page) -> tuple[str, bool]:
    """
    Extract tables from a page and convert to markdown format.

    Returns:
        (markdown_tables, has_tables)
    """
    tables = pdfplumber_page.extract_tables()
    if not tables:
        return "", False

    markdown_parts = []
    for table_idx, table in enumerate(tables):
        if not table:
            continue

        # Filter out empty rows
        rows = [row for row in table if row and any(cell for cell in row)]
        if not rows:
            continue

        # Convert to markdown table
        md_rows = []
        for i, row in enumerate(rows):
            # Clean cell content
            cells = []
            for cell in row:
                if cell:
                    # Clean whitespace and pipes (markdown table breaking)
                    cell_text = str(cell).strip().replace("|", "\\|")
                    cells.append(cell_text)
                else:
                    cells.append("")

            if cells:
                md_rows.append("| " + " | ".join(cells) + " |")

                # Add separator after header row (first row)
                if i == 0:
                    md_rows.append("| " + " | ".join(["---"] * len(cells)) + " |")

        if md_rows:
            markdown_parts.append(f"\n**Table {table_idx + 1}:**\n" + "\n".join(md_rows))

    return "\n\n".join(markdown_parts), True


def clean_ncert_text(raw_text: str, page_num: int) -> tuple[str, bool, int]:
    """
    Remove NCERT-specific noise from extracted text to save tokens.

    Removes:
    - Page numbers at top/bottom
    - Headers repeated on each page
    - NCERT copyright footers
    - "Free Textbook" notices
    - "Not to be republished" notices

    Preserves:
    - Chemical equations (contains →, ₂, ²)
    - Math formulas (contains =, √, π)
    - Numbered equations like (1.1), (2.3)
    - Multi-line formulas and reactions
    - All educational content

    Returns:
        (cleaned_text, has_formulas, words_removed)
    """
    lines = raw_text.split("\n")
    cleaned_lines = []
    has_formulas = False
    words_removed = 0

    # Formula indicators common in NCERT
    formula_chars = {'→', '₂', '₃', '⁺', '⁻', '²', '³', '√', 'π', '∠', '△', '∴', '∵', '≅', '∥', '±', '°', '∆', 'Σ', 'Ω'}
    math_operators = {'=', '+', '-', '×', '÷', '<', '>', '≤', '≥', '≠', '≈', '∝'}

    # Patterns that indicate a formula line (should never be removed)
    formula_patterns = [
        r'^\s*\([^)]+\)\s*$',  # Equation numbers like (1.1), (2.3)
        r'.*→.*',  # Chemical reactions
        r'.*=.*\d+.*',  # Equations with numbers
        r'^\s*\d+\s*[+\-×÷]\s*\d+',  # Math expressions
        r'.*[π∆∑Ω].*',  # Greek letters
        r'.*\s+→\s+.*',  # Reaction arrows with spaces
        r'^\s*[A-Za-z]+\s*=.*',  # Variable assignments like "F = ma"
    ]

    # NCERT footer patterns to remove
    footer_patterns = [
        r"^©\s*ncert",
        r"^free textbook",
        r"^reproduction prohibited",
        r"^not to be republished",
        r"^ncert not to be",
        r"^\d+\s*$",  # Standalone page numbers
        r"^\d+\s+of\s+\d+$",  # Page numbers like "1 of 15"
    ]

    # Header patterns (short, repeated text at start)
    header_patterns = [
        r"^(science|mathematics|social science|english|history|geography|civics|economics)\s*$",
        r"^chapter\s+\d+",
        r"^class\s+\d+",
    ]

    # Track if we're in a multi-line formula block
    in_formula_block = False
    formula_block_lines = []

    for i, line in enumerate(lines):
        original_line = line
        line_stripped = line.strip()

        # Skip empty lines but preserve them
        if not line_stripped:
            if in_formula_block and formula_block_lines:
                # End of formula block - add all lines
                cleaned_lines.extend(formula_block_lines)
                formula_block_lines = []
                in_formula_block = False
            cleaned_lines.append("")
            continue

        # Check if this line is a formula (should be preserved regardless of position)
        is_formula_line = False
        for pattern in formula_patterns:
            if re.match(pattern, line_stripped, re.IGNORECASE):
                is_formula_line = True
                has_formulas = True
                break

        # Also check for formula characters
        if any(char in line_stripped for char in formula_chars):
            is_formula_line = True
            has_formulas = True
        elif any(char in line_stripped for char in math_operators) and re.search(r'\d', line_stripped):
            is_formula_line = True
            has_formulas = True

        # If this looks like a formula line, preserve it completely
        if is_formula_line:
            if in_formula_block:
                formula_block_lines.append(line)
            else:
                cleaned_lines.append(line)
            continue

        # Check footer patterns
        is_footer = False
        for pattern in footer_patterns:
            if re.match(pattern, line_stripped.lower()):
                words_removed += len(line_stripped.split())
                is_footer = True
                break

        if is_footer:
            if in_formula_block and formula_block_lines:
                cleaned_lines.extend(formula_block_lines)
                formula_block_lines = []
                in_formula_block = False
            continue

        # Check header patterns (only for first few lines of page)
        is_header = False
        if len([l for l in cleaned_lines if l.strip()]) < 3:
            for pattern in header_patterns:
                if re.match(pattern, line_stripped.lower()):
                    words_removed += len(line_stripped.split())
                    is_header = True
                    break

        if is_header:
            if in_formula_block and formula_block_lines:
                cleaned_lines.extend(formula_block_lines)
                formula_block_lines = []
                in_formula_block = False
            continue

        # Regular content line
        if in_formula_block and formula_block_lines:
            cleaned_lines.extend(formula_block_lines)
            formula_block_lines = []
            in_formula_block = False
        cleaned_lines.append(line)

    # Add any remaining formula block
    if formula_block_lines:
        cleaned_lines.extend(formula_block_lines)

    return "\n".join(cleaned_lines), has_formulas, words_removed


def preserve_equation_blocks(text: str) -> str:
    """
    Post-processing to ensure equation blocks are properly formatted.

    Adds extra spacing around detected equations for better readability.
    """
    lines = text.split('\n')
    result = []
    prev_was_formula = False

    formula_indicators = ['→', '=', '₂', '₃', '⁺', '⁻', '²', '³', '√', 'π', '∠', '△']

    for line in lines:
        is_formula = any(c in line for c in formula_indicators) and len(line.strip()) > 3

        if is_formula:
            if not prev_was_formula:
                result.append('')  # Add space before formula block
            result.append(line)
            prev_was_formula = True
        else:
            if prev_was_formula and line.strip():
                result.append('')  # Add space after formula block
            result.append(line)
            prev_was_formula = False

    return '\n'.join(result)


def parse_pdf(
    pdf_path: Path,
    chapter_id: str,
    class_num: int = 8,
    subject: str = "science",
    chapter_num: int = 1,
) -> ChapterRaw:
    """
    Extract content from NCERT PDF with token optimization for cloud LLM.

    Key optimizations:
    1. Clean text (remove headers/footers) → saves 10-15% tokens
    2. Tables to markdown → structured, fewer tokens than raw text
    3. Flag pages needing VLM review → don't send all images to API
    4. Classify images locally → skip decorative images

    Args:
        pdf_path: Path to PDF file
        chapter_id: Unique chapter identifier
        class_num: Class number (8, 9, 10)
        subject: Subject name
        chapter_num: Chapter number

    Returns:
        ChapterRaw object with extracted content and metadata
    """
    images_dir = Path(settings.IMAGES_PATH) / chapter_id
    images_dir.mkdir(parents=True, exist_ok=True)

    pages: list[PageContent] = []
    all_images: list[ExtractedImage] = []
    image_counter = 0
    total_words = 0
    pages_needing_vlm = 0
    total_tables = 0
    total_formulas = 0

    # Open with fitz for text/images extraction
    doc = fitz.open(str(pdf_path))

    # Also open with pdfplumber for better table extraction
    try:
        pdf_doc = pdfplumber.open(str(pdf_path))
    except Exception as e:
        logger.warning(f"pdfplumber failed: {e}. Tables may not be extracted.")
        pdf_doc = None

    for page_num in range(len(doc)):
        fitz_page = doc[page_num]
        plumber_page = pdf_doc.pages[page_num] if pdf_doc and page_num < len(pdf_doc.pages) else None

        # 1. Detect page layout (columns)
        num_columns = detect_page_layout(fitz_page)

        # 2. Extract text respecting column layout
        if num_columns > 1:
            raw_text = extract_column_text(fitz_page, num_columns)
            logger.debug(f"Page {page_num + 1}: Detected {num_columns} columns")
        else:
            raw_text = fitz_page.get_text("text", sort=True)

        # 3. Clean text (preserve formulas)
        clean_text, has_formulas, words_removed = clean_ncert_text(raw_text, page_num)

        # 4. Apply formula block formatting
        clean_text = preserve_equation_blocks(clean_text)

        if has_formulas:
            total_formulas += 1

        # 5. Extract tables (if pdfplumber available)
        table_md, has_table = "", False
        if plumber_page:
            table_md, has_table = extract_tables_from_page(plumber_page)
            if has_table:
                total_tables += 1
                # Append tables to page text for LLM
                clean_text += "\n\n" + table_md

        # 6. Extract images with classification and captions
        page_image_ids = []
        image_list = fitz_page.get_images(full=True)

        # Get surrounding text for context (lowercase for matching)
        page_text_lower = clean_text.lower()

        for img_idx, img_info in enumerate(image_list):
            xref = img_info[0]
            try:
                base_image = doc.extract_image(xref)
            except Exception as e:
                logger.warning(f"Failed to extract image xref={xref}: {e}")
                continue

            w, h = base_image.get("width", 0), base_image.get("height", 0)

            # Skip tiny decorative images
            if w < 50 or h < 50:
                continue

            image_counter += 1
            image_id = f"{chapter_id}_p{page_num + 1}_img{image_counter}"
            ext = base_image.get("ext", "png")
            img_filename = f"{image_id}.{ext}"
            img_abs_path = images_dir / img_filename
            img_rel_path = f"{chapter_id}/{img_filename}"

            # Save image to disk
            img_abs_path.write_bytes(base_image["image"])

            # Get image position for caption detection
            img_rect = None
            for img_rect_in_page in fitz_page.get_image_rects(xref):
                img_rect = (img_rect_in_page.x0, img_rect_in_page.y0,
                           img_rect_in_page.x1, img_rect_in_page.y1)
                break

            # Find caption for this image
            caption = ""
            if img_rect:
                caption = find_caption_for_image(fitz_page, img_rect, page_text_lower)

            # Classify image type using heuristics (saves API calls)
            img_type = detect_image_type(w, h, page_text_lower)

            # Detect if needs VLM review (has text overlay)
            needs_vlm = needs_text_overlay_detection(w, h, page_text_lower)
            if needs_vlm:
                pages_needing_vlm += 1

            # Create image record with caption
            img_record = ExtractedImage(
                image_id=image_id,
                chapter_id=chapter_id,
                page_number=page_num + 1,
                image_path=img_rel_path,
                width=w,
                height=h,
                image_type=img_type,
                has_text_overlay=needs_vlm,
                caption=caption,  # Store detected caption
            )
            all_images.append(img_record)
            page_image_ids.append(image_id)

            if caption:
                logger.debug(f"  Image {image_id}: Found caption: {caption[:50]}...")

        # Determine if page needs VLM review
        # Flag pages where text extraction may have missed content
        needs_vlm_review = (
            needs_vlm or  # Has image with text overlay
            (has_table and not table_md) or  # Table detected but extraction failed
            (len(clean_text) < 100 and page_image_ids)  # Very little text but has images
        )

        # Create page record
        page_record = PageContent(
            page_number=page_num + 1,
            text=clean_text,
            word_count=len(clean_text.split()),
            image_ids=page_image_ids,
            has_table=has_table,
            has_formulas=has_formulas,
            needs_vlm_review=needs_vlm_review,
            tables_markdown=table_md,
        )
        pages.append(page_record)
        total_words += page_record.word_count

    doc.close()
    if pdf_doc:
        pdf_doc.close()

    # Build full text for RAG indexing (with page markers)
    full_text = "\n\n--- PAGE BREAK ---\n\n".join(
        f"[Page {p.page_number}]\n{p.text}" for p in pages
    )

    # ToC text (first 3 pages only - for AI structuring)
    toc_text = "\n\n".join(p.text for p in pages[:3])

    # Count images that need VLM
    images_needing_vlm = sum(1 for img in all_images if img.has_text_overlay)

    logger.info(
        f"Parsed PDF: {chapter_id} — "
        f"{len(pages)} pages, {len(all_images)} images ({images_needing_vlm} need VLM), "
        f"{total_words} words, {total_tables} tables, {total_formulas} formulas"
    )

    return ChapterRaw(
        chapter_id=chapter_id,
        class_num=class_num,
        subject=subject,
        chapter_num=chapter_num,
        page_count=len(pages),
        pages=pages,
        images=all_images,
        full_text=full_text,
        toc_text=toc_text,
        extraction_summary={
            "total_words": total_words,
            "total_words_removed": words_removed if 'words_removed' in dir() else 0,
            "total_images": len(all_images),
            "images_needing_vlm": images_needing_vlm,
            "pages_needing_vlm": pages_needing_vlm,
            "pages_with_tables": total_tables,
            "pages_with_formulas": total_formulas,
        }
    )
