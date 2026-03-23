"""
NCERT PDF URL catalog for all Classes 8–10.
Covers Science, Mathematics, Social Science (History/Civics/Geography/Economics), and English.
"""

NCERT_CATALOG = {
    8: {
        "science": {
            "prefix": "hesc1",
            "chapters": 18,
            "title": "Science"
        },
        "maths": {
            "prefix": "hemh1",
            "chapters": 16,
            "title": "Mathematics"
        },
        "social_science_history": {
            "prefix": "hess1",
            "chapters": 8,
            "title": "Our Pasts III (History)"
        },
        "social_science_civics": {
            "prefix": "hess2",
            "chapters": 10,
            "title": "Social and Political Life III (Civics)"
        },
        "social_science_geography": {
            "prefix": "hess3",
            "chapters": 6,
            "title": "Resources and Development (Geography)"
        },
        "english_honeydew": {
            "prefix": "heen1",
            "chapters": 10,
            "title": "Honeydew (English)"
        },
    },
    9: {
        "science": {
            "prefix": "iesc1",
            "chapters": 15,
            "title": "Science"
        },
        "maths": {
            "prefix": "iemh1",
            "chapters": 15,
            "title": "Mathematics"
        },
        "social_science_history": {
            "prefix": "iess1",
            "chapters": 5,
            "title": "India and the Contemporary World I (History)"
        },
        "social_science_civics": {
            "prefix": "iess2",
            "chapters": 5,
            "title": "Democratic Politics I (Civics)"
        },
        "social_science_geography": {
            "prefix": "iess3",
            "chapters": 6,
            "title": "Contemporary India I (Geography)"
        },
        "social_science_economics": {
            "prefix": "iess4",
            "chapters": 4,
            "title": "Economics"
        },
        "english_beehive": {
            "prefix": "ieen1",
            "chapters": 11,
            "title": "Beehive (English)"
        },
    },
    10: {
        "science": {
            "prefix": "jesc1",
            "chapters": 16,
            "title": "Science"
        },
        "maths": {
            "prefix": "jemh1",
            "chapters": 15,
            "title": "Mathematics"
        },
        "social_science_history": {
            "prefix": "jess1",
            "chapters": 5,
            "title": "India and the Contemporary World II (History)"
        },
        "social_science_civics": {
            "prefix": "jess2",
            "chapters": 8,
            "title": "Democratic Politics II (Civics)"
        },
        "social_science_geography": {
            "prefix": "jess3",
            "chapters": 7,
            "title": "Contemporary India II (Geography)"
        },
        "social_science_economics": {
            "prefix": "jess4",
            "chapters": 5,
            "title": "Understanding Economic Development"
        },
        "english_firstflight": {
            "prefix": "jeen1",
            "chapters": 11,
            "title": "First Flight (English)"
        },
    },
}

BASE_URL = "https://ncert.nic.in/textbook/pdf/"

# Human-friendly subject display names
SUBJECT_DISPLAY_NAMES = {
    "science": "Science",
    "maths": "Mathematics",
    "social_science_history": "History",
    "social_science_civics": "Civics",
    "social_science_geography": "Geography",
    "social_science_economics": "Economics",
    "english_honeydew": "English (Honeydew)",
    "english_beehive": "English (Beehive)",
    "english_firstflight": "English (First Flight)",
}


def get_chapter_url(class_num: int, subject: str, chapter_num: int) -> str:
    """Returns direct PDF URL for any NCERT chapter."""
    book = NCERT_CATALOG[class_num][subject]
    chapter_str = str(chapter_num).zfill(2)
    filename = f"{book['prefix']}{chapter_str}.pdf"
    return f"{BASE_URL}{filename}"


def get_chapter_id(class_num: int, subject: str, chapter_num: int) -> str:
    """Returns unique chapter ID used as DB key and ChromaDB collection name."""
    return f"cls{class_num}_{subject}_ch{chapter_num:02d}"


def get_all_chapter_ids() -> list[tuple[int, str, int]]:
    """Returns a list of (class_num, subject, chapter_num) for all known chapters."""
    entries = []
    for class_num, subjects in NCERT_CATALOG.items():
        for subject, meta in subjects.items():
            for ch in range(1, meta["chapters"] + 1):
                entries.append((class_num, subject, ch))
    return entries


def get_subject_title(class_num: int, subject: str) -> str:
    return NCERT_CATALOG.get(class_num, {}).get(subject, {}).get("title", subject)
