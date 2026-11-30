#!/usr/bin/env python3
"""Recheck the cited OCR and compare the reviewed pre-1905 roster cohorts."""

import csv
import gzip
import hashlib
import html
import itertools
import json
import re
import unicodedata
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENTITIES = ROOT / 'kg_build/entities'
READINGS = ROOT / 'kg_build/seeded2/read'
OCR = ROOT / 'ocr_chandra/out_chandra2'
MANIFEST = ENTITIES / 'career_network_cohorts.json'
RESULTS = ENTITIES / 'career_network_results.jsonl'
EXCLUSIONS = ENTITIES / 'career_network_exclusions.jsonl'


def key(text):
    text = html.unescape(re.sub(r'<[^>]+>|[—–]', ' ', text))
    text = unicodedata.normalize('NFKD', text.casefold())
    return ' '.join(re.findall(r'[a-z0-9]+', text.encode('ascii', 'ignore').decode()))


def bounds(locator):
    first, _, last = locator.partition('-')
    return int(first), int(last or first)


def check(condition, reference):
    if not condition:
        raise ValueError(f'Verification failed for {reference}')


def contains(text, phrase):
    return f' {key(phrase)} ' in f' {key(text)} '


@cache
def load_lines(source):
    return source.read_text(encoding='utf-8').split('\n')


class Corpus:
    def __init__(self, volumes):
        self.volumes = volumes
        self.paths = {}
        for code, (year, _, volume, _) in volumes.items():
            if year >= 1905:
                raise ValueError(f'Edition outside scope: {volume}')
            source, = (OCR / volume).glob('*/*.md')
            self.paths[code] = source

    def citation(self, code, locator):
        year, edition, volume, edition_id = self.volumes[code]
        return {
            'source': self.paths[code].relative_to(ROOT).as_posix(),
            'locator': f'OCR line(s) {locator}',
            'publication_year': year,
            'edition': edition,
            'edition_id': edition_id,
            'volume': volume,
        }

    def window(self, code, locator):
        lines = load_lines(self.paths[code])
        first, last = bounds(locator)
        check(0 < first <= last <= len(lines), self.citation(code, locator))
        return '\n'.join(lines[first-1:last])

    def verified_citation(self, code, locator, cue):
        ref = self.citation(code, locator)
        check(contains(self.window(code, locator), cue), (ref, cue))
        return ref

    def member(self, code, fields, roster_locator):
        name, role, locator, role_cue, *variant = fields
        first, last = bounds(locator)
        roster_start, roster_end = bounds(roster_locator)
        check(roster_start <= first <= last <= roster_end, (code, fields))
        printed = variant[0] if variant else name
        text = self.window(code, locator)
        adjacent = (contains(text, f'{role_cue} {printed}') or
                    contains(text, f'{printed} {role_cue}'))
        check(adjacent, (code, locator, printed, role_cue))
        record = {'name': name, 'name_key': key(name), 'role': role,
                  'locator': self.citation(code, locator)['locator']}
        if variant:
            record['name_in_ocr'] = printed
        return record


@cache
def seed_readings(seed):
    path = READINGS / f'{seed}.json'
    data = json.loads(path.read_text())
    check(data['qid'] == seed, path)
    return path.relative_to(ROOT).as_posix(), data


def reading_refs(seed, citation, locator):
    source, data = seed_readings(seed)
    first, last = bounds(locator)
    return [
        {'source': source, 'locator': f'chunks[{index}]',
         'ocr_line': int(chunk['line']), 'role_in_reading': chunk.get('role'),
         'same_in_reading': chunk.get('same')}
        for index, chunk in enumerate(data['chunks'])
        if chunk.get('volume') == citation['volume']
        and str(chunk.get('line')).isdigit()
        and first <= int(chunk['line']) <= last
    ]


def checked_table(reference):
    source, locator, name, role = reference
    table, row = re.fullmatch(r'(\S+) rows\[(\d+)\]', locator).groups()
    with gzip.open(ROOT / source, 'rt') as stream:
        record = next(record for record in map(json.loads, stream) if record['id'] == table)
    cells = record['rows'][int(row)]
    check(any(contains(cell, name) for cell in cells), reference)
    check(any(contains(cell, role) for cell in cells), reference)
    return {'source': source, 'locator': locator, 'name': name, 'role': role,
            'publication_year': record['year']}


def roster(corpus, case, fields):
    code, locator, heading, members = fields
    citation = corpus.verified_citation(code, locator, heading)
    people = [corpus.member(code, member, locator) for member in members]
    check(people[0]['name'] == seed_readings(case['seed_key'])[1]['label'], citation)
    check(len(people) == len({person['name_key'] for person in people}), citation)
    fingerprint = hashlib.sha256(key(corpus.window(code, locator)).encode()).hexdigest()
    return {
        **citation,
        'roster_key': f"{citation['publication_year']}|{case['cohort_key']}",
        'site': case['site'],
        'office': case['office'],
        'normalized_ocr_sha256': fingerprint,
        'candidate': people[0],
        'staff_checked': people[1:],
        'seeded2_read_refs': reading_refs(case['seed_key'], citation, locator),
    }


