#!/usr/bin/env python3
"""Index round-two Gazette hits without exporting the cached OCR windows.

Run with ``python -B kg_build/entities/career_third_source/build_evidence.py``.
The reviewed rows come from local annotations. Automated cues are leads.
"""

import csv
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


OUTPUT = Path(__file__).resolve().parent
ROOT = OUTPUT.parents[2]
REGISTRY = Path('sri_lanka_history/spine/sources/ocr_registry.tsv')
DECISIONS = Path('kg_build/entities/career_context_decisions.tsv')
HITS = Path('kg_build/seeded2/hits.tsv.gz')
GAZETTE = 'Ceylon Government Gazette'
SOURCE_EXTENSIONS = {'.pdf', '.md', '.txt', '.jsonl', '.html', '.xml'}
TITLE = re.compile(r'\bCeylon Government Gazette\b', re.I)
YEAR = re.compile(r'\b(?:18|19)\d{2}\b')
ISSUE = re.compile(r'_[EST]_([4-7]\d{3})(?=$|[-_ .])', re.I)
NUMBERED_ISSUE = re.compile(r'^(?:hue\s+|\d{5}-)?([4-7]\d{3})(?=$|[-_ .])', re.I)
TITLE_ISSUE = re.compile(r'\bno\.\s*([4-7],?\d{3})\b', re.I)
PART = re.compile(r'_p\d{5}$')
HONORIFIC = r'(?:(?:Mr|Mrs|Dr|Miss|Capt|Lieut|Maj|Hon)\.?\s+)?'
APPOINT_BEFORE = re.compile(
    r'\b(?:appoint(?:s|ed)?|appointment of)\s+' + HONORIFIC + r'$', re.I
)
APPOINT_AFTER = re.compile(
    r'^[ ,]*(?:(?:Esq|C\.?\s*C\.?\s*S)\.?[ ,]+)*'
    r'(?:to (?:be|act as|officiate as)|(?:was|is) (?:hereby )?appointed)\b', re.I
)
APPOINT_AS = re.compile(r'^[ ,]+(?:as\s+)?(?:assistant|acting|additional|deputy|chief)\b', re.I)
SPECIAL_OFFICER = re.compile(
    r'^\s*,?\s*(?:Esq\.?[ ,]*)?(?:a\s+)?Special Officer\s+appointed\s+under\s+'
    r'section\s+28\s+of\s+["“‘\']?(?:the\s+)?Waste Lands Ordinances?\b', re.I
)
SUCCESSION = re.compile(r'\b(?:vice|in succession to|in place of)\s+' + HONORIFIC + r'$', re.I)
TRANSFER = re.compile(
    r'^[ ,]+(?:[\w-]+[ ]+){0,4}(?:[\w-]+[, ]+)?(?:be )?transferred\b', re.I
)
BUDGET_VOTES = re.compile(r'\bfrom\s+vote\b.{1,55}\bto\s+vote\b', re.I)
MOTION = re.compile(r'\bmoved\s+(?:that\s+)?' + HONORIFIC + r'$', re.I)
MOTION_AFTER = re.compile(r'^\s+(?:be|was)\s+appointed\b', re.I)
PROPERTY = re.compile(
    r'\b(?:land settlement|Crown lands?|Waste Lands Ordinances?|land sale|land claim|'
    r'claims? to (?:the said|the|any) land|fiscal[’\']?s sale|co-claimants?)\b', re.I
)
LEGAL = re.compile(r'\b(?:last will|letters of administration|estate of the late|probate)\b', re.I)
PERSON = re.compile(
    r'(?<!\w)(?:[A-Z]\.\s*){1,5}(?:(?:[Dd]e|[Vv]an|[Vv]on|[Dd]ella|Mac)\s+)*'
    r'(?!(?:De|Van|Von|Della|Mac)\b)[A-Z][a-z]+(?:[A-Z][a-z]+|[-’\'][A-Z]?[a-z]+)*'
)
ROLL_HEADER = re.compile(r'^\s*Present\s*[:.\-—–]', re.I)
ROLL_END = re.compile(r'\b(?:minutes|confirmed|adjourned|read|resolution|absent|apologies)\b', re.I)
JOINT_CLAIM = re.compile(
    r'\(1\)\s*(?P<first>' + PERSON.pattern + r')\s*(?:[,;]\s*)?and\s*'
    r'\(2\)\s*(?P<second>' + PERSON.pattern + r')\s*[,;]?\s*(?:have\s+)?(?:made (?:a )?)?claim\w*\b'
)


