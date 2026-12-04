"""PDF -> bibliography -> bibliographic candidates -> auditable JSON report."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import unicodedata
from pubmed_search import PubMedClient, VERSION
from pdf_reader import extract_bibliography
import crossref_search
import grobid_parser
import openalex_search
from extraction_choice import select_extraction
from source_search import normalize_doi, search as search_source

SOURCES = {"PubMed": None, "Crossref": crossref_search, "OpenAlex": openalex_search}


def normalize(value):
    return ' '.join(re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', value).casefold()))


def matching_candidate(candidate):
    comparison = candidate['comparison']
    return (comparison['title'] and comparison['year'] and comparison['cited_surnames']
            and comparison['doi'] is not False)


def assess(reference, search):
    source = search.get('source', 'PubMed')
    if search['status'] == 'request_failed':
        return 'request_failed', f'{source} request or response parsing failed'
    if search['status'] == 'no_candidates_for_query':
        return f'not_found_in_{source.lower()}', f'No candidates for this query in {source}'
    for candidate in search['candidates']:
        title_matches = bool(reference['title']) and normalize(reference['title']) == normalize(candidate['title'] or '')
        doi_matches = bool(reference['doi']) and normalize_doi(reference['doi']) == normalize_doi(candidate['doi'])
        year_matches = reference['year'] is not None and reference['year'] == candidate['year']
        author_tokens = set(normalize(' '.join(candidate['authors'])).split())
        authors_match = bool(reference['author_surnames']) and all(
            set(normalize(surname).split()) <= author_tokens
            for surname in reference['author_surnames']
        )
        candidate['comparison'] = {'title': title_matches, 'doi': doi_matches if reference['doi'] else None,
                                   'year': year_matches, 'cited_surnames': authors_match}
    matches = [candidate for candidate in search['candidates'] if matching_candidate(candidate)]
    if len(matches) == 1:
        return 'metadata_match', f'Title, year and extracted surnames match one {source} record; extraction still requires review'
    return 'metadata_review', 'Candidate records need review for mismatches, ambiguity or missing fields'


def run(pdf, email=None, extract_only=False, limit=None, timeout=20, *,
        grobid_url=None, grobid_timeout=90, sources=("PubMed",), extractor=None):
    extractor = extractor or ('grobid' if grobid_url else 'local')
    selection = None
    if extractor == 'auto':
        try:
            local = extract_bibliography(pdf)
        except Exception as exc:
            local = {'status': 'pdfplumber_failed', 'references': [],
                     'error_type': type(exc).__name__}
        grobid = grobid_parser.extract_bibliography(pdf, grobid_url, grobid_timeout)
        extraction, selection = select_extraction(local, grobid, normalize)
    elif extractor == 'grobid':
        extraction = grobid_parser.extract_bibliography(pdf, grobid_url, grobid_timeout)
    else:
        extraction = extract_bibliography(pdf)
    enabled = () if extract_only else tuple(sources)
    report = {'software_version': VERSION, 'started_at_utc': datetime.now(timezone.utc).isoformat(),
              'input_file': Path(pdf).name, 'sha256': hashlib.sha256(Path(pdf).read_bytes()).hexdigest(),
              'mode': 'extract_only' if extract_only else 'pubmed' if enabled == ('PubMed',) else 'multi_source', 'extraction': extraction,
              'references': [], 'status': extraction['status'],
              'sources': {**{name: 'enabled' if name in enabled else 'not_run' for name in SOURCES},
                          'eLIBRARY': 'not_implemented', 'CyberLeninka': 'not_implemented',
                          'Google Scholar': 'not_implemented'}}
    if selection is not None:
        report['extraction_selection'] = selection
    client = PubMedClient(email, os.getenv('NCBI_API_KEY'), timeout) if 'PubMed' in enabled else None
    for index, reference in enumerate(extraction['references']):
        item = dict(reference, needs_human_review=True, matched_record=None)
        if extract_only or (limit is not None and index >= limit):
            item.update(status='not_checked', reason='Extraction only or per-run limit reached')
        elif not reference['title'] and not reference['doi']:
            item.update(status='parsing_review', reason='No reliable title or DOI extracted')
        else:
            searches = {}
            for name in enabled:
                if name == 'PubMed':
                    search = client.search(reference['title'] or '',
                                           doi=normalize_doi(reference['doi']) or None)
                    item['search'] = search
                else:
                    search = search_source(SOURCES[name], name, reference, timeout)
                status, reason = assess(reference, search)
                searches[name] = dict(search, assessment=status, reason=reason)
            item['searches'] = searches
            assessments = {result['assessment'] for result in searches.values()}
            matched = [
                (name, candidate) for name, result in searches.items()
                if result['assessment'] == 'metadata_match'
                for candidate in result['candidates'] if matching_candidate(candidate)
            ]
            known_dois = {normalize_doi(candidate['doi']) for _, candidate in matched
                          if candidate['doi']}
            if len(known_dois) > 1:
                item.update(status='metadata_review', reason='Matching sources returned different DOIs')
            elif matched:
                name, candidate = max(matched, key=lambda match: bool(match[1]['doi']))
                item['matched_record'] = {'source': name, 'record': candidate}
                item.update(status='metadata_match', reason=f'Matching metadata from {name}')
            elif len(searches) == 1:
                result = next(iter(searches.values()))
                item.update(status=result['assessment'], reason=result['reason'])
            elif 'metadata_review' in assessments:
                item.update(status='metadata_review', reason='Review candidate metadata by source')
            elif 'request_failed' in assessments:
                item.update(status='request_failed', reason='At least one source failed and no match was established')
            else:
                item.update(status='no_candidates', reason='No candidates for these queries in the selected sources')
        report['references'].append(item)
    if extraction['references']:
        report['status'] = 'completed_with_review'
    report['summary'] = {status: sum(r['status'] == status for r in report['references'])
                         for status in sorted({r['status'] for r in report['references']})}
    return report


def main():
    parser = argparse.ArgumentParser(description='Extract PDF references and retrieve bibliographic candidates')
    parser.add_argument('--pdf', required=True)
    parser.add_argument('--extractor', choices=('auto', 'grobid', 'local'), default='auto')
    parser.add_argument('--grobid-url', default=os.getenv('GROBID_URL'))
    parser.add_argument('--grobid-timeout', type=int, default=90)
    parser.add_argument('--sources', nargs='+', choices=SOURCES,
                        help='Defaults to Crossref, OpenAlex and PubMed when email is configured')
    parser.add_argument('--email', default=os.getenv('NCBI_EMAIL'))
    parser.add_argument('--extract-only', action='store_true')
    parser.add_argument('--limit', type=int, help='Check first N references; retain all others as not_checked')
    parser.add_argument('--timeout', type=int, default=20)
    parser.add_argument('--output', default='results/pdf_report.json')
    args = parser.parse_args()
    sources = tuple(dict.fromkeys(args.sources or (
        ('PubMed', 'Crossref', 'OpenAlex') if args.email else ('Crossref', 'OpenAlex')
    )))
    if args.extractor in ('auto', 'grobid') and not args.grobid_url:
        parser.error('Set GROBID_URL or --grobid-url for the approved remote server')
    if not args.extract_only and 'PubMed' in sources and (not args.email or '@' not in args.email):
        parser.error('Set NCBI_EMAIL or --email')
    if (args.limit is not None and args.limit < 1) or args.timeout < 1 or args.grobid_timeout < 1:
        parser.error('limit and timeout must be positive')
    try:
        report = run(args.pdf, args.email, args.extract_only, args.limit, args.timeout,
                     grobid_url=args.grobid_url, extractor=args.extractor,
                     grobid_timeout=args.grobid_timeout, sources=sources)
    except Exception as exc:
        # A document-level failure must still produce a report rather than zero verified references.
        report = {'software_version': VERSION, 'status': 'document_failed',
                  'error_type': type(exc).__name__, 'references': []}
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + '.tmp')
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(output)
    print(f"Status: {report['status']}")
    print(f"References: {len(report['references'])}")
    print(f'Report: {output.resolve()}')
    failed_search = any(
        result['status'] == 'request_failed'
        for reference in report['references']
        for result in reference.get('searches', {}).values()
    )
    return int(report['status'] != 'completed_with_review' or failed_search)


if __name__ == '__main__':
    raise SystemExit(main())
