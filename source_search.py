"""Common report for Crossref and OpenAlex search attempts."""
import re

import requests


def normalize_doi(value):
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "",
                  (value or "").strip(), flags=re.I).casefold()


def search(source, name, reference, timeout):
    result = {"source": name, "status": "no_candidates_for_query",
              "attempts": [], "candidates": []}
    title, doi = reference["title"], normalize_doi(reference["doi"])
    for field, query, lookup in (("doi", doi, source.search_by_doi),
                                 ("title", title, source.search_by_title)):
        if not query:
            continue
        attempt = {"field": field, "query": query, "status": "request_failed"}
        result["attempts"].append(attempt)
        try:
            candidates = source.extract_metadata(lookup(query, timeout=timeout))
        except requests.HTTPError as exc:
            status = exc.response.status_code
            attempt["http_status"] = status
            if field == "doi" and status == 404:
                attempt["status"] = "no_candidates_for_query"
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
            attempt["error_type"] = type(exc).__name__
        else:
            attempt["status"] = "candidates_found" if candidates else "no_candidates_for_query"
            if candidates:
                result.update(status="candidates_found", candidates=candidates)
                return result
    if any(attempt["status"] == "request_failed" for attempt in result["attempts"]):
        result["status"] = "request_failed"
    return result
