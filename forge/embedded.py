"""Build the opt-in UxROM embedded-stage proof and its controller replays."""

from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import struct

from . import asm, bps, build, mesen, replay, rom, uxrom
from .graphics import FONT_INDEX, pattern_tiles
from .project import ForgeError, THEMES, WIDTH, validate

EXAMPLE = Path(__file__).resolve().parent.parent / 'examples' / 'embedded'
STAGE = EXAMPLE / 'relay-switchroom.json'
SELECTED_BANK_MARKER = 0x65
CAVE = 0xff00
SCREEN_SIZE = 1024
DIRS = ((128, 1), (64, -1), (16, -WIDTH), (32, WIDTH))


def source(name):
    return (EXAMPLE / name).read_text(encoding='utf-8')


def image(lines, room=None):
    tiles = bytearray(SCREEN_SIZE)
    for row, line in lines:
        tiles[row * 32:(row + 1) * 32] = bytes(FONT_INDEX[char] for char in line.center(32))
    if room is not None:
        for y, line in enumerate(room):
            for x, cell in enumerate(line):
                at = (6 + y * 2) * 32 + 4 + x * 2
                base = build.GAME_TILE[cell]
                pieces = (21, 1, 3, 4) if cell == '*' else tuple(range(base, base + 4))
                tiles[at:at + 2] = bytes(pieces[:2])
                tiles[at + 32:at + 34] = bytes(pieces[2:])
    return tiles


def host():
    title = image([(6, 'SIGNAL DEPOT'), (13, 'DEPOT RELAY OFFLINE'), (22, 'PRESS START')])
    restored = image([(6, 'SIGNAL DEPOT'), (13, 'DEPOT RESTORED'), (22, 'ORIGINAL ROUTE RESUMED')])
    program = asm.assemble('\n'.join((source('depot-host.asm'), source('ppu.asm'),
                                     build.byte_list('title_image', title),
                                     build.byte_list('restored_image', restored))), origin=0xc000)
    if len(program.code) > CAVE - 0xc000:
        raise ForgeError('The original host overlaps the reviewed hook space.')
    fixed = bytearray(program.code.ljust(uxrom.BANK, b'\xff'))
    reset, interrupt = (program.symbols[label] for label in ('reset', 'interrupt'))
    struct.pack_into('<HHH', fixed, uxrom.BANK - 6, interrupt, reset, interrupt)
    bank = bytes([SELECTED_BANK_MARKER]).ljust(0x100, b'\xff') + pattern_tiles()[:0x800]
    header = b'NES\x1a\x02\x00\x20' + bytes(9)
    return header + bank.ljust(uxrom.BANK, b'\xff') + fixed, program.symbols


