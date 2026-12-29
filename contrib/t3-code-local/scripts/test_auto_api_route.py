import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import freehand_context as bridge


class AutoRouteTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, T3_FREEHAND_AUTO_API='1')
        env.start()
        self.addCleanup(env.stop)
        self.cfg = {'connection_id': 'nessy', 'auth': 'api_key', 'api_key_env': 'TEST_KEY',
                    'api_base': 'https://example.test/v1', 'model': 'test/model',
                    'provider': 'openai-chat', 'reasoning_effort': 'medium'}
        self.agent = SimpleNamespace(cfg=self.cfg, provider=SimpleNamespace(name='openai-chat'), switch_api=Mock())

    def test_checks_both_protocols_and_keeps_the_working_one(self):
        with patch.object(bridge.providers, 'api_key', return_value='fixture'), patch.object(
                bridge, 'probe_route', side_effect=[False, True, True]) as probe:
            routes = {}
            bridge.select_api_route(self.agent, routes)
            probe.assert_called_with('openai-chat', self.cfg, 'fixture')
            self.agent.switch_api.assert_not_called()
            bridge.select_api_route(self.agent, routes)
            self.assertEqual(probe.call_count, 2)
            self.cfg['reasoning_effort'] = 'high'
            bridge.select_api_route(self.agent, routes)
            self.assertEqual(probe.call_count, 3)
            self.assertEqual(self.cfg['model'], 'test/model')

    def test_successful_route_survives_a_new_cache_and_expires(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                bridge.providers, 'api_key', return_value='fixture'), patch.object(
                bridge, 'probe_route', side_effect=[False, True, True]) as probe:
            path = Path(tmp) / 'routes.sqlite3'
            with patch.object(bridge.time, 'time', return_value=100):
                bridge.select_api_route(self.agent, bridge.AutoRouteCache(path))
                bridge.select_api_route(self.agent, bridge.AutoRouteCache(path))
                self.assertEqual(probe.call_count, 2)
            with patch.object(bridge.time, 'time', return_value=100 + bridge.AutoRouteCache.TTL):
                bridge.select_api_route(self.agent, bridge.AutoRouteCache(path))
                self.assertEqual(probe.call_count, 3)

    def test_prefers_responses_for_reasoning_but_still_probes(self):
        self.cfg['model'] = 'openrouter/openai/gpt-5.4'
        with patch.object(bridge.providers, 'api_key', return_value='fixture'), patch.object(
                bridge, 'probe_route', return_value=True) as probe:
            bridge.select_api_route(self.agent, {})
        probe.assert_called_once_with('openai-responses', self.cfg, 'fixture')
        self.agent.switch_api.assert_called_once_with(self.cfg['model'], 'openai-responses')

    def test_transport_error_is_not_a_compatibility_result(self):
        with patch.object(bridge.providers, 'api_key', return_value='fixture'), patch.object(
                bridge, 'probe_route', side_effect=TimeoutError) as probe:
            with self.assertRaisesRegex(bridge.AutoRouteError, 'совместимость'):
                bridge.select_api_route(self.agent, {})
            self.assertEqual(probe.call_count, 1)
            self.agent.switch_api.assert_not_called()

    def test_custom_endpoint_and_name_work_only_with_opt_in(self):
        self.cfg.update(api_base='https://other.example/v1', connection_id='renamed')
        with patch.object(bridge.providers, 'api_key', return_value='fixture'), patch.object(
                bridge, 'probe_route', return_value=True) as probe:
            with patch.dict(os.environ, T3_AUTO_API='0', T3_FREEHAND_AUTO_API='0'):
                bridge.select_api_route(self.agent, {})
            probe.assert_not_called()
            routes = {}
            bridge.select_api_route(self.agent, routes)
            self.cfg['api_base'] = 'https://another.example/v1'
            bridge.select_api_route(self.agent, routes)
            self.assertEqual(probe.call_count, 2)

    def test_invalidation_only_removes_matching_route(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = bridge.AutoRouteCache(Path(tmp) / 'routes.sqlite3')
            a = bridge.route_key(self.cfg, 'https://a.example/v1')
            b = bridge.route_key(self.cfg, 'https://b.example/v1')
            cache[a] = cache[b] = 'openai-responses'
            cache.discard(a, 'openai-chat')
            self.assertEqual(cache.get(a), 'openai-responses')
            cache.discard(a, 'openai-responses')
            self.assertIsNone(cache.get(a))
            self.assertEqual(cache.get(b), 'openai-responses')
        self.assertTrue(bridge.route_incompatible('HTTP 400: function tools conflict with reasoning_effort'))
        self.assertFalse(bridge.route_incompatible('HTTP 429: function tools conflict with reasoning_effort'))
        self.assertFalse(bridge.route_incompatible('HTTP 400: invalid message'))

    def test_explicit_off_wins_over_legacy_enable(self):
        with patch.dict(os.environ, T3_AUTO_API='0', T3_FREEHAND_AUTO_API='1'):
            self.assertIsNone(bridge.auto_api_base(self.cfg))
        with patch.dict(os.environ, T3_AUTO_API='1', T3_FREEHAND_AUTO_API='0'):
            self.assertEqual(bridge.auto_api_base(self.cfg), self.cfg['api_base'])

    def test_base_rejects_insecure_or_ambiguous_urls(self):
        for base in ('http://test.example/v1', 'https://user@host/v1', 'https://host/v1?next=other',
                     'https://host/v1#fragment'):
            with self.subTest(base=base):
                self.cfg['api_base'] = base
                self.assertIsNone(bridge.auto_api_base(self.cfg))

    def test_responses_emits_final_text_only_when_no_delta_arrived(self):
        events = Mock()
        agent = SimpleNamespace(cfg=self.cfg, _on_stream=events)
        response = {'status': 'completed', 'output': [{'type': 'message', 'role': 'assistant',
                     'content': [{'type': 'output_text', 'text': 'hello'}]}]}
        for streamed in (False, True):
            events.reset_mock()

            def send(self, agent, token, kind):
                if streamed:
                    agent._on_stream('response.output_text.delta', {'delta': 'hello'})
                return response

            with patch.object(bridge.providers.Responses, 'send', send):
                self.assertIs(bridge.AutoResponses().send(agent, 'fixture', 'api_key'), response)
            events.assert_called_once_with('response.output_text.delta', {'delta': 'hello'})
            self.assertIs(agent._on_stream, events)
