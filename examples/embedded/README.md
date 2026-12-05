# Signal Depot and Relay Switchroom

The original Signal Depot cartridge opens the depot when you press Start. Apply the BPS patch and Start takes you into Relay Switchroom first. Use the D-pad to collect the relay core and reach the exit tile. A hazard sends you to the entrance. Clearing the room resumes the original depot sequence.

```sh
python3 -m forge prove-embedded output --mesen /path/to/Mesen
python3 -m forge apply-patch output/Signal-Depot.nes output/Relay-Switchroom.bps output/Applied.nes
```

The build requires Python, Node.js 18 or later, and Mesen 2. Open either generated ROM in Studio's ROM Lab or an emulator. To change the stage, edit a copy of [the room project](relay-switchroom.json) and pass its path with `--stage`. The prototype accepts one 12×10 room with a single core. The build, controller search, and verification run locally without an AI provider.

## Host requirements

| Area | Signal Depot integration |
| --- | --- |
| ROM identity | The installer checks the exact generated host. The hook checks the expanded cartridge hash, the expected JSR instruction and target, and the reviewed trampoline span. |
| PRG | iNES mapper 2 with CHR RAM. The build expands 32 KiB to 64 KiB and leaves the original banks at their old physical indices. The original fixed bank is also copied to the new fixed window before the hook is installed there. |
| Entry and return | The fixed-bank trampoline saves CPU registers and flags, selects bank 2, then calls the stage. On return it restores bank 0 and calls the original routine. Both mapper writes use fixed-bank bytes with matching values for bus-conflict boards. |
| RAM and devices | The host reserves scene RAM and shared zero-page scratch. The reviewed call has NMI and IRQ disabled. The scene uses resident CHR RAM. The host redraws nametables and palettes after return. |
| Evidence | BPS reproduces the patched ROM byte for byte. Cold-boot replays check scene entry, core collection, the return path, and a read from restored bank 0. Mesen compares full framebuffer bytes at the title, during the new stage, and after return. |

The embedded scene has its own movement and collision. Native extensions use a game adapter when the stage must share the host's mechanics. A further host needs its own revision-specific integration review, including interrupt and video timing, audio and RAM ownership, the current mapper state, and the return routine. Physical hardware verification is pending.

## References

- [UxROM windows and board capacity](https://www.nesdev.org/wiki/UxROM) and [bus-conflict-safe writes](https://www.nesdev.org/wiki/Bus_conflict)
- [Mesen Lua API](https://github.com/SourMesen/Mesen2/blob/master/UI/Debugger/Documentation/LuaDocumentation.json)
- [cc65 toolchain, including ca65 and ld65](https://cc65.github.io/doc/)
