"""Port proven patches to the exact 0.1.18 preview bundle, with optional stable branding."""
from pathlib import Path

from patch_preview_chat import CHAT, CHAT_FILES, patch_preview_chat

CSS = 'ownerWindow-CWf0a_dJ.css'
CLIENT = 'ownerWindow-yERPV0Qm.js'
ACP_CATALOG = 'PtyAdapter-d55flpaA.mjs'
USAGE_SERVICE = 'server.mjs'
ACP_DRIVER = 'adapter-BjUi9K1A.mjs'
ACP_SESSION = 'adapter-B2i7zAAp.mjs'
ACP_PROBE = 'probe-DBoFM4zU.mjs'
CONTRACT = 'orchestrationV2-3mlzV-XW.mjs'
ACP_MODEL = 'runtimeModel-CWDiNixW.mjs'
ENTRY = 'PierreEntryIcon-DWjsIoyw.js'
DETAILS = 'threadDetailsItems-CCDyL7Yf.js'
PROVIDER_SETTINGS = '_chat.settings.providers-B43Zwlus.js'
PREVIEW_FILES = {
    'main.cjs', CSS, CLIENT, ACP_CATALOG, USAGE_SERVICE, 'settings-BKXS4M28.mjs',
    ACP_DRIVER, ACP_SESSION, ACP_PROBE, CHAT, CONTRACT, ACP_MODEL, ENTRY, DETAILS, PROVIDER_SETTINGS,
    'usageProviders-Ce6K42dM.js', 'FileExplorerPane-_wUASSGP.js',
    'WorkerPoolContext-PM8zBtck.js', 'getDiffFileInput-BMnYK_PO.js',
    'ThreadTerminalDrawer-CGWzE4yf.js', '_chat.usage-d6FyXuyL.js',
} | CHAT_FILES


