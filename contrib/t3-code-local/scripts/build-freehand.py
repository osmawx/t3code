#!/usr/bin/env python3
"""Build T3 Code Local from an exact upstream macOS bundle."""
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
PREVIEW_HEADER_HASH = '3483021d200a7bc3077215c9d6555301737eadfc9f0ce710cc490811d2f67d22'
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


def patch_reply(files):
    name = 'ReadOnlyThreadTimeline-CiBrpDmJ.js'
    s = replace_once(files[name], 'className:Ie,children:[Le,be&&',
                     'className:Ie,children:[Le,k.attribution===null&&(0,Z.jsx)(T3UserReply,{row:n,context:r,text:me}),be&&')
    s = replace_once(s, 'onCopyCapture:Se,children:(0,Z.jsx)(k0,', '''onCopyCapture:Se,
"data-user-reply-source":n.message.id,"data-assistant-citation-thread":r.threadRef?.threadId,
"data-assistant-citation-environment":r.threadRef?.environmentId,children:(0,Z.jsx)(k0,''')
    s = replace_once(s, 'function _0(e)', '''
function T3UserReply({row, context, text}) {
  const translate = $t();
  const {threadRef, canOperateThread, onReplyToResponse} = context;
  const itemId = row.projectedItem?.sourceItemId;
  if (!threadRef || !canOperateThread || !onReplyToResponse || !itemId || !text.trim()) return null;
  const label = translate(X('Reply to this message'));
  const onClick = () => {
    const source = [...document.querySelectorAll('[data-user-reply-source]')].find(({dataset}) =>
      dataset.userReplySource === row.message.id && dataset.assistantCitationThread === threadRef.threadId &&
      dataset.assistantCitationEnvironment === threadRef.environmentId);
    const excerpt = Ps(source ?? null, text);
    if (excerpt) onReplyToResponse(Bt({
      citation: {version: 1, ...threadRef, messageId: row.message.id, ...excerpt}, itemId, subagents: []
    }));
  };
  return (0,Z.jsx)(K,{label,render:(0,Z.jsx)(bn,{
    type:'button',size:'xs',variant:'ghost-muted','aria-label':label,onClick
  }),children:(0,Z.jsx)(Ko,{className:'size-3'})});
}
function _0(e)''')
    # The citation loader and row scroller normally accept only assistant messages.
    s = replace_once(s, 'e.kind===`message`&&e.message.role===`assistant`&&e.message.id===He.citation.messageId',
                     'e.kind===`message`&&e.message.id===He.citation.messageId')
    s = replace_once(s, 'if(t.kind===`message`&&t.message.role!==`assistant`)return{_tag:`failed`};', '')
    s = replace_once(s, 'message:t===void 0?null:t.type===`user_message`?`other`:`assistant`,',
                     'message:t===void 0?null:`found`,')
    files[name] = replace_once(s, 'if(r.message===`assistant`)return{_tag:`found`};'
                               'if(r.message===`other`)return{_tag:`failed`,title:X(`The citation does not refer to an assistant response`),'
                               'description:X(`The selected text is still saved in your citation.`)};',
                               'if(r.message===`found`)return{_tag:`found`};')
    name = 'ChatMarkdown-DeMNfQ00.js'
    # Add user sources to navigation, not to the assistant text-selection toolbar.
    files[name] = replace_once(files[name],
                               'e.querySelectorAll(`[data-assistant-citation-source]`)].find(e=>e.dataset.assistantCitationSource===t.messageId',
                               'e.querySelectorAll(`[data-assistant-citation-source], [data-user-reply-source]`)]'
                               '.find(e=>(e.dataset.assistantCitationSource??e.dataset.userReplySource)===t.messageId')
    # Keep the existing wire format and make its provider-facing description role-neutral.
    for name in ('diffRendering-DymrpUg7.js', 'model-BxAJ8pVx.mjs'):
        files[name] = replace_once(files[name], 'replying to this earlier response of yours.',
                                   'replying to this earlier message.')


