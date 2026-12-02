"""Validate a reviewed analysis and publish an immutable daily edition.

--check never changes publication state. Git commit/push remains explicit.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from collect import parse_ranking

ROOT = Path(__file__).resolve().parents[2]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def require(value, message):
    if not value:
        raise ValueError(message)

def nonempty(value):
    return isinstance(value, str) and bool(value.strip())

def validate(state):
    snapshot = json.loads((state / 'snapshot.json').read_text())
    analysis = json.loads((state / 'analysis.json').read_text())
    review = json.loads((state / 'review.json').read_text())
    images = json.loads((state / 'images.json').read_text())
    date = snapshot['date']
    require(re.fullmatch(r'\d{4}-\d{2}-\d{2}', date), 'Invalid date')
    datetime.strptime(date, '%Y-%m-%d')
    require(analysis['date'] == date and review['date'] == date, 'Edition dates differ')
    require(snapshot['rankingUrl'] == 'https://github.com/trending?since=daily' and snapshot['period'] == 'daily' and snapshot['language'] == 'all', 'Invalid ranking scope')
    require(datetime.fromisoformat(snapshot['capturedAt']).astimezone(ZoneInfo('Asia/Seoul')).date().isoformat() == date, 'Capture date mismatch')
    require(review.get('approved') is True and review.get('responseComplete') is True, 'Completed analysis and approval required')
    provider = review.get('analysisProvider', 'chatgpt')
    require(provider in {'chatgpt', 'codex'}, 'Unsupported analysis provider')
    if provider == 'chatgpt':
        require(nonempty(review.get('conversationUrl')) and review['conversationUrl'].startswith('https://chatgpt.com/'), 'Missing ChatGPT provenance')
        require(review.get('responseSha256') == digest(state / 'chatgpt-response.txt'), 'Response changed after review')
    else:
        research = state / 'codex-research.md'
        require(research.is_file() and review.get('researchSha256') == digest(research), 'Codex research changed after review')
    require('[DailyK-GitHub:' + date + ']' in (state / 'request.txt').read_text(), 'Request edition marker missing')
    for name in ['snapshot', 'analysis', 'images']:
        require(review.get(name + 'Sha256') == digest(state / (name + '.json')), name + ' changed after review')
    require(nonempty(analysis.get('intro')), 'Missing intro')
    count = snapshot.get('itemCount', 10)
    require(type(count) is int and count > 0, 'Invalid snapshot count')
    require(len(snapshot['items']) == len(analysis['items']) == len(images) == count, 'Every captured entry is required')
    if 'itemCount' in snapshot:
        captured = parse_ranking((state / 'trending.html').read_text())
        require([{k: i[k] for k in ['rank', 'repo', 'starsToday', 'starsTotal', 'forks', 'language']} for i in captured] == [{k: i.get(k) for k in ['rank', 'repo', 'starsToday', 'starsTotal', 'forks', 'language']} for i in snapshot['items']], 'Snapshot differs from full captured ranking')
    require(len({i['repo'] for i in snapshot['items']}) == count, 'Duplicate repository')
    checks = review.get('items', [])
    require(len(checks) == count, 'Every captured entry needs a source review')
    output = []
    for rank, (original, item, image, check) in enumerate(zip(snapshot['items'], analysis['items'], images, checks), 1):
        repo = original['repo']
        require(re.fullmatch(r'[\w.-]+/[\w.-]+', repo), 'Invalid repository')
        require(item['repo'] == image['repo'] == check['repo'] == repo and item['rank'] == original['rank'] == rank, 'Ranking/order mismatch')
        require(type(original['starsToday']) is int and original['starsToday'] >= 0, 'Invalid stars')
        require(check.get('factsChecked') is True and check.get('imageChecked') is True and nonempty(check.get('notes')), 'Source/image review incomplete')
        for field in ['title', 'summary', 'useCase', 'requirements']:
            require(nonempty(item.get(field)), 'Missing ' + field)
        emphasis = item.get('emphasis', [])
        require(isinstance(emphasis, list) and len(emphasis) <= 3 and all(nonempty(p) and (p in item['summary'] or p in item['requirements']) for p in emphasis), 'Invalid emphasis phrases')
        require(isinstance(item.get('explanation'), list) and len(item['explanation']) > 0 and all(map(nonempty, item['explanation'])), 'Missing explanation')
        require(isinstance(item.get('sources'), list) and item['sources'], 'Missing sources')
        for source in item['sources']:
            require(nonempty(source.get('label')) and source.get('url', '').startswith('https://'), 'Invalid source URL')
        require(re.fullmatch(r'[\w-]+\.(png|jpg|webp)', image['file']), 'Unsafe image filename')
        file = state / 'images' / image['file']
        require(file.is_file() and file.stat().st_size > 100 and file.stat().st_size < 15_000_000, 'Missing/invalid image')
        require(image.get('sha256') == digest(file), 'Image changed after review')
        data = file.read_bytes()
        require(data.startswith(b'\x89PNG\r\n\x1a\n') or data.startswith(b'\xff\xd8\xff') or (data.startswith(b'RIFF') and data[8:12] == b'WEBP'), 'Unsupported image bytes')
        require(nonempty(image.get('alt')) and nonempty(image.get('caption')) and image.get('sourceUrl', '').startswith('https://'), 'Missing image attribution')
        output.append({**{k: item[k] for k in ['rank', 'repo', 'title', 'summary', 'explanation', 'useCase', 'requirements', 'sources']},
                       'emphasis': emphasis, 'url': f'https://github.com/{repo}', 'starsToday': original['starsToday'],
                       **{k: original[k] for k in ['starsTotal', 'forks', 'language'] if k in original},
                       'image': {'src': f"/daily-k/data/github/images/{date}/{image['file']}", **{k: image[k] for k in ['alt', 'caption', 'sourceUrl']}}})
    picks = analysis.get('recommendations', [])
    if 'recommendations' in analysis:
        repos = {item['repo'].lower() for item in output}
        require(isinstance(picks, list) and len(picks) == 3 and all(
            isinstance(pick, dict) and nonempty(pick.get('repo'))
            and re.fullmatch(r'[\w.-]+/[\w.-]+', pick['repo']) and pick['repo'].lower() not in repos
            and nonempty(pick.get('title')) and nonempty(pick.get('imageUrl'))
            and re.fullmatch(r'https://avatars\.githubusercontent\.com/u/\d+\?v=4', pick['imageUrl'])
            and nonempty(pick.get('reason')) and len(pick['reason'].splitlines()) == 1
            for pick in picks
        ) and len({pick['repo'].lower() for pick in picks}) == 3, 'Expected three distinct recommendations outside the official ranking')
    return {'schemaVersion': 1, 'date': date, **({'itemCount': count} if 'itemCount' in snapshot else {}), 'capturedAt': snapshot['capturedAt'],
            **({'recommendations': [{k: pick[k] for k in ('repo', 'title', 'reason', 'imageUrl')} for pick in picks]} if picks else {}),
            'publishedAt': datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),
            'rankingUrl': snapshot['rankingUrl'], 'intro': analysis['intro'], 'items': output}, images

def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')
    os.replace(f.name, path)

def publish(state, root=ROOT, check=False):
    brief, images = validate(state)
    date = brief['date']
    # Validate both destinations before writing. Existing editions are immutable.
    for folder in ['public', 'docs']:
        path = root / folder / 'data/github' / f'{date}.json'
        if path.exists():
            existing = json.loads(path.read_text())
            brief['publishedAt'] = existing['publishedAt']
            require(existing == brief, 'Edition already published with different content; preserve it and review a correction separately')
        for image in images:
            published = root / folder / 'data/github/images' / date / image['file']
            require(not published.exists() or digest(published) == image['sha256'], 'Published image differs; preserve the original')
    if check:
        return {'checked': True, 'date': date, 'count': len(brief['items'])}
    lock = root / '.github-publish.lock'
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        for folder in ['public', 'docs']:
            base = root / folder / 'data/github'
            target = base / 'images' / date
            target.mkdir(parents=True, exist_ok=True)
            for image in images:
                shutil.copyfile(state / 'images' / image['file'], target / image['file'])
            atomic_json(base / f'{date}.json', brief)
            index_path = base / 'index.json'
            index = json.loads(index_path.read_text()) if index_path.exists() else {'schemaVersion': 1, 'editions': []}
            entries = [e for e in index['editions'] if e['date'] != date]
            entries.append({'date': date, 'path': f'{date}.json', 'count': len(brief['items'])})
            atomic_json(index_path, {'schemaVersion': 1, 'editions': sorted(entries, key=lambda e: e['date'], reverse=True)})
    finally:
        os.close(fd)
        lock.unlink()
    return {'written': True, 'date': date, 'count': len(brief['items']), 'gitPushRequired': True}

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    print(json.dumps(publish(args.state, check=args.check)))
