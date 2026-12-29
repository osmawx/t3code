"""Checks against the separately assembled 0.1.18 app."""
import json
import os
from pathlib import Path
import struct
import subprocess
import unittest

from patch_preview import ACP_CATALOG, ACP_DRIVER, ACP_PROBE, ACP_SESSION, CHAT, PREVIEW_FILES


@unittest.skipUnless(os.environ.get('T3_PREVIEW_APP'), 'requires an assembled macOS preview')
class PreviewTest(unittest.TestCase):
    def test_packaged_patches(self):
        archive = Path(os.environ['T3_PREVIEW_APP']) / 'Contents/Resources/app.asar'
        with archive.open('rb') as src:
            _, size, _, length = struct.unpack('<4I', src.read(16))

            def find(tree):
                for name, entry in tree['files'].items():
                    if 'files' in entry:
                        yield from find(entry)
                    elif name in PREVIEW_FILES and 'offset' in entry:
                        src.seek(8 + size + int(entry['offset']))
                        yield name, src.read(entry['size']).decode()

            files = dict(find(json.loads(src.read(length))))
        self.assertEqual(files.keys(), PREVIEW_FILES)
        for name, text in files.items():
            if name.endswith(('.cjs', '.mjs', '.js')):
                mode = 'commonjs' if name.endswith('.cjs') else 'module'
                subprocess.run(['node', f'--input-type={mode}', '--check'], input=text, text=True, check=True)
        self.assertIn('ve(t,e.settings)', files[ACP_DRIVER])
        self.assertIn('freehandContextLaunch(a, e.commandArgs)', files[ACP_CATALOG])
        self.assertIn("freehandInstance(e)?.usageAccess === 'allowed'", files['server.mjs'])
        self.assertRegex(files['main.cjs'], r'displayName: "T3 (?:Code Local Preview|Osmaw)"')

        launcher = files[ACP_CATALOG]
        self.assertIn('n=t3AutoApiDefaults(n??m);', launcher)
        defaults = launcher[launcher.index('function t3AutoApiDefaults('):launcher.index('export function freehandUpdateTool(')]
        subprocess.run(['node', '--input-type=module'], input=defaults + """
import assert from 'node:assert/strict';
assert.deepEqual(t3AutoApiDefaults({PATH:'/bin'}), {PATH:'/bin',T3_AUTO_API:'1'});
assert.equal(t3AutoApiDefaults({T3_FREEHAND_AUTO_API:'0'}).T3_AUTO_API, '0');
assert.equal(t3AutoApiDefaults({T3_FREEHAND_AUTO_API:'1',T3_AUTO_API:'0'}).T3_AUTO_API, '0');
""", text=True, check=True)

        settings = files['_chat.settings.providers-B43Zwlus.js']
        choice = settings[settings.index('function t3AutoApiEnvironment('):]
        self.assertIn('control:(0,$.jsx)(qn,{', choice)
        subprocess.run(['node', '--input-type=module'], input=choice + """
import assert from 'node:assert/strict';
const other = {name:'OTHER',value:'kept',sensitive:true};
const legacy = {name:'T3_FREEHAND_AUTO_API',value:'1',sensitive:false};
assert.deepEqual(t3AutoApiEnvironment([other,legacy],true),
  [other,{name:'T3_AUTO_API',value:'1',sensitive:false}]);
assert.deepEqual(t3AutoApiEnvironment([other,legacy],false),
  [other,{name:'T3_AUTO_API',value:'0',sensitive:false}]);
const $ = {jsx:(type,props)=>({type,...props})}, kr='settings-row', qn='native-switch';
const document = {documentElement:{lang:'en'}};
let changed;
const {control} = T3AutoApiRow({environment:[other,legacy],disabled:false,onChange:value=>changed=value});
assert.equal(control.type,qn);
assert.equal(control.checked,true);
assert.equal(control['aria-label'],'Automatic API routing');
assert.equal(T3AutoApiRow({environment:[],disabled:false}).control.checked,true);
assert.equal(T3AutoApiRow({environment:[{name:'T3_AUTO_API',value:'0'},legacy]}).control.checked,false);
control.onCheckedChange(false);
assert.deepEqual(changed,[other,{name:'T3_AUTO_API',value:'0',sensitive:false}]);

""", text=True, check=True)

        chat = files[CHAT]
        start = chat.index('const t3ContextBar=')
        end = chat.index('let _v=', start)
        bar = chat[start:end]
        subprocess.run(['node', '--input-type=module'], input=f'''
import assert from 'node:assert/strict';
const $ = {{jsx:(_type,props)=>props}}, T3PreviewContextBar = null;
const clicks = [];
const Z_ = () => clicks.push('compact'), mg = () => clicks.push('clear'), CT = key => clicks.push(key);
function render({{il={{}}, Rh=false, ag=true, Jh=false, rl=false, Vc=false, saving=false}}={{}}) {{
  const gv=true, Qc=false, Re={{isSaving:saving}}, T='thread';
  {bar}
  return t3ContextBar;
}}
const ready=render();
assert.equal(ready.fresh,false);
ready.compact(); ready.clear();
const queued=render({{il:null,Rh:true}});
assert.equal(queued.fresh,true);
queued.undo();
assert.deepEqual(clicks,['compact','clear','thread']);
assert.equal(render({{ag:false}}).clear,undefined);
assert.equal(render({{Jh:true}}).clear,mg);
assert.equal(render({{saving:true}}).clear,undefined);
assert.equal(render({{Jh:true}}).compact,undefined);
''', text=True, check=True)

        runtime = files[ACP_SESSION]
        publish = runtime[runtime.index('Io=O(function*'):runtime.index(',Lo=O(function*')]
        prepare = runtime[runtime.index('const userText=w.freehandSuggestions'):runtime.index('yield*followPrompt(S')]
        self.assertIn('prompt:freehandCompact?[{type:`text`,text:`/compact`}]:d.prompt', runtime)
        self.assertIn('appContext:freehandCompact?undefined:O', runtime)
        skills = files[ACP_PROBE].split('function isFreehandLauncher', 1)[1]
        subprocess.run(['node', '--input-type=module'], input=f'''
import assert from 'node:assert/strict';
const w = {{freehandSuggestions:true}}, At=true, gn=()=>true, O=x=>x, L='acpRegistry';
const isCompactionMessage=message=>message.text==='/compact';
const input={{runId:'current', threadId:'thread', message:{{text:'Test the patch'}}}};
const Ft=null, K=function*(){{return {{nativeThreadId:'session',input}}}};
const hn=(_input,text)=>text;
const config=()=>function*(){{return true}}();
let last;
const emitProviderEvent=function*(event){{last=event;}};
let {publish.replace('yield*_t','yield*config()')};
const suggest=[{{prompt:[{{type:'text',text:'Add a test'}}]}}];
Io('session',suggest,{{t3RunId:'stale'}}).next();
Io('wrong',suggest,{{t3RunId:'current'}}).next();
assert.equal(last,undefined);
Io('session',suggest,{{t3RunId:'current'}}).next();
assert.equal(last.text,'Add a test');
function* prepare(e){{{prepare.replace('yield*_t','yield*config()')}return {{predictionMeta,freehandCompact}};}}
assert.equal(prepare(input).next().value.predictionMeta.t3SuggestionRun,'current');
assert.deepEqual(prepare({{...input,message:{{text:'/compact'}}}}).next().value,
  {{predictionMeta:undefined,freehandCompact:true}});
function isFreehandLauncher{skills}
const command={{_meta:{{freehandSkillPath:'/home/docs/SKILL.md'}}}};
assert.equal(freehandSkillPath({{source:'local',commandPath:'/x/freehand-nessy'}},command),'/home/docs/SKILL.md');
assert.equal(freehandSkillPath({{source:'registry',commandPath:'/x/freehand-nessy'}},command),undefined);
''', text=True, check=True)
