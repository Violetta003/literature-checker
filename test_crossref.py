
from crossref_search import extract_metadata


def expected_metadata(**kwargs):
    metadata = {
        "title": None,
        "doi": None,
        "authors": [],
        "year": None,
        "container_title": None,
        "publication_type": None,
        "volume": None,
        "issue": None,
        "pages": None
    }
    metadata.update(kwargs)
    return metadata


# 1. Пустой результат поиска
assert extract_metadata({
    "message": {"items": []}
}) == []


# 2. Отсутствующие метаданные
actual = extract_metadata({"message": {"items": [{}]}})
expected = [expected_metadata()]

assert actual == expected


# 3. Поиск по DOI
assert extract_metadata({
    "message": {
        "title": ["Deep Learning"],
        "DOI": "10.1234/test"
    }
}) == [
    expected_metadata(
        title="Deep Learning",
        doi="10.1234/test"
    )
]


# 4. Несколько публикаций
assert extract_metadata({
    "message": {
        "items": [
            {"title": ["Deep Learning"], "DOI": "10.1234/test1"},
            {"title": [], "DOI": "10.1234/test2"}
        ]
    }
}) == [
    expected_metadata(title="Deep Learning", doi="10.1234/test1"),
    expected_metadata(doi="10.1234/test2")
]


# 5. Полные имена авторов
assert extract_metadata({
    "message": {
        "author": [
            {"given": "Elise", "family": "Whitley"},
            {"given": "Jonathan", "family": "Ball"}
        ]
    }
}) == [
    expected_metadata(authors=["Elise Whitley", "Jonathan Ball"])
]


# 6. Неполные имена авторов
assert extract_metadata({
    "message": {
        "author": [
            {"family": "Ball"},
            {"given": "John"},
            {"given": None, "family": "Smith"},
            {"given": "Anna", "family": None},
            {},
            {"given": None, "family": None}
        ]
    }
}) == [
    expected_metadata(authors=["Ball", "John", "Smith", "Anna"])
]


# 7–8. Пустой список авторов и None
for authors in ([], None):
    assert extract_metadata({
        "message": {"author": authors}
    }) == [expected_metadata()]


# 9. Авторы разных публикаций
assert extract_metadata({
    "message": {
        "items": [
            {"author": [{"given": "John", "family": "Smith"}]},
            {"author": [{"given": "Anna", "family": "Brown"}]}
        ]
    }
}) == [
    expected_metadata(authors=["John Smith"]),
    expected_metadata(authors=["Anna Brown"])
]


# 10–18. Год публикации
year_cases = [
    ({"published": {"date-parts": [[2002]]}}, 2002),
    ({"published": {"date-parts": [[2002, 8, 15]]}}, 2002),
    ({}, None),
    ({"published": None}, None),
    ({"published": {}}, None),
    ({"published": {"date-parts": None}}, None),
    ({"published": {"date-parts": []}}, None),
    ({"published": {"date-parts": [[]]}}, None),
    ({"published": {"date-parts": [[None]]}}, None)
]

for article, year in year_cases:
    assert extract_metadata({
        "message": article
    }) == [expected_metadata(year=year)]


# 19. Журнал, том, выпуск, страницы
assert extract_metadata({
    "message": {
        "container-title": ["Critical Care"],
        "volume": "6",
        "issue": "4",
        "page": "335"
    }
}) == [
    expected_metadata(
        container_title="Critical Care",
        volume="6",
        issue="4",
        pages="335"
    )
]


# 20. Пустые дополнительные метаданные
assert extract_metadata({
    "message": {
        "container-title": [],
        "volume": "",
        "issue": None,
        "page": ""
    }
}) == [expected_metadata()]


# 21. Все метаданные одновременно
assert extract_metadata({
    "message": {
        "title": ["Test article"],
        "DOI": "10.1234/test",
        "author": [{"given": "John", "family": "Smith"}],
        "published": {"date-parts": [[2020]]},
        "container-title": ["Test Journal"],
        "volume": "10",
        "issue": "2",
        "page": "15-20"
    }
}) == [
    expected_metadata(
        title="Test article",
        doi="10.1234/test",
        authors=["John Smith"],
        year=2020,
        container_title="Test Journal",
        volume="10",
        issue="2",
        pages="15-20"
    )
]

# 22. Коллективные и индивидуальные авторы
assert extract_metadata({
    "message": {
        "author": [
            {"name": "World Health Organization"},
            {"given": "John", "family": "Smith"},
            {"name": None, "family": "Brown"},
            {"name": ""},
            {}
        ]
    }
}) == [
    expected_metadata(
        authors=[
            "World Health Organization",
            "John Smith",
            "Brown"
        ]
    )
]

# 23–27. Разные типы публикаций
publication_types = [
    "journal-article",
    "book-chapter",
    "book",
    "proceedings-article",
    "posted-content"
]

for pub_type in publication_types:
    assert extract_metadata({
        "message": {"type": pub_type}
    }) == [
        expected_metadata(publication_type=pub_type)
    ]


# 28–29. Пустой тип публикации
for pub_type in (None, ""):
    assert extract_metadata({
        "message": {"type": pub_type}
    }) == [expected_metadata()]


# 30. Глава книги
assert extract_metadata({
    "message": {
        "title": ["Introduction to Deep Learning"],
        "container-title": ["Deep Learning"],
        "type": "book-chapter"
    }
}) == [
    expected_metadata(
        title="Introduction to Deep Learning",
        container_title="Deep Learning",
        publication_type="book-chapter"
    )
]


# 31. Журнальная статья
assert extract_metadata({
    "message": {
        "title": ["Sample size calculations"],
        "container-title": ["Critical Care"],
        "type": "journal-article"
    }
}) == [
    expected_metadata(
        title="Sample size calculations",
        container_title="Critical Care",
        publication_type="journal-article"
    )
]


# 32. Коллективный автор с лишними пробелами
assert extract_metadata({
    "message": {
        "author": [
            {"name": "  World Health Organization  "}
        ]
    }
}) == [
    expected_metadata(
        authors=["World Health Organization"]
    )
]
