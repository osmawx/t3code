"""Wire the pinned desktop settings panel to the edition's updater."""
import json

PANEL = 'SettingsPanels-uGbboyGu.js'


def patch_fork_update_ui(files, replace, name, version):
    main = files['main.cjs']
    main = replace(main, "\nrequire(require('node:path').join(process.resourcesPath,",
                   "\nconst forkUpdater = require(require('node:path').join(process.resourcesPath,")
    main = replace(main, 'return yield* (yield* DesktopUpdates).check("web-ui");', '''const state = yield* (yield* DesktopUpdates).getState;
		const policy = yield* (yield* DesktopManagedPolicy).read.pipe(orElseSucceed(() => ({unavailable:true})));
		const allowed = !policy?.unavailable && policy?.document?.limits?.updates?.mode !== "off";
		const result = allowed ? yield* tryPromise({try:()=>forkUpdater.check(true),catch:String}) :
			{checked:false,message:"App updates are disabled by policy."};
		return {checked:result.checked, state:{...state,currentVersion:forkUpdater.version,message:result.message}};''')
    files['main.cjs'] = main
    panel = files[PANEL]
    start, end = panel.index('function aa(){'), panel.index('function oa(')
    assert start < end and 't(`app-version`)' in panel[start:end]
    panel = panel[:start] + '''function aa(){
    const [busy,setBusy]=(0,Zn.useState)(false), [message,setMessage]=(0,Zn.useState)(null);
    const ru=/^ru\\b/i.test(navigator.language);
    const bridge=window.desktopBridge;
    const check=async()=>{
      if(busy||!bridge)return;
      setBusy(true);setMessage(null);
      try{
        const result=await bridge.checkForUpdate();
        setMessage(result.state.message??null);
      }catch{setMessage(ru?'Не удалось проверить обновления.':'Could not check for updates.');}
      finally{setBusy(false);}
    };
    return (0,$.jsx)(Q,{id:`app-version`,title:(0,$.jsx)(Qn,{}),
      description:(0,$.jsx)(`span`,{role:`status`,children:message??FORK_APP_NAME+(ru?' — стабильный канал':' — stable channel')}),
      control:(0,$.jsx)(De,{size:`sm`,variant:`outline`,disabled:busy||!bridge?.checkForUpdate,onClick:check,
        children:busy?(ru?'Проверяю…':'Checking…'):(ru?'Проверить обновления':'Check for Updates')})});
}
''' + panel[end:]
    panel = replace(panel, 'function Qn(){let e=', 'function Qn(){const h=FORK_APP_VERSION;let e=')
    panel = replace(panel, 'function $n(e){return()=>e(h,void 0)}',
                    'function $n(e){return()=>e(FORK_APP_VERSION,void 0)}')
    files[PANEL] = panel + f'\nconst FORK_APP_NAME={json.dumps(name)},FORK_APP_VERSION={json.dumps(version)};\n'
