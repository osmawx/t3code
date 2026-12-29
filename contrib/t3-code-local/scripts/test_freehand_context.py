import os
import tempfile
import unittest
from pathlib import Path
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock, patch

from freehand import acp, control, session
from freehand_context import ContextConversation, ContextServer, predict_prompt


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.agent = Mock(cfg={'context_window': 272000, 'compaction': {'enabled': False}},
                          meta={'last_context_tokens': 42000}, context_est=None, _compacting=False)
        self.agent._session_lock.return_value = nullcontext()
        self.ctl = SimpleNamespace(agent=self.agent, dir=SimpleNamespace(name='a'), cwd=Path.cwd(), listeners=[], busy=False)
        self.updates = []
        self.conv = ContextConversation(self.ctl, Mock(), lambda msg: self.updates.append(msg['params']['update']))

    def test_acp_fork_version_is_only_reported_when_selected(self):
        for selected in ('0.1.5-osmawx.2', ''):
            with patch.dict(os.environ, T3_FREEHAND_VERSION=selected):
                info = ContextServer(Mock()).dispatch('initialize', {'protocolVersion': 1}, 1)['agentInfo']
                self.assertEqual(info['version'], selected or acp.__version__)

    def test_nessy_gpt_excludes_thinking_toggle_only(self):
        from freehand_context import NessyChat
        extra = {'enable_thinking': True, 'temperature': 0.4}
        cfg = {'api_base': 'https://proxy.example/v1', 'connection_id': 'nessy',
               'model': 'openrouter/openai/gpt-5.4', 'reasoning_effort': 'medium', 'request_extra': extra}
        agent = SimpleNamespace(cfg=cfg, prompt='test', items=[], tools=[])
        chat = NessyChat()
        body = chat.body(agent)
        self.assertNotIn('enable_thinking', body)
        self.assertEqual(body['reasoning_effort'], 'medium')
        self.assertEqual(body['temperature'], 0.4)
        self.assertTrue(extra['enable_thinking'])
        cfg['connection_id'] = 'another'
        self.assertTrue(chat.body(agent)['enable_thinking'])

    def test_nessy_thinking_follows_route_and_effort(self):
        from freehand_context import NessyChat
        extra = {'enable_thinking': True, 'chat_template_kwargs': {'preserve_thinking': True}}
        cfg = {'api_base': 'https://proxy.example/v1', 'connection_id': 'nessy',
               'reasoning_effort': 'medium', 'request_extra': extra}
        agent = SimpleNamespace(cfg=cfg, prompt='test', items=[], tools=[])
        chat = NessyChat()
        for model in ('tgpt/qwen35-397b-a17b-fp8-vl', 'tgpt/qwen35-397b-a17b-fp8',
                      'tgpt/qwen36-35b-a3b-fp8'):
            cfg.update(model=model, reasoning_effort='high')
            body = chat.body(agent)
            self.assertNotIn('enable_thinking', body)
            self.assertEqual(body['chat_template_kwargs'], {'preserve_thinking': True, 'enable_thinking': True})
            cfg['reasoning_effort'] = 'none'
            self.assertFalse(chat.body(agent)['chat_template_kwargs']['enable_thinking'])
        self.assertEqual(extra['chat_template_kwargs'], {'preserve_thinking': True})
        cfg.update(reasoning_effort='medium', request_extra={})
        self.assertTrue(chat.body(agent)['chat_template_kwargs']['enable_thinking'])
        cfg['request_extra'] = {'enable_thinking': False}
        self.assertFalse(chat.body(agent)['chat_template_kwargs']['enable_thinking'])
        cfg['request_extra'] = {'enable_thinking': True, 'chat_template_kwargs': {'enable_thinking': True}}
        for model in ('openrouter/qwen/qwen3.5-flash-02-23', 'openrouter/google/gemini-3-flash-preview',
                      'anthropic/claude-sonnet-5-5', 'xai/grok-4.20-reasoning', 'tgpt/unknown'):
            cfg['model'] = model
            body = chat.body(agent)
            self.assertNotIn('enable_thinking', body)
            self.assertNotIn('chat_template_kwargs', body)

    def test_nessy_failure_hints_do_not_leak_or_persist(self):
        self.agent.cfg['connection_id'] = 'nessy'
        self.ctl.worker = Mock()
        for summary, expected in [('HTTP 400: Unknown parameter: \'enable_thinking\'. private', 'enable_thinking'),
                                  ('HTTP 429: quota tpm limit exceeded private', 'TPM'),
                                  ('private failure', 'The Freehand turn failed')]:
            self.ctl.send = lambda *_: self.conv.event({'type': 'turn_end', 'status': 'error', 'summary': summary})
            finish = Mock()
            with patch.object(session, 'credentials_problem', return_value=None):
                self.conv.prompt(1, [{'type': 'text', 'text': 'test'}], finish)
                self.conv.finished.join(2)
            message = finish.call_args.args[1]['error']['message']
            self.assertIn(expected, message)
            self.assertNotIn('private', message)

    def test_skill_picker_respects_project_trust(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root) / 'home'
            cwd = Path(root).resolve() / 'work'
            for path, description in [(home / 'skills/honey', 'Personal'),
                                      (cwd / '.agents/skills/honey', 'Project')]:
                path.mkdir(parents=True)
                (path / 'SKILL.md').write_text(
                    f'---\nname: honey\ndescription: {description}\n---\nPrivate instructions')
            self.ctl.cwd = cwd
            with patch.dict(os.environ, {'FREEHAND_HOME': str(home)}):
                for trusted, description in [(False, 'Personal'), (True, 'Project')]:
                    self.agent.cfg['project_instructions'] = trusted
                    updates = []
                    ContextConversation(self.ctl, Mock(), lambda m: updates.append(m['params']['update']))
                    self.assertEqual(updates[0]['availableCommands'], [
                        {'name': 'compact', 'description': 'Summarize earlier messages to free context'},
                        {'name': '$honey', 'description': description, '_meta': {'freehandSkillPath': str(
                            (cwd / '.agents' if trusted else home) / 'skills/honey/SKILL.md')}},
                    ])

    def test_prompt_suggestion_only_after_opted_in_success(self):
        self.ctl.worker = Mock()
        finish = Mock()

        def send(*_):
            self.conv.event({'type': 'text', 'delta': 'Fixed the issue.'})
            self.conv.event({'type': 'turn_end', 'status': 'replied'})

        self.ctl.send = send
        blocks = [{'type': 'text', 'text': 'Fix it'}]
        with patch.object(session, 'credentials_problem', return_value=None), patch(
            'freehand_context.predict_prompt', return_value='Add a regression test.'
        ) as predict:
            self.conv.prompt(1, blocks, finish)
            self.conv.finished.join(2)
            predict.assert_not_called()
            self.conv.prompt(2, blocks, finish, suggestion=('run-2', 'Fix it'))
            self.conv.finished.join(2)
            self.conv.suggestion_worker.join(2)
            self.assertEqual(finish.call_args.args, (2, {'result': {'stopReason': 'end_turn'}}))
            self.assertEqual(self.updates[-1], {
                'sessionUpdate': 'prompt_suggestions_update', '_meta': {'t3RunId': 'run-2'},
                'suggestions': [{'prompt': [{'type': 'text', 'text': 'Add a regression test.'}]}],
            })
            self.assertEqual(predict.call_args.args[1:], ('Fix it', 'Fixed the issue.'))

    def test_stale_suggestion_is_not_published(self):
        with patch('freehand_context.predict_prompt', return_value='Continue.'):
            self.conv.suggestion_revision = 2
            self.conv.suggest(1, {}, 'old-run', 'Continue?', 'Yes.')
        self.assertFalse(any(u['sessionUpdate'] == 'prompt_suggestions_update' for u in self.updates))

    def test_prompt_metadata_is_not_part_of_chat(self):
        server = ContextServer(Mock())
        server.initialized = True
        server.sessions['example'] = Mock()
        blocks = [{'type': 'text', 'text': 'Keep this unchanged.'}]
        server.dispatch('session/prompt', {'sessionId': 'example', 'prompt': blocks,
                        '_meta': {'t3SuggestionRun': 'run', 't3SuggestionUser': 'Just the user text'}}, 7)
        server.sessions['example'].prompt.assert_called_once_with(
            7, blocks, server.finish, suggestion=('run', 'Just the user text'))

    def test_prediction_uses_same_provider_without_tools(self):
        from freehand.runtime import providers

        cfg = {'provider': providers.CHAT, 'model': 'my-model', 'auth': 'none',
               'api_base': 'https://example.test/v1', 'request_extra': {'tools': ['should not be sent']}}
        with patch.object(providers, '_post') as post:
            def respond(*_):
                return {'choices': [{'finish_reason': 'stop', 'message': {'content': 'Добавь тест.'}}]}
            post.side_effect = respond
            self.assertEqual(predict_prompt(cfg, 'Исправь ошибку.', 'Исправил.'), 'Добавь тест.')
            request, url, _, body, _ = post.call_args.args
            self.assertEqual(url, 'https://example.test/v1/chat/completions')
            self.assertEqual(body['model'], cfg['model'])
            self.assertEqual(request.tools, [])
            self.assertFalse(body.get('tools'))
            self.assertEqual(cfg['request_extra']['tools'], ['should not be sent'])
            self.assertIn('Исправь ошибку.', body['messages'][1]['content'])
            for bad in ('NONE', '/clear', 'first line\nsecond line'):
                post.side_effect = None
                post.return_value = {'choices': [{'finish_reason': 'stop', 'message': {'content': bad}}]}
                self.assertIsNone(predict_prompt(cfg, 'user', 'assistant'))

    def test_usage(self):
        self.assertEqual(self.updates[0]['availableCommands'][0]['name'], 'compact')
        self.agent.meta['last_context_tokens'] = 55000
        self.conv.active = True
        self.conv.event({'type': 'model_call'})
        self.assertEqual(self.updates[-1], {'sessionUpdate': 'usage_update', 'used': 55000, 'size': 272000})

    def test_thought_summary_parts_keep_paragraph_boundaries(self):
        self.conv.active = True
        for kind, delta in [('reasoning', '**Implementing GIF decoder'),
                            ('reasoning', ' integration**'), ('block_end', ''),
                            ('block_end', ''), ('reasoning', ''),
                            ('reasoning', '**Preparing GIF encoder tests**'),
                            ('block_end', ''), ('text', 'Done'),
                            ('model_call', ''), ('reasoning', '**Next step**')]:
            self.conv.event({'type': kind, 'delta': delta})
        self.assertEqual([(u['sessionUpdate'], u['content']['text']) for u in self.updates if 'content' in u], [
            ('agent_thought_chunk', '**Implementing GIF decoder'),
            ('agent_thought_chunk', ' integration**'),
            ('agent_thought_chunk', '\n\n**Preparing GIF encoder tests**'),
            ('agent_message_chunk', 'Done'),
            ('agent_thought_chunk', '**Next step**'),
        ])

    def compact(self):
        finish = Mock()
        self.conv.prompt(1, [{'type': 'text', 'text': '/compact'}], finish)
        self.conv.finished.join(2)
        self.assertFalse(self.conv.active or self.ctl.busy)
        self.assertFalse(self.agent.cfg['compaction']['enabled'])
        return finish.call_args.args[1]

    def test_manual_compaction(self):
        def summarize(*, force):
            self.assertTrue(force and self.agent.cfg['compaction']['enabled'])
            self.agent.context_est = 12000
            return True
        self.agent.compact_context.side_effect = summarize
        self.assertEqual(self.compact()['result']['stopReason'], 'end_turn')
        self.assertEqual(self.updates[-2]['status'], 'completed')
        self.assertEqual(self.updates[-1]['used'], 12000)

    def test_manual_compaction_selects_api_before_summary(self):
        with patch('freehand_context.select_api_route', return_value=False) as route:
            def summarize(*, force):
                route.assert_called_once_with(self.agent, self.conv.api_routes)
                return True
            self.agent.compact_context.side_effect = summarize
            self.assertEqual(self.compact()['result']['stopReason'], 'end_turn')

    def test_unsuccessful_compaction(self):
        self.agent.compact_context.return_value = False
        self.assertIn('error', self.compact())
        self.agent.compact_context.side_effect = OSError()
        self.assertIn('error', self.compact())

    def test_only_standalone_command(self):
        with patch.object(acp.Conversation, 'prompt') as send:
            self.conv.prompt(1, [{'type': 'text', 'text': '/compact examples'}], Mock())
            send.assert_called_once()
        self.conv.active = True
        with self.assertRaises(acp.RpcError):
            self.conv.prompt(2, [{'type': 'text', 'text': '/compact'}], Mock())


