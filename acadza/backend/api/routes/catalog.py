from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_session
from db import crud
from scraper.catalog import NCERT_CATALOG, SUBJECT_DISPLAY_NAMES, get_chapter_id

router = APIRouter()


@router.get("/catalog")
async def get_catalog(db: AsyncSession = Depends(get_session)):
    """
    Returns full class/subject/chapter catalog with pipeline status from DB.
    """
    # Preload all chapters from DB for status lookup
    all_chapters = await crud.get_all_chapters(db)
    chapter_status_map = {ch.id: ch for ch in all_chapters}

    classes = []
    for class_num, subjects in NCERT_CATALOG.items():
        subject_list = []
        for subject_key, meta in subjects.items():
            chapters = []
            for ch_num in range(1, meta["chapters"] + 1):
                ch_id = get_chapter_id(class_num, subject_key, ch_num)
                ch_record = chapter_status_map.get(ch_id)

                # Derive an overall status label
                if ch_record is None:
                    status = "not_started"
                elif ch_record.status_answers == "done":
                    status = "ready"
                elif ch_record.status_scrape == "failed":
                    status = "failed"
                else:
                    status = "processing"

                chapters.append({
                    "id": ch_id,
                    "chapter_num": ch_num,
                    "title": ch_record.chapter_title if ch_record else f"Chapter {ch_num}",
                    "status": status,
                    "question_count": 0,  # Could query count if needed
                })

            subject_list.append({
                "key": subject_key,
                "display_name": SUBJECT_DISPLAY_NAMES.get(subject_key, subject_key),
                "book_title": meta["title"],
                "chapter_count": meta["chapters"],
                "chapters": chapters,
            })

        classes.append({
            "class_num": class_num,
            "label": f"Class {class_num}",
            "subjects": subject_list,
        })

    return {"classes": classes}