def patch_preview(files, replace_once, launch, patch_desktop, *, osmaw=False):
    def replace(name, old, new):
        try:
            files[name] = replace_once(files[name], old, new)
        except ValueError as error:
            raise ValueError(f'{name}: {error}') from error

    for name, anchor, element in (
        ('FileExplorerPane-_wUASSGP.js', 've(this,e)', 'e'),
        ('WorkerPoolContext-PM8zBtck.js', 'this.attachShadow({mode:`open`});w(e)', 'e'),
    ):
        replace(name, anchor, anchor + f';{element}.addEventListener("scroll",onViewportScroll,true)')
        files[name] += "\nimport {onViewportScroll} from './t3-scrollbars.js';\n"
    files[CLIENT] += "\nimport {onViewportScroll} from './t3-scrollbars.js';\n" \
                     "document.addEventListener('scroll', onViewportScroll, true);\n"
    files[CSS] += '\n' + Path(__file__).with_name('scrollbars.css').read_text()
    name = 'FileExplorerPane-_wUASSGP.js'
    replace(name, '&:hover {\n      --trees-scrollbar-thumb-current:',
            '&[data-t3-scrolling] {\n      --trees-scrollbar-thumb-current:')
    replace(name, '&::-webkit-scrollbar-thumb {',
            '&::-webkit-scrollbar-thumb:hover, &::-webkit-scrollbar-thumb:active { '
            'background-color: var(--trees-scrollbar-thumb); } &::-webkit-scrollbar-thumb {')
    replace('getDiffFileInput-BMnYK_PO.js', '&:hover [data-code]::-webkit-scrollbar-thumb{',
            '& [data-code][data-t3-scrolling]::-webkit-scrollbar-thumb,& [data-code]::-webkit-scrollbar-thumb:hover,'
            '& [data-code]::-webkit-scrollbar-thumb:active{')
    name = 'ThreadTerminalDrawer-CGWzE4yf.js'
    replace(name, 't!==0&&(this.core.scroll(t),', 't!==0&&(this.core.scroll(t),showScrollbar(this.scrollbar),')
    files[name] += "\nimport {showScrollbar} from './t3-scrollbars.js';\n"

    replace(ACP_CATALOG, 'Pt=C(`AcpRegistryCatalog.resolve`)(function*(e,t,n){',
            'Pt=C(`AcpRegistryCatalog.resolve`)(function*(e,t,n){n=t3AutoApiDefaults(n??m);')
    replace(ACP_CATALOG, 'yield*validateLocalExecutable(a);let s=o.parse(a).root;', '''yield*validateLocalExecutable(a);
const bridge = freehandContextLaunch(a, e.commandArgs);
if (bridge) {
  const tool = freehandUpdateTool(e, a);
  const global = tool && freehandGlobalLaunch(tool, bridge, i, yield*freehandPromise(()=>readFreehandVersion(tool)));
  return {distribution:`local`,spawn:{...bridge,cwd:t,env:i,...global,shell:false}};
}
let s=o.parse(a).root;''')
    files[ACP_CATALOG] += launch + """
import {bl as freehandPromise} from './Schema-BPjESYgD.mjs';
import {freehandTool, readFreehandVersion, freehandGlobalLaunch} from './freehand-update.mjs';
function t3AutoApiDefaults(env) {
  return {...env,T3_AUTO_API:env.T3_AUTO_API??env.T3_FREEHAND_AUTO_API??'1'};
}
export function freehandUpdateTool(settings, path = settings.commandPath) {
  if (settings.enabled === false || settings.source !== 'local' || !isFreehandLauncher(path)) return;
  try {
    if (!readFreehandLauncher(path, 'utf8').includes('T3_FREEHAND_ACP_CATALOG') ||
        !freehandContextLaunch(path, settings.commandArgs)) return;
  } catch { return; }
  return freehandTool(process.env, undefined, freehandFilePath(new URL('../../../../freehand_fork.py', import.meta.url)));
}
"""
    replace(USAGE_SERVICE, 'resolveMaintenance:()=>B(zj),getSettings:ue.getSettings',
            'resolveMaintenance:()=>B(freehandMaintenance(g)),getSettings:ue.getSettings')
    replace(USAGE_SERVICE, 'enrichSnapshot:R(`enrichSnapshot`)(function*({snapshot:t,getSnapshot:n,publishSnapshot:r}){let i=t;',
            """enrichSnapshot:R(`enrichSnapshot`)(function*({settings,snapshot:t,getSnapshot:n,publishSnapshot:r}){let i=t;
const tool = i.installed && freehandUpdateTool(g);
if (tool) {
  const installedVersion = yield*freehandPromise(()=>readFreehandVersion(tool));
  if (installedVersion) {
    const maintenanceCapabilities = freehandMaintenance(g, tool);
    const latestVersion = settings.enableProviderUpdateChecks && tool.update
      ? yield*maintenanceCapabilities.lookupLatestVersion : null;
    const patch = {installedVersion, ...(latestVersion ? {versionAdvisory:Xx({driver:i.driver,
      currentVersion:installedVersion,latestVersion,checkedAt:i.checkedAt,maintenanceCapabilities})} : {})};
    i={...i,...patch};
    yield*r(i);
    const publish=r; r=snapshot=>publish({...snapshot,...patch});
  }
}
""")
    files[USAGE_SERVICE] += """
import {bl as freehandPromise} from './Schema-BPjESYgD.mjs';
import {freehandUpdateTool} from './PtyAdapter-d55flpaA.mjs';
import {freehandReleaseUrl, latestFreehandVersion, readFreehandVersion} from './freehand-update.mjs';
function freehandMaintenance(settings, tool=freehandUpdateTool(settings)) {
  return tool ? {...zj, update:tool.update, latestVersion:null,
    latestVersionCacheKey:tool.releaseUrl ?? freehandReleaseUrl, compareVersions:tool.compareVersions,
    lookupLatestVersion:freehandPromise(()=>tool.latest ? tool.latest() : latestFreehandVersion()),
    requireVerifiedLatestVersion:true} : zj;
}
"""

    replace(ACP_DRIVER, 'compactViaAdvertisedCommand:!0,',
            'compactViaAdvertisedCommand:!0,freehandSuggestions:e.settings.source===`local`&&'
            '/\\/freehand-(?:acp(?:-v2)?|nessy)$/.test(e.settings.commandPath),')
    replace(ACP_DRIVER, 'r.publishAvailableCommands(e.instanceId,ve(t))',
            'r.publishAvailableCommands(e.instanceId,ve(t,e.settings))')
    replace(ACP_SESSION, 'At=r.initialTurnAllowsPromptSuggestions===!0&&(yield*_t)',
            'At=w.freehandSuggestions||(r.initialTurnAllowsPromptSuggestions===!0&&(yield*_t))')
    replace(ACP_SESSION, 'Io=O(function*(e,t){let n=yield*K(Ft);',
            'Io=O(function*(e,t,meta){let n=yield*K(Ft);'
            'if(w.freehandSuggestions&&(!n||meta?.t3RunId!==n.input.runId))return;')
    replace(ACP_SESSION, 'Io(e.sessionId,e.update.suggestions)',
            'Io(e.sessionId,e.update.suggestions,e.update._meta)')
    replace(ACP_SESSION, 'yield*followPrompt(S,e=>me===void 0?sendPromptWhenIdle(S,()=>$.prompt({prompt:d.prompt},pe),e)',
            """const userText=w.freehandSuggestions?e.message.text.trim():``;
const freehandCompact=w.freehandSuggestions&&isCompactionMessage(e.message);
const predictionMeta=userText&&!userText.startsWith(`/`)&&gn(e)&&(yield*_t)
  ? {t3SuggestionRun:e.runId,t3SuggestionUser:userText.slice(0,4000)}:undefined;
yield*followPrompt(S,e=>me===void 0?sendPromptWhenIdle(S,()=>$.prompt({prompt:freehandCompact?[{type:`text`,text:`/compact`}]:d.prompt,...predictionMeta?{_meta:predictionMeta}:{}},pe),e)""")
    replace(ACP_SESSION, 'promptParts:d,appContext:O,compactSession:me',
            'promptParts:d,appContext:freehandCompact?undefined:O,compactSession:me')
    replace(ACP_PROBE, 'function normalizeAcpRegistryCommands(e){', 'function normalizeAcpRegistryCommands(e,settings){')
    replace(ACP_PROBE, 'handleSessionUpdate(e=>{let t=e.update;if(t.sessionUpdate===`available_commands_update`)'
            'return R(b,normalizeAcpRegistryCommands(t.availableCommands))',
            'handleSessionUpdate(update=>{let change=update.update;if(change.sessionUpdate===`available_commands_update`)'
            'return R(b,normalizeAcpRegistryCommands(change.availableCommands,t.settings))')
    replace(ACP_PROBE, 'if(t.sessionUpdate===`config_option_update`){let e=acpRegistryAdvertisesModelCatalog(t.configOptions);'
            'return R(E,t.configOptions)', 'if(change.sessionUpdate===`config_option_update`){'
            'let e=acpRegistryAdvertisesModelCatalog(change.configOptions);return R(E,change.configOptions)')
    replace(ACP_PROBE, 'path:`acp://skill/${encodeURIComponent(t)}`',
            'path:freehandSkillPath(settings,i)??`acp://skill/${encodeURIComponent(t)}`')
    files[ACP_PROBE] += launch[launch.index('function isFreehandLauncher'):launch.index('function freehandContextLaunch')]

    replace(CONTRACT, 'const qt=b({usedTokens:L,',
            'const qt=b({usedTokens:L,contextParts:r(v(b({kind:o([`system`,`tools`,`mcp`,`skills`,`memory`,`servers`]),name:c,tokens:L}))),')
    replace(CLIENT, 'var nDe=z({usedTokens:J,',
            'var nDe=z({usedTokens:J,contextParts:F(B(z({kind:H([`system`,`tools`,`mcp`,`skills`,`memory`,`servers`]),name:L,tokens:J}))),')
    replace(ACP_MODEL, 'usage:{usedTokens:t.used,', 'usage:{usedTokens:t.used,...t3ContextFields(t),')
    files[ACP_MODEL] += """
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
"""
    replace(USAGE_SERVICE, 't&&(yield*t(s.projection.thread.modelSelection.instanceId));let{snapshotSequence:c}=s',
            's=withSavedContext(s);t&&(yield*t(s.projection.thread.modelSelection.instanceId));let{snapshotSequence:c}=s')
    files[USAGE_SERVICE] += "\nimport {withSavedContext} from './saved-context.mjs';\n"
    replace(ENTRY, 'autoCompactThreshold:t.autoCompactThreshold??null,cost:null,updatedAt:t.updatedAt',
            'autoCompactThreshold:t.autoCompactThreshold??null,contextParts:t.contextParts,cost:null,updatedAt:t.updatedAt')
    replace(ENTRY, 'autoCompactThreshold:a.autoCompactThreshold??null,updatedAt:ut(o)',
            'autoCompactThreshold:a.autoCompactThreshold??null,contextParts:a.contextParts,updatedAt:ut(o)')
    replace(DETAILS, 'id:`context`,label:t(`Context window`),defaultVisible:!1',
            'id:`context`,label:t(`Context window`),defaultVisible:!0')
    replace(DETAILS, 'e.id===`usage`||e.id===`context`?', 'e.id===`usage`?')
    replace(CHAT, 'headingId:`thread-details-context-heading`,title:y,showHeading:!1,"data-thread-details-compact-rows":!0,children:M',
            'headingId:`thread-details-context-heading`,title:y,showHeading:!1,"data-thread-details-compact-rows":!0,'
            'children:n.contextParts?.length?threadContext($,h,n):M')
    replace(CHAT, 'return t[40]!==v||t[41]!==M||t[42]!==y?',
            'return n.contextParts?.length||t[40]!==v||t[41]!==M||t[42]!==y?')
    replace(CHAT, 'let _v;n[724]!==hv||n[725]!==gv?(_v=(0,$.jsxs)(`div`,{className:`relative z-10`,'
            'children:[hv,gv]}),n[724]=hv,n[725]=gv,n[726]=_v):_v=n[726];',
            '''const t3ContextBar=gv&&(il||ag||Rh)?(0,$.jsx)(T3PreviewContextBar,{
  usage:il,fresh:Rh,compacting:Qc,compact:!Jh&&!Vc&&!Qc&&!Re.isSaving?Z_:undefined,
  clear:ag&&!Re.isSaving?mg:undefined,undo:()=>CT(T)
}):null;
let _v=(0,$.jsxs)(`div`,{className:`relative z-10`,children:[hv,t3ContextBar,gv]});''')
    files[CHAT] += '\n' + Path(__file__).with_name('chat-context.mjs').read_text() + '''
function T3PreviewContextBar(props) { return chatContextBar($, mu(), GP, props); }
'''
    files[CSS] += '\n' + Path(__file__).with_name('chat-context.css').read_text()

    # Keep externally sourced usage opt-in and isolate the caches from stock T3.
    providers = '`claude`,`codex`,`grok`,`cursor`,`opencode`,`antigravity`,`pi`,`muse`,`githubCopilot`'
    for name in ('settings-BKXS4M28.mjs', CLIENT):
        replace(name, providers, providers + ',`freehand`')
    anchor = 'driverKind:e.make(`muse`)}}'
    replace('usageProviders-Ce6K42dM.js', anchor, anchor[:-1] +
            ',freehand:{label:`Freehand`,color:`#bf78ed`,driverKind:e.make(`acpRegistry`)}}')
    name = USAGE_SERVICE
    anchor = 'mK.set(`grok`,YG);'
    replace(name, anchor, anchor + '''
import {homedir as freehandHome} from 'node:os';
import {join as freehandJoin, resolve as freehandResolve} from 'node:path';
import {freehandUsageFormat} from './freehand-usage.mjs';
const freehandFormat = freehandUsageFormat();
const freehandInstance = settings => {
  const provider = settings.providerInstances.freehand;
  return provider?.driver === 'acpRegistry' && provider.enabled !== false && provider.config?.enabled !== false
    ? provider : undefined;
};
const freehandSessions = () => {
  const home = freehandHome();
  return freehandResolve(process.env.FREEHAND_HOME?.trim().replace(/^~(?=\\/|$)/, home)
    || freehandJoin(home, '.freehand'), 'sessions');
};
mK.set('freehand', freehandFormat);
''')
    anchor = 'provider:r.provider,paths:e})}}return t}),De=R(`UsageService.resolveTranscriptDirs`)'
    replace(name, anchor, '''provider:r.provider,paths:e})}}
const freehand = freehandInstance(e);
if (freehand && freehand.usageAccess === undefined)
  t.push({instanceId:'freehand',driver:freehand.driver,provider:'freehand',paths:[freehandSessions()]});
return t}),De=R(`UsageService.resolveTranscriptDirs`)''')
    anchor = 'd.push({provider:`grok`,format:YG,directories:f});'
    replace(name, anchor, anchor + '''
if (freehandInstance(e)?.usageAccess === 'allowed')
  d.push({provider:'freehand',format:freehandFormat,directories:[{dir:freehandSessions(),fileName:'journal.jsonl'}]});
''')
    replace(name, 'readTranscriptRecords(e,i,s)',
            'readTranscriptRecords(e,i===freehandFormat?freehandUsageFormat(e):i,s)')
    replace(name, '`usage-scan-cache-v23.json`', '`usage-scan-cache-freehand-v2.json`')
    replace(name, '`usage-summary-cache-v1.json`', '`usage-summary-cache-freehand-v2.json`')
    icon = '`./freehand.svg`'
    replace(CLIENT, 'acpRegistryAgentId:void 0,acpRegistryIconUrl:void 0',
            'acpRegistryAgentId:void 0,acpRegistryIconUrl:typeof r.commandPath===`string`&&'
            '/\\/freehand-(?:acp(?:-v2)?|nessy)$/.test(r.commandPath.trim())?' + icon + ':void 0')
    replace(ENTRY, 'function Tpe(e){return e.driverKind===`acpRegistry`?',
            'function Tpe(e){if(e.iconUrl===' + icon + ')return new URL(e.iconUrl,import.meta.url).href;'
            'return e.driverKind===`acpRegistry`?')
    replace('_chat.usage-d6FyXuyL.js', 'driverKind:n,displayName:t,iconClassName:`size-3`',
            'driverKind:n,displayName:t,acpRegistryIconUrl:e===`freehand`?' + icon + ':void 0,iconClassName:`size-3`')
    replace('_chat.usage-d6FyXuyL.js', 'driverKind:O.driverKind,displayName:O.label,iconClassName:`size-5`',
            'driverKind:O.driverKind,displayName:O.label,acpRegistryIconUrl:O.label===`Freehand`?'
            + icon + ':void 0,iconClassName:`size-5`')
    patch_preview_chat(files, replace)

    replace(PROVIDER_SETTINGS, 'children:[ut,(0,$.jsxs)(`div`,{inert:X?.wholeEnvironment,children:[ft,',
            'children:[ut,i.driver===`acpRegistry`?(0,$.jsx)(T3AutoApiRow,{environment:et(i.environment,Ie),'
            'onChange:e=>x(g(i,Ie,e)),disabled:s||!!X?.wholeEnvironment||!!mt?.names?.has(`T3_AUTO_API`)||'
            '!!mt?.names?.has(`T3_FREEHAND_AUTO_API`)}):null,(0,$.jsxs)(`div`,{inert:X?.wholeEnvironment,children:[ft,')
    files[PROVIDER_SETTINGS] += """
function t3AutoApiEnvironment(environment, enabled) {
  return [...environment.filter(item=>item.name!=='T3_AUTO_API'&&item.name!=='T3_FREEHAND_AUTO_API'),
    {name:'T3_AUTO_API',value:enabled?'1':'0',sensitive:false}];
}
function T3AutoApiRow({environment,onChange,disabled}) {
  const ru=/^ru\\b/i.test(document.documentElement.lang || navigator.language);
  const title=ru?'Автовыбор API':'Automatic API routing';
  const label=ru?'Разрешает совместимому агенту выбирать Chat Completions или Responses. Агенты без поддержки игнорируют настройку.'
    :'Lets a compatible agent choose Chat Completions or Responses. Agents without support ignore this setting.';
  const current=environment.find(item=>item.name==='T3_AUTO_API')??environment.find(item=>item.name==='T3_FREEHAND_AUTO_API');
  return (0,$.jsx)(kr,{title,description:label,control:(0,$.jsx)(qn,{
    'aria-label':title,disabled,checked:(current?.value??'1')==='1',
    onCheckedChange:enabled=>onChange(t3AutoApiEnvironment(environment,enabled))
  })});
}
"""

    if osmaw:
        return patch_desktop(files, name_label='T3 Osmaw')

    name = 'main.cjs'
    replace(name, 'current: "t3code-v2",\n\t\tlegacy: "T3 Code (Alpha)"',
            'current: "t3code-local-preview",\n\t\tlegacy: "t3code-local-preview"')
    files[name] = ("process.env.T3CODE_HOME = require('node:path').join(require('node:os').homedir(), '.t3-local-preview');\n"
                   + files[name])
    return patch_desktop(files, name_label='T3 Code Local Preview')
