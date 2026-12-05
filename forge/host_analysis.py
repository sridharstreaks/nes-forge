"""Find observed room-transition calls and report candidate host resources."""

from itertools import groupby

from . import mesen, prg, rom, terrain, uxrom
from .project import ForgeError

SCRIPT = mesen.SCRIPT.with_name('mesen-host.lua')
LIMIT = 2048
PRG_WINDOWS = (0x8000, 0xa000, 0xc000, 0xe000)


def scan(binary, trace, program=None, *, first_frame=1, last_frame=None, watches=()):
    cart = rom.inspect(binary)
    window = terrain.replay_window(cart, trace, first_frame, last_frame)
    if (not isinstance(watches, (list, tuple)) or len(watches) > 8
            or any(type(address) is not int or not 0 <= address <= 0x7ff for address in watches)
            or len(set(watches)) != len(watches)):
        raise ForgeError('Use up to eight distinct internal RAM addresses for stage-change watches.')
    config = '\n'.join((f'local firstFrame, lastFrame, limit = {window.first}, {window.last}, {LIMIT}',
                        'local inputs = ' + mesen.lua_inputs(window.inputs),
                        'local watches = {' + ','.join(map(str, watches)) + '}'))
    output = mesen.run_script(binary, config + '\n' + SCRIPT.read_text(encoding='utf-8'), program)
    payload = prg.prg_bytes(binary, cart)
    calls, ram, changes, mappings, capped = parse_output(output, cart, payload, window, watches)
    calls.sort(key=lambda call: (
        -bool(call['peak_watched_changes']), -call['peak_ppu_data_writes'],
        -call['fixed_window'], call['observed_returns'], call['prg_offset'],
    ))
    try:
        selectors = uxrom.bank_select_addresses(binary, cart)
    except ForgeError:
        selectors = {}
    return {
        'version': 1, 'status': 'review-required', 'rom_sha256': cart.sha256, 'mapper': cart.mapper,
        'first_frame': window.first, 'last_frame': window.last, 'capture_capped': capped,
        'observed_prg_windows': list(mappings.values()), 'watched_ram_changes': changes,
        'ram_bytes_observed': sum(mode != '0' for mode in ram),
        'unobserved_ram_ranges': untouched_ranges(ram),
        'matching_uxrom_selector_bytes': selectors, 'candidates': calls[:32],
    }


def untouched_ranges(ram):
    # Skip the CPU stack and split at page boundaries. These ranges are
    # observations from the replay window and must still be reviewed.
    ranges = []
    for page in (0, 2, 3, 4, 5, 6, 7):
        base = page * 256
        start = base
        for mode, values in groupby(ram[base:base + 256]):
            size = sum(1 for _ in values)
            if mode == '0' and size >= 16:
                ranges.append({'address': start, 'length': size})
            start += size
    return ranges


def parse_output(output, cart, payload, window, watches):
    calls, changes, mappings = {}, {}, {}
    ram, capped, frames = None, None, []
    expected = sorted(set(range(window.first, window.last + 1, 8)) | {window.last})
    try:
        for line in output.splitlines():
            if not line.startswith('HOST '):
                continue
            _, event, *values = line.split()
            if capped is not None:
                raise ValueError()
            if event == 'ram' and ram is None:
                ram, = values
                if len(ram) != 0x800 or set(ram) - set('0123'):
                    raise ValueError()
                continue
            values = list(map(int, values))
            if event == 'windows':
                frame, *offsets = values
                if (len(frames) >= len(expected) or frame != expected[len(frames)] or len(offsets) != 4
                        or any(offset != -1 and not 0 <= offset < cart.prg_bytes for offset in offsets)):
                    raise ValueError()
                frames.append(frame)
                key = tuple(offsets)
                mapping = mappings.setdefault(key, {'first_sample': frame, 'last_sample': frame,
                    'sample_count': 0, 'windows': [
                        {'cpu_address': address, 'prg_offset': offset if offset >= 0 else None,
                         'file_offset': cart.prg_offset + offset if offset >= 0 else None}
                        for address, offset in zip(PRG_WINDOWS, offsets)
                    ]})
                mapping['last_sample'] = frame
                mapping['sample_count'] += 1
            elif event == 'change':
                address, count = values
                if address not in watches or address in changes or count < 1:
                    raise ValueError()
                changes[address] = count
            elif event == 'call':
                candidate = observed_call(values, cart, payload, window)
                key = tuple(values[:4])
                if key in calls or len(calls) >= LIMIT:
                    raise ValueError()
                calls[key] = candidate
            elif event == 'complete':
                frame, flag = values
                if frame != window.last or flag not in (0, 1):
                    raise ValueError()
                capped = bool(flag)
            else:
                raise ValueError()
    except ValueError as error:
        raise ForgeError('Mesen returned a malformed host analysis report.') from error
    if ram is None or capped is None or frames != expected:
        raise ForgeError('Mesen did not finish host analysis. Use Mesen 2 with Lua debugger support.')
    return list(calls.values()), ram, changes, mappings, capped


def observed_call(values, cart, payload, window):
    pc, offset, target, dest, first, last, returns, ppu, ram = values
    if (not 0x8000 <= pc <= 0xfffc or not 0x8000 <= target <= 0xffff or not 0 <= offset <= cart.prg_bytes - 3
            or not 0 <= dest < cart.prg_bytes or not window.first <= first <= last <= window.last
            or returns < 1 or min(ppu, ram) < 0 or not (ppu or ram)):
        raise ValueError()
    call = prg.decode(payload, cart.prg_offset, offset, pc, 'Observed JSR/RTS', 3)
    if call.mnemonic != 'JSR' or call.target != target:
        raise ValueError()
    window = {2: 0xc000, 4: 0xe000}.get(cart.mapper)
    fixed = ((window is not None and pc >= window and offset == cart.prg_bytes - 0x10000 + pc)
             or (cart.mapper == 0 and prg.layout(cart) == 'NROM'))
    return {'cpu_address': pc, 'prg_offset': offset, 'file_offset': cart.prg_offset + offset,
            'target_cpu_address': target, 'target_prg_offset': dest, 'expected_bytes': call.bytes,
            'fixed_window': fixed, 'first_call_frame': first, 'last_return_frame': last,
            'observed_returns': returns, 'peak_ppu_data_writes': ppu, 'peak_watched_changes': ram}