class SessionTest(unittest.TestCase):
    def test_reload_compacted_history(self):
        # Exercise Freehand's actual transcript, locking and summary logic offline.
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {'FREEHAND_HOME': home}):
            cwd = Path(home).resolve()
            folder = session.create(cwd, interactive=True, overrides={'context_window': 272000})
            updates = []

            def connect():
                ctl = control.Controller(folder, cwd)
                return ContextConversation(ctl, Mock(), lambda m: updates.append(m['params']['update']))

            conv = connect()
            agent = conv.ctl.agent
            agent.items = [agent.provider.user([{'type': 'input_text', 'text': f'{i} ' + 'notes ' * 20000}])
                           for i in range(3)]
            agent.meta['last_context_tokens'] = 110000
            agent.save_transcript()
            agent.save_meta()
            response = {'status': 'completed', 'output': [{'type': 'message', 'role': 'assistant',
                        'content': [{'type': 'output_text', 'text': 'Earlier checkpoint.'}]}],
                        'usage': {'input_tokens': 500, 'output_tokens': 10}}
            with patch.object(agent, 'call_model', return_value=response):
                conv.prompt(1, [{'type': 'text', 'text': '/compact'}], Mock())
                conv.finished.join(5)
            conv.close()
            self.assertEqual(len(agent.items), 2)
            after = updates[-1]['used']
            self.assertLess(after, 110000)
            connect().close()
            self.assertEqual(updates[-1]['used'], after)


if __name__ == '__main__':
    unittest.main()
