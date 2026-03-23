from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_session
from db import crud
from config import settings

router = APIRouter()


@router.get("/subconcepts/{subconcept_id}/theory")
async def get_theory(subconcept_id: str, db: AsyncSession = Depends(get_session)):
    """Returns theory markdown + inline image URLs + key terms."""
    subconcept = await crud.get_subconcept(db, subconcept_id)
    if not subconcept:
        raise HTTPException(status_code=404, detail=f"Subconcept '{subconcept_id}' not found")

    theory = await crud.get_theory(db, subconcept_id)
    if not theory:
        raise HTTPException(
            status_code=404,
            detail=f"Theory not yet generated for subconcept '{subconcept_id}'"
        )

    # Resolve embedded image URLs
    embedded_images = []
    for img_id in (theory.embedded_image_ids or []):
        from db.models import NCERTImage
        from sqlalchemy import select
        result = await db.execute(
            select(NCERTImage).where(NCERTImage.id == img_id)
        )
        img = result.scalar_one_or_none()
        if img:
            embedded_images.append({
                "id": img.id,
                "url": f"/images/{img.image_path}",
                "caption": img.caption or "",
                "width": img.width,
                "height": img.height,
            })

    return {
        "subconcept_id": subconcept_id,
        "title": subconcept.title,
        "chapter_id": subconcept.chapter_id,
        "page_range": {"start": subconcept.page_start, "end": subconcept.page_end},
        "key_terms": subconcept.key_terms or [],
        "markdown_content": theory.markdown_content,
        "key_formulas": theory.key_formulas or [],
        "embedded_images": embedded_images,
        "word_count": theory.word_count,
        "generated_at": theory.generated_at.isoformat() if theory.generated_at else None,
    }
