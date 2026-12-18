import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from freehand_context import ContextConversation


class ContextPartsTest(unittest.TestCase):
    def setUp(self):
        self.agent = SimpleNamespace(
            cfg={'context_window': 100000, 'compaction': {'enabled': True, 'reserve_tokens': 5000}},
            prompt='private prompt', tools=[{'name': 'bash', 'description': 'private tool'}],
            context_est=None, meta={'last_context_tokens': 8000}, items=[])
        ctl = SimpleNamespace(agent=self.agent, dir=SimpleNamespace(name='x'), cwd=Path.cwd(), listeners=[])
        self.updates = []
        self.conv = ContextConversation(ctl, Mock(), lambda m: self.updates.append(m['params']['update']))

    def test_real_input_sections_no_contents_or_paths(self):
        text = ('<context>\n<environment>private</environment>\n'
                '<user_instructions path="/private/AGENTS.md">\nprivate\n</user_instructions>\n'
                '<skills>\nprivate\n- demo: private (/private/SKILL.md)\n</skills>\n'
                '<mcp_servers>\nprivate\n- jira\n</mcp_servers>\n</context>\n\nprivate request')
        self.agent.items = [{'role': 'user', 'content': [{'type': 'input_text', 'text': text}]}]
        self.conv.usage(force=True)
        update = self.updates[-1]
        details = update['_meta']['t3Context']
        self.assertEqual(details['autoCompactThreshold'], 95000)
        self.assertEqual(update['used'], 8000)
        parts = details['parts']
        self.assertEqual({p['kind'] for p in parts}, {'system', 'tools', 'skills', 'memory', 'servers'})
        self.assertIn('AGENTS.md', {p['name'] for p in parts})
        self.assertNotIn('private', json.dumps(update))
        self.assertTrue(all(p['tokens'] > 0 for p in parts))

    def test_after_compaction_no_stale_categories_or_forced_buffer(self):
        self.agent.cfg['compaction']['enabled'] = False
        self.agent.items = [{'role': 'user', 'content': 'Summary <skills>not context</skills>'}]
        self.agent.context_est = 1000
        self.conv.usage()
        details = self.updates[-1]['_meta']['t3Context']
        self.assertNotIn('autoCompactThreshold', details)
        self.assertEqual({p['kind'] for p in details['parts']}, {'tools', 'system'})
