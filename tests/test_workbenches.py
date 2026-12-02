"""Regression checks for the binary formats and edit transactions."""

import json
from pathlib import Path
import unittest

from forge import fds, ips, patches, prg, rom
from forge.project import ForgeError

EXAMPLES = Path(__file__).resolve().parent.parent / 'examples'
BASE = (EXAMPLES / 'cartridges' / 'signal-below.nes').read_bytes()
DISK = (EXAMPLES / 'cartridges' / 'forge-data-demo.fds').read_bytes()
PLAN = json.loads((EXAMPLES / 'quick-step-prg.json').read_text())


class ProgramTest(unittest.TestCase):
    def test_vector_walk_and_cdl_preserve_provenance(self):
        offset = PLAN['edits'][0]['offset']
        traced = prg.trace(BASE)
        item = next(item for item in traced['instructions'] if item['prg_offset'] == offset)
        self.assertEqual((item['mnemonic'], item['operand'], item['evidence']),
                         ('LDA', '#$07', 'Static path from vector'))
        self.assertFalse(traced['truncated'])

        mask = bytearray(rom.inspect(BASE).prg_bytes)
        mask[offset:offset + 3] = b'\x01\x01\x02'
        rows = prg.disassemble(BASE, offset, count=3, cdl=mask)['instructions']
        self.assertEqual([r['evidence'] for r in rows], ['Logged code', 'Logged data', 'Unlogged'])
        self.assertEqual([r['mnemonic'] for r in rows], ['LDA', '.byte', '.byte'])

    def test_banked_mappings_and_expected_bytes(self):
        banked = bytearray(BASE)
        banked[6] = 0x20
        row = prg.disassemble(banked, 0x4000, count=1)['instructions'][0]
        self.assertEqual(row['cpu_address'], 0xC000)
        with self.assertRaises(ForgeError):
            prg.trace(banked)

        target = prg.edit(BASE, PLAN)
        self.assertEqual(rom.inspect(BASE).chr_offset, rom.inspect(target).chr_offset)
        self.assertEqual(rom.raw_chr(BASE, 0, 512), rom.raw_chr(target, 0, 512))
        with self.assertRaisesRegex(ForgeError, 'SHA-256'):
            prg.edit(target, PLAN)
        wrong = {**PLAN, 'edits': [{**PLAN['edits'][0], 'before': 'A9 06'}]}
        with self.assertRaisesRegex(ForgeError, 'Original bytes differ'):
            prg.edit(BASE, wrong)
        with self.assertRaisesRegex(ForgeError, 'overlap'):
            prg.edit(BASE, {**PLAN, 'edits': PLAN['edits'] * 2})


class FormatTest(unittest.TestCase):
    def test_ips_eof_offset_rle_and_size(self):
        source = bytearray(ips.RESERVED + 2)
        target = source[:]
        target[ips.RESERVED] = 9
        self.assertEqual(ips.apply(source, ips.create(source, target)), target)
        self.assertEqual(ips.apply(b'ab', b'PATCH\0\0\1\0\0\0\3xEOF'), b'axxx')
        self.assertEqual(ips.apply(b'abcdef', ips.create(b'abcdef', b'abc')), b'abc')
        with self.assertRaisesRegex(ForgeError, 'invalid size'):
            ips.apply(b'ab', b'PATCHEOFxx')

    def test_raw_chr_edit_preserves_surrounding_bytes(self):
        info = rom.inspect(BASE)
        original = rom.raw_chr(BASE, 17, 1)
        target = rom.replace_chr(BASE, 17, original[::-1], info.sha256)
        offset = info.chr_offset + 17 * 16
        self.assertEqual(target[:offset], BASE[:offset])
        self.assertEqual(target[offset:offset + 16], original[::-1])
        self.assertEqual(target[offset + 16:], BASE[offset + 16:])
        with self.assertRaisesRegex(ForgeError, 'whole'):
            rom.replace_chr(BASE, 17, original[:-1], info.sha256)

    def test_fds_headerless_and_two_sides_with_extra_file(self):
        image = fds.inspect(DISK)
        self.assertEqual(len(image.sides), 2)
        self.assertTrue(image.sides[0].files[2].extra)
        bare = fds.inspect(DISK[16:])
        self.assertFalse(bare.headered)
        self.assertEqual(bare.sides[1].files[0].offset + 16, image.sides[1].files[0].offset)
        target = fds.replace(DISK, 0, 0, b'HELLO', image.sha256)
        self.assertEqual(fds.extract(target, 0, 0), b'HELLO')
        self.assertEqual(fds.extract(target, 1, 0), fds.extract(DISK, 1, 0))
        for name in ('ips', 'bps'):
            self.assertEqual(patches.apply(DISK, patches.create(DISK, target, name)), (target, name))
        with self.assertRaisesRegex(ForgeError, 'exactly 5 bytes'):
            fds.replace(DISK, 0, 0, b'HELLO!', image.sha256)


if __name__ == '__main__':
    unittest.main()
