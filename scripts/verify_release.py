"""Check both Windows editions in isolation, including the actual embedded payload."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'Release'
VERSION = json.loads((ROOT / 'package.json').read_text('utf8'))['version']
PREFIX = 'Rejuice-' + VERSION


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify_update(install, env, home, folder, files):
    """Update an isolated installed copy with a linked workspace and private files."""
    import sqlite3
    from contextlib import closing

    def stage(target, success):
        result = subprocess.run([install, '--stage-installed', target], env=env, timeout=150)
        require(result.returncode == (0 if success else 1), 'Unexpected update result')
        require(not list(target.glob('.rejuice-update-*')), 'Update did not finish cleanup')

    state = home / 'Local' / 'Rejuice'
    linked = home / 'Custom data'
    dbs = [state/'Data'/'echo.sqlite3', linked/'echo.sqlite3', linked/'Versions.sqlite3',
           linked/'Watchlist.sqlite3', linked/'example'/'Index.sqlite3', folder/'Data'/'echo.sqlite3']
    for db in dbs:
        db.parent.mkdir(exist_ok=True, parents=True)
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute('CREATE TABLE saved (name TEXT)')
            conn.execute('INSERT INTO saved VALUES (?)', (db.name,))
    settings = {state/'library.json':json.dumps({'library':str(linked)}),
                state/'updates.json':'{"enabled":false}', folder/'custom.txt':'keep',
                folder/'_rejuice'/'my-private-note.txt':'user file'}
    for path, value in settings.items():
        path.write_text(value, 'utf8')
    preserved = {f:digest(f) for f in dbs+list(settings)+[folder/'installed.flag']}

    # Force a sharing violation after the first replacement, then retry.
    first, locked = folder/'Community-Beta.txt', folder/'README.md'
    first.write_bytes(b'old release')
    locked.write_bytes(b'previous guide')
    with locked.open('rb'):
        stage(folder, False)
    require(first.read_bytes() == b'old release' and locked.read_bytes() == b'previous guide',
            'Rollback did not restore old files')
    stage(folder, True)
    require(all(digest(folder/name)==sha for name,sha in files.items()), 'Incomplete in-place repair')
    require(all(digest(f)==sha for f,sha in preserved.items()), 'Workspace or user file changed')
    print('In-place repair, rollback, private files and',len(dbs),'SQLite databases verified')


def verify():
    install = OUT / (PREFIX + '-Setup-Win64.exe')
    portable = OUT / (PREFIX + '-Portable-Win64.zip')
    lines = (OUT / 'SHA256.txt').read_text('ascii').splitlines()
    require(lines == [digest(p) + '  ' + p.name for p in (portable, install)], 'Checksum mismatch')
    tag = os.environ.get('GITHUB_REF', '')
    if tag.startswith('refs/tags/'):
        require(tag == 'refs/tags/v' + VERSION, 'Tag must match the package version')
    with zipfile.ZipFile(portable) as package:
        require(package.testzip() is None, 'Corrupt archive')
        files = {}
        for name in package.namelist():
            parts = name.lower().split('/')
            require(name not in files and not set(parts) & {'', '..', 'data', 'private', 'raw_files', 'installed.flag'},
                    'Unexpected file ' + name)
            require(not name.lower().endswith(('.rjuice', '.db', '.sqlite3', '.pem', '.env', '.sdf', '.pdb', '.py', '.lnk')), name)
            content = package.read(name)
            if name.startswith(('_rejuice/bin/', 'Rejuice.exe')) or name.endswith(('.md', '.html', '.js')):
                for encoding in ('utf8', 'utf-16le'):
                    require('c:\\users\\'.encode(encoding) not in content.lower(), 'Profile path in ' + name)
            files[name] = hashlib.sha256(content).hexdigest()
    for name in ['Licenses/GPL-3.0.txt', 'Licenses/THIRD_PARTY.md', '_rejuice/runtime/ThirdPartyNotices.txt',
                 '_rejuice/bin/RejuiceReader.dll', 'Rejuice.exe']:
        require(name in files, name)
    require(files['Licenses/GPL-3.0.txt'] == digest(ROOT / 'LICENSE'), 'License mismatch')
    with tempfile.TemporaryDirectory() as work:
        home = Path(work)
        env = dict(os.environ, LOCALAPPDATA=str(home / 'Local'))
        occupied = home / 'occupied'
        occupied.mkdir()
        marker = occupied / 'keep.txt'
        marker.write_text('keep')
        result = subprocess.run([install, '--stage-installed', occupied], env=env, timeout=60)
        require(result.returncode == 1 and marker.read_text() == 'keep' and len(list(occupied.iterdir())) == 1,
                'Installer overwrote a nonempty directory')
        for mode in ('--extract', '--stage-installed'):
            folder = home / ('Test build ' + mode)
            installed = mode == '--stage-installed'
            if installed:
                folder.mkdir()
            subprocess.run([install, mode, folder], check=True, env=env, timeout=120)
            actual = {p.relative_to(folder).as_posix():digest(p) for p in folder.rglob('*') if p.is_file()}
            require(('installed.flag' in actual) == installed, 'Wrong workspace mode')
            actual.pop('installed.flag', None)
            require(files == actual, 'Embedded files differ from portable archive')
            state = home / 'Local' / 'Rejuice' if installed else folder
            result = subprocess.run([folder / 'Rejuice.exe', '--self-test'], env=env, timeout=150)
            report = json.loads((state / 'Rejuice-Self-Test.json').read_text('utf8'))
            require(result.returncode == 0 and report['ok'] and report['version'] == VERSION
                    and 'Local schematic icons' in report['checks'] and 'Offline update manager' in report['checks']
                    and 'Portable snapshots' in report['checks'] and len(report['checks']) >= 11, str(report))
            require(not (state / 'Data').exists(), 'Smoke test created a real workspace')
            if installed:
                verify_update(install, env, home, folder, files)
            else:
                refused = subprocess.run([install, '--stage-installed', folder], env=env, timeout=90)
                require(refused.returncode == 1 and not (folder/'installed.flag').exists(),
                        'Setup attempted to update a portable folder')
            print(mode, len(actual), 'verified files,', len(report['checks']), 'offline checks passed')


if __name__ == '__main__':
    verify()
