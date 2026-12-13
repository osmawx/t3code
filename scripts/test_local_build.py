import importlib.util
import json
import os
from pathlib import Path
import plistlib
import struct
import subprocess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('builder', Path(__file__).with_name('build-freehand.py'))
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class LocalTest(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('T3_LOCAL_APP'), 'requires an assembled macOS app')
    def test_electron_helpers(self):
        contents = Path(os.environ['T3_LOCAL_APP']) / 'Contents'
        info = plistlib.loads((contents / 'Info.plist').read_bytes())
        self.assertEqual(info['CFBundleDisplayName'], 'T3 Code Local')
        for suffix in ('', ' (GPU)', ' (Renderer)', ' (Plugin)'):
            name = info['CFBundleName'] + ' Helper' + suffix
            binary = contents / 'Frameworks' / (name + '.app') / 'Contents/MacOS' / name
            self.assertTrue(os.access(binary, os.X_OK), f'Missing Electron helper: {name}')

    def test_replace_only_local_app(self):
        with tempfile.TemporaryDirectory() as root:
            app = Path(root) / 'T3 Code Local.app'
            new = Path(root) / 'staging' / app.name
            for folder in (app, new):
                (folder / 'Contents').mkdir(parents=True)
            with self.assertRaises(FileExistsError):
                builder.install(new, app)
            for folder in (app, new):
                (folder / 'Contents/Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier': 'local.t3code.desktop'}))
            (new / 'version2').touch()
            builder.install(new, app)
            self.assertTrue((app / 'version2').exists())
            self.assertFalse((new / 'version2').exists())

    def test_draft_ready_before_rollback_finishes(self):
        with (builder.ORIGINAL / 'Contents/Resources/app.asar').open('rb') as src:
            _, size, _, length = struct.unpack('<4I', src.read(16))
            def find(item):
                for name, child in item.get('files', {}).items():
                    if name == 'ThreadRouteView-D9vnULoe.js':
                        return child
                    found = find(child)
                    if found:
                        return found
            entry = find(json.loads(src.read(length)))
            src.seek(8 + size + int(entry['offset']))
            route = builder.patch_edit(src.read(entry['size']).decode())
        code = route[route.index('async function W8('):route.index('function G8(')]
        subprocess.run(['node', '--input-type=module'], input=code + '''
import assert from 'node:assert/strict';
let prompt = 'draft', focused, release;
const Dt = { getState: () => ({ getComposerDraft: () => ({ prompt, images:[], files:[] }), setPrompt: (_, p) => prompt = p,
  addThreadContexts(){}, addEnvironmentContexts(){}, addImages(){}, addFiles(){} }) };
const st=()=>({}), Wc=async()=>[], Fo={make:String}, ss=()=>1, I8=t=>({prompt:t.text, mentions:{}});
const $p=async(a,b,c,dispatch)=>{ await dispatch(); return new Promise(done=>release=done); };
const props={message:{text:'original'},revertThreadCheckpoint:async()=>({_tag:'Success'}),onDraftReady:p=>focused=p};
const result=W8(props);
await new Promise(setImmediate);
assert.equal(prompt,'draft\\n\\noriginal'); assert.equal(focused,prompt);
prompt='typed while waiting'; release([]); assert.equal((await result).error,null); assert.equal(prompt,'typed while waiting');
const failed=await W8({...props,revertThreadCheckpoint:async()=>{throw Error('rejected')}});
assert.equal(failed.error,'rejected'); assert.equal(prompt,'typed while waiting');
''', text=True, check=True)