def compare_rosters(first, second):
    if (first['publication_year'] == second['publication_year']
            or first['edition_id'] == second['edition_id']
            or first['normalized_ocr_sha256'] == second['normalized_ocr_sha256']):
        return None
    a, b = ({person['name_key']: person for person in roster['staff_checked']}
            for roster in (first, second))
    common = sorted(a.keys() & b.keys())
    if len(common) < 2:
        return None
    # The reviewed staff must show a role or personnel change across issues.
    first_staff = {(name, member['role']) for name, member in a.items()}
    second_staff = {(name, member['role']) for name, member in b.items()}
    if first_staff == second_staff and first['candidate']['role'] == second['candidate']['role']:
        return None
    return {
        'roster_keys': [first['roster_key'], second['roster_key']],
        'peer_count': len(common),
        'shared_peers': [
            {'name_key': name, 'name': a[name]['name'],
             'roles': [a[name]['role'], b[name]['role']],
             'name_forms': [row.get('name_in_ocr', row['name']) for row in (a[name], b[name])],
             'locators': [a[name]['locator'], b[name]['locator']]}
            for name in common
        ],
    }


def held_listing(corpus, seed, fields):
    code, locator, cue, cohort, site, office, member, baseline_ids = fields
    ref = corpus.verified_citation(code, locator, cue)
    return {
        **ref, 'cohort_key': cohort, 'site': site, 'office': office,
        'candidate': corpus.member(code, member, locator),
        'seeded2_read_refs': reading_refs(seed, ref, locator),
        'baseline_comparison_ids': baseline_ids,
        'status': 'hold_apart',
    }


def run_case(corpus, case, baseline):
    seed = case['seed_key']
    rosters = [roster(corpus, case, fields) for fields in case['rosters']]
    check(len({r['roster_key'] for r in rosters}) == len(rosters), seed)
    check(any(r['seeded2_read_refs'] for r in rosters), seed)
    pairs = [pair for a, b in itertools.combinations(rosters, 2)
             if (pair := compare_rosters(a, b)) is not None]
    check({roster_key for pair in pairs for roster_key in pair['roster_keys']}
          == {r['roster_key'] for r in rosters}, seed)
    holds = [held_listing(corpus, seed, fields) for fields in case.get('held_apart', [])]
    ids = set(case['baseline_ids'])
    for hold in holds:
        ids.update(hold['baseline_comparison_ids'])
    check(ids <= baseline[seed], (seed, ids - baseline[seed]))
    context = [
        corpus.verified_citation(*fields) for fields in case.get('site_support', [])
    ] + [checked_table(fields) for fields in case.get('other_support', [])]
    return {
        'seed_key': seed,
        'label': seed_readings(seed)[1]['label'],
        'cohort_key': case['cohort_key'],
        'site': case['site'],
        'office': case['office'],
        'status': 'supported_roster_link',
        'assessment': case['assessment'],
        'baseline_path': 'kg_build/entities/career_context_decisions.tsv',
        'baseline_comparison_ids': case['baseline_ids'],
        'rosters': rosters,
        'comparisons': pairs,
        'held_apart': holds,
        'supporting_citations': context,
    }


def run_exclusion(corpus, entry):
    seed = entry['seed_key']
    refs = []
    for code, window, cue in entry['sources']:
        citation = corpus.verified_citation(code, window, cue)
        refs.append({**citation, 'seeded2_read_refs': reading_refs(seed, citation, window)})
    if entry['classification'] in {'same_volume_duplicate', 'same_edition_copy'}:
        check(len({ref['edition_id'] for ref in refs}) == 1, entry)
    if entry['classification'] == 'reprinted_event':
        check(len({ref['publication_year'] for ref in refs}) > 1, entry)
        for code, window, _ in entry['sources']:
            passage = corpus.window(code, window)
            for term in ['1879', 'C. P. Dias', 'J. A. Perera', 'October 14']:
                check(contains(passage, term), (entry['classification'], code, term))
    seen = {str(note['ocr_line']) for ref in refs for note in ref['seeded2_read_refs']}
    check(set(entry['read_lines']) <= seen, entry)
    return {k: entry[k] for k in ['seed_key', 'cohort_key', 'classification', 'reason']} | {
        'status': 'excluded', 'sources': refs,
    }


def load_baseline(seeds):
    csv.field_size_limit(10_000_000)
    with (ENTITIES / 'career_context_decisions.tsv').open() as stream:
        return {r['seed_key']: {a['id'] for a in json.loads(r['evidence'])}
                for r in csv.DictReader(stream, delimiter='\t') if r['seed_key'] in seeds}


def write_jsonl(path, rows):
    with path.open('w', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')


def main():
    manifest = json.loads(MANIFEST.read_text())
    corpus = Corpus(manifest['volumes'])
    cases = manifest['cases']
    baseline = load_baseline({case['seed_key'] for case in cases})
    results = [run_case(corpus, case, baseline) for case in cases]
    exclusions = [run_exclusion(corpus, case) for case in manifest['exclusions']]
    write_jsonl(RESULTS, results)
    write_jsonl(EXCLUSIONS, exclusions)
    print(f"{len(results)} cohorts, {sum(len(r['comparisons']) for r in results)} "
          f"passing edition pairs, {len(exclusions)} exclusions")


if __name__ == '__main__':
    main()
