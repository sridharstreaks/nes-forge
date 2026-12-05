"""Two-pass assembler for the official NMOS 6502 instruction set."""

import re
from dataclasses import dataclass

from . import prg

OPCODES = {}
for opcode, entry in enumerate(prg.OPCODES):
    if entry is not None:
        mnemonic, mode = entry
        OPCODES.setdefault(mnemonic.lower(), {})[mode] = opcode


@dataclass(frozen=True)
class Assembly:
    code: bytes
    symbols: dict


def assemble(source, origin=0x8000, *, prefer_zero_page=True):
    if type(origin) is not int or not 0 <= origin <= 0xffff:
        raise ValueError('Assembly origin must be a 16-bit address.')
    symbols, entries = {}, []
    pc = origin
    for number, line in enumerate(source.splitlines(), 1):
        line = line.partition(';')[0].strip().lower()
        if not line:
            continue
        if line.endswith(':') or '=' in line:
            name, _, value = line.rstrip(':').partition('=')
            name = name.strip()
            if name in symbols:
                raise ValueError(f'Line {number}: duplicate symbol {name}')
            symbols[name] = resolve(value.strip(), symbols) if value else pc
            continue
        fields = line.split(maxsplit=1)
        op = fields[0]
        operand = ''.join(''.join(fields[1:]).split())
        if op in ('.byte', '.word'):
            size = (1 if op == '.byte' else 2) * len(operand.split(','))
            entries.append((number, pc, op, operand, '', size))
        else:
            mode, operand = addressing(op, operand, symbols, prefer_zero_page)
            if mode not in OPCODES.get(op, {}):
                raise ValueError(f'Line {number}: unsupported instruction {line}')
            size = prg.WIDTH[mode]
            entries.append((number, pc, op, operand, mode, size))
        pc += size
        if pc > 0x10000:
            raise ValueError(f'Line {number}: assembly exceeds the CPU address space')

    code = bytearray()
    for number, address, op, operand, mode, size in entries:
        try:
            if op in ('.byte', '.word'):
                for item in operand.split(','):
                    code.extend(resolve(item, symbols).to_bytes(1 if op == '.byte' else 2, 'little'))
                continue
            code.append(OPCODES[op][mode])
            if size > 1:
                value = resolve(operand, symbols)
                if mode == 'r':
                    if not 0 <= value <= 0xffff:
                        raise ValueError('branch target must be a 16-bit address')
                    displacement = (value - address - 2 + 0x8000) % 0x10000 - 0x8000
                    value = displacement.to_bytes(1, 'little', signed=True)[0]
                code.extend(value.to_bytes(size - 1, 'little'))
        except (ValueError, KeyError, OverflowError) as error:
            raise ValueError(f'Assembly line {number} at ${address:04X}: {op} {operand} ({error})') from error
    return Assembly(bytes(code), symbols)


def addressing(op, operand, symbols, prefer_zero_page):
    modes = OPCODES.get(op, {})
    if not operand or (operand == 'a' and 'c' in modes):
        return ('c' if 'c' in modes else 'i'), operand
    if 'r' in modes:
        return 'r', operand
    if operand.startswith('#'):
        return 'n', operand[1:]
    for suffix, mode in ((',x)', 'ix'), ('),y', 'iy'), (')', 'ind')):
        if operand.startswith('(') and operand.endswith(suffix):
            return mode, operand[1:-len(suffix)]

    force = operand[:2]
    if force in ('a:', 'z:'):
        operand = operand[2:]
    index = operand[-1] if operand.endswith((',x', ',y')) else ''
    if index:
        operand = operand[:-2]
    short, long = 'z' + index, 'a' + index
    if force in ('a:', 'z:'):
        return force[0] + index, operand
    if long not in modes:
        return short, operand
    # A forward label takes the stable absolute form. z: explicitly selects
    # zero page for a forward reference and remains range-checked in pass two.
    if short in modes and prefer_zero_page:
        try:
            value = resolve(operand, symbols)
        except KeyError:
            pass
        else:
            if 0 <= value <= 255:
                return short, operand
    return long, operand


def resolve(expression, symbols):
    if expression.startswith('<'):
        return resolve(expression[1:], symbols) & 255
    if expression.startswith('>'):
        return resolve(expression[1:], symbols) >> 8
    if expression.startswith('$'):
        return int(expression[1:], 16)
    if re.fullmatch(r'\d+', expression):
        return int(expression)
    return symbols[expression]
