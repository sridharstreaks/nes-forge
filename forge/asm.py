"""Two-pass assembler for the instructions used by the Forge NROM runtime."""

import re
from dataclasses import dataclass

OPCODES = {
    'adc': {'#': 0x69, 'a': 0x6D}, 'and': {'#': 0x29},
    'asl': {'': 0x0A}, 'bcc': {'r': 0x90}, 'bcs': {'r': 0xB0},
    'beq': {'r': 0xF0}, 'bne': {'r': 0xD0}, 'bpl': {'r': 0x10},
    'bit': {'a': 0x2C}, 'clc': {'': 0x18}, 'cld': {'': 0xD8},
    'cmp': {'#': 0xC9, 'a': 0xCD}, 'cpx': {'#': 0xE0},
    'cpy': {'#': 0xC0}, 'dec': {'a': 0xCE}, 'dex': {'': 0xCA},
    'dey': {'': 0x88}, 'inc': {'a': 0xEE}, 'inx': {'': 0xE8},
    'iny': {'': 0xC8}, 'jmp': {'a': 0x4C}, 'jsr': {'a': 0x20},
    'lda': {'#': 0xA9, 'a': 0xAD, 'x': 0xBD, 'y': 0xB9, 'i': 0xB1},
    'ldx': {'#': 0xA2, 'a': 0xAE, 'y': 0xBE}, 'ldy': {'#': 0xA0, 'a': 0xAC},
    'lsr': {'': 0x4A}, 'ora': {'#': 0x09, 'a': 0x0D},
    'pha': {'': 0x48}, 'php': {'': 0x08}, 'pla': {'': 0x68}, 'plp': {'': 0x28}, 'rol': {'a': 0x2E},
    'rti': {'': 0x40}, 'rts': {'': 0x60}, 'sei': {'': 0x78},
    'sbc': {'#': 0xE9}, 'sec': {'': 0x38},
    'sta': {'a': 0x8D, 'x': 0x9D, 'y': 0x99}, 'stx': {'a': 0x8E},
    'sty': {'a': 0x8C}, 'tax': {'': 0xAA}, 'tay': {'': 0xA8},
    'txa': {'': 0x8A}, 'txs': {'': 0x9A}, 'tya': {'': 0x98},
}


@dataclass(frozen=True)
class Assembly:
    code: bytes
    symbols: dict


def assemble(source, origin=0x8000):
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
        operand = ''.join(fields[1:]).replace(' ', '')
        if op in ('.byte', '.word'):
            size = (1 if op == '.byte' else 2) * len(operand.split(','))
            entries.append((number, pc, op, operand, '', size))
        else:
            mode, operand = addressing(op, operand)
            if mode not in OPCODES.get(op, {}):
                raise ValueError(f'Line {number}: unsupported instruction {line}')
            size = 1 if not mode else 2 if mode in ('#', 'r', 'i') else 3
            entries.append((number, pc, op, operand, mode, size))
        pc += size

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
                    value = (value - address - 2).to_bytes(1, 'little', signed=True)[0]
                code.extend(value.to_bytes(size - 1, 'little'))
        except (ValueError, KeyError, OverflowError) as error:
            raise ValueError(f'Assembly line {number} at ${address:04X}: {op} {operand} ({error})') from error
    return Assembly(bytes(code), symbols)


def addressing(op, operand):
    if not operand:
        return '', ''
    if 'r' in OPCODES.get(op, {}):
        return 'r', operand
    if operand.startswith('#'):
        return '#', operand[1:]
    if operand.startswith('(') and operand.endswith('),y'):
        return 'i', operand[1:-3]
    if operand.endswith((',x', ',y')):
        return operand[-1], operand[:-2]
    return 'a', operand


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
