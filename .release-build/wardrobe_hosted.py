"""Build the new Workshop release from its verified source commit on GitHub Actions."""

from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import uuid
import zipfile

import package_release as package


ROOT = Path.cwd()
REPO = os.environ['GITHUB_REPOSITORY']
TAG = os.environ['WORKSHOP_TAG']
SOURCE = os.environ['WORKSHOP_SOURCE']


def gh(*args):
    return subprocess.check_output(['gh', *args, '-R', REPO], encoding='utf-8')


def build(job):
    entry, game, prior = job
    card = package.project.read(ROOT / entry)
    preview = ROOT / card['preview']
    path = ROOT / card['model']
    meta = package.project.read(ROOT / card['metadata'])
    assert card['counts']['costumes'] > 0 and path.is_file()
    filename = f'{game.lower()}_{card["id"]}_Workshop.wpk'
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / filename
        if filename not in prior:
            identity = uuid.uuid5(uuid.NAMESPACE_URL, f'https://luvpet/workshop/{game}/{card["id"]}')
            item = str(10**18 + (identity.int & ((1 << 59) - 1)))
            report = {'id': card['id'], 'root': str(path.parent), 'entry': str(path), 'title': card['name'],
                      'publishedfileid': item, 'metadata_guid': str(identity), 'package_id': item}
            raw = Path(tmp) / f'{item}.lpk'
            package.build(report, raw)
            package.verify(raw, report)
            config = {'file': '', 'fileId': item, 'lpkFile': raw.name, 'previewFile': 'preview.png',
                      'metaData': str(identity), 'type': 0, 'stereoMode': 0, 'title': card['name'],
                      'author': '', 'description': meta['description']}
            with zipfile.ZipFile(target, 'w', zipfile.ZIP_STORED) as archive:
                archive.write(preview, f'{item}/preview.png')
                archive.write(raw, f'{item}/{raw.name}')
                archive.writestr(f'{item}/config.json', package.encode(config))
            with zipfile.ZipFile(target) as archive:
                assert archive.testzip() is None, filename
            size = target.stat().st_size
            with target.open('rb') as stream:
                digest = 'sha256:' + hashlib.file_digest(stream, 'sha256').hexdigest()
            for attempt in range(3):
                try:
                    gh('release', 'upload', TAG, str(target), '--clobber')
                    break
                except subprocess.CalledProcessError:
                    if attempt == 2:
                        raise
                    time.sleep(5 * (attempt + 1))
        else:
            size, digest = prior[filename]
        print(filename, size, flush=True)
    return dict(id=card['id'], name=card['name'], group=card['group'], file=filename, entry=entry,
                cover=card['preview'], bytes=size, costumes=card['counts']['costumes'],
                voices=card['counts']['voices'], sourceRef=SOURCE), digest


def assets():
    release = json.loads(gh('release', 'view', TAG, '--json', 'isDraft,assets,targetCommitish'))
    assert release['isDraft'] and release['targetCommitish'] == SOURCE
    return {row['name']: row for row in release['assets'] if row['state'] == 'uploaded' and row['digest']}


def main():
    present = subprocess.run(['gh', 'release', 'view', TAG, '-R', REPO], capture_output=True)
    if present.returncode:
        assert b'release not found' in present.stderr.lower(), present.stderr
        name = REPO.split('/')[-1].removesuffix('Live2D-Workshop')
        gh('release', 'create', TAG, '--draft', '--target', SOURCE,
           '--title', f'{name} 创意工坊角色库 1.1.0',
           '--notes', '全库加入原生衣装列表。点选衣装后自动换装并退出菜单。')
    previous = {k: (v['size'], v['digest']) for k, v in assets().items()}
    index = package.project.read(ROOT / 'workshop/catalog.json')
    jobs = [(entry, index['game'], previous) for entry in index['characters']]
    with ProcessPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(build, jobs))
    remote = assets()
    assert all(remote[card['file']]['digest'] == digest and remote[card['file']]['size'] == card['bytes']
               for card, digest in results)
    models = [card for card, _ in results]
    path = Path('catalog.json')
    path.write_bytes(package.encode(dict(version=TAG, models=models)))
    gh('release', 'upload', TAG, str(path), '--clobber')
    assert assets()[path.name]['digest'] == 'sha256:' + hashlib.sha256(path.read_bytes()).hexdigest()
    print('Verified draft release assets:', len(models), flush=True)


if __name__ == '__main__':
    main()
