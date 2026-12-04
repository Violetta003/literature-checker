"""OpenAlex works lookup and metadata conversion."""
import os
from urllib.parse import quote

import requests

URL = "https://api.openalex.org/works"


def request(url, timeout, **params):
    if api_key := os.getenv("OPENALEX_API_KEY"):
        params["api_key"] = api_key
    response = requests.get(url, params=params, timeout=timeout)
    response.raise_for_status()
    return response.json()


def search_by_title(title, timeout=10):
    return request(URL, timeout, search=title, per_page=5)


def search_by_doi(doi, timeout=10):
    return request(f"{URL}/https://doi.org/{quote(doi, safe='/')}", timeout)


def extract_metadata(response):
    works = response["results"] if "results" in response else [response]
    results = []
    for work in works:
        if not work.get("id"):
            raise ValueError("Missing OpenAlex work ID")
        source = (work.get("primary_location") or {}).get("source") or {}
        biblio = work.get("biblio") or {}
        first, last = biblio.get("first_page"), biblio.get("last_page")
        results.append({
            "openalex_id": work["id"],
            "title": work.get("title") or work.get("display_name"),
            "doi": work.get("doi"),
            "authors": [name for authorship in (work.get("authorships") or [])
                        if (name := (authorship.get("author") or {}).get("display_name"))],
            "year": work.get("publication_year"),
            "container_title": source.get("display_name"),
            "volume": biblio.get("volume"),
            "issue": biblio.get("issue"),
            "pages": f"{first}-{last}" if first and last and first != last else first or last,
            "publication_type": work.get("type"),
        })
    return results
