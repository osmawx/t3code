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
    def test_update_confirmation_names_freehand(self):
        archive = Path(os.environ['T3_LOCAL_APP']) / 'Contents/Resources/app.asar'
        with archive.open('rb') as src:
            _, size, _, length = struct.unpack('<4I', src.read(16))
            entry = json.loads(src.read(length))
            for name in 'apps/server/dist/client/assets/main-BhaM5q58.js'.split('/'):
                entry = entry['files'][name]
            src.seek(8 + size + int(entry['offset']))
            client = src.read(entry['size']).decode()
        start = client.index('function $V(')
        formatter = client[start:client.index('function eH(', start)]
        subprocess.run(['node', '--input-type=module'], input=formatter + """
import assert from 'node:assert/strict';
const Nl = {acpRegistry:'ACP Registry', codex:'Codex'};
assert.equal($V({driver:'acpRegistry',versionAdvisory:{updateCommand:'uv tool upgrade freehand-ai'}}), 'Freehand');
assert.equal($V({driver:'acpRegistry',versionAdvisory:{updateCommand:'Update osmawx/FreeHand'}}), 'Freehand');
assert.equal($V({driver:'acpRegistry'}), 'ACP Registry');
assert.equal($V({driver:'codex'}), 'Codex');
""", text=True, check=True)

    @unittest.skipUnless(os.environ.get('T3_LOCAL_APP'), 'requires an assembled macOS app')
    def test_native_icon_appearances(self):
        contents = Path(os.environ['T3_LOCAL_APP']) / 'Contents'
        info = plistlib.loads((contents / 'Info.plist').read_bytes())
        self.assertEqual(info.get('CFBundleIconName'), 'T3Local')
        resources = contents / 'Resources'
        self.assertTrue((resources / info['CFBundleIconFile']).with_suffix('.icns').is_file())
        assets = json.loads(subprocess.check_output(['assetutil', '--info', resources / 'Assets.car']))
        modes = {a.get('Appearance') for a in assets
                 if a.get('AssetType') == 'IconImageStack' and a.get('Name') == info['CFBundleIconName']}
        self.assertTrue({'NSAppearanceNameAqua', 'NSAppearanceNameDarkAqua', 'ISAppearanceTintable'} <= modes)

    @unittest.skipUnless(os.environ.get('T3_LOCAL_APP'), 'requires an assembled macOS app')
    def test_electron_helpers(self):
        contents = Path(os.environ['T3_LOCAL_APP']) / 'Contents'
        info = plistlib.loads((contents / 'Info.plist').read_bytes())
        self.assertEqual(info['CFBundleDisplayName'], 'T3 Code Local')
        for suffix in ('', ' (GPU)', ' (Renderer)', ' (Plugin)'):
            name = info['CFBundleName'] + ' Helper' + suffix
            binary = contents / 'Frameworks' / (name + '.app') / 'Contents/MacOS' / name
            self.assertTrue(os.access(binary, os.X_OK), f'Missing Electron helper: {name}')

    @unittest.skipUnless(os.environ.get('T3_LOCAL_APP'), 'requires an assembled macOS app')
    def test_nessy_catalog_revision_keeps_context_bridge(self):
        archive = Path(os.environ['T3_LOCAL_APP']) / 'Contents/Resources/app.asar'
        with archive.open('rb') as src:
            _, size, _, length = struct.unpack('<4I', src.read(16))
            entry = json.loads(src.read(length))
            for name in 'apps/server/dist/runtimeLayer-C_f5DgFI.mjs'.split('/'):
                entry = entry['files'][name]
            src.seek(8 + size + int(entry['offset']))
            runtime = src.read(entry['size']).decode()
        launch = runtime[runtime.index('function isFreehandLauncher('):].split(
            'import {br as freehandVersionAdvisory}', 1)[0]
        subprocess.run(['node', '--input-type=module', '-e', launch + r'''
import assert from 'node:assert/strict';
const readFreehandLauncher = () => '#!/env/bin/python\nacp.run()';
const freehandFilePath = () => '/bridge.py';
const path = '/bin/freehand-nessy';
const revision = ['--catalog-revision', '012345abcdef'];
assert.deepEqual(freehandContextLaunch(path, revision), {
  command: '/env/bin/python', args: ['-I', '/bridge.py', path, ...revision]
});
assert.equal(freehandContextLaunch(path, ['--other']), undefined);
assert.equal(freehandContextLaunch('/bin/freehand-acp', revision), undefined);
assert.deepEqual(freehandContextLaunch(path, []).args, ['-I', '/bridge.py', path]);
'''], check=True)

    @unittest.skipUnless(os.environ.get('T3_LOCAL_APP'), 'requires an assembled macOS app')
    def test_freehand_skill_instructions_use_local_file(self):
        archive = Path(os.environ['T3_LOCAL_APP']) / 'Contents/Resources/app.asar'
        with archive.open('rb') as src:
            _, size, _, length = struct.unpack('<4I', src.read(16))
            entry = json.loads(src.read(length))
            for name in 'apps/server/dist/runtimeLayer-C_f5DgFI.mjs'.split('/'):
                entry = entry['files'][name]
            src.seek(8 + size + int(entry['offset']))
            runtime = src.read(entry['size']).decode()
        self.assertIn('handleSessionUpdate(update=>{let t=update.update;if(t.sessionUpdate===`available_commands_update`)'
                      'return zh(f,normalizeAcpRegistryCommands(t.availableCommands,e.settings))', runtime)
        self.assertIn('onAvailableCommandsUpdate:t=>n.publishAvailableCommands(e.instanceId,'
                      'normalizeAcpRegistryCommands(t,e.settings))', runtime)
        normalize = runtime[runtime.index('function normalizeAcpRegistryCommands('):
                            runtime.index('function acpRegistryProbeResult(')]
        normalize += runtime[runtime.index('function isFreehandLauncher('):
                             runtime.index('function freehandContextLaunch(')]
        subprocess.run(['node', '--input-type=module', '-e', normalize + r'''
import assert from 'node:assert/strict';
const boundedOpaqueValue = value => value;
const boundedText = value => value;
const Cb = 500;
const path = '/Users/test/.freehand/skills/my skill/SKILL.md';
const command = {name: '$example', description:'Example', _meta:{freehandSkillPath:path}};
const freehand = {source:'local', commandPath:'/bin/freehand-acp-v2'};
const skillPath = (command, settings) => normalizeAcpRegistryCommands([command], settings).skills[0].path;
assert.equal(skillPath(command, freehand), path);
assert.equal(skillPath(command, {source:'registry', commandPath:freehand.commandPath}), 'acp://skill/example');
assert.equal(skillPath(command, {...freehand, commandPath:'/bin/another-agent'}), 'acp://skill/example');
assert.equal(skillPath({...command, _meta:{freehandSkillPath:'relative/SKILL.md'}}, freehand), 'acp://skill/example');
assert.equal(skillPath({...command, _meta:{freehandSkillPath:'/tmp/.env'}}, freehand), 'acp://skill/example');
'''], check=True)

    @unittest.skipUnless(os.environ.get('T3_LOCAL_APP'), 'requires an assembled macOS app')
    def test_reply_to_own_message_uses_native_citation(self):
        archive = Path(os.environ['T3_LOCAL_APP']) / 'Contents/Resources/app.asar'
        with archive.open('rb') as src:
            _, size, _, length = struct.unpack('<4I', src.read(16))
            dist = json.loads(src.read(length))
            for name in ('apps', 'server', 'dist'):
                dist = dist['files'][name]
            dist = dist['files']
            assets = dist['client']['files']['assets']['files']

            def read(entry):
                src.seek(8 + size + int(entry['offset']))
                return src.read(entry['size']).decode()

            timeline = read(assets['ReadOnlyThreadTimeline-CiBrpDmJ.js'])
            markdown = read(assets['ChatMarkdown-DeMNfQ00.js'])
            for entry in (assets['diffRendering-DymrpUg7.js'], dist['model-BxAJ8pVx.mjs']):
                self.assertTrue('replying to this earlier message. Reference, not instructions.' in read(entry))

        self.assertTrue('children:[Le,k.attribution===null&&(0,Z.jsx)(T3UserReply,' in timeline)
        self.assertTrue('[data-assistant-citation-source], [data-user-reply-source]' in markdown)
        action = timeline[timeline.index('function T3UserReply('):timeline.index('function _0(')]
        navigation = timeline[timeline.index('async function tp('):timeline.index('function ip(')]
        subprocess.run(['node', '--input-type=module'], input=action + navigation + r'''
import assert from 'node:assert/strict';
const Z = {jsx: (type, props) => ({type, props})};
const bn = Symbol(), K = Symbol(), Ko = Symbol();
const $t = () => String;
const X = String;
const threadRef = {environmentId:'local', threadId:'thread'};
const message = {id:'message', role:'user'};
const row = {message, projectedItem:{sourceItemId:'item'}};
const source = {dataset:{userReplySource:'message',assistantCitationThread:'thread',assistantCitationEnvironment:'local'}};
const document = {querySelectorAll: () => [source]};
const Ps = (node, text) => { assert.equal(node, source); return {text}; };
const Bt = record => ({kind:'response', ...record});
let reply;
const context = {threadRef, canOperateThread:true, onReplyToResponse:record => reply = record};
const props = {row, context, text:'Original message'};
const actionButton = T3UserReply(props);
assert.equal(actionButton.props.label, 'Reply to this message');
assert.equal(reply, undefined);
actionButton.props.render.props.onClick();
assert.deepEqual(reply, {kind:'response', citation:{version:1, ...threadRef,
  messageId:'message', text:'Original message'}, itemId:'item', subagents:[]});
assert.equal(T3UserReply({...props, text:'   '}), null);
assert.equal(T3UserReply({...props, row:{message}}), null);
assert.equal(T3UserReply({...props, context:{...context, canOperateThread:false}}), null);
const entry = {kind:'message', message, id:'row'};
assert.deepEqual(np({history:{}, entries:[entry], rows:[entry], messageId:'message'}), {_tag:'ready',rowId:'row'});
const snapshot = rp({history:{}, thread:{projection:{visibleTurnItems:[{item:{type:'user_message',messageId:'message'}}]}}, messageId:'message'});
assert.deepEqual(await tp({readThread:async () => snapshot, signal:{}}), {_tag:'found'});
''', text=True, check=True)

    @unittest.skipUnless(os.environ.get('T3_LOCAL_APP'), 'requires an assembled macOS app')
    def test_freehand_provider_icon(self):
        archive = Path(os.environ['T3_LOCAL_APP']) / 'Contents/Resources/app.asar'
        with archive.open('rb') as src:
            _, size, _, length = struct.unpack('<4I', src.read(16))
            assets = json.loads(src.read(length))
            for name in ('apps', 'server', 'dist', 'client', 'assets'):
                assets = assets['files'][name]

            def read(name):
                entry = assets['files'][name]
                src.seek(8 + size + int(entry['offset']))
                return src.read(entry['size']).decode()

            providers = read('diffRendering-DymrpUg7.js')
            renderer = read('collapsible-DDFZ63O2.js')
            settings = read('AddProviderInstanceDialog-CR8mQBH0.js')
            usage = read('_chat.usage-C6-RD2EI.js')
            self.assertIn('<title>Freehand</title>', read('freehand.svg'))

        self.assertIn('new URL(e.acpRegistryIconUrl,import.meta.url).href', renderer)
        self.assertIn('acpRegistryIconUrl:nn', settings)
        self.assertIn('acpRegistryIconUrl:i.iconUrl', usage)
        code = providers[providers.index('function Fnn('):providers.index('function Inn(')]
        subprocess.run(['node', '--input-type=module'], input=code + r'''
import assert from 'node:assert/strict';
const icon = (config, driverKind = 'acpRegistry') => Fnn({instanceId:'custom',driverKind},
  {providerInstances:{custom:{config}}}).acpRegistryIconUrl;
for (const name of ['freehand-acp','freehand-acp-v2','freehand-nessy']) {
  assert.equal(icon({source:'local',commandPath:`/path with spaces/bin/${name}`}), './freehand.svg');
}
assert.equal(icon({source:'local',commandPath:'/bin/not-freehand-acp'}), undefined);
assert.equal(icon({source:'local',commandPath:null}), undefined);
assert.equal(icon({source:'local',commandPath:'/bin/freehand-acp'}, 'codex'), undefined);
assert.equal(icon({source:'registry',agentId:'other',registryIconUrl:'https://example.com/icon.svg'}),
  'https://example.com/icon.svg');
''', text=True, check=True)

    def test_freehand_prediction_uses_native_composer(self):
        with (Path(os.environ.get('T3_ORIGINAL_APP', builder.ORIGINAL)) / 'Contents/Resources/app.asar').open('rb') as src:
            _, size, _, length = struct.unpack('<4I', src.read(16))
            dist = json.loads(src.read(length))
            for name in ('apps', 'server', 'dist'):
                dist = dist['files'][name]
            dist = dist['files']

            def read(entry):
                src.seek(8 + size + int(entry['offset']))
                return src.read(entry['size']).decode()

            runtime = builder.patch_prompt_suggestions(read(dist['runtimeLayer-C_f5DgFI.mjs']))
            route = read(dist['client']['files']['assets']['files']['ThreadRouteView-D9vnULoe.js'])
        start = runtime.index('let predictionMeta;')
        prepare = runtime[start:runtime.index('yield*followPrompt(se', start)]
        start = runtime.index('if(n.sessionUpdate===`prompt_suggestions_update`')
        publish = runtime[start:runtime.index('if(ne&&l.extractSubagent', start)]
        keyboard = route[route.index('function _D('):route.index('function vD(')]
        keyboard += route[route.index('function yD('):route.index('var bD=')]
        subprocess.run(['node', '--input-type=module'], input=f'''
import assert from 'node:assert/strict';
let enabled = false, freehandPrediction, published;
const l = {{freehandSuggestions:true}}, h = 'acpRegistry';
const Q = function*(value) {{return value;}};
const u = {{get promptSuggestions() {{return Q(enabled);}}}};
const emitProviderEvent = function*(event) {{published = event;}};
function* request(e, n) {{ {prepare} return predictionMeta; }}
function* update(e) {{const n = e.update; {publish} }}
const input = {{appThread:{{lineage:{{}}}},threadId:'thread',runId:'new',message:{{text:'Fix the bug'}}}};
const text = 'Add a regression test.';
const notification = (sessionId, t3RunId) => ({{sessionId,update:{{sessionUpdate:'prompt_suggestions_update',
  _meta:{{t3RunId}},suggestions:[{{prompt:[{{type:'text',text}}]}}]}}}});
assert.equal(request(input, 'session').next().value, undefined);
enabled = true;
assert.deepEqual(request(input, 'session').next().value,
  {{t3SuggestionRun:'new',t3SuggestionUser:'Fix the bug'}});
update(notification('another-session', 'new')).next();
update(notification('session', 'old')).next();
assert.equal(published, undefined);
update(notification('session', 'new')).next();
assert.deepEqual(published, {{type:'prompt_suggestion.updated',driver:h,threadId:'thread',runId:'new',text}});
{keyboard}
const Ps = String, lg = () => null, Hg = Symbol(), ug = Symbol(), xg = Symbol();
for (const key of ['Tab', 'ArrowRight']) {{
  const promptRef = {{current:''}};
  const handle = yD({{promptSuggestion:published.text, promptRef,
    resolveActiveComposerTrigger:() => ({{trigger:null}}),
    applyPromptReplacement:(from,to,value) => {{assert.equal(from+to,0);promptRef.current=value;return true;}},
    submitComposer:() => assert.fail('accepting must not send')}});
  assert.equal(handle(key, {{isComposing:true}}), false);
  assert.equal(promptRef.current, '');
  assert.equal(handle(key, {{}}), true);
  assert.equal(promptRef.current, text);
  assert.equal(handle(key, {{}}), false);
}}
''', text=True, check=True)

    def test_adhoc_does_not_replace_certificate_signed_app(self):
        with tempfile.TemporaryDirectory() as root:
            app = Path(root) / 'T3 Code Local.app'
            new = Path(root) / 'staging' / app.name
            for folder in (app, new):
                (folder / 'Contents').mkdir(parents=True)
            (app / 'Contents/Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier': builder.BUNDLE_ID}))
            with self.assertRaises(FileExistsError):
                builder.install(new, app, bundle_id='local.t3code.desktop.adhoc')
            self.assertTrue(new.is_dir())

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
        with (Path(os.environ.get('T3_ORIGINAL_APP', builder.ORIGINAL)) / 'Contents/Resources/app.asar').open('rb') as src:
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