def patch_freehand_icon(files):
    icon = '`./freehand.svg`'
    def local_icon(path):
        return rf'typeof {path}===`string`&&/\/freehand-(?:acp(?:-v2)?|nessy)$/.test({path}.trim())?{icon}:void 0'

    name = 'diffRendering-DymrpUg7.js'
    files[name] = replace_once(files[name], 'acpRegistryAgentId:void 0,acpRegistryIconUrl:void 0',
                               'acpRegistryAgentId:void 0,acpRegistryIconUrl:' + local_icon('r.commandPath'))
    name = 'AddProviderInstanceDialog-CR8mQBH0.js'
    old = 'ji(a.config,`source`)===`local`?void 0:ji(a.config,`registryIconUrl`)'
    files[name] = replace_once(files[name], old, old.replace('?void 0:',
                               '?(' + local_icon('a.config.commandPath') + '):'))
    name = 'collapsible-DDFZ63O2.js'
    files[name] = replace_once(files[name], 'm=c?(0,Z.jsx)(Yse,',
                               f'm=c?e.acpRegistryIconUrl==={icon}?(0,Z.jsx)(`img`,{{alt:``,'
                               'className:l(`size-5 shrink-0 object-contain`,o),'
                               'src:new URL(e.acpRegistryIconUrl,import.meta.url).href}):(0,Z.jsx)(Yse,')
    name = 'usageProviders-DtlYNVGE.js'
    files[name] = replace_once(files[name], 'label:`Freehand`,color:', f'label:`Freehand`,iconUrl:{icon},color:')
    name = '_chat.usage-C6-RD2EI.js'
    files[name] = replace_once(files[name], 'driverKind:i.driverKind,displayName:i.label,iconClassName:r',
                               'driverKind:i.driverKind,displayName:i.label,acpRegistryIconUrl:i.iconUrl,iconClassName:r')


def patch_prompt_suggestions(runtime):
    runtime = replace_once(runtime, 'compactViaAdvertisedCommand:!0,...o?',
        'compactViaAdvertisedCommand:!0,freehandSuggestions:e.settings.source===`local`&&'
        'isFreehandLauncher(e.settings.commandPath),...o?')
    runtime = replace_once(runtime, 'openSession:z(`AcpAdapterV2.openSession`)(function*(u){',
        'openSession:z(`AcpAdapterV2.openSession`)(function*(u){let freehandPrediction;')
    runtime = replace_once(runtime, 'Xn=Z(function*(e){let t=yield*$(E),n=e.update;', '''Xn=Z(function*(e){let t=yield*$(E),n=e.update;
if(n.sessionUpdate===`prompt_suggestions_update` && l.freehandSuggestions){
  const pending = freehandPrediction;
  if(!pending || pending.sessionId !== e.sessionId || pending.runId !== n._meta?.t3RunId) return;
  freehandPrediction = undefined;
  const prompt = n.suggestions[0]?.prompt;
  const text = prompt?.length === 1 && prompt[0].type === `text` ? prompt[0].text.trim() : ``;
  if(text && text.length <= 240 && (yield*(u.promptSuggestions??Q(!1))))
    yield*emitProviderEvent({type:`prompt_suggestion.updated`,driver:h,threadId:pending.threadId,runId:pending.runId,text});
  return;
}
''')
    runtime = replace_once(runtime, '...l.clientCapabilitiesMeta?{_meta:l.clientCapabilitiesMeta}:{}},clientInfo:',
        '...l.freehandSuggestions?{session:{promptSuggestions:{}}}:{},'
        '...l.clientCapabilitiesMeta?{_meta:l.clientCapabilitiesMeta}:{}},clientInfo:')
    return replace_once(runtime, 'yield*followPrompt(se,e=>Te===void 0?sendPromptWhenIdle(se,()=>Ht.prompt({prompt:p.prompt},we),e)', '''let predictionMeta;
if(l.freehandSuggestions){
  freehandPrediction = undefined;
  const text = e.message.text.trim();
  if(e.appThread.lineage.relationshipToParent !== `subagent` && text && !text.startsWith(`/`) &&
      (yield*(u.promptSuggestions??Q(!1)))){
    freehandPrediction = {sessionId:n,threadId:e.threadId,runId:e.runId};
    predictionMeta = {t3SuggestionRun:e.runId,t3SuggestionUser:text.slice(0,4000)};
  }
}
yield*followPrompt(se,e=>Te===void 0?sendPromptWhenIdle(se,()=>Ht.prompt({prompt:p.prompt,...predictionMeta?{_meta:predictionMeta}:{}},we),e)''')


