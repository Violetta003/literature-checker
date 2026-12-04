import io
from pathlib import Path
import unittest
from unittest.mock import patch

import requests

from literature_checker import run

PDF = Path(__file__).parent / "tests" / "fixtures" / "numbered.pdf"
SERVER = "https://grobid.example.invalid"
TEI = b"""<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><back><listBibl>
<biblStruct xml:id="b0"><analytic><title>Sample <hi>size</hi> calculations</title>
<author><persName><surname>Ball</surname></persName></author>
<idno type="DOI">10.1186/cc1521</idno></analytic>
<monogr><imprint><date type="published" when="2002"/></imprint></monogr>
<note type="raw_reference">Ball. Sample size calculations. 2002.</note>
</biblStruct></listBibl></back></text></TEI>"""


def response(status, content):
    result = requests.Response()
    result.status_code = status
    result.raw = io.BytesIO(content)
    return result


class RemotePipelineTests(unittest.TestCase):
    @patch("grobid_parser.requests.post", return_value=response(200, TEI))
    def test_extract_only_parses_remote_tei(self, post):
        report = run(PDF, extract_only=True, grobid_url=SERVER)
        self.assertEqual(post.call_args.args[0], SERVER + "/api/processReferences")
        self.assertEqual(post.call_args.kwargs["data"],
                         {"includeRawCitations": "1", "consolidateCitations": "0"})
        ref, = report["references"]
        self.assertEqual(ref["title"], "Sample size calculations")
        self.assertEqual(ref["year"], 2002)
        self.assertEqual(ref["author_surnames"], ["Ball"])
        self.assertEqual(ref["raw"], "Ball. Sample size calculations. 2002.")

    @patch("grobid_parser.requests.post", return_value=response(503, b""))
    def test_grobid_error_is_visible(self, post):
        report = run(PDF, extract_only=True, grobid_url=SERVER)
        self.assertEqual(report["status"], "grobid_request_failed")
        self.assertEqual(report["extraction"]["http_status"], 503)

    @patch("openalex_search.search_by_title")
    @patch("openalex_search.search_by_doi")
    @patch("crossref_search.search_by_doi")
    @patch("grobid_parser.requests.post", return_value=response(200, TEI))
    def test_crossref_match_and_openalex_doi_fallback(self, post, crossref, open_doi, open_title):
        crossref.return_value = {"message": {"title": ["Sample size calculations"],
                                "DOI": "10.1186/cc1521", "author": [{"family": "Ball"}],
                                "published": {"date-parts": [[2002]]}}}
        open_doi.side_effect = requests.HTTPError(response=response(404, b""))
        open_title.return_value = {"results": [{
            "id": "https://openalex.org/W123", "title": "Sample size calculations",
            "doi": "https://doi.org/10.1186/cc1521", "publication_year": 2002,
            "authorships": [{"author": {"display_name": "Jonathan Ball"}}],
        }]}
        report = run(PDF, grobid_url=SERVER, sources=("Crossref", "OpenAlex"))
        ref, = report["references"]
        self.assertEqual(ref["searches"]["Crossref"]["assessment"], "metadata_match")
        openalex = ref["searches"]["OpenAlex"]
        self.assertEqual(openalex["assessment"], "metadata_match")
        self.assertEqual([attempt["field"] for attempt in openalex["attempts"]], ["doi", "title"])
        self.assertEqual(openalex["attempts"][0]["http_status"], 404)
        self.assertEqual(ref["matched_record"]["source"], "Crossref")

    @patch("grobid_parser.requests.post", return_value=response(503, b""))
    def test_auto_falls_back_to_pdfplumber_on_grobid_error(self, post):
        report = run(PDF, extract_only=True, grobid_url=SERVER, extractor="auto")
        selection = report["extraction_selection"]
        self.assertEqual(selection["selected"], "pdfplumber")
        self.assertEqual(selection["reports"]["grobid"]["status"], "grobid_request_failed")
        self.assertEqual(len(report["references"]), 2)

    def test_repeated_bibliography_does_not_inflate_quality(self):
        from extraction_choice import select_extraction
        from literature_checker import normalize

        refs = [{"title": f"Publication {i}", "year": 2000 + i,
                 "author_surnames": ["Ball"], "doi": None} for i in range(4)]
        local = {"references": refs}
        grobid = {"references": refs + refs}
        extraction, selection = select_extraction(local, grobid, normalize)
        self.assertIs(extraction, local)
        self.assertEqual(selection["scores"]["grobid"]["suspected_repeated_entries"], 4)