def read_tsv(path, quoting=csv.QUOTE_MINIMAL):
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rt', encoding='utf-8', newline='') as stream:
        yield from csv.DictReader(stream, delimiter='\t', quoting=quoting)


def name_key(name):
    return ''.join(re.findall(r'[^\W_]+', name.casefold()))


def gazette_sources():
    rows = dict(enumerate(read_tsv(ROOT / REGISTRY), 2))
    sources = {}
    for row_number, row in rows.items():
        collection = row['collection']
        if collection != 'ceylon_gazettes' and not TITLE.search(row['title']):
            continue
        source_path = Path(row['source_path_relative'])
        year_hint = source_path.parts[1] if collection == 'ceylon_gazettes' else row['title']
        year = YEAR.search(row['date']) or YEAR.search(year_hint)
        if collection == 'ceylon_gazettes':
            issue = ISSUE.search(source_path.stem) or NUMBERED_ISSUE.match(source_path.stem)
        else:
            issue = TITLE_ISSUE.search(row['title'])
        sources[row['ocr_folder']] = dict(
            document_title=GAZETTE,
            registry_row=row_number,
            registry_collection=collection,
            source_pdf_catalog_path=source_path.as_posix(),
            publication_year=int(year[0]) if year else None,
            year_basis='registry_date' if YEAR.search(row['date']) else (
                'registry_path_year' if collection == 'ceylon_gazettes' else 'catalog_title'
            ),
            issue_hint=issue[1].replace(',', '') if issue else None,
            registry_ocr_downloaded=row['ocr_downloaded'],
        )
    return sources, len(rows)


def attendance_peers(window, matched):
    if not ROLL_HEADER.match(window) or not re.search(r'\bChairman\b', window[:110], re.I):
        return {}
    names = {name_key(name): name for name in PERSON.findall(ROLL_END.split(window, 1)[0])}
    if len(names) >= 4 and matched in names:
        del names[matched]
        return names
    return {}


def classify(window, name):
    # Window offsets were discarded by the original search. Scan every literal
    # occurrence and preserve the result as a cue at the source-line level.
    window = re.sub(r'[*_]+', '', window)
    name = re.sub(r'[*_]+', '', name.strip())
    matched = name_key(name)
    rules = set()
    co_claimants = {}
    occurrences = re.finditer(r'(?<!\w)' + re.escape(name) + r'(?!\w)', window, re.I)
    for hit in occurrences:
        before = window[max(0, hit.start() - 90):hit.start()]
        after = window[hit.end():hit.end() + 125]
        if APPOINT_BEFORE.search(before) and (APPOINT_AFTER.match(after) or APPOINT_AS.match(after)):
            rules.add('appointment_syntax')
        if SPECIAL_OFFICER.match(after):
            rules.add('statutory_signatory')
        if TRANSFER.match(after) and BUDGET_VOTES.search(before):
            rules.add('budget_transfer_wording')
        elif TRANSFER.match(after):
            rules.add('transfer_wording')
        if SUCCESSION.search(before):
            rules.add('succession_wording')
        if MOTION.search(before) and MOTION_AFTER.match(after):
            rules.add('appointment_motion')
        context = window[max(0, hit.start() - 250):hit.end() + 250]
        if PROPERTY.search(context):
            rules.add('property_context')
        if LEGAL.search(context):
            rules.add('probate_context')
    roster_peers = attendance_peers(window, matched)
    if roster_peers:
        rules.add('attendance_roll')
    for pair in JOINT_CLAIM.finditer(window):
        first, second = pair.group('first', 'second')
        for candidate, peer in ((first, second), (second, first)):
            if name_key(candidate) == matched and name_key(peer) != matched:
                co_claimants[name_key(peer)] = peer
    if co_claimants:
        rules.add('joint_claim_wording')
    return rules, roster_peers, co_claimants


