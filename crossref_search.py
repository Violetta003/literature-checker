from urllib.parse import quote

import requests

URL =  "https://api.crossref.org/works"

# поиск по title"

{'status': 'ok',
 'message-type': 'work-list',
 'message-version': '1.0.0',
 'message': {
     'facets': {},
     'total-results': 3205853,
     'items': [
         {'DOI': '10.4135/9781506368603.n2',
             'title': ['What’s Deep About Deep Learning?']},
             {'DOI': '10.4135/9781506368603.n5',
              'title': ['Designing Deep Learning: Learning Partnerships']},
              {'DOI': '10.4135/9781506368603.n4', 'title': ['Deep Learning in Action']},
              {'DOI': '10.4135/9781506368603.n9', 'title': ['New Measures for Deep Learning']},
              {'DOI': '10.4135/9781526493446', 'title': ['Deep Learning in Python: Introduction to Deep Learning']}],
              'items-per-page': 5,
              'query': {'start-index': 0, 'search-terms': None}}}

# поиск по doi

{'status': 'ok',
 'message-type': 'work',
 'message-version': '1.0.0',
 'message': {
    'author': [
        {
            'given': 'Elise',
            'family': 'Whitley',
            'sequence': 'first',
            'affiliation': [],
            'role': [
                {
                    'vocabulary': 'crossref',
                    'role': 'author'}]},
        {
            'given': 'Jonathan',
            'family': 'Ball',
            'sequence': 'additional',
            'affiliation': [],
            'role': [{'vocabulary': 'crossref',
            'role': 'author'}]}], 'member': '297', 'container-title': ['Critical Care'], 'original-title': [], 'deposited': {'date-parts': [[2016, 5, 16]], 'date-time': '2016-05-16T20:11:43Z', 'timestamp': 1463429503000}, 'score': 1, 'resource': {'primary': {'URL': 'http://ccforum.biomedcentral.com/articles/10.1186/cc1521'}}, 'subtitle': [], 'short-title': [], 'issued': {'date-parts': [[2002]]}, 'references-count': 0, 'journal-issue': {'issue': '4'}, 'alternative-id': ['cc1521'], 'URL': 'https://doi.org/10.1186/cc1521', 'relation': {}, 'ISSN': ['1364-8535'], 'issn-type': [{'value': '1364-8535', 'type': 'print'}], 'subject': [], 'published': {'date-parts': [[2002]]}}}





def extract_metadata(response):

    if "items" in response["message"]:
        articles = response["message"]["items"]
    else:
        articles = [response["message"]]

    results = []

    for item in articles:
        # Название и DOI
        title = item.get("title")
        title = title[0] if title else None
        doi = item.get("DOI") or None

        # Год публикации
        published = item.get("published") or item.get("issued") or {}
        date_parts = published.get("date-parts") or []
        year = date_parts[0][0] if date_parts and date_parts[0] else None

        # Авторы
        authors = []
        for author in (item.get("author") or []):
            full_name = (author.get("name") or "").strip() or \
                f"{author.get('given') or ''} {author.get('family') or ''}".strip()
            if full_name:
                authors.append(full_name)

        # Журнал, том, выпуск, страницы
        container_title = item.get("container-title")
        container_title = container_title[0] if container_title else None
        volume = item.get("volume") or None
        issue = item.get("issue") or None
        pages = item.get("page") or None

        # Тип публикации
        publication_type = item.get("type") or None

        results.append({
            "title": title,
            "doi": doi,
            "authors": authors,
            "year": year,
            "container_title": container_title,
            "volume": volume,
            "issue": issue,
            "pages": pages,
            "publication_type" : publication_type
        })

    return results

def search_by_title(title, timeout=10):
    req_params = {
    'query.bibliographic': title,
    'rows' : 5,
    'select': 'DOI,title,author,published,issued,container-title,volume,issue,page,type'
    }

    crossref_request = requests.get(URL, params=req_params, timeout=timeout)
    crossref_request.raise_for_status()
    response = crossref_request.json()

    return response

def search_by_doi(doi, timeout=10):
    url_with_doi = URL + "/" + quote(doi, safe="/")
    crossref_request = requests.get(url_with_doi, timeout=timeout)
    crossref_request.raise_for_status()
    response = crossref_request.json()

    return response

if __name__ == "__main__":
    response = search_by_title("Deep Learning")

    for article in extract_metadata(response):
        print(article)