def patch_freehand_updates(runtime):
    for old, new in (
        ('re=wde(x).pipe(Sf(AcpRegistryCatalog,o),',
         're=wde(x).pipe(J(snapshot=>freehandInstalledSnapshot(v,snapshot)),Sf(AcpRegistryCatalog,o),'),
        ('resolveMaintenance:()=>Q(Sde),getSettings:fe.getSettings',
         'resolveMaintenance:()=>Q(freehandMaintenance(v)),getSettings:fe.getSettings'),
        ('function*({snapshot:t,getSnapshot:n,publishSnapshot:r}){let i=t;',
         'function*({settings,snapshot:t,getSnapshot:n,publishSnapshot:r}){let i=t;'
         'const maintenance=freehandMaintenance(v);'
         'if(maintenance!==Sde&&i.installed){'
         'i=yield*freehandVersionAdvisory(i,maintenance,settings);yield*r(i);'
         'const publish=r; r=snapshot=>publish({...snapshot,installedVersion:i.installedVersion,versionAdvisory:i.versionAdvisory});}'),
        ('if (bridge) return {distribution:`local`,spawn:{...bridge,cwd:t,env:a,shell:false}};',
         """if (bridge) {
  const tool = freehandUpdateTool(e, o);
  const global = tool && freehandGlobalLaunch(tool, bridge, a, yield*$f(()=>readFreehandVersion(tool)));
  return {distribution:`local`,spawn:{...bridge,cwd:t,env:a,...global,shell:false}};
}"""),
    ):
        runtime = replace_once(runtime, old, new)
    return runtime + """
import {br as freehandVersionAdvisory} from './WorkflowStore-DVF8thJe.mjs';
import {freehandTool, readFreehandVersion, freehandGlobalLaunch, freehandReleaseUrl, latestFreehandVersion} from './freehand-update.mjs';
function freehandUpdateTool(settings, path = settings.commandPath) {
  if (settings.enabled === false || settings.source !== 'local' || !isFreehandLauncher(path)) return;
  try {
    if (!readFreehandLauncher(path, 'utf8').includes('T3_FREEHAND_ACP_CATALOG') ||
        !freehandContextLaunch(path, settings.commandArgs)) return;
  } catch { return; }
  return freehandTool(process.env, undefined, freehandFilePath(new URL('../../../../freehand_fork.py', import.meta.url)));
}
function freehandMaintenance(settings) {
  const tool = freehandUpdateTool(settings);
  return tool ? {...Sde, update:tool.update, latestVersion:null, latestVersionCacheKey:tool.releaseUrl ?? freehandReleaseUrl,
    compareVersions:tool.compareVersions, lookupLatestVersion:$f(()=>tool.latest ? tool.latest() : latestFreehandVersion()), requireVerifiedLatestVersion:true} : Sde;
}
function freehandInstalledSnapshot(settings, snapshot) {
  const tool = snapshot.installed && freehandUpdateTool(settings);
  return tool ? $f(async()=>({...snapshot,installedVersion:await readFreehandVersion(tool)})) : Q(snapshot);
}
"""