def stage_program(project, host_symbols):
    validate(project)
    if len(project['rooms']) != 1:
        raise ForgeError('The UxROM prototype runs one authored room.')
    room = project['rooms'][0]
    cells = ''.join(room['map'])
    if cells.count('*') != 1:
        raise ForgeError('The UxROM prototype room needs one relay core.')
    core_y, core_x = divmod(cells.index('*'), WIDTH)
    symbols = [f'{name} = ${host_symbols[name]:04x}' for name in ('frame_image', 'vblank', 'controller')]
    symbols.extend((f'spawn = {cells.index("S")}', f'core_tile = ${0x2000 + (6 + core_y * 2) * 32 + 4 + core_x * 2:04x}'))
    rendered = image([(2, project['title']), (4, room['name']), (27, 'D-PAD COLLECT CORE THEN EXIT')], room['map'])
    compiled = asm.assemble('\n'.join((*symbols, source('depot-stage.asm'),
                                     build.byte_list('stage_colors', THEMES[room['theme']]),
                                     build.byte_list('stage_cells', (build.GAME_TILE[cell] for cell in cells)),
                                     build.byte_list('stage_image', rendered),
                                     build.byte_list('player_x', (36 + i % WIDTH * 16 for i in range(len(cells)))),
                                     build.byte_list('player_y', (51 + i // WIDTH * 16 for i in range(len(cells)))))))
    return compiled.code, cells


def install(binary, project):
    original, symbols = host()
    if binary != original:
        raise ForgeError('The prototype hook is reviewed for the generated Signal Depot host only.')
    program, cells = stage_program(project, symbols)
    expanded, stage_bank = uxrom.expand(binary, program)
    cart = rom.inspect(expanded)
    if stage_bank != 2:
        raise ForgeError('The reviewed bus-conflict-safe selector needs stage bank 2.')
    # This site's host redraws nametables and palettes after return. The stage
    # shares the resident CHR RAM and uses the host's reserved scratch space.
    trampoline = asm.assemble(f"""
        php
        pha
        txa
        pha
        tya
        pha
        lda #${stage_bank:02x}
        sta ${symbols['bank_extension']:04x}
        jsr $8000
        lda #0
        sta ${symbols['bank_zero']:04x}
        pla
        tay
        pla
        tax
        pla
        plp
        jmp ${symbols['original_step']:04x}
    """, origin=CAVE).code
    for label, bank in (('bank_zero', 0), ('bank_extension', stage_bank)):
        at = cart.prg_offset + uxrom.address_to_offset(cart, symbols[label])
        if expanded[at] != bank:
            raise ForgeError('The mapper write is not safe on a bus-conflict cartridge.')
    target = uxrom.install_call(expanded, source_sha256=cart.sha256, site=symbols['call_site'],
                                original=symbols['original_step'], cave=CAVE, trampoline=trampoline)
    patch = bps.create(binary, target, append_from=rom.inspect(binary).prg_offset)
    if bps.apply(binary, patch) != target:
        raise ForgeError('The embedded-stage BPS patch did not reproduce the target.')
    return target, patch, cells


def route(cells, start, goal):
    pending = deque([(start, [])])
    seen = {start}
    while pending:
        position, path = pending.popleft()
        if position == goal:
            return path
        for mask, delta in DIRS:
            next_position = position + delta
            if next_position not in seen and cells[next_position] not in '#X':
                seen.add(next_position)
                pending.append((next_position, [*path, mask]))
    raise ForgeError('The verified route cannot reach its goal.')


def traces(base, target, cells):
    spawn, core, exit_cell = (cells.index(marker) for marker in 'S*D')
    inputs = [[120, 8], [126, 0]]
    at = 180
    checks = [{'frame': 100, 'label': 'Host intro ready', 'memory': [[0x700, 0x51], [0x701, 0]]},
              {'frame': 155, 'label': 'Embedded room entered', 'memory': [[0x700, 0x51], [0x701, 0],
                   [0x740, 1], [0x741, spawn], [0x742, 1]]}]
    for button in route(cells, spawn, core):
        inputs.extend(([at, button], [at + 3, 0]))
        at += 12
    checks.append({'frame': at, 'label': 'Relay core collected', 'memory': [[0x740, 1], [0x741, core], [0x742, 0]]})
    for button in route(cells, core, exit_cell):
        inputs.extend(([at, button], [at + 3, 0]))
        at += 12
    completed = {'frame': at + 45, 'label': 'Original host resumed with bank 0 restored',
                 'memory': [[0x700, 0x51], [0x701, 1], [0x702, SELECTED_BANK_MARKER]]}
    def trace(binary, entries):
        return {'version': 2, 'rom_sha256': sha256(binary).hexdigest(), 'frames': completed['frame'],
                'inputs': inputs, 'checks': entries}
    return trace(base, [checks[0], completed]), trace(target, [*checks,
                 {**completed, 'memory': [*completed['memory'], [0x740, 2], [0x741, exit_cell]]}])


def mesen_frames(binary, trace, frames, program):
    entries = {check['frame']: check['memory'] for check in trace['checks']}
    checks = ','.join(f'[{frame}]={mesen.lua_inputs(memory)}' for frame, memory in entries.items())
    screens = ','.join(f'[{frame}]=true' for frame in frames)
    script = (f"local lastFrame = {trace['frames']}\nlocal inputs = {mesen.lua_inputs(trace['inputs'])}\n"
              f"local checks = {{{checks}}}\nlocal screens = {{{screens}}}\n" + source('proof.lua'))
    output = mesen.run_script(binary, script, program)
    checked, pixels = [], {frame: bytearray() for frame in frames}
    for line in output.splitlines():
        if not line.startswith('PROOF '):
            continue
        _, event, data = line.split(' ', 2)
        if event == 'fail':
            raise ForgeError(f'Mesen embedded replay failed at {data}.')
        if event == 'checked':
            checked.append(int(data))
        elif event == 'row':
            frame, row = data.split(' ', 1)
            pixels[int(frame)].extend(bytes.fromhex(row))
    if checked != list(entries) or any(len(image) != 256 * 240 * 4 for image in pixels.values()):
        raise ForgeError('Mesen did not return all embedded-stage checkpoints and full frames.')
    return pixels


def prove(project, program=None):
    base, _ = host()
    target, patch, cells = install(base, project)
    baseline, extension = traces(base, target, cells)
    for binary, spec in ((base, baseline), (target, extension)):
        replay.run(binary, spec)
    intro, inserted, resumed = 100, 155, extension['frames']
    frames = (intro, inserted, resumed)
    original = mesen_frames(base, baseline, frames, program)
    patched = mesen_frames(target, extension, frames, program)
    if (original[intro] != patched[intro] or original[resumed] != patched[resumed]
            or original[inserted] == patched[inserted] or original[intro] == original[resumed]):
        raise ForgeError('Mesen frames did not demonstrate a distinct stage and identical surrounding host screens.')
    report = {
        'mapper': 2, 'original_sha256': baseline['rom_sha256'], 'patched_sha256': extension['rom_sha256'],
        'original_prg_bytes': rom.inspect(base).prg_bytes, 'patched_prg_bytes': rom.inspect(target).prg_bytes,
        'patch_bytes': len(patch), 'bps_round_trip': True, 'cold_boot_replays': ['JSNES', 'Mesen'],
        'stage_checkpoints': extension['checks'],
        'mesen_argb_sha256': [
            {'frame': frame, 'original': sha256(original[frame]).hexdigest(),
             'patched': sha256(patched[frame]).hexdigest()} for frame in frames
        ],
    }
    return base, target, patch, baseline, extension, report
