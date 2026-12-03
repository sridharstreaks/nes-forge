# streaksnes Studio v0.5.1

streaksnes is a local studio and command-line toolkit for building original NES room games, inspecting existing cartridges, and working with Famicom Disk System files. It builds runnable cartridges, plays compatible cartridges in an integrated emulator, and exports BPS and IPS patches. The included original game, **Signal Below**, starts with two rooms. The example extension adds **Root Relay**.

## Launch Studio

Requirements are Python 3.10 or later and a modern web browser. streaksnes bundles the emulator and uses the Python standard library. Node.js 18 or later enables controller replays and the Chase stage picker. Chase builds need the [cc65 toolchain](examples/chase/README.md#build-from-source).

Open a terminal in the extracted streaksnes folder or repository checkout and run:

```sh
python3 -m forge serve --open
```

On Windows, use `py -3` in place of `python3`. The studio opens at [127.0.0.1:8765](http://127.0.0.1:8765/). If the port is busy, pass `--port 8770`.

| Workflow | In the studio |
| --- | --- |
| Create an original game | Choose **New project**. Name it, paint a room, add rooms, then select **Build & play**. Export source JSON to keep the editable project. |
| Extend Signal Below | Choose **Try an extension** in the AI workshop, review **Root Relay**, and select **Apply & build**. Use **ROM** to export the expanded game or **BPS** to patch the original. |
| Extend a streaksnes cartridge from binary | Open its `.nes` from **Open project or ROM**. streaksnes recovers the embedded editable project after a byte-for-byte rebuild check. Add or modify rooms, rebuild, and export a BPS patch against the imported ROM. |
| Inspect or edit cartridge code | In **ROM Lab**, select **Program ROM**. Disassemble a PRG offset, jump to an interrupt vector, trace static NROM paths, or import a FCEUX CDL. Select an offset to stage a byte edit and play the result. |
| Extend Chase and verify it | Open **Adapters**. Edit or import a stage manifest, then validate, build and export the ROM and BPS patch. Pick a stage from either shipped cartridge, or run the shipped proof and compare the replay reports. |
| Modify cartridge graphics | Select a CHR tile and paint its palette indices. Import or export raw `.chr` under **Raw CHR and RGB palette**. Load a 192-byte or 1,536-byte RGB `.pal` and choose four color indices for tile previews. |
| Inspect or edit disk files | In **Disk Lab**, open a headered or headerless fwNES `.fds`. Browse each side, extract a file, or replace its payload with an equal-size file. Use **Open sample disk** to try the synthetic two-sided fixture. |
| Apply or share a patch | ROM Lab and Disk Lab accept BPS and classic IPS. Use the matching base image for either format. BPS verifies source and target checksums. IPS stores offsets and replacement bytes without checksums. |

Press Enter or tap **Start** to play. Move with the arrow keys or on-screen D-pad. Recover every relay core before entering the exit. Hazards restart the current room. The project is held in memory during the session. Export source JSON before leaving a draft.

## Extract cartridge banks

The optional [cartridge extractor](third_party/nes-forge-extractor/README.md) from the-pepsi-kid's NES Forge exports raw PRG and CHR banks, grayscale tile contact sheets, and JSON with physical file offsets and SHA-256 hashes. It runs locally with Node.js.

```sh
node third_party/nes-forge-extractor/extract-cartridge.cjs examples/cartridges/signal-below.nes /tmp/streaksnes-extraction
```

## Extend an external game

streaksnes adds **Cobalt Circuit**, an original sixth stage for Shiru's public-domain NES game *Chase*. The stage follows the game's visual style and gameplay rules. The streaksnes adapter builds the base game from its independent cc65 source tree, compiles the added stage and art, and produces a verified BPS patch. The packaged [proof and rebuild instructions](examples/chase/README.md) include both cartridges, the patch, and controller replays from the title screen. Open **Adapters → Stage preview** and choose an original stage or **Stage 6 Cobalt Circuit**. Stage selection starts a Studio playtest from a checked controller replay and preserves the exported ROM’s original title screen. For an edited layout, select **Build extension → Jump to Stage 6 & record**. Clear the maze, wait for **WELL DONE**, then use **Verify replay → Export replay JSON**. Also export the extended ROM, since the replay is tied to its exact SHA-256.

```sh
python3 -m forge adapters
python3 -m forge identify-adapter examples/chase/proof/Chase-Base.nes
python3 -m forge verify-adapter chase
python3 -m forge replay examples/chase/proof/Chase-Cobalt-Circuit.nes examples/chase/target-replay.json
```

Replay JSON contains `version`, `rom_sha256`, `frames`, ordered `inputs`, and ordered `checks`. The runner accepts v1 input pairs of `[frame, button]`, where `null` releases the button. Studio exports v2 input pairs of `[frame, mask]`. The mask replaces the held buttons and can encode simultaneous presses. Bits 0–7 map to A, B, Select, Start, Up, Down, Left, and Right, in that order. Each checkpoint has a `frame` and `label`, plus `memory` address/byte pairs, a `nametable_sha256` over the first PPU nametable’s 960 tile bytes, or a `frame_sha256` over the rendered 256 × 240 RGB pixels in row order. A checkpoint can combine these checks. Checkpoints run before the input at that frame. Frame hashes check the render produced by the preceding emulated frame. The runner uses the bundled JSNES emulator for supported iNES cartridges without trainers and binds every run to the original ROM bytes. Browse the [example trace](examples/chase/target-replay.json) for a complete run.

## Extend a ROM without its source

Select **Adapters → Stallar** and open the exact 0.1.0 cartridge from the author's release. The mapper 4 adapter reads the packed level columns directly, appends **Ridge Crossing**, and exports a verified BPS patch. See the [Stallar build, replay, and tracing walkthrough](examples/stallar/README.md).

**ROM Lab → Mesen runtime trace** records CPU RAM samples and bank-resolved PRG access from an installed Mesen 2. Use built-in controls or import a JSON spec. This CLI example drives the controller and captures the new section loader.

```sh
python3 -m forge mesen-trace ROM.nes trace.json --spec examples/stallar/mesen-crossing.json --mesen /path/to/Mesen
```

A trace spec accepts `first_frame`, `frames` (the last frame), `sample_every`, `watches` (internal CPU RAM addresses), and `inputs` (ordered frame/mask pairs in the replay v2 format). Mesen-host frame timing can differ from JSNES. The settings capture evidence in Mesen, while the shipped replay checks are verified in JSNES.

For individual PRG reads, add `"prg_reads": {"offset": 4096, "length": 128, "limit": 256}` to the trace settings. The offset and length select physical PRG bytes. The optional limit caps the number of chronological records saved. Exported JSON includes the frame, value, file and CPU addresses, and the CPU PC at the time of each read. The PC can already point past the instruction's operands. The result gives the total hit count and marks truncated captures.

To see what led to a RAM change, enter **RAM write addresses** in Studio or add `"ram_writes": {"addresses": [125, 1533], "limit": 32, "reads": 12, "lookback_frames": 2}` to a trace spec. Addresses in JSON are decimal and the three other fields are optional. The report includes changes to the selected RAM bytes, the old and new values, the last executed instruction's CPU and physical PRG addresses, and the most recent PRG reads preceding each write. Studio displays these reads under the corresponding write. The report counts all matching changes within the selected window and records up to `limit`. Reads provide context for investigating where a value came from. Use a focused frame window and verify the candidate data by replaying a controlled edit.

In **ROM Lab → CHR tile editor → Import PNG as CHR**, select the destination tile and enter four NES color indices. Studio previews the source and quantized image, checks available CHR space, and exports raw 2bpp tiles or stages a replacement for BPS, IPS, and ROM export. PNG dimensions must be multiples of eight. Pixels below 50% alpha become slot 0. You can load a custom RGB `.pal` in **Raw CHR and RGB palette**. CHR changes affect pattern bytes. For sprite placement and in-game palettes, use the target game's own data.

## Enable live AI

Set `OPENAI_API_KEY` and `STREAKSNES_MODEL` before launching. Existing configurations can still use `TILEHARBOR_MODEL` or `NES_FORGE_MODEL`. Use a model available to your API project that supports Chat Completions JSON mode. These shell commands read the key without echoing it:

```sh
read -rs -p "OpenAI API key: " OPENAI_API_KEY
echo
export OPENAI_API_KEY
export STREAKSNES_MODEL="gpt-4.1-mini"
python3 -m forge serve --open
```

The key stays in the local server process. **Generate plan** sends your brief and editable project JSON to OpenAI. **Generate tile** sends the selected tile's 8 × 8 palette-index grid, tile index, and brief. **Explain listing** sends up to 64 decoded PRG rows, including their opcode bytes, offsets, evidence labels and mapper context. AI observations must cite an offset present in those rows. You review the result and apply any edits separately. Offline mode includes manual tools, plan import and the bundled examples.

## Command-line workflow for agents

```sh
python3 -m forge build examples/signal-below.json signal.nes
python3 -m forge reopen signal.nes recovered.json
python3 -m forge apply-plan recovered.json examples/extend-signal.json extended.json
python3 -m forge build extended.json extended.nes
node tools/playtest.cjs extended.nes extended.json
python3 -m forge make-patch signal.nes extended.nes extension.bps
python3 -m forge apply-patch signal.nes extension.bps patched.nes
```

`python3 -m forge --help` lists the complete interface, including `propose`, `propose-tile`, `inspect`, `read-tiles`, and `edit-tiles`. Use `node tools/playtest.cjs` for a JSON report from a controller-driven run that visits every room, collects cores, reaches the win screen, and restarts.

The ZIP includes the built base cartridge and extension patch under `examples/cartridges`. Open `signal-below.nes` in ROM Lab, then apply `root-relay.bps` to play or download the three-room build.

### Edit an existing build

Open the included `signal-below.nes` in ROM Lab. In **Program ROM**, disassemble PRG offset `00CF` to find `LDA #$07`. Under **Byte edits and patch export**, import `examples/quick-step-prg.json` and select **Play edited ROM**. The example changes the movement repeat delay. It produces a binary edit against the packaged base cartridge.

```sh
python3 -m forge disassemble examples/cartridges/signal-below.nes code.json --offset 0xCF
python3 -m forge trace examples/cartridges/signal-below.nes trace.json
python3 -m forge edit-prg examples/cartridges/signal-below.nes examples/quick-step-prg.json quick.nes
python3 -m forge make-patch examples/cartridges/signal-below.nes quick.nes quick.ips --format ips
python3 -m forge inspect-fds examples/cartridges/forge-data-demo.fds
python3 -m forge extract-fds examples/cartridges/forge-data-demo.fds extracted.bin --side 0 --index 0
python3 -m unittest discover -s tests -v
```

PRG plans use `source_sha256` and an `edits` list. Each edit has a zero-based PRG-relative `offset` plus hexadecimal `before` and `after` byte strings of equal length. streaksnes verifies the source hash, expected bytes, range and absence of overlaps before writing. File offsets in the analysis JSON include headers and trainers. CPU addresses are a third coordinate, based on mapped banks.

The linear decoder supports the official 6502 instruction set. Unofficial opcodes appear as raw bytes. Static tracing walks direct jumps, calls and both branch paths from NROM vectors. Indirect jumps and unresolved addresses appear as stops in the JSON. UxROM listings identify the fixed upper bank and display switchable offsets against their usual lower CPU window. Other mappers use file offsets or a manually supplied CPU origin. A FCEUX CDL adds runtime markings to a linear listing. Each log must match its ROM revision, and unlogged bytes remain unclassified.

### Project format

Each v1 project has `version`, `title`, and a `rooms` array. A room has `name`, `theme`, and `map`. Maps are 12 columns by 10 rows, with a wall border, exactly one spawn and exit, and one to twelve cores. Every core and exit needs a safe route from spawn. The four themes are `tidal`, `foundry`, `canopy`, and `lunar`.

| Character | Meaning |
| --- | --- |
| `.` | Floor |
| `#` | Wall |
| `S` | Player spawn |
| `*` | Core |
| `D` | Exit |
| `X` | Hazard |

A project edit plan has a text `summary` and an `operations` array. Operations run in order and the complete result is validated before writing. Coordinates and room indexes are zero-based.

| Operation | Other fields |
| --- | --- |
| `set_title` | `title` |
| `append_room` | `room` |
| `replace_room` | `index`, `room` |
| `set_theme` | `index`, `theme` |
| `set_cell` | `index`, `x`, `y`, `tile` |

A binary tile edit plan has `source_sha256` from `inspect` and a `tiles` array of objects with `index` and an 8 × 8 integer `pixels` grid. Values 0–3 refer to slots within the palette selected by the running game. For a sprite, slot 0 is transparent. Every occurrence of the edited pattern sees the change. streaksnes verifies the source SHA-256 before applying the edits. BPS separately stores checksums for source, target, and patch.

### Framework boundaries

| Component | v0.5.1 scope |
| --- | --- |
| Builder | Original mapper 0 engine, one fixed ruleset, 16 rooms per project, 32 KiB PRG and 8 KiB CHR. The engine and art live in `forge/runtime.asm` and `forge/graphics.py`. |
| Existing ROM support | Header and bank inspection, PRG listing and fixed-size edits, CHR tile work, and BPS/IPS import/export. Semantic changes to existing levels and enemies require a game-specific adapter. CHR-RAM games keep their tile patterns elsewhere. |
| External game adapters | Exact cartridge identification, stage manifest editing, source-based builds and verified BPS patches for the pinned *Chase* revision. The stage picker covers the shipped cartridges. Edited Chase builds can jump directly to Stage 6, record a clear, and export a fresh replay verified from power-on. Stallar 0.1.0 supports a ROM-only extension to its scrolling opening. |
| FDS | fwNES side and directory inspection, file extraction and equal-length payload replacement. QD, disk rebuilding, file resizing, and FDS emulation are future work. |
| Emulator | Bundled JSNES for supported iNES mappers without trainers. The included tests cover the original NROM engine in emulation. Physical hardware remains untested. |
| Agent integration | JSON plans, annotated PRG and disk exports, and a CLI per workflow. The local HTTP studio uses these same validators and build functions. |

A new engine or authorized existing title can be supported through a game-specific adapter that maps editable data to explicit cartridge addresses or source files, validates changes, and provides controller-driven regression tests. Mapper parsing alone provides the bank layout. Level formats, scripts, compressed graphics, and transition logic are game-specific.

[Tool coverage and integration roadmap](TOOL-COVERAGE.md) maps the researched utilities to streaksnes workflows.

## References and dependencies

- [NESdev iNES format](https://www.nesdev.org/wiki/INES)
- [NESdev NROM cartridge documentation](https://www.nesdev.org/wiki/NROM)
- [BPS format specification](https://floating.muncher.se/byuu/bps/bps_spec.html)
- [JSNES 1.2.1](https://www.npmjs.com/package/jsnes/v/1.2.1), Apache-2.0. Its distribution and license are included under `web/vendor`.
