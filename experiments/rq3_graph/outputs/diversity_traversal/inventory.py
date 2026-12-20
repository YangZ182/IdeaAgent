"""Read-only AMI inventory and reproducible query preparation."""
import hashlib
import json
import re
import tarfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path('D:/projects/IdeaAgent')
SNAPSHOT = ROOT / 'figures/ami20-multi-idea-20261216/snapshot'
OUT = ROOT / 'artifacts/runs/rq3/prepared'
SERIES = ['ES2008', 'ES2003', 'ES2014', 'TS3010', 'IS1007', 'ES2007']


def write(name, value):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    words = {}
    skipped = []
    with tarfile.open(SOURCE / '.idea-agent/ami_manual_1.6.1.tar.gz') as archive:
        for member in archive:
            match = re.fullmatch(r'words/([A-Z]{2}\d{4}[abcd])\.([A-D])\.words.xml', member.name)
            if not match or match[1][:-1] not in SERIES:
                continue
            for element in ET.fromstring(archive.extractfile(member).read()):
                if element.tag != 'w' or element.get('punc') or not (element.text or '').strip():
                    continue
                try:
                    start, end = float(element.get('starttime')), float(element.get('endtime'))
                    assert 0 <= start <= end
                except (TypeError, ValueError, AssertionError):
                    skipped.append({'file': member.name, 'attributes': element.attrib, 'text': element.text})
                    continue
                words.setdefault(match[1], []).append(dict(start=start, end=end, speaker=match[2], text=element.text, word_id=next(iter(element.attrib.values()))))
    cards, queries, inventory = [], [], []
    for series in SERIES:
        record = json.loads((SNAPSHOT / 'records' / (series + 'a.json')).read_text(encoding='utf-8-sig'))
        meeting_id = record['meeting']['id']
        folder = SNAPSHOT / 'files/.idea-agent/runtime/meetings' / meeting_id
        chunks = json.loads((folder / 'input.json').read_text(encoding='utf-8-sig'))
        extraction = json.loads((folder / 'ideas.json').read_text(encoding='utf-8-sig'))
        digest = hashlib.sha256(json.dumps([{k: v for k, v in c.items() if k != 'events'} for c in chunks], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        assert digest == extraction['transcript_hash']
        for card in extraction['extraction']['ideas']:
            evidence = [chunks[i] for i in card['evidence_ids']]
            assert evidence and all(c['content'].strip() for c in evidence)
            cards.append(dict(card_id=card['idea_id'], series_id=series, meeting_id=series+'a', title=card['title'], description=card['description'], evidence=evidence, source='frozen_asr_extraction', transcript_hash=digest))
        for stage in 'abcd':
            meeting = series + stage
            items = sorted(words[meeting], key=lambda w: (w['start'], w['end'], w['speaker'], w['word_id']))
            duration = max(w['end'] for w in items)
            write('transcripts/' + meeting + '.json', items)
            count = 0
            if stage != 'a':
                for end in range(180, int(duration)+1, 180):
                    selected = [w for w in items if end-90 <= w['start'] and w['end'] <= end]
                    queries.append(dict(query_id=f'{meeting}_Q{end//180:02d}', series_id=series, meeting_id=meeting, split='dev' if series in SERIES[:2] else 'test', start_time=end-90, end_time=end, words=selected, query_text='\n'.join(f"{w['speaker']}: {w['text']}" for w in selected), history_meetings=[series+s for s in 'abc' if s < stage]))
                    count += 1
            inventory.append(dict(meeting_id=meeting, last_word_end=duration, queries=count, words=len(items)))
    assert len(cards) == 25 and sum(len(c['evidence']) for c in cards) == 123
    assert len(queries) == 200 and sum(q['split']=='dev' for q in queries) == 73
    write('cards_a.json', cards)
    write('queries.json', queries)
    write('inventory.json', inventory)
    write('excluded_words.json', skipped)
    write('split.json', dict(dev=SERIES[:2], test=SERIES[2:], seed=42))
    print(json.dumps(dict(cards=len(cards), queries=len(queries), excluded_words=len(skipped), output=str(OUT))))


if __name__ == '__main__':
    main()
