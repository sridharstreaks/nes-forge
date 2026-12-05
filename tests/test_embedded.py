"""Exercise UxROM expansion and guards around the reviewed call site."""

import json
import unittest

from forge import bps, embedded, rom, uxrom
from forge.project import ForgeError


class EmbeddedStageTest(unittest.TestCase):
    def test_expansion_preserves_old_bank_views_and_rebuilds_from_bps(self):
        base, _ = embedded.host()
        original = rom.inspect(base)
        project = json.loads(embedded.STAGE.read_bytes())
        target, patch, _ = embedded.install(base, project)
        expanded = rom.inspect(target)
        self.assertEqual(expanded.prg_bytes, original.prg_bytes * 2)
        self.assertEqual(target[expanded.prg_offset:expanded.prg_offset + original.prg_bytes],
                         base[original.prg_offset:])
        self.assertEqual(target[-6:], base[-6:])
        self.assertEqual(uxrom.address_to_offset(expanded, 0x8000, bank=2), 2 * uxrom.BANK)
        self.assertEqual(uxrom.address_to_offset(expanded, 0xfffa), expanded.prg_bytes - 6)
        with self.assertRaisesRegex(ForgeError, 'resolved physical'):
            uxrom.address_to_offset(expanded, 0x8000)
        self.assertEqual(bps.apply(base, patch), target)

    def test_install_requires_reviewed_base_call_and_cave(self):
        base, symbols = embedded.host()
        options = {'source_sha256': rom.inspect(base).sha256, 'site': symbols['call_site'],
                   'original': symbols['original_step'], 'cave': embedded.CAVE, 'trampoline': b'\x60'}
        with self.assertRaisesRegex(ForgeError, 'different ROM revision'):
            uxrom.install_call(base, **{**options, 'source_sha256': '0' * 64})
        with self.assertRaisesRegex(ForgeError, 'expected JSR'):
            uxrom.install_call(base, **{**options, 'original': symbols['original_step'] + 1})
        with self.assertRaisesRegex(ForgeError, 'occupied'):
            uxrom.install_call(base, **{**options, 'cave': symbols['reset']})
        with self.assertRaisesRegex(ForgeError, 'vectors'):
            uxrom.install_call(base, **{**options, 'cave': 0xfffa})
        with self.assertRaisesRegex(ForgeError, 'Signal Depot'):
            embedded.install(base[:-1] + bytes([base[-1] ^ 1]), json.loads(embedded.STAGE.read_bytes()))
