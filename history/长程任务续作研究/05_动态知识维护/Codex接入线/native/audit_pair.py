"""Offline publication and verification. Reads signatures without starting either client."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import build_isolated as build
from build_isolated import check, sha, fp

OUT = BASE / 'out'
RECEIPT = BASE / 'receipt.json'


def apply_diff(info, raw, path, reverse=False):
    """Match every hunk at the recorded offset without fuzzy matching."""
    parts = path.read_bytes().split(b'--- ')
    check(not parts[0] and len(parts) == 5, 'patch file count')
    for section in parts[1:]:
        oldfile, newfile, content = section.split(b'\n', 2)
        check(newfile.startswith(b'+++ b/codex-rs/core/src/'), 'unexpected patch path')
        name = newfile[6:].decode()
        check(oldfile in (b'/dev/null', b'a/' + name.encode()), 'unexpected rename')
        src = raw.get(name, b'').splitlines(keepends=True)
        result, cursor = [], 0
        for hunk in content.split(b'@@ -')[1:]:
            label, body = hunk.split(b' @@\n', 1)
            loc = tuple(map(int, re.findall(rb'\d+', label)))
            start, n_old, newstart, n_new = loc[2:] + loc[:2] if reverse else loc
            start = max(0, start-1)
            lines = body.splitlines(keepends=True)
            removed, added = (b'+', b'-') if reverse else (b'-', b'+')
            before = [line[1:] for line in lines if line[:1] != added]
            after = [line[1:] for line in lines if line[:1] != removed]
            check(start >= cursor and len(before) == n_old and len(after) == n_new and
                  src[start:start+n_old] == before, 'non-exact patch context')
            result.extend(src[cursor:start])
            check(len(result) == max(0, newstart-1), 'non-exact patch offset')
            result.extend(after)
            cursor = start + n_old
        data = b''.join(result + src[cursor:])
        if reverse and oldfile == b'/dev/null':
            check(not data, 'partial file removal')
            del raw[name], info[name]
        else:
            raw[name] = data
            info[name] = hashlib.sha256(data).hexdigest()


def archived_trees(ref):
    info, raw = {}, {}
    archive = build.V2 / 'codex-0.179.0-g51-source.tar.gz'
    check(sha(archive) == ref['archive'] and sha(build.V2/'changes.patch') == ref['old_patch']
          and sha(build.V4/'build/changes.patch') == ref['patch'], 'unexpected source inputs')
    with tarfile.open(archive, 'r:gz') as tar:
        for member in tar:
            if member.isdir():
                continue
            name = member.name.split('/', 1)[1]
            check(name not in info, 'duplicate source')
            if member.issym():
                info[name] = 'link:' + member.linkname
            else:
                data = tar.extractfile(member).read()
                info[name] = hashlib.sha256(data).hexdigest()
                if name in ref['changed'] or name.endswith('/g51_view.rs'):
                    raw[name] = data
    apply_diff(info, raw, build.V2/'changes.patch', reverse=True)
    original = info.copy()
    apply_diff(info, raw, build.V4/'build/changes.patch')
    changes = {k: {'old': original.get(k), 'new': info.get(k)}
               for k in sorted(info.keys() | original.keys()) if original.get(k) != info.get(k)}
    check(changes == ref['changed'] and len(original) == ref['files'] and
          len(info) == ref['files'] + 1 and fp(original) == ref['source_old'] and
          fp(info) == ref['source_new'], 'archived trees do not match historical build')
    check(original['codex-rs/Cargo.lock'] == info['codex-rs/Cargo.lock'] == ref['cargo_lock'], 'lock mismatch')
    return original, info


def signature(path):
    env = dict(HOME='/var/empty', CFFIXED_USER_HOME='/var/empty', PATH='/usr/bin:/bin')
    def run(*args):
        return subprocess.run(['/usr/bin/codesign', *args, path], env=env,
                              capture_output=True, check=True).stderr.decode()
    run('--verify', '--strict')
    detail = run('--display', '--verbose=2')
    check('Format=Mach-O thin (arm64)' in detail and 'Signature=adhoc' in detail and
          'linker-signed' in detail, 'unexpected architecture or signature')
    return {'signature_verified': True, 'signature': 'adhoc,linker-signed', 'arch': 'arm64'}


def identify(path):
    mode = path.lstat().st_mode
    check(path.resolve() == path and stat.S_ISREG(mode) and stat.S_IMODE(mode) == 0o400 and
          path.stat().st_nlink == 1 and path.stat().st_uid == os.getuid(), 'unsafe binary mode')
    return {'sha256': sha(path), 'bytes': path.stat().st_size, 'mode': '0400', **signature(path)}


def provenance(ref, trees):
    a, d = trees
    return {
        'codex_version': '0.179.0',
        'source_archive': ref['archive'], 'reverse_patch': ref['old_patch'], 'forward_patch': ref['patch'],
        'source_old': fp(a), 'source_new': fp(d), 'files': {'A': len(a), 'D': len(d)},
        'changed': ref['changed'], 'cargo_lock': ref['cargo_lock'], 'compiler': ref['compiler'],
        'target': ref['target'], 'mode': f'cargo build --frozen -j {build.JOBS} -p codex-cli --bin codex',
        'tools': {k: sha(BASE/k) for k in ('build_isolated.py', 'audit_pair.py')},
        'sandbox': {'nice_increment': build.NICE, 'network': 'deny', 'write_scope': 'private build tree',
                    'user_files': 'deny', 'app_read_exception': 'Xcode developer tools and SDK',
                    'template_sha256': fp(build.policy('<private-build>'))},
    }


def install(root, ref, trees):
    build.validate_root(root)
    check(not OUT.exists() and not OUT.is_symlink() and not RECEIPT.exists() and
          not RECEIPT.is_symlink(), 'publish only into a new destination')
    check(build.tree(root/'work', ref, 'D') == trees[1], 'work tree differs from sealed D')
    check((root/'build.sh').read_text() == build.build_script(), 'build parameters differ')
    check((root/'stage.ok').read_text().strip() == sha(root/'cargo-home/config.toml'), 'stage drift')
    check(json.loads((root/'pins.json').read_text()) == json.loads((build.V2/'pins.json').read_text()), 'git pins')
    count = len(list((root/'dl').iterdir()))
    check(count == ref['dep_archive_count'], 'archive count')
    receipt = dict(provenance(ref, trees), recorded_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                   dep_archive_count=count, binaries={}, logs={})
    with tempfile.TemporaryDirectory(prefix='.pair_', dir=BASE) as safe:
        staged = Path(safe)/'out'
        staged.mkdir(mode=0o700)
        for name in build.OUTPUTS:
            src = root/name
            binary = identify(src)
            check((root/(name+'.ok')).read_text().strip() == binary['sha256'], 'build not confirmed')
            log = root/(name+'.log')
            lines = log.read_text().splitlines()
            check('Finished ' in lines[-1] and 'unoptimized' in lines[-1], 'incomplete build log')
            check(re.fullmatch(r'[\w ()\[\].: \x60]+', lines[-1]), 'unexpected build summary')
            warning_lines = [s for s in lines if s.startswith('warning:')]
            issues = []
            for warning in warning_lines:
                if 'unused variable: `include_internal`' in warning:
                    issues.append('unused variable include_internal')
                elif '__eh_frame section too large' in warning:
                    issues.append('large __eh_frame section may affect exception handling performance')
                elif ' generated ' not in warning:
                    issues.append('other warning, see temporary build log before cleanup')
                    print('Additional compiler warning in', name + '.log', file=sys.stderr)
            receipt['logs'][name] = {'sha256': sha(log), 'finished': lines[-1].strip(),
                                      'warning_count': len(warning_lines), 'diagnostics': issues}
            dst = staged/name
            shutil.copyfile(src, dst)
            dst.chmod(0o400)
            check(dst.stat().st_ino != src.stat().st_ino and identify(dst) == binary, 'copy drift')
            receipt['binaries'][name] = binary
        check(len({v['sha256'] for v in receipt['binaries'].values()}) == 2, 'identical clients')
        text = json.dumps(receipt, indent=2, ensure_ascii=False, sort_keys=True) + '\n'
        check(not any(s in text for s in ('/Users/', '/private/', 'CODEX_HOME', 'sk-')), 'private data')
        record = Path(safe)/'receipt.json'
        record.write_text(text)
        record.chmod(0o400)
        staged.rename(OUT)
        record.rename(RECEIPT)


def verify(ref, trees):
    check(OUT.resolve() == OUT and OUT.is_dir() and stat.S_IMODE(OUT.stat().st_mode) == 0o700 and
          {p.name for p in OUT.iterdir()} == set(build.OUTPUTS), 'unexpected output directory')
    check(RECEIPT.resolve() == RECEIPT and stat.S_IMODE(RECEIPT.stat().st_mode) == 0o400, 'receipt permissions')
    receipt = json.loads(RECEIPT.read_text())
    for k, v in provenance(ref, trees).items():
        check(v == receipt[k], 'receipt mismatch: ' + k)
    check(receipt['dep_archive_count'] == ref['dep_archive_count'], 'dependency count')
    check(receipt['binaries'] == {name: identify(OUT/name) for name in build.OUTPUTS}, 'binary changes')
    check(len({v['sha256'] for v in receipt['binaries'].values()}) == 2, 'clients must differ')
    print('Verified A and D, read-only arm64, local signatures valid, receipt', sha(RECEIPT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--install', type=Path, metavar='BUILD_ROOT')
    options.add_argument('--sources-only', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    ref = build.inputs()
    trees = archived_trees(ref)
    print('Sealed A and D:', *(fp(v) for v in trees), flush=True)
    if args.sources_only:
        return
    if args.install:
        install(args.install, ref, trees)
    verify(ref, trees)


if __name__ == '__main__':
    main()
