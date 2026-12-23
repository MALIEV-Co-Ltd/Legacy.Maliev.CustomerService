"""Strict, separately reviewed .NET 11 successor. Immutable predecessor evidence is not resealed."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import zipfile

BASE = '439f34c15b5535df0554618b3ef7bdc9deae491b'
DEFAULTS = 'f938b4b6cb9976ea94fb190f753f77dc84948b56'
OLD_DEFAULTS = 'c40a7f82cea347b949444dcd7fb730f2b8dc3c0e'
CONTRACTS = '78e48ffc4ee000df0510cba5e7c7a3c4c4d539d7'
ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = 'scripts/customer-net11-predecessor.zip'
OLD_INDEX = 'scripts/customer-net11-predecessor-index.json'
INPUTS = 'scripts/customer-net11-reviewed-inputs.json'
ARCHIVE_SHA = '96274d7cf818f004bfeed4aae27ad1ecb20336d0d6d19af40e57b8a669308e82'
INDEX_SHA = '6452800d5ac9540322d4fe8580a2c701893d2386851e2320d79e9e0a687c2465'
INPUTS_SHA = '02a369c55da56f74100046fc0c15cf44ae6c3219445abc36fb8f5371ee1a0a15'
PROFILES = {'scripts/customer-address-focused-net11-manifest.json': {'sha256': '1dccfb906094189a1a55b30217a026575875047eff3d556d2adb2238e034e3c0', 'predecessor': 'scripts/customer-address-focused-manifest.json', 'predecessorSha256': '4dc2a49d09f976ddaaf5b7ddd0746f3197a8a097cbbe88008e8e391f40094074'}, 'scripts/customer-company-focused-net11-manifest.json': {'sha256': '58be22febd33b00a595627d37f136a2950efe32834a7ed1b7303c191cffb0407', 'predecessor': 'scripts/customer-company-focused-manifest.json', 'predecessorSha256': '1da6cacfb93a6af7204c1653d901cbde2a1fc83976e0b8282c91478280bd7dfa'}, 'scripts/customer-default-page-focused-net11-manifest.json': {'sha256': '102d516d3922980f9529901f0bb599b5ae4e76410294d335b8f5ffa6d461a9bc', 'predecessor': 'scripts/customer-default-page-focused-manifest.json', 'predecessorSha256': '9a602a2ea866c9282d270469a768f476585d4ec86a66579483a5425ae1b74a5e'}, 'scripts/customer-email-focused-net11-manifest.json': {'sha256': '41347370af557d38d9cc747de1042b09590dab5363360d5f34e29884bc98389d', 'predecessor': 'scripts/customer-email-focused-manifest.json', 'predecessorSha256': '4092ff54977b9195480e9f7f29b5feff7c0a1e03997c6fcda217fb3f0a87f6ed'}}
# No profile, source list, or archive may grant its own authority. These literal
# hashes form the candidate's review root and require independent PR approval.

def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def checked_path(root, relative):
    need(type(relative) is str and relative and '\\' not in relative and not relative.startswith('/')
         and all(piece not in ('', '.', '..') for piece in relative.split('/')), 'Closed relative path')
    p = Path(root)
    for piece in relative.split('/'):
        p = p / piece
        need(not p.is_symlink(), f'Symlink refused: {relative}')
    need(stat.S_ISREG(p.stat().st_mode), f'Regular source required: {relative}')
    return p


def read(root, path):
    p = checked_path(root, path)
    need(p.stat().st_size <= 4 * 1024 * 1024, f'Source size bound: {path}')
    return p.read_bytes()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def parse(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            need(key not in result, 'Duplicate JSON key')
            result[key] = value
        return result
    return json.loads(data, object_pairs_hook=unique)


def fixed(root, path, sha):
    data = read(root, path)
    need(digest(data) == sha, f'Independently reviewed input mismatch: {path}')
    return data


def rows(data):
    result = {}
    for row in parse(data):
        need(type(row) is dict and set(row) == {'path','bytes','sha256'} and type(row['bytes']) is int
             and row['bytes'] >= 0 and len(row['sha256']) == 64 and row['path'] not in result, 'Canonical unique input row')
        result[row['path']] = row
    return result


def exact(row, value):
    need(len(value) == row['bytes'] and digest(value) == row['sha256'], f'Exact reviewed bytes required: {row["path"]}')


def current_inputs(root):
    table = rows(fixed(root, INPUTS, INPUTS_SHA))
    for path, row in table.items():
        exact(row, read(root, path))
    # Detect newly injected buildable files even if absent from a pin list.
    allowed = set(table) | set(PROFILES) | {ARCHIVE, OLD_INDEX, INPUTS, 'scripts/customer_net11_successor.py'}
    for scope in list(Path(root).glob('Legacy.Maliev.CustomerService.*')) + [
        Path(root)/'tooling', Path(root)/'scripts', Path(root)/'.github', Path(root)/'.dependencies/Legacy.Maliev.ServiceDefaults',
        Path(root)/'.dependencies/Legacy.Maliev.CompatibilityContracts']:
        if not scope.is_dir():
            continue
        for directory, folders, files in os.walk(scope, followlinks=False):
            folders[:] = [name for name in folders if name not in ('.git','bin','obj','__pycache__')]
            for filename in files:
                p = Path(directory)/filename
                if p.suffix.lower() in ('.cs','.fs','.vb','.csproj','.fsproj','.vbproj','.props','.targets','.yml','.yaml','.py','.ps1'):
                    need(p.relative_to(root).as_posix() in allowed, f'Unreviewed buildable source: {p.relative_to(root)}')
            for folder in folders:
                need(not (Path(directory)/folder).is_symlink(), f'Unreviewed symlink folder: {folder}')
    for p in Path(root).iterdir():
        if p.is_file() and (p.name.lower() in {'global.json','nuget.config','msbuild.rsp','directory.build.rsp'}
                            or p.suffix.lower() in ('.csproj','.fsproj','.vbproj','.props','.targets','.slnx')):
            need(p.relative_to(root).as_posix() in allowed, f'Unreviewed root build input: {p.name}')
    return table


@contextmanager
def predecessor(root, *, validate=True):
    if validate:
        current_inputs(root)
    old = rows(fixed(root, OLD_INDEX, INDEX_SHA))
    archive_raw = fixed(root, ARCHIVE, ARCHIVE_SHA)
    with tempfile.TemporaryDirectory(prefix='customer-net11-predecessor-', dir=Path(root).resolve().parent) as directory:
        target = Path(directory)
        with zipfile.ZipFile(io.BytesIO(archive_raw)) as archive:
            names = archive.namelist()
            need(len(set(names)) == len(names) and set(names) <= set(old), 'Exact unique known archive members')
            for path, row in old.items():
                value = archive.read(path) if path in names else read(root, path)
                exact(row, value)
                destination = target / path
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(value)
        yield target


def authenticate_profile(root, path, manifest):
    need(path in PROFILES, 'Current .NET 11 successor profile required; no historical fallback')
    raw = fixed(root, path, PROFILES[path]['sha256'])
    need(json.dumps(parse(raw), sort_keys=True, separators=(',', ':')) ==
         json.dumps(manifest, sort_keys=True, separators=(',', ':')), 'Exact current profile bytes required')
    table = current_inputs(root)
    old_path = PROFILES[path]['predecessor']
    previous = parse(read(root, old_path))
    need(digest(read(root, old_path)) == PROFILES[path]['predecessorSha256'], 'Historical manifest drift')
    need(manifest['codePins'] == [table[row['path']] for row in previous['codePins']], 'Exact retained active roster')
    historical = {'codePins', 'preDocumentationCodePins', 'documentationSuccessor',
                  'artifactTransportSuccessor', 'ambiguitySuccessor'}
    retained = {key:value for key,value in previous.items() if key not in historical}
    live = {key:value for key,value in manifest.items() if key not in {'codePins','net11Successor'}}
    need(json.dumps(retained, sort_keys=True, separators=(',', ':')) ==
         json.dumps(live, sort_keys=True, separators=(',', ':')), 'All active proof identities and policy must remain exact')
    metadata = manifest['net11Successor']
    need(metadata == {'schemaVersion': 1,'predecessorMain': BASE,'predecessorServiceDefaults': OLD_DEFAULTS,
                      'serviceDefaults': DEFAULTS,'compatibilityContracts': CONTRACTS,
                      'predecessorManifestSha256': PROFILES[path]['predecessorSha256'],
                      'predecessorArchiveSha256': ARCHIVE_SHA,'predecessorIndexSha256': INDEX_SHA,
                      'reviewedCurrentInputsSha256': INPUTS_SHA}, 'Exact reviewed successor lineage')
    # Authenticate the original profile through its original code in reconstructed
    # immutable evidence. No inherited test result is treated as a current runtime pass.
    with predecessor(root, validate=False) as before:
        script = ('import json,pathlib,sys; from customer_artifact_transport_profile import authenticate_profile; '
                  'p=pathlib.Path("."); name=sys.argv[1]; authenticate_profile(p,name,json.loads((p/name).read_bytes()))')
        result = subprocess.run([sys.executable,'-B','-c',script,old_path], cwd=before,
                                env={**os.environ,'PYTHONPATH':str(before/'scripts')}, check=False,
                                capture_output=True, text=True, timeout=15)
        need(result.returncode == 0, 'Original immutable profile authentication failed: '+result.stderr[-1000:])
    return previous


def run_controls(root):
    # The complete original suite runs unchanged on the same historically pinned
    # bytes. Current profile mutation controls run separately against actual sources.
    with predecessor(root) as before:
        subprocess.run([sys.executable,'-B','scripts/test_customer_optional_contact_focus.py'],cwd=before,check=True,timeout=35)
    subprocess.run([sys.executable,'-B','scripts/test_customer_net11_successor.py'],cwd=root,check=True,timeout=20)