def collect(sources, decisions):
    locations = {}
    coverage = Counter()
    total_seeds = set()
    all_gazette_docs = set()
    for row_number, row in enumerate(read_tsv(ROOT / HITS, csv.QUOTE_NONE), 2):
        seed, volume, line, match, window = (row[k] for k in ('qid', 'volume', 'line', 'match', 'text'))
        coverage['all_round2_cache_rows'] += 1
        total_seeds.add(seed)
        tag = volume if volume in sources else PART.sub('', volume)
        if tag not in sources:
            continue
        coverage['all_round2_gazette_cache_rows'] += 1
        all_gazette_docs.add(tag)
        if seed not in decisions:
            continue
        coverage['unsure_gazette_cache_rows'] += 1
        key = seed, volume, int(line)
        if key not in locations:
            locations[key] = dict(
                seed_key=seed, volume=volume, markdown_line=int(line), registry_tag=tag,
                **sources[tag], matches=set(), cached_windows={}, rules=set(), roster_peers={}, joint_claimants={},
            )
        loc = locations[key]
        loc['matches'].add(match.strip())
        digest = hashlib.sha256(window.encode('utf-8')).hexdigest()
        loc['cached_windows'].setdefault(digest, row_number)
        rules, peers, claimants = classify(window, match)
        loc['rules'].update(rules)
        loc['roster_peers'].update(peers)
        loc['joint_claimants'].update(claimants)
    coverage['all_round2_seeds_with_cache_hits'] = len(total_seeds)
    coverage['all_round2_gazette_registry_documents_with_hits'] = len(all_gazette_docs)
    return locations, coverage, total_seeds


def citation(loc):
    return {key: loc[key] for key in (
        'document_title', 'volume', 'markdown_line', 'registry_row', 'source_pdf_catalog_path',
        'publication_year', 'year_basis', 'issue_hint',
    )} | {
        'cache_path': HITS.as_posix(),
        'cache_windows': [dict(row=n, sha256=h) for h, n in loc['cached_windows'].items()],
        'registry_path': REGISTRY.as_posix(),
    }


def roster_leads(locations):
    by_pair = defaultdict(dict)
    for loc in locations:
        if not loc['issue_hint']:
            continue
        issue = loc['issue_hint']
        for key, name in loc['roster_peers'].items():
            pair = loc['seed_key'], key
            by_pair[pair].setdefault(issue, (name, citation(loc)))
    for (seed, key), issues in sorted(by_pair.items()):
        if len(issues) >= 2:
            yield dict(
                seed_key=seed, peer_name_key=key,
                status='lead', relationship='repeated_co_listing_on_attendance_rolls',
                issue_count=len(issues),
                observations=[dict(peer_name=name, citation=ref) for name, ref in issues.values()],
            )


