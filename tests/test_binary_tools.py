"""Focused tests for the ROM-only adapter format and trace coordinate mapping."""

import json
import unittest

from forge import mesen, rom
from forge.adapters import chase, stallar
from forge.project import ForgeError


class StallarFormatTest(unittest.TestCase):
    def test_variable_size_object_records_consume_the_original_section(self):
        column = bytes(15)
        records = bytes((0, 9, 1, 11, 5, 2, 12, 5)) + bytes((0, 7)) * 11
        first = column + bytes([14]) + records
        program = bytes(stallar.OPENING) + bytes([60]) + first + (column + b'\0') * 59
        self.assertEqual(len(program), stallar.NEXT_SECTION)
        self.assertEqual(stallar.opening_columns(program)[0], first)

    def test_example_star_and_revision_guard(self):
        rows = stallar.validate(json.loads(stallar.STAGE.read_bytes()))['map']
        columns = stallar.encode_columns(rows)
        self.assertEqual(len(columns), 16)
        self.assertEqual(columns[6][15:], bytes((1, 0, 7)))
        with self.assertRaisesRegex(ForgeError, 'original Stallar 0.1.0 ROM'):
            stallar.check_base(chase.proof_binary('base'))


class MesenFormatTest(unittest.TestCase):
    def test_read_capture_preserves_order_and_reports_its_limit(self):
        cart = rom.inspect(chase.proof_binary('base'))
        capture = mesen.read_window({'prg_reads': {'offset': 48, 'length': 8, 'limit': 1}}, cart.prg_bytes)
        output = '\n'.join(('SNT sample 3', 'SNT read 3 50 32818 51 49152 0',
                            'SNT read_count 3', f'SNT complete {cart.prg_bytes}'))
        hit = mesen.parse_output(output, cart, 3, 3, 1, [], capture)['prg_reads']
        self.assertEqual(hit['total'], 3)
        self.assertTrue(hit['truncated'])
        self.assertEqual(hit['events'], [{'frame': 3, 'prg_offset': 50, 'file_offset': 66,
                                          'cpu_address': 32818, 'value': 51, 'cpu_pc': 49152,
                                          'pc_prg_offset': 0}])
        with self.assertRaisesRegex(ForgeError, 'capture limit'):
            mesen.read_window({'prg_reads': {'offset': 48, 'length': 8, 'limit': 0}}, cart.prg_bytes)

    def test_trace_reports_distinct_prg_and_file_offsets(self):
        cart = rom.inspect(chase.proof_binary('base'))
        output = '\n'.join(('SNT sample 3 16', 'SNT prg 48 10 1', 'SNT prg 64 2 2',
                            f'SNT complete {cart.prg_bytes}'))
        trace = mesen.parse_output(output, cart, 3, 3, 1, [0x5b])
        self.assertEqual(trace['samples'], [{'frame': 3, 'values': [16]}])
        self.assertEqual(trace['prg_access'][0], {'prg_offset': 48, 'file_offset': 64, 'length': 10,
                                                  'read': True, 'executed': False})
        with self.assertRaisesRegex(ForgeError, 'complete trace'):
            mesen.parse_output(output, cart, 2, 3, 1, [0x5b])

    def test_trace_rejects_inputs_outside_the_frame_window(self):
        with self.assertRaisesRegex(ForgeError, 'increasing controller frames'):
            mesen.specification({'frames': 6, 'inputs': [[6, 8]]})
