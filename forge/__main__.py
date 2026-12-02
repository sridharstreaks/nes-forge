"""Command-line entry point for people and coding agents."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from . import adapters, ai, analysis_ai, build, fds, mesen, patches, prg, replay, rom, server
from .adapters import chase, stallar
from .project import ForgeError, apply_plan


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def emit_json(value):
    return json.dumps(value, indent=2) + '\n'


def write_json(path, value):
    path.write_text(emit_json(value), encoding='utf-8')


def read_binary(path, limit=rom.MAX_ROM):
    if path.stat().st_size > limit:
        raise ForgeError(f'{path.name} exceeds the {limit} byte input limit.')
    return path.read_bytes()


def integer(value):
    if value.startswith('$'):
        return int(value[1:], 16)
    return int(value, 16) if value.lower().startswith('0x') else int(value, 10)


def cli():
    parser = argparse.ArgumentParser(prog='python -m forge', description=__doc__)
    options = parser.add_subparsers(dest='action', required=True)
    options.add_parser('serve', help='Run the local Studio.')
    options.choices['serve'].add_argument('--port', type=int, default=8765)
    options.choices['serve'].add_argument('--open', action='store_true')
    arguments = {
        'build': ('Compile a project to .nes', ('project', 'output')),
        'reopen': ('Extract a streaksnes project from its generated .nes', ('rom', 'output')),
        'inspect': ('Read a cartridge header, bank layout and SHA-256', ('rom',)),
        'apply-plan': ('Validate a plan and write the edited project', ('project', 'plan', 'output')),
        'propose': ('Generate a validated OpenAI plan from a text brief file', ('project', 'brief', 'output')),
        'propose-tile': ('Generate a validated OpenAI CHR tile edit from a brief file', ('rom', 'brief', 'output')),
        'read-tiles': ('Export decoded CHR-ROM tiles as JSON', ('rom', 'output')),
        'edit-tiles': ('Apply a SHA-256-bound CHR edit plan', ('rom', 'plan', 'output')),
        'read-chr': ('Extract a contiguous raw .chr tile range', ('rom', 'output')),
        'write-chr': ('Replace a contiguous raw .chr range on a matching base', ('rom', 'payload', 'output')),
        'disassemble': ('Decode a PRG region to JSON, optionally with a FCEUX CDL', ('rom', 'output')),
        'trace': ('Walk static NROM paths from interrupt vectors', ('rom', 'output')),
        'mesen-trace': ('Record CPU RAM and physical PRG access in Mesen', ('rom', 'output')),
        'explain-prg': ('Generate AI observations for a PRG listing', ('rom', 'brief', 'output')),
        'edit-prg': ('Apply length-preserving byte edits to a matching PRG', ('rom', 'plan', 'output')),
        'inspect-fds': ('List fwNES disk sides, file blocks and offsets', ('disk',)),
        'extract-fds': ('Extract one file payload from a disk side', ('disk', 'output')),
        'replace-fds': ('Replace a same-size file payload on a matching disk', ('disk', 'payload', 'output')),
        'make-patch': ('Create a BPS or IPS patch for a cartridge or disk', ('base', 'target', 'output')),
        'apply-patch': ('Apply a BPS or IPS patch to a cartridge or disk', ('base', 'patch', 'output')),
        'adapters': ('List game adapters and their supported stages', ()),
        'identify-adapter': ('Match a cartridge to an adapter by SHA-256', ('rom',)),
        'verify-adapter': ('Verify a game adapter’s packaged patch and playthroughs', ()),
        'replay': ('Run a controller replay and check its RAM and PPU checkpoints', ('rom', 'trace')),
        'extend-chase': ('Build Chase with an appended stage and export its BPS patch', ('output',)),
        'extend-stallar': ('Append columns to Stallar’s opening from the released ROM', ('rom', 'output')),
    }
    for action, (help_text, positionals) in arguments.items():
        command = options.add_parser(action, help=help_text)
        for position in positionals:
            command.add_argument(position, type=Path)
    options.choices['read-tiles'].add_argument('--start', type=int, default=0)
    options.choices['read-tiles'].add_argument('--count', type=int, default=64)
    options.choices['propose-tile'].add_argument('--index', type=int, required=True)
    options.choices['read-chr'].add_argument('--count', type=integer, required=True)
    for action in ('read-chr', 'write-chr'):
        options.choices[action].add_argument('--start', type=integer, default=0)
    for action in ('disassemble', 'explain-prg'):
        options.choices[action].add_argument('--offset', type=integer, default=0)
        options.choices[action].add_argument('--count', type=integer, default=42)
        options.choices[action].add_argument('--origin', type=integer)
        options.choices[action].add_argument('--cdl', type=Path)
    options.choices['trace'].add_argument('--count', type=integer, default=512)
    options.choices['mesen-trace'].add_argument('--spec', type=Path)
    options.choices['mesen-trace'].add_argument('--mesen', type=Path)
    for action in ('extract-fds', 'replace-fds'):
        options.choices[action].add_argument('--side', type=integer, required=True)
        options.choices[action].add_argument('--index', type=integer, required=True)
    for action in ('replace-fds', 'write-chr'):
        options.choices[action].add_argument('--sha256', required=True)
    options.choices['make-patch'].add_argument('--format', choices=['bps', 'ips'], default='bps')
    options.choices['extend-chase'].add_argument('--stage', type=Path, default=chase.STAGE)
    options.choices['extend-stallar'].add_argument('--stage', type=Path, default=stallar.STAGE)
    options.choices['verify-adapter'].add_argument('adapter', choices=adapters.ADAPTERS)
    options.choices['verify-adapter'].add_argument('--rom', type=Path)
    args = parser.parse_args()

    try:
        match args.action:
            case 'serve':
                server.serve(args.port, args.open)
            case 'build':
                args.output.write_bytes(build.compile_project(read_json(args.project)))
            case 'reopen':
                write_json(args.output, build.reopen(read_binary(args.rom)))
            case 'inspect':
                print(emit_json(asdict(rom.inspect(read_binary(args.rom)))), end='')
            case 'apply-plan':
                write_json(args.output, apply_plan(read_json(args.project), read_json(args.plan)))
            case 'propose':
                write_json(args.output, ai.propose(read_json(args.project), args.brief.read_text(encoding='utf-8')))
            case 'propose-tile':
                write_json(args.output, ai.propose_tile(read_binary(args.rom), args.index, args.brief.read_text(encoding='utf-8')))
            case 'read-tiles':
                write_json(args.output, rom.read_tiles(read_binary(args.rom), args.start, args.count))
            case 'edit-tiles':
                args.output.write_bytes(rom.edit_tiles(read_binary(args.rom), read_json(args.plan)))
            case 'read-chr':
                args.output.write_bytes(rom.raw_chr(read_binary(args.rom), args.start, args.count))
            case 'write-chr':
                args.output.write_bytes(rom.replace_chr(read_binary(args.rom), args.start,
                                                        read_binary(args.payload), args.sha256))
            case 'disassemble' | 'explain-prg':
                log = read_binary(args.cdl) if args.cdl else None
                listing = prg.disassemble(read_binary(args.rom), args.offset, args.count, args.origin, log)
                result = (analysis_ai.explain(listing, args.brief.read_text(encoding='utf-8'))
                          if args.action == 'explain-prg' else listing)
                write_json(args.output, result)
            case 'trace':
                write_json(args.output, prg.trace(read_binary(args.rom), args.count))
            case 'mesen-trace':
                spec = replay.parse_trace(read_binary(args.spec, replay.MAX_TRACE)) if args.spec else {}
                write_json(args.output, mesen.trace(read_binary(args.rom), spec, args.mesen))
            case 'edit-prg':
                args.output.write_bytes(prg.edit(read_binary(args.rom), read_json(args.plan)))
            case 'inspect-fds':
                print(emit_json(asdict(fds.inspect(read_binary(args.disk)))), end='')
            case 'extract-fds':
                args.output.write_bytes(fds.extract(read_binary(args.disk), args.side, args.index))
            case 'replace-fds':
                args.output.write_bytes(fds.replace(read_binary(args.disk), args.side, args.index,
                                                     read_binary(args.payload), args.sha256))
            case 'make-patch':
                source, target = read_binary(args.base), read_binary(args.target)
                args.output.write_bytes(patches.create(source, target, args.format))
            case 'apply-patch':
                target, _ = patches.apply(read_binary(args.base), read_binary(args.patch, 16 * 1024 * 1024))
                args.output.write_bytes(target)
            case 'adapters':
                print(emit_json(adapters.catalog()), end='')
            case 'identify-adapter':
                print(emit_json(adapters.identify(read_binary(args.rom))), end='')
            case 'verify-adapter':
                adapter = adapters.get(args.adapter)
                print(emit_json(adapters.verify(adapter, read_binary(args.rom) if args.rom else None)), end='')
            case 'replay':
                trace = replay.parse_trace(read_binary(args.trace, replay.MAX_TRACE))
                print(emit_json(replay.run(read_binary(args.rom), trace)), end='')
            case 'extend-chase':
                print(emit_json(chase.extend(args.output, args.stage)), end='')
            case 'extend-stallar':
                _, target, patch, report = stallar.build_extension(read_json(args.stage), read_binary(args.rom))
                args.output.mkdir(parents=True, exist_ok=True)
                (args.output / 'Stallar-Extended.nes').write_bytes(target)
                (args.output / 'Stallar-Extended.bps').write_bytes(patch)
                write_json(args.output / 'build.json', report)
                print(emit_json(report), end='')
    except (OSError, ValueError, RecursionError) as error:
        parser.exit(1, f'streaksnes: {error}\n')


if __name__ == '__main__':
    cli()
