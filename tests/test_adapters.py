"""Regression checks for exact adapter matching and replay verification."""

import copy
import json
import shutil
import unittest

from forge import adapters, replay
from forge.adapters import chase
from forge.project import ForgeError


class ChaseAdapterTest(unittest.TestCase):
    def test_identification_requires_exact_rom(self):
        for variant in chase.VARIANTS:
            original = chase.proof_binary(variant)
            with self.subTest(variant=variant):
                self.assertEqual(adapters.identify(original)['variant'], variant)
                edited = original[:-1] + bytes([original[-1] ^ 1])
                self.assertIsNone(adapters.identify(edited)['adapter'])

    def test_manifest_validation_and_original_stage_range(self):
        sample = json.loads(chase.STAGE.read_bytes())
        self.assertEqual(chase.validate(sample), sample)
        bad = copy.deepcopy(sample)
        bad['map'][0] = bad['map'][0][1:]
        with self.assertRaisesRegex(ForgeError, 'thirteen rows of sixteen'):
            chase.validate(bad)
        with self.assertRaisesRegex(ForgeError, '1 to 5'):
            chase.preview_stage('base', 6)

    def test_recording_prefix_checks_the_edited_layout(self):
        layout = json.loads((chase.EXAMPLE / 'cobalt-crossing.json').read_bytes())
        receipt = chase.proof_receipt()
        plan = chase.recording_plan(layout, receipt)
        prefix = plan['prefix']
        entry = dict(prefix['checks'][-1]['memory'])
        symbols = receipt['target_symbols']
        self.assertEqual(prefix['version'], 2)
        self.assertEqual(len(prefix['checks']), 11)
        self.assertEqual(entry[symbols['items_count']], 80)
        self.assertEqual(entry[symbols['map'] + 16 + 4], 0xa0)
        self.assertEqual(entry[symbols['map'] + 16 + 3], 0x44)
        self.assertEqual(entry[symbols['map'] + 3 * 16 + 3], 0x45)
        self.assertEqual(dict(plan['clear']['memory'])[symbols['items_collected']], 80)

    @unittest.skipUnless(shutil.which('node'), 'Requires Node.js for JSNES replays.')
    def test_proof_preserves_the_original_five_stages(self):
        report = chase.verify_proof()
        self.assertTrue(report['patch_verified'])
        self.assertEqual(report['shared_checkpoints'], 10)
        self.assertEqual(report['base']['checks'][-1]['label'], 'Original WELL DONE ending displayed')
        self.assertEqual(report['target']['checks'][-2]['label'], 'Stage 6 Cobalt Circuit cleared')
        self.assertEqual(report['target']['checks'][-1]['label'], 'Original WELL DONE ending displayed')

    def test_replay_rejects_a_trace_for_another_rom(self):
        with self.assertRaisesRegex(ForgeError, 'SHA-256 mismatch'):
            replay.run(chase.proof_binary('base'), chase.proof_trace('target'))

    @unittest.skipUnless(shutil.which('node'), 'Requires Node.js for JSNES replays.')
    def test_replay_rejects_out_of_order_input(self):
        trace = chase.proof_trace('target')
        trace['inputs'][:2] = trace['inputs'][1::-1]
        with self.assertRaisesRegex(ForgeError, 'Controller events must be ordered'):
            replay.run(chase.proof_binary('target'), trace)