def patch_thread_context(files):
    # Carry the optional ACP metadata through both copies of the provider-thread schema.
    for name, anchor, field in (
        ('src-BEASriXP.mjs', 'const A3=C({usedTokens:z,', 'contextParts:g(k(C({kind:L,name:j,tokens:z}))),'),
        ('diffRendering-DymrpUg7.js', 'var gje=z({usedTokens:J,', 'contextParts:F(B(z({kind:q,name:L,tokens:J}))),'),
    ):
        files[name] = replace_once(files[name], anchor, anchor + field)
    name = 'runtimeLayer-C_f5DgFI.mjs'
    anchor = 'usage:{usedTokens:t.used,...t.size>0?{maxTokens:t.size}:{},'
    files[name] = replace_once(files[name], anchor, anchor + '...t3ContextFields(t),') + '''
function t3ContextFields(update) {
  const info = update._meta?.t3Context;
  if (!info) return;
  const {parts, autoCompactThreshold} = info;
  const fields = {};
  if (Number.isSafeInteger(autoCompactThreshold) && autoCompactThreshold > 0)
    fields.autoCompactThreshold = autoCompactThreshold;
  if (Array.isArray(parts) && parts.length <= 512 && parts.every(p =>
      ['system','tools','mcp','skills','memory','servers'].includes(p?.kind) &&
      typeof p.name === 'string' && p.name.length <= 192 && Number.isSafeInteger(p.tokens) && p.tokens > 0))
    fields.contextParts = parts.map(({kind,name,tokens}) => ({kind,name,tokens}));
  return fields;
}
'''
    name = 'collapsible-DDFZ63O2.js'
    anchor = 'usedTokens:t,totalProcessedTokens:zQ(a.totalProcessedTokens),'
    files[name] = replace_once(files[name], anchor, anchor + 'contextParts:a.contextParts,')
    name = 'threadDetailsItems-ClHn75pa.js'
    files[name] = replace_once(files[name], 'id:`context`,label:t(`Context window`),defaultVisible:!1',
                               'id:`context`,label:t(`Context window`),defaultVisible:!0')
    files[name] = replace_once(files[name], 'e.id===`usage`||e.id===`context`?', 'e.id===`usage`?')
    name = 'ThreadRouteView-D9vnULoe.js'
    route = files[name]
    old = route[route.index('function NA(e){'):route.index('function PA(e){', route.index('function NA(e){'))]
    files[name] = replace_once(route, old, '''function NA({usage}) {
  const title = $a()({$_hash:`000eb0d8ff801e9b`,$_tree:`Context`,context:`context window row label`});
  return $.jsx(vA, {headingId:'thread-details-context-heading', title, children:threadContext($, Si(), usage)});
}
''')


def patch_scrollbars(files):
    files['diffRendering-iPGVJzTB.css'] += '\n' + Path(__file__).with_name('scrollbars.css').read_text()
    files['main-BhaM5q58.js'] += '''
import {onViewportScroll} from './t3-scrollbars.js';
document.addEventListener('scroll', onViewportScroll, true);
'''
    # The tree and code diff have independent shadow roots and stylesheets.
    for name, anchor, root in (
        ('FileExplorerPane-BZJoBC7k.js', 'function be(e,t){xe(e,t),ye(t),_e(e,t)', 't'),
        ('WorkerPoolContext-BQy5ZTIb.js', 'connectedCallback(){let e=this.shadowRoot??this.attachShadow({mode:`open`});w(e)', 'e'),
    ):
        files[name] = replace_once(files[name], anchor, anchor + f';{root}.addEventListener("scroll",onViewportScroll,true)')
        files[name] += "\nimport {onViewportScroll} from './t3-scrollbars.js';\n"
    name = 'FileExplorerPane-BZJoBC7k.js'
    files[name] = replace_once(files[name], '&:hover {\n      --trees-scrollbar-thumb-current:',
                               '&[data-t3-scrolling] {\n      --trees-scrollbar-thumb-current:')
    files[name] = replace_once(files[name], '&::-webkit-scrollbar-thumb {', '''&::-webkit-scrollbar-thumb:hover,
    &::-webkit-scrollbar-thumb:active { background-color: var(--trees-scrollbar-thumb); }
    &::-webkit-scrollbar-thumb {''')
    name = 'getDiffFileInput-BSYf5nlf.js'
    files[name] = replace_once(files[name], '&:hover [data-code]::-webkit-scrollbar-thumb{',
        '& [data-code][data-t3-scrolling]::-webkit-scrollbar-thumb,& [data-code]::-webkit-scrollbar-thumb:hover,'
        '& [data-code]::-webkit-scrollbar-thumb:active{')
    name = 'ThreadTerminalDrawer-CnEFLGHS.js'
    anchor = 't!==0&&(this.core.scroll(t),'
    files[name] = replace_once(files[name], anchor, anchor + 'showScrollbar(this.scrollbar),')
    files[name] += "\nimport {showScrollbar} from './t3-scrollbars.js';\n"