def reviewed_leads(decisions, locations):
    with (OUTPUT / 'review_annotations.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            annotation = json.loads(line)
            seed = annotation['seed_key']
            row = decisions[seed]
            old_evidence = {item['id']: item for item in json.loads(row['evidence'])}
            partitions = {
                evidence_id: partition['partition_id']
                for partition in (json.loads(row['candidate_partitions']) or {}).get('candidates', [])
                for evidence_id in partition['evidence_ids']
            }
            refs = []
            for spec in annotation.pop('gazette'):
                volume, number = spec['volume'], spec['line']
                loc = locations[seed, volume, number]
                expected = spec.get('window_sha256_prefix')
                if expected and not any(h.startswith(expected) for h in loc['cached_windows']):
                    raise ValueError(f'Annotated window changed at {volume}:{number}')
                prior = [
                    item['id'] for item in old_evidence.values()
                    if item['source_type'] == 'existing_reading_note' and item['volume'] == volume
                    and item['locator'].endswith(f' line {number}')
                ]
                refs.append(citation(loc) | {
                    k: v for k, v in spec.items() if k not in ('line', 'volume')
                } | {'prior_baseline_reading_ids': prior})
            comparisons = []
            for evidence_id in annotation.pop('compare'):
                record = old_evidence[evidence_id]
                comparisons.append(dict(
                    evidence_id=evidence_id, candidate_partition=partitions.get(evidence_id),
                    **{k: record.get(k) for k in (
                        'source', 'locator', 'source_series', 'source_year', 'event_date',
                        'name', 'role', 'institution', 'place',
                    )},
                ))
            yield annotation | dict(
                seed_label=row['label'], baseline_decision=row['decision'],
                baseline_path=DECISIONS.as_posix(),
                gazette_citations=refs, baseline_comparisons=comparisons,
            )


def physical_source_checks(sources):
    # The archive path is documented in the workspace's source notes. Check
    # its presence and look for catalog filenames and OCR tags in this checkout.
    archive = Path('/home/jic823/Documents/ceylon/gazettes')
    pdf_names = {Path(source['source_pdf_catalog_path']).name for source in sources.values()}
    pdf_stems = {Path(name).stem for name in pdf_names}
    local_assets = []
    for path in ROOT.rglob('*'):
        if OUTPUT in path.parents or path.suffix.lower() not in SOURCE_EXTENSIONS or not path.is_file():
            continue
        relative = path.relative_to(ROOT)
        if path.name in pdf_names or any(PART.sub('', part) in sources for part in relative.parts):
            local_assets.append(relative.as_posix())
        elif path.stem in pdf_stems and re.search(r'gazet', relative.as_posix(), re.I):
            local_assets.append(relative.as_posix())
    return dict(documented_archive_path=str(archive), documented_archive_present=archive.is_dir(),
                workspace_catalog_or_ocr_tag_asset_matches=sorted(local_assets))


def write_jsonl(name, rows):
    with (OUTPUT / name).open('w', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + '\n')


def main():
    csv.field_size_limit(100_000_000)
    sources, registry_count = gazette_sources()
    baseline = list(read_tsv(ROOT / DECISIONS))
    unsure = {row['seed_key']: row for row in baseline if row['decision'] == 'unsure'}
    locations, counts, cached_seeds = collect(sources, unsure)
    if not locations:
        raise ValueError('No unsure seed Gazette hits joined to the registry')
    ordered = [locations[key] for key in sorted(locations)]
    rosters = list(roster_leads(ordered))
    reviewed = list(reviewed_leads(unsure, locations))
    write_jsonl('reviewed_evidence.jsonl', reviewed)
    write_jsonl('repeated_roster_leads.jsonl', rosters)
    write_jsonl('gazette_hit_index.jsonl', (
        dict(seed_key=loc['seed_key'], matched_names=sorted(loc['matches']),
             status='indexed_candidate', rule_cues=sorted(loc['rules']),
             co_listed_names=sorted(loc['roster_peers'].values()),
             joint_claimant_names=sorted(loc['joint_claimants'].values()), citation=citation(loc))
        for loc in ordered
    ))

    by_year = defaultdict(list)
    by_seed = defaultdict(list)
    rules = Counter()
    for loc in ordered:
        by_year[loc['publication_year']].append(loc)
        by_seed[loc['seed_key']].append(loc)
        rules.update(loc['rules'])
    coverage = dict(counts) | dict(
        corpus_scope='Existing round-two name-hit windows matched to Ceylon Government Gazette catalog metadata',
        limitations=[
            'Cached windows cover names and locations found by the prior seed search. Gazette pages and notices without hits are outside this index.',
            'Registry documents can be issue parts, duplicates or bound files. Issue hints come from catalog filenames or titles.',
            'The review used the cached windows. Page images and complete issue text were unavailable for verification.',
            'Rule cues and repeated co-listing are candidates. A repeated publication can describe the same event.',
        ],
        baseline_decisions=Counter(row['decision'] for row in baseline),
        unsure_seeds_with_any_cached_hit=len(set(unsure) & cached_seeds),
        unsure_seeds_with_gazette_hit=len(by_seed),
        unsure_seeds_without_gazette_hit=len(unsure) - len(by_seed),
        unsure_seeds_with_rule_cues=len({loc['seed_key'] for loc in ordered if loc['rules']}),
        unsure_gazette_unique_seed_volume_lines=len(ordered),
        unsure_gazette_unique_volume_lines=len({(loc['volume'], loc['markdown_line']) for loc in ordered}),
        unsure_gazette_registry_documents=len({loc['registry_tag'] for loc in ordered}),
        unsure_gazette_unique_seed_volume_lines_with_rule_cues=sum(bool(loc['rules']) for loc in ordered),
        cue_counts_by_seed_volume_line=rules,
        repeated_roster_seed_peer_pairs=len(rosters),
        repeated_roster_seeds=len({row['seed_key'] for row in rosters}),
        reviewed_seeds=len({row['seed_key'] for row in reviewed}),
        reviewed_evidence_by_status=Counter(row['status'] for row in reviewed),
        registry_rows_total=registry_count,
        registry_gazette_rows_by_collection=Counter(s['registry_collection'] for s in sources.values()),
        registry_gazette_collection_ocr_flags=Counter(
            s['registry_ocr_downloaded'] for s in sources.values() if s['registry_collection'] == 'ceylon_gazettes'
        ),
        physical_sources=physical_source_checks(sources),
        unsure_gazette_coverage_by_year={
            str(year): dict(seed_volume_lines=len(items), seeds=len({loc['seed_key'] for loc in items}),
                            registry_documents=len({loc['registry_tag'] for loc in items}))
            for year, items in sorted(by_year.items(), key=lambda item: item[0] or 0)
        },
    )
    (OUTPUT / 'coverage.json').write_text(json.dumps(coverage, indent=2, sort_keys=True) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
