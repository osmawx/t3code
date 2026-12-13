import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock, patch

from freehand import acp
from freehand_context import ContextConversation


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.agent = Mock(cfg={'context_window': 272000, 'compaction': {'enabled': False}},
                          meta={'last_context_tokens': 42000}, context_est=None, _compacting=False)
        self.agent._session_lock.return_value = nullcontext()
        self.ctl = SimpleNamespace(agent=self.agent, dir=SimpleNamespace(name='a'), listeners=[], busy=False)
        self.updates = []
        self.conv = ContextConversation(self.ctl, Mock(), lambda msg: self.updates.append(msg['params']['update']))

    def test_usage(self):
        self.assertEqual(self.updates[0]['availableCommands'][0]['name'], 'compact')
        self.agent.meta['last_context_tokens'] = 55000
        self.conv.active = True
        self.conv.event({'type': 'model_call'})
        self.assertEqual(self.updates[-1], {'sessionUpdate': 'usage_update', 'used': 55000, 'size': 272000})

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


if __name__ == '__main__':
    unittest.main()