def patch(files, *, version=None):
    patch_thread_context(files)
    patch_scrollbars(files)
    patch_reply(files)
    for name in ('src-BEASriXP.mjs', 'diffRendering-DymrpUg7.js'):
        files[name] = replace_once(files[name], PROVIDERS, PROVIDERS + ',`freehand`')
    name = 'usageProviders-DtlYNVGE.js'
    old = 'driverKind:e.make(`muse`)}}'
    files[name] = replace_once(files[name], old, old[:-1] + ',freehand:{label:`Freehand`,color:`#bf78ed`,driverKind:e.make(`acpRegistry`)}}')
    patch_freehand_icon(files)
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
    runtime = patch_prompt_suggestions(files[name])
    for old, new in (
        ('normalizeAcpRegistryCommands(e){', 'normalizeAcpRegistryCommands(e,settings){'),
        ('yield*d.handleSessionUpdate(e=>{let t=e.update;if(t.sessionUpdate===`available_commands_update`)'
         'return zh(f,normalizeAcpRegistryCommands(t.availableCommands))',
         'yield*d.handleSessionUpdate(update=>{let t=update.update;if(t.sessionUpdate===`available_commands_update`)'
         'return zh(f,normalizeAcpRegistryCommands(t.availableCommands,e.settings))'),
        ('normalizeAcpRegistryCommands(t)),', 'normalizeAcpRegistryCommands(t,e.settings)),'),
        ('path:`acp://skill/${encodeURIComponent(t)}`',
         'path:freehandSkillPath(settings,i)??`acp://skill/${encodeURIComponent(t)}`'),
    ):
        runtime = replace_once(runtime, old, new)
    files[name] = runtime
    old = 'yield*validateLocalExecutable(o);let s=i.parse(o).root;return{distribution:`local`,spawn:{command:'
    files[name] = replace_once(files[name], old, '''yield*validateLocalExecutable(o);
const bridge = freehandContextLaunch(o, e.commandArgs);
if (bridge) return {distribution:`local`,spawn:{...bridge,cwd:t,env:a,shell:false}};
let s=i.parse(o).root;return{distribution:`local`,spawn:{command:''')
    files[name] += FREEHAND_LAUNCH
    files[name] = patch_freehand_updates(files[name])
    name = 'main-BhaM5q58.js'
    files[name] = replace_once(files[name], 'function $V(e){return Nl[e.driver]??e.driver}',
                               'function $V(e){return e.driver===`acpRegistry`&&'
                               '[`uv tool upgrade freehand-ai`,`Update osmawx/FreeHand`].includes(e.versionAdvisory?.updateCommand)'
                               '?`Freehand`:Nl[e.driver]??e.driver}')
    return patch_desktop(files, version=version)


