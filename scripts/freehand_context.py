"""Extend only this T3 process's Freehand ACP conversation; keep its local catalog and settings."""
import runpy
import sys
import threading
import uuid

from freehand import acp, session
from freehand.runtime import compaction, providers
from freehand.runtime.agent import Cancelled, SessionBusy


# LLM Proxy uses chat_template_kwargs for these TGPT routes, not other Qwen hosts.
TGPT_THINKING_MODELS = {
    'tgpt/qwen3-235b-a22b', 'tgpt/qwen35-397b-a17b-fp8',
    'tgpt/qwen35-397b-a17b-fp8-vl', 'tgpt/qwen36-35b-a3b-fp8',
}


class NessyChat(providers.Chat):
    def body(self, agent):
        body = super().body(agent)
        if agent.cfg.get('connection_id') != 'nessy':
            return body

        # request_extra is shared with the saved profile; only edit an outgoing copy.
        toggle = body.pop('enable_thinking', None)
        template = dict(body.pop('chat_template_kwargs', None) or {})
        toggle = template.pop('enable_thinking', toggle)
        if body['model'] in TGPT_THINKING_MODELS:
            effort = agent.cfg.get('reasoning_effort')
            if effort or toggle is not None:
                template['enable_thinking'] = effort not in ('none', 'off') and toggle is not False
        if template:
            body['chat_template_kwargs'] = template
        return body


def nessy_error(summary):
    # Never echo gateway responses: they can contain sensitive request details.
    if 'HTTP 429' in summary and 'tpm limit exceeded' in summary.lower():
        return 'Nessy: превышен лимит токенов в минуту (TPM). Повторите запрос позже.'
    if 'HTTP 400' in summary and "Unknown parameter: 'enable_thinking'" in summary:
        return 'Nessy: выбранная модель не поддерживает параметр enable_thinking.'


class ContextConversation(acp.Conversation):
    def __init__(self, *args):
        super().__init__(*args)
        self.error_hint = None
        self.last_usage = None
        self.thought_part = None
        trusted = self.ctl.agent.cfg.get('project_instructions') is True
        self.update(sessionUpdate='available_commands_update', availableCommands=[
            {'name': 'compact', 'description': 'Summarize earlier messages to free context'},
            *({'name': '$' + skill['name'], 'description': skill['description'],
               '_meta': {'freehandSkillPath': skill['path']}}
              for skill in session.skills(self.ctl.cwd, project=trusted)),
        ])
        self.usage()

    def usage(self, *, force=False):
        agent = self.ctl.agent
        # Freehand persists the last model input, not its post-edit estimate.
        used = agent.context_est
        if used is None:
            used = (compaction.context_tokens(agent) if agent.meta.get('transcript_edit_pending')
                    else agent.meta.get('last_context_tokens'))
        size = agent.cfg.get('context_window') or 0
        if used and (force or self.last_usage != (used, size)):
            self.update(sessionUpdate='usage_update', used=used, size=size)
            self.last_usage = (used, size)

    def event(self, event):
        kind = event['type']
        if self.active:
            if kind == 'reasoning' and event.get('delta'):
                if self.thought_part == 'ended':
                    event = {**event, 'delta': '\n\n' + event['delta']}
                self.thought_part = 'streaming'
            elif kind == 'block_end' and self.thought_part == 'streaming':
                self.thought_part = 'ended'
            elif kind in ('tool_start', 'turn_end', 'retry', 'transport_fallback') or (kind == 'text' and event.get('delta')):
                self.thought_part = None
        if self.active and kind == 'turn_end' and self.ctl.agent.cfg.get('connection_id') == 'nessy':
            self.error_hint = nessy_error(event.get('summary') or '') if event['status'] == 'error' else None
        super().event(event)
        if self.active and kind in ('tool_start', 'turn_end', 'compaction', 'model_call'):
            self.usage()

    def prompt(self, rid, blocks, finish):
        if not (isinstance(blocks, list) and len(blocks) == 1 and isinstance(blocks[0], dict)
                and blocks[0].get('type') == 'text' and str(blocks[0].get('text')).strip() == '/compact'):
            def complete(request_id, reply):
                if self.error_hint and 'error' in reply:
                    reply['error']['message'] = self.error_hint
                self.error_hint = None
                finish(request_id, reply)
            return super().prompt(rid, blocks, complete)
        with self.lock:
            if self.active or self.ctl.busy:
                raise acp.RpcError(-32000, 'Session busy')
            self.ctl.agent.reset_cancel()
            self.ctl.stopping = self.cancelled = False
            self.active = self.ctl.busy = True
            self.finished = threading.Thread(target=self.compact, args=(rid, finish), daemon=True)
            self.finished.start()

    def compact(self, rid, finish):
        agent = self.ctl.agent
        cid = uuid.uuid4().hex
        self.update(sessionUpdate='compaction_update', compactionId=cid, status='in_progress')
        error = None
        try:
            with agent._session_lock():
                agent.sync()
                agent.load_transcript_if_edited(when='between turns')
                # Force a single summary without enabling automatic compaction on future requests.
                original = agent.cfg
                options = {**(original.get('compaction') or {}), 'enabled': True}
                agent.cfg = {**original, 'compaction': options}
                try:
                    if not agent.compact_context(force=True):
                        error = 'Freehand could not shorten the context. The history may be too short.'
                finally:
                    agent.cfg = original
        except Cancelled:
            self.cancelled = True
        except SessionBusy:
            error = 'This Freehand session is busy in another process.'
        except Exception:
            error = 'Freehand could not compact this session.'
        with self.lock:
            status = 'cancelled' if self.cancelled else 'failed' if error else 'completed'
            self.update(sessionUpdate='compaction_update', compactionId=cid, status=status, error=error)
            self.usage(force=True)
            self.active = self.ctl.busy = False
            if status == 'failed':
                finish(rid, {'error': {'code': -32603, 'message': error}})
            else:
                finish(rid, {'result': {'stopReason': 'cancelled' if self.cancelled else 'end_turn'}})


if __name__ == '__main__':
    acp.Conversation = ContextConversation
    sys.argv.pop(0)
    if sys.argv[0].endswith('/freehand-nessy'):
        providers.PROVIDERS[providers.CHAT] = NessyChat
    runpy.run_path(sys.argv[0], run_name='__main__')
