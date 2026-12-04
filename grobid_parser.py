import xml.etree.ElementTree as ET
import re
from pathlib import Path

import requests

NS = {"tei": "http://www.tei-c.org/ns/1.0"}

def load_xml(file_path):
    tree = ET.parse(file_path)
    root = tree.getroot()

    return root

def find_references(root):
    references = root.findall(".//tei:biblStruct", NS)
    return references

def element_text(element):
    if element is None:
        return None
    return " ".join("".join(element.itertext()).split()) or None

def extract_title(reference):
    title = reference.find(".//tei:analytic/tei:title", NS)
    if title is not None:
        return element_text(title)

    book = reference.find(".//tei:monogr/tei:title[@level='m']", NS)
    if book is not None:
        return element_text(book)

    return None

def extract_authors(reference):
    authors = []

    author_elements = reference.findall(
        ".//tei:analytic/tei:author", NS
    )

    if not author_elements:
        author_elements = reference.findall(
            ".//tei:monogr/tei:author", NS
        )

    for author in author_elements:
        forenames = author.findall(
            "./tei:persName/tei:forename", NS
        )

        surname = author.find(
            "./tei:persName/tei:surname", NS
        )

        name_parts = []

        for forename in forenames:
            if forename.text:
                name_parts.append(forename.text.strip())

        if surname is not None and surname.text:
            name_parts.append(surname.text.strip())

        full_name = " ".join(name_parts)

        if full_name:
            authors.append(full_name)

    return authors

def extract_journal(reference):
    journal = reference.find(
        ".//tei:monogr/tei:title[@level='j']", NS
    )

    if journal is not None:
        return element_text(journal)

    return None

def extract_year(reference):
    date = reference.find(
        ".//tei:monogr/tei:imprint/tei:date[@type='published']", NS
    )

    if date is not None:
        when = date.get("when") or element_text(date)

        if when and (year := re.search(r"\b\d{4}\b", when)):
            return year.group()

    return None

def extract_doi(reference):
    doi = reference.find(
        ".//tei:idno[@type='DOI']", NS
    )

    if doi is not None:
        return doi.text

    return None

def extract_volume(reference):
    volume = reference.find(
        ".//tei:imprint/tei:biblScope[@unit='volume']", NS
    )

    if volume is not None:
        return volume.text

    return None

def extract_issue(reference):
    issue = reference.find(
        ".//tei:imprint/tei:biblScope[@unit='issue']", NS
    )

    if issue is not None:
        return issue.text

    return None

def extract_pages(reference):
    pages = reference.find(
        ".//tei:imprint/tei:biblScope[@unit='page']", NS
    )

    if pages is None:
        return None

    start = pages.get("from")
    end = pages.get("to")

    if start and end:
        return f"{start}-{end}"

    if start:
        return start

    if end:
        return end

    return pages.text

def parse_reference(reference):
    author_elements = (reference.findall("./tei:analytic/tei:author", NS)
                       or reference.findall("./tei:monogr/tei:author", NS))
    surnames = [element_text(author.find("./tei:persName/tei:surname", NS))
                for author in author_elements]
    return {
        "raw": element_text(reference.find("./tei:note[@type='raw_reference']", NS)),
        "tei_id": reference.get("{http://www.w3.org/XML/1998/namespace}id"),
        "author_surnames": [surname for surname in surnames if surname],
        "title": extract_title(reference),
        "authors": extract_authors(reference),
        "journal": extract_journal(reference),
        "year": extract_year(reference),
        "doi": extract_doi(reference),
        "volume": extract_volume(reference),
        "issue": extract_issue(reference),
        "pages": extract_pages(reference)
    }

def parse_references(file_path):
    root = load_xml(file_path)
    references = find_references(root)

    return [parse_reference(ref) for ref in references]

def extract_bibliography(pdf_path, server_url, timeout=90):
    """Send a PDF to the configured GROBID server and return the pipeline schema."""
    report = {"method": "grobid", "status": "bibliography_not_found",
              "pages": [], "references": [], "warnings": [], "section_text": ""}
    url = server_url.rstrip("/")
    if not url.endswith("/api/processReferences"):
        url += "/processReferences" if url.endswith("/api") else "/api/processReferences"

    with Path(pdf_path).open("rb") as pdf:
        try:
            response = requests.post(
                url, files={"input": (Path(pdf_path).name, pdf, "application/pdf")},
                data={"includeRawCitations": "1", "consolidateCitations": "0"},
                headers={"Accept": "application/xml"}, timeout=timeout,
                allow_redirects=False,
            )
            report["http_status"] = response.status_code
            if response.status_code == 204:
                return report
            if response.status_code != 200:
                report["status"] = "grobid_request_failed"
                return report
            root = ET.fromstring(response.content)
            if root.tag != f"{{{NS['tei']}}}TEI":
                report["status"] = "grobid_invalid_response"
                return report
        except requests.RequestException as exc:
            report.update(status="grobid_request_failed", error_type=type(exc).__name__)
            return report
        except ET.ParseError:
            report["status"] = "grobid_invalid_response"
            return report

    for number, node in enumerate(find_references(root), 1):
        reference = parse_reference(node)
        reference.update(number=number, pages=[], parsing_method="grobid",
                         metadata_requires_review=True)
        reference["year"] = int(reference["year"]) if reference["year"] else None
        report["references"].append(reference)
    if report["references"]:
        report["status"] = "references_extracted"
        report["section_text"] = "\n".join(
            ref["raw"] for ref in report["references"] if ref["raw"])
        if any(not ref["raw"] for ref in report["references"]):
            report["warnings"].append("Some references have no raw text in the TEI response")
    return report
