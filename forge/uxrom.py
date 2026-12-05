"""Bank layout and guarded call hooks for the prototype's UxROM cartridges."""

from . import prg, rom
from .project import ForgeError

BANK = 0x4000
BANK_COUNTS = (2, 4, 8, 16)


def count(cart):
    banks = cart.prg_bytes // BANK
    if (cart.mapper != 2 or cart.format != 'iNES' or cart.has_trainer or cart.chr_bytes
            or cart.trailing_bytes or banks not in BANK_COUNTS or cart.prg_bytes != banks * BANK):
        raise ForgeError('Embedded stages require a clean iNES UxROM image with CHR RAM and 2, 4, 8 or 16 PRG banks.')
    return banks


def address_to_offset(cart, address, *, bank=None):
    banks = count(cart)
    if type(address) is not int or not 0x8000 <= address <= 0xffff:
        raise ForgeError('UxROM CPU addresses must be in $8000–$FFFF.')
    if address >= 0xc000:
        return (banks - 1) * BANK + address - 0xc000
    if type(bank) is not int or not 0 <= bank < banks:
        raise ForgeError('The switchable window requires a resolved physical PRG bank.')
    return bank * BANK + address - 0x8000


def expand(binary, stage):
    cart = rom.inspect(binary)
    old_banks = count(cart)
    if old_banks == BANK_COUNTS[-1] or not 1 <= len(stage) <= BANK:
        raise ForgeError('The embedded stage must fit one bank and the cartridge must have expansion headroom.')
    new_banks = old_banks * 2
    header = bytearray(binary[:cart.prg_offset])
    header[4] = new_banks
    original = prg.prg_bytes(binary, cart)
    # Keep the old fixed bank at its old selectable index and at the new fixed end.
    slack = (new_banks - old_banks - 1) * BANK
    target = bytes(header) + original + stage.ljust(slack, b'\xff') + original[-BANK:]
    return target, old_banks


def install_call(binary, *, source_sha256, site, original, cave, trampoline):
    cart = rom.inspect(binary)
    if source_sha256 != cart.sha256:
        raise ForgeError('The hook was reviewed for a different ROM revision.')
    if not (0xc000 <= site <= 0xfff7 and 0xc000 <= original <= 0xfff9
            and 1 <= len(trampoline) <= 256 and 0xc000 <= cave <= 0xfffa - len(trampoline)
            and (site + 3 <= cave or cave + len(trampoline) <= site)
            and not (site <= original < site + 3 or cave <= original < cave + len(trampoline))):
        raise ForgeError('The reviewed call site, original call target and trampoline must be disjoint and outside the vectors.')
    payload = prg.prg_bytes(binary, cart)
    site_offset, cave_offset = (address_to_offset(cart, address) for address in (site, cave))
    instruction = prg.decode(payload, cart.prg_offset, site_offset, site, 'reviewed call', 3)
    if instruction.mnemonic != 'JSR' or instruction.size != 3 or instruction.target != original:
        raise ForgeError('The reviewed hook site no longer contains its expected JSR.')
    replacing = payload[cave_offset:cave_offset + len(trampoline)]
    if replacing != b'\xff' * len(trampoline):
        raise ForgeError('The reviewed trampoline space is occupied.')
    return prg.edit(binary, {'source_sha256': source_sha256, 'edits': [
        {'offset': site_offset, 'before': payload[site_offset:site_offset + 3].hex(),
         'after': (b'\x20' + cave.to_bytes(2, 'little')).hex()},
        {'offset': cave_offset, 'before': replacing.hex(), 'after': trampoline.hex()},
    ]})
