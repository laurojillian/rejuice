"""Opt-in public release checks. No account, workspace access or automatic execution."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

import engine
from page_export import downloads

VERSION = '0.9.5'
REPO = 'laurojillian/rejuice'
WEB = 'https://github.com/' + REPO
API = 'https://api.github.com/repos/' + REPO
FLOW = '.github/workflows/release.yml'
DAY = 86400
MIB = 1024**2
TAG = re.compile(r'v(0|[1-9][0-9]{0,6})\.(0|[1-9][0-9]{0,6})\.(0|[1-9][0-9]{0,6})')
HOSTS = {'api.github.com', 'github.com', 'release-assets.githubusercontent.com',
         'objects.githubusercontent.com'}


class UpdateError(Exception):
    pass


def number(tag):
    match = TAG.fullmatch(tag) if isinstance(tag, str) else None
    return tuple(map(int, match.groups())) if match else ()


def load(path):
    defaults = dict(enabled=False, download=False, beta=VERSION.startswith('0.'),
                    days=1, skip='', last=0, later=0, attempt=0)
    try:
        if path.stat().st_size > 4096:
            raise ValueError
        raw = json.loads(path.read_bytes())
        if not isinstance(raw, dict) or any(type(raw.get(k)) is not type(v) for k,v in defaults.items()):
            raise ValueError
        if raw['days'] not in (1, 7) or (raw['skip'] and not number(raw['skip'])):
            raise ValueError
        for key in ('last', 'attempt', 'later'):
            if not 0 <= raw[key] <= int(time.time()) + (DAY if key == 'later' else 0):
                raw[key] = 0
        defaults.update((k, raw[k]) for k in defaults)
        defaults['download'] &= defaults['enabled']
        return defaults, False
    except (OSError, ValueError, RecursionError):
        return defaults, True


def save(path, prefs):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, encoding='utf8', mode='w') as f:
        json.dump(prefs, f)
    try:
        Path(f.name).replace(path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def due(prefs, now):
    return (prefs['enabled'] and now >= prefs['later']
            and now >= prefs['attempt'] + 3600 and now >= prefs['last'] + prefs['days'] * DAY)


def latest(rows, beta, current=VERSION):
    if not isinstance(rows, list) or not number('v' + current):
        raise UpdateError('Invalid release information.')
    best = None
    for row in rows:
        if not isinstance(row, dict) or row.get('draft') is not False:
            continue
        if type(row.get('prerelease')) is not bool or (row['prerelease'] and not beta):
            continue
        if number(row.get('tag_name')) > number(best['tag_name'] if best else 'v' + current):
            best = row
    return best


def allowed(url):
    p = urlsplit(url)
    return p.scheme == 'https' and p.netloc in HOSTS and '\\' not in url and not p.fragment


class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            raise UpdateError('Blocked an unexpected download redirect.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def connect(url):
    if not allowed(url):
        raise UpdateError('Unknown update source.')
    return build_opener(Redirect()).open(Request(url, headers={'User-Agent':'rejuice-update-check',
                                                           'Accept':'application/json' if url.startswith(API) else '*/*'}),
                                         timeout=12)


def check(stop):
    if stop.is_set():
        raise UpdateError('Cancelled.')


def transfer(url, limit, stop, write, progress=None):
    total = 0
    digest = hashlib.sha256()
    check(stop)
    deadline = time.monotonic() + (600 if progress else 45)
    with connect(url) as stream:
        if stream.status != 200 or int(stream.headers.get('Content-Length', 0)) > limit:
            raise UpdateError('Unexpected response or download size.')
        while True:
            check(stop)
            if time.monotonic() > deadline:
                raise UpdateError('GitHub request timed out.')
            block = stream.read(256 * 1024)
            if not block:
                break
            total += len(block)
            if total > limit:
                raise UpdateError('Download exceeded the expected size.')
            write(block)
            digest.update(block)
            if progress:
                progress(total, limit)
    check(stop)
    return total, digest.hexdigest()


def request_json(endpoint, stop):
    buf = bytearray()
    transfer(API + endpoint, 4*MIB, stop, buf.extend)
    return json.loads(buf)


def find(beta, stop, current=VERSION):
    rows = request_json('/releases?per_page=100', stop)
    result = latest(rows, beta, current)
    # A long series of beta releases can push the stable build off page one.
    if len(rows) == 100:
        try:
            stable = request_json('/releases/latest', stop)
        except HTTPError as exc:
            if exc.code != 404:
                raise
        else:
            result = latest(rows + [stable], beta, current)
    return result


def page(row):
    return WEB + '/releases' + ('/tag/' + row['tag_name'] if row else '')


def notes(row):
    text = row.get('body')
    if not isinstance(text, str):
        return ''
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text[:2000]).replace('**', '')
    return ' '.join(text.split())[:600]


def package(row, installed):
    tag = row['tag_name']
    if not number(tag) or row.get('draft') is not False:
        raise UpdateError('Invalid release tag.')
    edition = 'Setup-Win64.exe' if installed else 'Portable-Win64.zip'
    name = 'Rejuice-' + tag[1:] + '-' + edition
    url = WEB + '/releases/download/' + tag + '/' + name
    assets = [a for a in row.get('assets', []) if isinstance(a, dict) and a.get('name') == name]
    if len(assets) != 1:
        raise UpdateError('Package unavailable. Visit GitHub for details.')
    asset = assets[0]
    size = asset.get('size')
    digest = asset.get('digest')
    if (asset.get('state') != 'uploaded' or asset.get('browser_download_url') != url
            or type(size) is not int or not 0 < size <= 512*MIB
            or not isinstance(digest, str) or not re.fullmatch('sha256:[a-f0-9]{64}', digest)):
        raise UpdateError('Invalid release asset or missing SHA-256.')
    return name, url, size, digest[7:]


def provenance(tag, name, digest, stop):
    """Match the public GitHub record. Independent signature verification uses gh."""
    data = request_json('/attestations/sha256:' + digest, stop)
    for record in data['attestations']:
        try:
            envelope = record['bundle']['dsseEnvelope']
            statement = json.loads(base64.b64decode(envelope['payload'], validate=True))
            build = statement['predicate']['buildDefinition']
            workflow = build['externalParameters']['workflow']
            if (not envelope.get('signatures') or statement['predicateType'] != 'https://slsa.dev/provenance/v1'
                    or workflow['repository'] != WEB or workflow['ref'] != 'refs/tags/' + tag
                    or workflow['path'] != FLOW):
                continue
            if any(s['name'] == name and s['digest']['sha256'] == digest for s in statement['subject']):
                return
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    raise UpdateError('No matching GitHub build record. Download stopped.')


def matches(path, size, digest):
    if engine.reparse(path.lstat()) or not path.is_file() or path.stat().st_size != size:
        return False
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest() == digest


def destination():
    folder = downloads()
    if not folder.is_absolute() or str(folder).startswith(('\\\\','//')):
        raise UpdateError('Choose a local Downloads folder or open GitHub.')
    if os.name == 'nt':
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(folder.anchor)) == 4:
            raise UpdateError('Network Downloads folders are unsupported.')
    folder.mkdir(exist_ok=True, parents=True)
    if any(engine.reparse(p.lstat()) for p in (folder, *folder.parents)):
        raise UpdateError('Downloads folder contains a link. Use GitHub instead.')
    return folder


def download(row, installed, stop, progress):
    name, url, size, digest = package(row, installed)
    provenance(row['tag_name'], name, digest, stop)
    target = destination() / name
    if os.path.lexists(target):
        if matches(target, size, digest):
            return target
        raise UpdateError('A different file already exists. Move it first or visit GitHub.')
    out = tempfile.NamedTemporaryFile(dir=target.parent, prefix='.rejuice-', suffix='.part', delete=False)
    temp = Path(out.name)
    try:
        with out:
            result = transfer(url, size, stop, out.write, progress)
        if result != (size, digest):
            raise UpdateError('Size or SHA-256 mismatch. Download discarded.')
        if not matches(temp, size, digest):
            raise UpdateError('Saved file failed verification.')
        if os.name == 'nt':
            # Preserve Windows security prompts for an Internet download.
            with open(str(temp) + ':Zone.Identifier', 'w', encoding='ascii') as zone:
                zone.write('[ZoneTransfer]\nZoneId=3\nHostUrl=' + url + '\n')
        check(stop)
        if os.name == 'nt':
            temp.rename(target)  # On Windows rename refuses an existing destination.
        else:
            os.link(temp, target)
        return target
    finally:
        temp.unlink(missing_ok=True)


def cli():
    # Never resolve an executable via a workspace, Downloads or the current directory.
    base = os.environ.get('ProgramFiles')
    if os.name == 'nt' and base:
        path = Path(base) / 'GitHub CLI' / 'gh.exe'
        if path.is_absolute() and path.is_file():
            return path


def verify_cli(row, path, stop):
    import subprocess
    gh = cli()
    name, _, size, digest = package(row, engine.INSTALLED)
    error = UpdateError('Signature check failed. Check GitHub CLI access and the download.')
    if not gh or path.name != name or not matches(path, size, digest):
        raise error
    check(stop)
    command = [str(gh), 'attestation', 'verify', str(path), '--repo', REPO,
               '--source-ref', 'refs/tags/' + row['tag_name'], '--signer-workflow', REPO+'/'+FLOW,
               '--format', 'json', '--jq', '.[].verificationResult.statement.subject[]']
    try:
        result = subprocess.run(command, cwd=gh.parent, capture_output=True, timeout=60,
                                stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
                                env=dict(os.environ, GH_PROMPT_DISABLED='1', GH_NO_UPDATE_NOTIFIER='1',
                                         PYINSTALLER_RESET_ENVIRONMENT='1'))
        if result.returncode or not any(s['name'] == name and s['digest']['sha256'] == digest
                                       for s in map(json.loads, result.stdout.splitlines())):
            raise error
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        raise error from None
    check(stop)
    return digest


def launch(row, path, verified):
    """Only invoked after explicit consent, with the digest from the CLI check."""
    import ctypes as ct
    name, _, size, expected = package(row, True)
    if not engine.INSTALLED or expected != verified or path != destination() / name:
        raise UpdateError('Unexpected installer.')
    # Deny replacement or modification until Windows accepts the launch request.
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [ct.c_wchar_p, ct.c_uint32, ct.c_uint32, ct.c_void_p,
                       ct.c_uint32, ct.c_uint32, ct.c_void_p]
    create.restype = ct.c_void_p
    lock = create(str(path), 0x80000000, 1, None, 3, 0x80, None)
    if lock == ct.c_void_p(-1).value:
        raise OSError('Could not lock installer.')
    try:
        if not matches(path, size, expected):
            raise UpdateError('Installer changed after verification.')
        os.startfile(str(path), arguments='--from-install "' + str(engine.HOME) + '"',
                     cwd=os.environ['SystemRoot'])
    finally:
        kernel.CloseHandle(ct.c_void_p(lock))