FREEHAND_LAUNCH = r'''
import {readFileSync as readFreehandLauncher} from 'node:fs';
import {fileURLToPath as freehandFilePath} from 'node:url';
function isFreehandLauncher(path) { return /\/freehand-(?:acp(?:-v2)?|nessy)$/.test(path); }
function freehandSkillPath(settings, command) {
  if (settings?.source !== 'local' || !isFreehandLauncher(settings.commandPath)) return;
  const path = command._meta?.freehandSkillPath;
  if (typeof path === 'string' && path.startsWith('/') && path.endsWith('/SKILL.md') &&
      !path.includes('\0') && !path.split('/').includes('..')) return path;
}
function freehandContextLaunch(path, args) {
  if (!isFreehandLauncher(path)) return;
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


def patch_desktop(files, *, version=None, name_label='T3 Code Local'):
    name = 'main.cjs'
    files[name] = replace_once(files[name], 'disabledByEnv: config.disableAutoUpdate,', 'disabledByEnv: true,')
    if version is not None:
        patch_release(files, version)
    files[name] = replace_once(files[name], 'displayName: `${APP_BASE_NAME} (${stageLabel})`',
                               'displayName: ' + json.dumps(name_label))
    files[name] = replace_once(files[name], 'electronApp.setName(`${environment.branding.baseName} ${environment.branding.stageLabel}`)',
                               'electronApp.setName(environment.displayName)')
    return files


def digest(data):
    return hashlib.sha256(data).hexdigest()


def rebuild(archive, output, *, version=None, preview=False, osmaw=False):
    if preview and version is not None and not osmaw:
        raise ValueError('The 0.1.18 preview cannot be released.')
    with archive.open('rb') as src:
        first, header_size, _, size = struct.unpack('<4I', src.read(16))
        header = src.read(size)
        if first != 4 or digest(header) != (PREVIEW_HEADER_HASH if preview else HEADER_HASH):
            expected = '0.1.18' if preview else '0.1.15'
            raise ValueError(f'This build requires the original T3 Code Beta {expected} bundle.')
        tree = json.loads(header)
        base = 8 + header_size

        def entries(folder):
            for name, entry in folder['files'].items():
                if 'files' in entry:
                    yield from entries(entry)
                elif 'offset' in entry:
                    yield name, entry

        wanted = {'main.cjs', 'main-BhaM5q58.js', 'server-Ie9T7x7j.mjs', 'src-BEASriXP.mjs',
                  'diffRendering-DymrpUg7.js', 'usageProviders-DtlYNVGE.js',
                  'AddProviderInstanceDialog-CR8mQBH0.js', 'collapsible-DDFZ63O2.js', '_chat.usage-C6-RD2EI.js',
                  'threadDetailsItems-ClHn75pa.js', 'FileExplorerPane-BZJoBC7k.js', 'WorkerPoolContext-BQy5ZTIb.js',
                  'getDiffFileInput-BSYf5nlf.js', 'ThreadTerminalDrawer-CnEFLGHS.js',
                  'ThreadRouteView-D9vnULoe.js', 'diffRendering-iPGVJzTB.css', 'runtimeLayer-C_f5DgFI.mjs',
                  'ReadOnlyThreadTimeline-CiBrpDmJ.js', 'ChatMarkdown-DeMNfQ00.js', 'model-BxAJ8pVx.mjs'}
        if preview:
            from patch_preview import PREVIEW_FILES
            wanted = set(PREVIEW_FILES)
        if osmaw:
            from patch_fork_update_ui import PANEL
            wanted.add(PANEL)
        if version is not None:
            wanted.add('package.json')
        files = {}
        packed = list(entries(tree))
        for name, entry in packed:
            if name in wanted and (name != 'package.json' or entry is tree['files']['package.json']):
                src.seek(base + int(entry['offset']))
                files[name] = src.read(entry['size']).decode()
        if preview:
            from patch_preview import patch_preview
            patched = patch_preview(files, replace_once, FREEHAND_LAUNCH, patch_desktop, osmaw=osmaw)
            if osmaw:
                patch_release(patched, version)
                from patch_fork_update_ui import patch_fork_update_ui
                patch_fork_update_ui(patched, replace_once, "T3 Osmaw", version)
        else:
            patched = patch(files, version=version)
        dist = tree['files']['apps']['files']['server']['files']['dist']['files']
        for name in ('freehand-usage.mjs', 'saved-context.mjs', 'freehand-update.mjs'):
            dist[name] = {'offset': '0', 'size': 0}
            packed.append((name, dist[name]))
            patched[name] = Path(__file__).with_name(name).read_text()

        assets = dist['client']['files']['assets']['files']
        assets['t3-scrollbars.js'] = {'offset': '0', 'size': 0}
        packed.append(('t3-scrollbars.js', assets['t3-scrollbars.js']))
        patched['t3-scrollbars.js'] = Path(__file__).with_name('scrollbars.mjs').read_text()
        assets['freehand.svg'] = {'offset': '0', 'size': 0}
        packed.append(('freehand.svg', assets['freehand.svg']))
        patched['freehand.svg'] = (Path(__file__).resolve().parents[1] / 'assets/freehand.svg').read_text()

        def payload(name, entry):
            if name in patched and (name != 'package.json' or entry is tree['files']['package.json']):
                return patched[name].encode()
            src.seek(base + int(entry['offset']))
            return src.read(entry['size'])

        offset = 0
        with tempfile.TemporaryFile(dir=output.parent) as data:
            for name, entry in packed:
                content = payload(name, entry)
                entry.update(offset=str(offset), size=len(content))
                if name in patched and (name != 'package.json' or entry is tree['files']['package.json']):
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
ADHOC_BUNDLE_ID = BUNDLE_ID + '.adhoc'
SIGNER = APP_NAME + ' Signing'
FORK_BUNDLE_ID = 'io.github.osmawx.t3code'


def release_version(value):
    if not re.fullmatch(r'(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}', value):
        raise ValueError('Use a stable release version such as 1.0.0, without v.')
    return value


def patch_release(files, version):
    version = release_version(version)
    package = json.loads(files['package.json'])
    package.update(version=version, buildVersion=version)
    if 't3codeWebAuthn' in package:
        package['t3codeWebAuthn'] = {'browserPasskeys': False}
    files['package.json'] = json.dumps(package)
    files['main.cjs'] += ("\nrequire(require('node:path').join(process.resourcesPath, 'fork-updates.cjs'))"
                          f".start({json.dumps(version)}, require('electron'));\n")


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


def install(app, destination, *, bundle_id=BUNDLE_ID):
    if destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.exists():
        app.rename(destination)
        return
    plist = destination / 'Contents/Info.plist'
    if not plist.is_file() or plistlib.loads(plist.read_bytes()).get('CFBundleIdentifier') != bundle_id:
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


def build(original, destination, init_signing=False, *, adhoc=False, version=None, preview=False, osmaw=False):
    if osmaw and (not preview or not version):
        raise ValueError("T3 Osmaw requires the pinned 0.1.18 base and a release version")
    if preview and (not adhoc or (version is not None and not osmaw)):
        raise ValueError('The 0.1.18 preview requires ad hoc signing and no release version.')
    if adhoc and init_signing:
        raise ValueError('Ad hoc signing does not use a signing identity')
    if version is not None:
        release_version(version)
        if not adhoc or init_signing:
            raise ValueError('Fork releases use ad hoc signing; pass --adhoc.')
    bundle_id = FORK_BUNDLE_ID if version else ADHOC_BUNDLE_ID if adhoc else BUNDLE_ID
    if preview and not osmaw:
        bundle_id = ADHOC_BUNDLE_ID + '.preview'
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.resolve() == original.resolve() or destination.suffix != '.app':
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        app = Path(staging) / destination.name
        subprocess.run(['ditto', str(original), str(app)], check=True)
        contents = app / 'Contents'
        archive = contents / 'Resources/app.asar'
        updated = archive.with_suffix('.new')
        integrity = rebuild(archive, updated, version=version, preview=preview, osmaw=osmaw)
        updated.replace(archive)
        for script in ('freehand_context.py', 'freehand_fork.py'):
            shutil.copyfile(Path(__file__).with_name(script), archive.parent / script)
        plist = contents / 'Info.plist'
        info = plistlib.loads(plist.read_bytes())
        # Electron resolves its signed helper executables by the original CFBundleName.
        info.update(CFBundleDisplayName='T3 Osmaw' if osmaw else APP_NAME + (' Preview' if preview else ''),
                    CFBundleIdentifier=bundle_id)
        if version:
            info.update(CFBundleShortVersionString=version, CFBundleVersion=version)
            (archive.parent / 'app-update.yml').unlink(missing_ok=True)
            updater = 'osmaw-updates.cjs' if osmaw else 'fork-updates.cjs'
            shutil.copyfile(Path(__file__).with_name(updater), archive.parent / 'fork-updates.cjs')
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
        subprocess.run(['codesign', '--force', '--sign', '-' if adhoc else signing_identity(init_signing), '--timestamp=none',
                        '--entitlements', str(entitlements), str(app)], check=True)
        subprocess.run(['codesign', '--verify', '--deep', '--strict', str(app)], check=True)
        # ditto preserves the vendor bundle date, which can leave the old Dock icon cached.
        os.utime(app, None)
        install(app, destination, bundle_id=bundle_id)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original', type=Path, default=ORIGINAL)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--preview', action='store_true', help='Try the incomplete 0.1.18 port without updating the installed app')
    parser.add_argument('--osmaw', action='store_true', help='Build the 0.1.18 T3 Osmaw stable edition')
    parser.add_argument('--release-version', type=release_version)
    signing = parser.add_mutually_exclusive_group()
    signing.add_argument('--init-signing', action='store_true', help='Create a dedicated local signing identity once')
    signing.add_argument('--adhoc', action='store_true', help='Build a separate app without a Keychain signing key')
    args = parser.parse_args()
    default_name = 'T3 Code Local Ad Hoc.app' if args.adhoc else 'T3 Code Local.app'
    output = args.output or Path.home() / 'Applications' / default_name
    if args.osmaw and not args.release_version:
        parser.error('--osmaw requires --release-version')
    if (args.release_version or args.preview) and not args.output:
        parser.error('Release and preview builds require an explicit --output')
    build(args.original.resolve(), output.absolute(), args.init_signing, adhoc=args.adhoc,
          version=args.release_version, preview=args.preview or args.osmaw, osmaw=args.osmaw)
    print(output)
