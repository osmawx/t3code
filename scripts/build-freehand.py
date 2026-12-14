#!/usr/bin/env python3
"""Build T3 Code Local from the exact T3 Code 0.1.15 macOS bundle."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import struct
import subprocess
import tempfile

ORIGINAL = Path('/Applications/T3 Code (Beta).app')
HEADER_HASH = '0b8ce2fac3e63dd52f15275e63c377b6afb3bc61dc14425de66f032ce4b8cdde'
PROVIDERS = '`claude`,`codex`,`grok`,`cursor`,`opencode`,`antigravity`,`pi`,`muse`'


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected T3 Code bundle: {old}')
    return text.replace(old, new, 1)


def patch_edit(route):
    # W8 normally restores the draft only after the provider has restarted. Move
    # the original attachment/mention logic to the command-accepted callback.
    start = route.index('let d=[],f=[],p=new Map;', route.index('async function W8('))
    end = route.index('{error:null,prompt:v}', start)
    restore = route[start:end]
    route = replace_once(route, restore + '{error:null,prompt:v}', 'return {error:null}')
    route = replace_once(route, 'if(t._tag===`Failure`)throw Ir(t)});u.length>0&&Vt.add(',
                         'if(t._tag===`Failure`)throw Ir(t);restoreDraft()});u.length>0&&Vt.add(')
    route = replace_once(route, 'let l=Fo.make(ss()),u=await $p(e.routeThreadRef,',
                         'const restoreDraft=()=>{' + restore + 'e.onDraftReady(v)};let l=Fo.make(ss()),u=await $p(e.routeThreadRef,')
    focus = ('h.current=e,_.current?.resetCursorState({prompt:e,cursor:e.length}),'
             'requestAnimationFrame(()=>{a.current===i&&_.current?.focusAtEnd()})')
    route = replace_once(route, 'else if(a.current===i){let e=S.prompt;' + focus + '}', '')
    return replace_once(route, 'createAssetUrl:C,revertThreadCheckpoint:T});',
                        'createAssetUrl:C,revertThreadCheckpoint:T,onDraftReady:e=>{if(a.current===i){' + focus + '}}});')


def patch(files):
    for name in ('src-BEASriXP.mjs', 'diffRendering-DymrpUg7.js'):
        files[name] = replace_once(files[name], PROVIDERS, PROVIDERS + ',`freehand`')
    name = 'usageProviders-DtlYNVGE.js'
    old = 'driverKind:e.make(`muse`)}}'
    files[name] = replace_once(files[name], old, old[:-1] + ',freehand:{label:`Freehand`,color:`#bf78ed`,driverKind:e.make(`acpRegistry`)}}')
    name = 'server-Ie9T7x7j.mjs'
    s = files[name]
    s = replace_once(s, 'DJ.set(`grok`,uJ);', '''DJ.set(`grok`,uJ);
import {withSavedContext} from './saved-context.mjs';
import {freehandUsageFormat} from './freehand-usage.mjs';
const freehandFormat = freehandUsageFormat();
const isFreehandInstance = (settings) => {
  const instance = settings.providerInstances.freehand;
  return instance?.driver === 'acpRegistry' && instance.enabled !== false && instance.config?.enabled !== false;
};
DJ.set('freehand', freehandFormat);
''')
    old = 'provider:r.provider,paths:e})}}return t}),be=L(`UsageService.resolveTranscriptDirs`)'
    s = replace_once(s, old, '''provider:r.provider,paths:e})}}
if (isFreehandInstance(e) && e.providerInstances.freehand.usageAccess === undefined) {
  const home = yield*m7;
  t.push({instanceId:f1.make('freehand'),driver:e.providerInstances.freehand.driver,
    provider:'freehand', paths:[n.resolve(d8(o.FREEHAND_HOME?.trim() || n.join(home, '.freehand'), home), 'sessions')]});
}
return t}),be=L(`UsageService.resolveTranscriptDirs`)''')
    old = 'l.push({provider:`grok`,format:uJ,directories:u});'
    s = replace_once(s, old, old + '''
if (isFreehandInstance(e) && e.providerInstances.freehand.usageAccess === 'allowed') {
  const home = yield*m7;
  l.push({provider:'freehand',format:freehandFormat,
    directories:[{dir:n.resolve(d8(o.FREEHAND_HOME?.trim() || n.join(home, '.freehand'), home), 'sessions'),fileName:'journal.jsonl'}]});
}
''')
    s = replace_once(s, 'readTranscriptRecords(e,i,o)', 'readTranscriptRecords(e,i===freehandFormat?freehandUsageFormat(e):i,o)')
    # The stock build cannot decode the new variant; keep its usage caches untouched.
    s = replace_once(s, '`usage-scan-cache-v18.json`', '`usage-scan-cache-freehand-v1.json`')
    s = replace_once(s, '`usage-summary-cache-v1.json`', '`usage-summary-cache-freehand-v1.json`')
    # Hydrate the initial thread subscription only, without modifying T3's database.
    old = 'cause:t}))),{snapshotSequence:s}=o,c=r?one({...o,'
    files[name] = replace_once(s, old, 'cause:t})),P(snapshot=>withSavedContext(snapshot))),{snapshotSequence:s}=o,c=r?one({...o,')
    # The composer is memoized independently of usage, so render its sibling outside
    # that cache. Reuse T3's active-window selection, command guards and /clear flag.
    name = 'ThreadRouteView-D9vnULoe.js'
    old = ('let ev;n[699]!==Z0||n[700]!==Q0?(ev=(0,$.jsxs)(`div`,{className:`relative z-10`,'
           'children:[Z0,Q0]}),n[699]=Z0,n[700]=Q0,n[701]=ev):ev=n[701];')
    files[name] = replace_once(patch_edit(files[name]), old, '''
const contextBusy = ol || bl || Pn || qe || hs || _u || wn || Me.isEditing || Me.isSaving || wc.length || Tc.length;
const contextBar = Q0 && Xr && ea > 0 && (0,$.jsx)(T3ChatContext, {
  usage: xl, fresh: dg, compacting: gl,
  compact: !contextBusy && !sg && ag === null && kr === null ? X_ : undefined,
  clear: !contextBusy && y && bg ? kg : undefined,
  undo: () => Rx(k)
});
let ev=(0,$.jsxs)(`div`,{className:`relative z-10`,children:[Z0,contextBar,Q0]});
''')
    files[name] += '\n' + Path(__file__).with_name('chat-context.mjs').read_text() + '''
function T3ChatContext(props) { return chatContextBar($, Si(), wS, props); }
'''
    files['diffRendering-iPGVJzTB.css'] += '\n' + Path(__file__).with_name('chat-context.css').read_text()

    # Use the same Freehand interpreter and launcher for both discovery and chat.
    # Other local agents, the original app and the shared launcher remain untouched.
    name = 'runtimeLayer-C_f5DgFI.mjs'
    old = 'yield*validateLocalExecutable(o);let s=i.parse(o).root;return{distribution:`local`,spawn:{command:'
    files[name] = replace_once(files[name], old, '''yield*validateLocalExecutable(o);
const bridge = freehandContextLaunch(o, e.commandArgs);
if (bridge) return {distribution:`local`,spawn:{...bridge,cwd:t,env:a,shell:false}};
let s=i.parse(o).root;return{distribution:`local`,spawn:{command:''')
    files[name] += r'''
import {readFileSync as readFreehandLauncher} from 'node:fs';
import {fileURLToPath as freehandFilePath} from 'node:url';
function freehandContextLaunch(path, args) {
  if (!/\/freehand-(?:acp(?:-v2)?|nessy)$/.test(path)) return;
  const nessyRevision = path.endsWith('/freehand-nessy') && args.length === 2 &&
    args[0] === '--catalog-revision' && /^[a-f0-9]+$/i.test(args[1]);
  if (args.length && !nessyRevision) return;
  const launcher = readFreehandLauncher(path, 'utf8');
  const python = /^#!(\/[^\r\n]+\/python[\d.]*)\r?\n/.exec(launcher)?.[1];
  if (!python || !launcher.includes('acp.run(')) return;
  const script = freehandFilePath(new URL('../../../../freehand_context.py', import.meta.url));
  return {command:python,args:['-I',script,path,...args]};
}
'''
    name = 'main.cjs'
    files[name] = replace_once(files[name], 'disabledByEnv: config.disableAutoUpdate,', 'disabledByEnv: true,')
    files[name] = replace_once(files[name], 'displayName: `${APP_BASE_NAME} (${stageLabel})`',
                               'displayName: "T3 Code Local"')
    files[name] = replace_once(files[name], 'electronApp.setName(`${environment.branding.baseName} ${environment.branding.stageLabel}`)',
                               'electronApp.setName(environment.displayName)')
    return files


def digest(data):
    return hashlib.sha256(data).hexdigest()


def rebuild(archive, output):
    with archive.open('rb') as src:
        first, header_size, _, size = struct.unpack('<4I', src.read(16))
        header = src.read(size)
        if first != 4 or digest(header) != HEADER_HASH:
            raise ValueError('This builder requires the original T3 Code Beta 0.1.15 bundle.')
        tree = json.loads(header)
        base = 8 + header_size

        def entries(folder):
            for name, entry in folder['files'].items():
                if 'files' in entry:
                    yield from entries(entry)
                elif 'offset' in entry:
                    yield name, entry

        wanted = {'main.cjs', 'server-Ie9T7x7j.mjs', 'src-BEASriXP.mjs',
                  'diffRendering-DymrpUg7.js', 'usageProviders-DtlYNVGE.js',
                  'ThreadRouteView-D9vnULoe.js', 'diffRendering-iPGVJzTB.css', 'runtimeLayer-C_f5DgFI.mjs'}
        files = {}
        packed = list(entries(tree))
        for name, entry in packed:
            if name in wanted:
                src.seek(base + int(entry['offset']))
                files[name] = src.read(entry['size']).decode()
        patched = patch(files)
        dist = tree['files']['apps']['files']['server']['files']['dist']['files']
        for name in ('freehand-usage.mjs', 'saved-context.mjs'):
            dist[name] = {'offset': '0', 'size': 0}
            packed.append((name, dist[name]))
            patched[name] = Path(__file__).with_name(name).read_text()

        def payload(name, entry):
            if name in patched:
                return patched[name].encode()
            src.seek(base + int(entry['offset']))
            return src.read(entry['size'])

        offset = 0
        with tempfile.TemporaryFile(dir=output.parent) as data:
            for name, entry in packed:
                content = payload(name, entry)
                entry.update(offset=str(offset), size=len(content))
                if name in patched:
                    block = entry.get('integrity', {}).get('blockSize', 4 * 1024 * 1024)
                    entry['integrity'] = {'algorithm': 'SHA256', 'hash': digest(content), 'blockSize': block,
                                          'blocks': [digest(content[i:i + block]) for i in range(0, len(content), block)]}
                data.write(content)
                offset += len(content)
            header = json.dumps(tree, separators=(',', ':'), ensure_ascii=False).encode()
            pad = bytes(-len(header) % 4)
            with output.open('wb') as dst:
                dst.write(struct.pack('<4I', 4, len(header) + len(pad) + 8, len(header) + len(pad) + 4, len(header)))
                dst.write(header + pad)
                data.seek(0)
                shutil.copyfileobj(data, dst)
    return digest(header)


APP_NAME = 'T3 Code Local'
BUNDLE_ID = 'local.t3code.desktop'
SIGNER = APP_NAME + ' Signing'


def signing_identity(create):
    # Use a dedicated, non-exportable signing key. Never change trust settings,
    # use another app's identity, or fall back to a build-specific ad hoc hash.
    identities = subprocess.check_output(['security', 'find-identity', '-p', 'codesigning'], text=True)
    matches = re.findall(r'([A-F0-9]{40}) "' + re.escape(SIGNER) + '"', identities)
    if len(matches) == 1:
        return matches[0]
    if matches or not create:
        raise RuntimeError(f'Expected one {SIGNER} identity. For first setup use --init-signing.')
    with tempfile.TemporaryDirectory() as tmp:
        cfg = Path(tmp) / 'cert.cnf'
        cfg.write_text(f'''[req]
prompt=no
distinguished_name=dn
x509_extensions=ext
[dn]
CN={SIGNER}
[ext]
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=critical,codeSigning
''')
        subprocess.run(['/usr/bin/openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '3650',
                        '-config', str(cfg), '-keyout', 'key.pem', '-out', 'cert.pem'], cwd=tmp, check=True,
                       stderr=subprocess.PIPE)
        for file in ('key.pem', 'cert.pem'):
            subprocess.run(['security', 'import', file, '-k', str(Path.home() / 'Library/Keychains/login.keychain-db'),
                            '-x', '-T', '/usr/bin/codesign'], cwd=tmp, check=True)
    return signing_identity(False)


def install(app, destination):
    if destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.exists():
        app.rename(destination)
        return
    plist = destination / 'Contents/Info.plist'
    if not plist.is_file() or plistlib.loads(plist.read_bytes()).get('CFBundleIdentifier') != BUNDLE_ID:
        raise FileExistsError(f'Not a {APP_NAME} bundle: {destination}')
    # Both directories are on the same volume. On failure the previous app stays in place.
    swap = ctypes.CDLL(None, use_errno=True).renamex_np
    if swap(os.fsencode(app), os.fsencode(destination), 0x2):  # RENAME_SWAP
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), destination)


def build_icon(resources, info, staging):
    # Let macOS choose the icon appearance, including when the app is not running.
    source = Path(__file__).resolve().parents[1] / 'assets/T3Local.icon'
    partial = staging / 'icon.plist'
    if (resources / 'Assets.car').exists():
        raise ValueError('Refusing to overwrite an existing asset catalog')
    subprocess.run(['xcrun', 'actool', str(source), '--compile', str(resources),
                    '--platform', 'macosx', '--minimum-deployment-target', info['LSMinimumSystemVersion'],
                    '--app-icon', source.stem, '--output-partial-info-plist', str(partial),
                    '--output-format', 'human-readable-text', '--warnings'], check=True)
    icon = plistlib.loads(partial.read_bytes())
    info.update(CFBundleIconName=icon['CFBundleIconName'], CFBundleIconFile=icon['CFBundleIconFile'])


def build(original, destination, init_signing=False):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.resolve() == original.resolve() or destination.suffix != '.app':
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        app = Path(staging) / destination.name
        subprocess.run(['ditto', str(original), str(app)], check=True)
        contents = app / 'Contents'
        archive = contents / 'Resources/app.asar'
        updated = archive.with_suffix('.new')
        integrity = rebuild(archive, updated)
        updated.replace(archive)
        shutil.copyfile(Path(__file__).with_name('freehand_context.py'), archive.parent / 'freehand_context.py')
        plist = contents / 'Info.plist'
        info = plistlib.loads(plist.read_bytes())
        # Electron resolves its signed helper executables by the original CFBundleName.
        info.update(CFBundleDisplayName=APP_NAME, CFBundleIdentifier=BUNDLE_ID)
        helper = info['CFBundleName'] + ' Helper'
        if not (contents / 'Frameworks' / (helper + '.app') / 'Contents/MacOS' / helper).is_file():
            raise FileNotFoundError(f'Missing Electron helper: {helper}')
        build_icon(archive.parent, info, Path(staging))
        info['ElectronAsarIntegrity']['Resources/app.asar']['hash'] = integrity
        plist.write_bytes(plistlib.dumps(info))
        # The vendor identity is unavailable. Preserve nested code signatures and only
        # carry entitlements that do not require the vendor's provisioning profile.
        entitlements = Path(staging) / 'entitlements.plist'
        original_entitlements = plistlib.loads(subprocess.check_output(
            ['codesign', '-d', '--entitlements', ':-', str(original)], stderr=subprocess.DEVNULL))
        entitlements.write_bytes(plistlib.dumps({k: v for k, v in original_entitlements.items()
                                                 if k.startswith('com.apple.security.')}))
        subprocess.run(['codesign', '--force', '--sign', signing_identity(init_signing), '--timestamp=none',
                        '--entitlements', str(entitlements), str(app)], check=True)
        subprocess.run(['codesign', '--verify', '--deep', '--strict', str(app)], check=True)
        # ditto preserves the vendor bundle date, which can leave the old Dock icon cached.
        os.utime(app, None)
        install(app, destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original', type=Path, default=ORIGINAL)
    parser.add_argument('--output', type=Path, default=Path.home() / 'Applications/T3 Code Local.app')
    parser.add_argument('--init-signing', action='store_true', help='Create a dedicated local signing identity once')
    args = parser.parse_args()
    build(args.original.resolve(), args.output.absolute(), args.init_signing)
    print(args.output)
