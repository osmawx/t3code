import json
import os
import struct
import subprocess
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


@unittest.skipUnless(os.environ.get('T3_LOCAL_APP'), 'requires an assembled macOS app')
class PackedContextTest(unittest.TestCase):
    def test_acp_to_details(self):
        archive = Path(os.environ['T3_LOCAL_APP']) / 'Contents/Resources/app.asar'
        with archive.open('rb') as src:
            _, size, _, length = struct.unpack('<4I', src.read(16))
            root = json.loads(src.read(length))

            def read(name):
                entry = root
                for key in ('apps/server/dist/' + name).split('/'):
                    entry = entry['files'][key]
                src.seek(8 + size + int(entry['offset']))
                return src.read(entry['size']).decode()

            runtime = read('runtimeLayer-C_f5DgFI.mjs')
            client = read('client/assets/collapsible-DDFZ63O2.js')
            route = read('client/assets/ThreadRouteView-D9vnULoe.js')
            self.assertIn('onViewportScroll', read('client/assets/main-BhaM5q58.js'))
            self.assertIn('function showScrollbar', read('client/assets/t3-scrollbars.js'))
            self.assertIn('::-webkit-scrollbar-thumb:hover', read('client/assets/diffRendering-iPGVJzTB.css'))
        code = runtime[runtime.index('function parseSessionUpdateEvent('):runtime.index('function text$1(', runtime.index('function parseSessionUpdateEvent('))]
        start = runtime.index('function t3ContextFields(')
        code += runtime[start:runtime.index('\n}', start)+2]
        code += client[client.index('function ele('):client.index('function tle(', client.index('function ele('))]
        code += route[route.index('function NA('):route.index('function PA(', route.index('function NA('))]
        code += route[route.index('function threadContext('):route.index('function T3ChatContext(')]
        subprocess.run(['node', '--input-type=module'], input=code + """
import assert from 'node:assert/strict';
const Jl = String, zQ = n => n ?? null, Si = () => 'en', $a = () => o => o.$_tree, vA = 'section';
const jsx = (type, props) => ({type, ...props}), $ = {jsx, jsxs:jsx};
const parse = parts => parseSessionUpdateEvent({update:{sessionUpdate:'usage_update',used:500,size:1000,
    _meta:{t3Context:{parts,autoCompactThreshold:900}}}}).events[0].usage;
const contextUsage = parse([{kind:'tools', name:'bash', tokens:50}]);
const view = NA({usage:ele([],null,{contextUsage,updatedAt:'2026-01-01'})});
assert.equal(view.title, 'Context');
assert.match(JSON.stringify(view), /50% used.*Messages.*450.*System tools.*Autocompact buffer.*Free space.*400.*bash/);
assert.equal(parse([{kind:'other', tokens:-1}]).contextParts, undefined);
assert.equal(parse(null).usedTokens, 500);
""", text=True, check=True)
