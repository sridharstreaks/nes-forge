"""Read-only runtime evidence from Mesen's official Lua test runner."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from . import rom
from .project import ForgeError

SCRIPT = Path(__file__).resolve().parents[1] / 'tools' / 'mesen-trace.lua'


def executable():
    configured = os.environ.get('STREAKSNES_MESEN')
    return shutil.which(configured) if configured else shutil.which('Mesen') or shutil.which('mesen')


def specification(spec):
    if not isinstance(spec, dict) or set(spec) - {'frames', 'first_frame', 'sample_every', 'watches', 'inputs', 'prg_reads'}:
        raise ForgeError('Mesen tracing accepts frames, first_frame, sample_every, watches, inputs and prg_reads.')
    last = spec.get('frames', 300)
    first = spec.get('first_frame', 1)
    every = spec.get('sample_every', 60)
    if (not all(type(n) is int for n in (first, last, every))
            or not 1 <= first <= last <= 36000 or not 1 <= every <= 36000
            or (last - first) // every > 2000):
        raise ForgeError('Use a trace window within frames 1–36,000 and at most 2,002 samples.')
    watches = spec.get('watches', [])
    if (not isinstance(watches, list) or len(watches) > 32
            or any(type(n) is not int or not 0 <= n <= 0x7ff for n in watches)
            or len(set(watches)) != len(watches)):
        raise ForgeError('Use up to 32 distinct internal CPU RAM addresses ($0000–$07FF).')
    inputs = spec.get('inputs', [])
    if not isinstance(inputs, list) or len(inputs) > 36000:
        raise ForgeError('Mesen controller inputs must be [frame, button mask] pairs.')
    previous = -1
    for event in inputs:
        if (not isinstance(event, list) or len(event) != 2 or not all(type(n) is int for n in event)
                or not previous < event[0] < last or not 0 <= event[1] <= 255):
            raise ForgeError('Use increasing controller frames starting at 0, with masks from 0 to 255.')
        previous = event[0]
    return first, last, every, watches, inputs


def read_window(spec, prg_bytes):
    if 'prg_reads' not in spec:
        return None
    options = spec['prg_reads']
    if not isinstance(options, dict) or set(options) - {'offset', 'length', 'limit'}:
        raise ForgeError('PRG read capture accepts offset, length and limit.')
    start, length, limit = options.get('offset'), options.get('length'), options.get('limit', 256)
    if (not all(type(n) is int for n in (start, length, limit))
            or not 0 <= start < start + length <= prg_bytes or not 1 <= limit <= 4096):
        raise ForgeError('Choose a PRG span within the cartridge and a capture limit from 1 to 4,096.')
    return start, length, limit


def parse_output(output, cart, first, last, every, watches, capture=None):
    samples, spans = [], []
    events = []
    count = None
    completed = None
    previous_end = 0
    for line in output.splitlines():
        if not line.startswith('SNT '):
            continue
        try:
            _, kind, *columns = line.split()
            numbers = [int(n) for n in columns]
            if kind == 'sample' and len(numbers) == len(watches) + 1:
                frame, *values = numbers
                if any(not 0 <= byte <= 255 for byte in values):
                    raise ValueError()
                samples.append({'frame': frame, 'values': values})
            elif kind == 'prg' and len(numbers) == 3:
                offset, length, bits = numbers
                if not (previous_end <= offset < offset + length <= cart.prg_bytes and bits in (1, 2, 3)):
                    raise ValueError()
                previous_end = offset + length
                spans.append({'prg_offset': offset, 'file_offset': cart.prg_offset + offset, 'length': length,
                              'read': bool(bits & 1), 'executed': bool(bits & 2)})
            elif kind == 'complete' and len(numbers) == 1 and completed is None:
                completed = numbers[0]
            elif kind == 'read' and capture is not None and len(numbers) == 6:
                frame, offset, address, value, pc, pc_offset = numbers
                start, length, limit = capture
                if (len(events) >= limit or not first <= frame <= last
                        or (events and frame < events[-1]['frame']) or not start <= offset < start + length
                        or not 0x8000 <= address <= 0xffff or not 0 <= value <= 255 or not 0 <= pc <= 0xffff
                        or not -1 <= pc_offset < cart.prg_bytes):
                    raise ValueError()
                events.append({'frame': frame, 'prg_offset': offset, 'file_offset': cart.prg_offset + offset,
                               'cpu_address': address, 'value': value, 'cpu_pc': pc,
                               'pc_prg_offset': None if pc_offset == -1 else pc_offset})
            elif kind == 'read_count' and capture is not None and len(numbers) == 1 and count is None:
                count = numbers[0]
            else:
                raise ValueError()
        except ValueError as error:
            raise ForgeError('Mesen returned a malformed trace record.') from error
    expected = sorted(set(range(first, last + 1, every)) | {last})
    if completed != cart.prg_bytes or [sample['frame'] for sample in samples] != expected:
        raise ForgeError('Mesen did not return the complete trace. Use a Mesen 2 release with Lua test runner support.')
    report = {'version': 1, 'engine': 'Mesen', 'rom_sha256': cart.sha256, 'mapper': cart.mapper,
              'first_frame': first, 'frames': last, 'watches': watches, 'samples': samples, 'prg_access': spans}
    if capture is not None:
        start, length, limit = capture
        if count is None or count < 0 or len(events) != min(count, limit):
            raise ForgeError('Mesen did not return the complete PRG read capture.')
        report['prg_reads'] = {'offset': start, 'length': length, 'total': count,
                               'truncated': count > limit, 'events': events}
    return report


def trace(binary, spec, program=None):
    cart = rom.inspect(binary)
    first, last, every, watches, inputs = specification(spec)
    capture = read_window(spec, cart.prg_bytes)
    mesen = shutil.which(str(program)) if program is not None else executable()
    if not mesen:
        raise ForgeError('Install Mesen 2 and set STREAKSNES_MESEN to its executable, or put Mesen on PATH.')
    mesen = Path(mesen).resolve()

    with tempfile.TemporaryDirectory(prefix='streaksnes-mesen-') as directory:
        folder = Path(directory)
        settings = folder / 'Mesen2'
        env = os.environ.copy()
        if sys.platform.startswith('linux'):
            env.update(XDG_CONFIG_HOME=directory, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
            env.setdefault('DOTNET_SYSTEM_GLOBALIZATION_INVARIANT', '1')
        if not sys.platform.startswith('linux') or mesen.with_name('settings.json').is_file():
            settings = folder
            isolated = folder / mesen.name
            shutil.copy2(mesen, isolated)
            mesen = isolated
        settings.mkdir(exist_ok=True)
        (settings / 'settings.json').write_text('{"Nes":{"Port1":{"Type":"NesController"}}}', encoding='utf-8')
        cartridge = folder / 'game.nes'
        script = folder / 'trace.lua'
        cartridge.write_bytes(binary)
        config_lines = [
            f'local firstFrame, lastFrame, sampleEvery = {first}, {last}, {every}',
            'local watches = {' + ','.join(map(str, watches)) + '}',
            'local inputs = {' + ','.join('{%d,%d}' % tuple(event) for event in inputs) + '}',
            'local capture = ' + ('{%d,%d,%d}' % capture if capture is not None else 'nil'),
        ]
        script.write_text('\n'.join(config_lines) + '\n' + SCRIPT.read_text(encoding='utf-8'), encoding='utf-8')
        command = [str(mesen), '--testrunner', '--enableStdout', '--timeout=35',
                   str(cartridge), str(script)]
        try:
            result = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True,
                                    errors='replace', timeout=45, check=False)
        except subprocess.TimeoutExpired as error:
            raise ForgeError('Mesen did not finish the trace within 45 seconds.') from error
        except OSError as error:
            raise ForgeError(f'Could not start Mesen. {error}') from error
    if result.returncode:
        message = next((line for line in result.stderr.splitlines() if line.strip()), '')
        raise ForgeError(f'Mesen trace failed (exit {result.returncode}). {message}'.strip())
    return parse_output(result.stdout, cart, first, last, every, watches, capture)
