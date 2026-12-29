"""Chat adaptations for the pinned 0.1.18 preview."""
CHAT = 'ChatView-C7QGXF8Z.js'
MAIN = 'main-Bg2NIYRp.js'
TIMELINE = 'ReadOnlyThreadTimeline-MHu2wcTA.js'
MARKDOWN = 'ChatMarkdown-BcFG7Ecq.js'
REFERENCES = 'composerContextReferences-CFqZlPkE.mjs'
CHAT_FILES = {MAIN, TIMELINE, MARKDOWN, REFERENCES}


def patch_preview_chat(files, replace):
    # Reuse upstream's attachment and mention restoration, but run it on command acceptance.
    main = files[MAIN]
    start = main.index('let d=n.context?.records??[]', main.index('async function cj(e)'))
    end = main.index('{error:null,prompt:A}', start)
    restore = main[start:end].replace('return j&&', 'j&&', 1)
    replace(MAIN, main[start:end] + '{error:null,prompt:A}', 'return {error:null}')
    replace(MAIN, 'if(t._tag===`Failure`)throw jf(t)});u.length>0',
            'if(t._tag===`Failure`)throw jf(t);restoreDraft()});u.length>0')
    replace(MAIN, 'let l=C.make(Ep()),u=await Sg(e.routeThreadRef,',
            'const restoreDraft=()=>{' + restore + 'e.onDraftReady?.(A)};let l=C.make(Ep()),u=await Sg(e.routeThreadRef,')
    focus = ('y.current=e,h.current?.resetCursorState({prompt:e,cursor:e.length}),'
             'requestAnimationFrame(()=>{v.current===d&&h.current?.focusAtEnd()})')
    replace(CHAT, 'else if(v.current===d){let e=w.prompt;' + focus + '}', '')
    replace(CHAT, 'createAssetUrl:g,revertThreadCheckpoint:_});',
            'createAssetUrl:g,revertThreadCheckpoint:_,onDraftReady:e=>{if(v.current===d){' + focus + '}}});')

    # User text uses a separate source marker; do not opt it into the assistant selection toolbar.
    replace(TIMELINE, 'onCopyCapture:Ee,children:(0,Z.jsx)(Hb',
            'onCopyCapture:Ee,"data-user-reply-source":n.message.id,'
            '"data-assistant-citation-thread":i.threadRef?.threadId,'
            '"data-assistant-citation-environment":i.threadRef?.environmentId,children:(0,Z.jsx)(Hb')
    replace(TIMELINE, 'className:Ie,children:[Le,we&&',
            'className:Ie,children:[Le,O.attribution===null&&n.projectedItem?.sourceItemId&&'
            '(0,Z.jsx)(T3UserReply,{message:n.message,itemId:n.projectedItem.sourceItemId,context:i}),we&&')
    files[TIMELINE] += '''
function T3UserReply({message,itemId,context}) {
  const {threadRef,onReplyToResponse}=context, translate=Ke();
  if (!threadRef || !onReplyToResponse || !message.text.trim()) return null;
  const label=translate(Y('Reply to this message'));
  return (0,Z.jsx)(ae,{label,render:(0,Z.jsx)(qr,{type:'button',size:'xs',variant:'ghost-muted',
    'aria-label':label,onClick:Yx(Xx(message,onReplyToResponse,threadRef,itemId))}),
    children:(0,Z.jsx)(Cl,{className:'size-3'})});
}
'''
    for name, anchor, field in (
        (TIMELINE, 'i.querySelectorAll(`[data-assistant-citation-source]`)].find(t=>t.dataset.assistantCitationSource===e.id', 't'),
        (MARKDOWN, 'e.querySelectorAll(`[data-assistant-citation-source]`)].find(e=>e.dataset.assistantCitationSource===t.messageId', 'e'),
    ):
        replace(name, anchor, anchor.replace('[data-assistant-citation-source]',
                '[data-assistant-citation-source], [data-user-reply-source]').replace(
                f'{field}.dataset.assistantCitationSource===',
                f'({field}.dataset.assistantCitationSource??{field}.dataset.userReplySource)==='))
    replace(TIMELINE, '&&e.message.role===`assistant`&&e.message.id===We.citation.messageId',
            '&&e.message.id===We.citation.messageId')
    replace(TIMELINE, 'if(t.kind===`message`&&t.message.role!==`assistant`)return{_tag:`failed`};', '')
    replace(TIMELINE, 'message:t===void 0?null:t.type===`user_message`?`other`:`assistant`,',
            'message:t===void 0?null:`found`,')
    replace(TIMELINE, 'if(r.message===`assistant`)return{_tag:`found`};'
            'if(r.message===`other`)return{_tag:`failed`,title:Y(`The citation does not refer to an assistant response`),'
            'description:Y(`The selected text is still saved in your citation.`)};',
            'if(r.message===`found`)return{_tag:`found`};')
    for name in ('ownerWindow-yERPV0Qm.js', REFERENCES):
        replace(name, 'replying to this earlier response of yours.', 'replying to this earlier message.')
