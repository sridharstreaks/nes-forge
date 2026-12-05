# Signal Depot and Relay Switchroom

The original Signal Depot cartridge opens the depot when you press Start. Apply the BPS patch to visit Relay Switchroom and the Cooling Annex first. Collect each room's relay core and reach its exit. A hazard or contact with the patrol drone sends you back to that room's entrance. The last exit resumes the original depot sequence.

```sh
python3 -m forge prove-embedded output --mapper 2 --mesen /path/to/Mesen
python3 -m forge apply-patch output/Signal-Depot.nes output/Relay-Switchroom.bps output/Applied.nes
```

Use mapper 1 for MMC1, 2 for UxROM, or 4 for MMC3. The command requires Python, Node.js 18 or later, and Mesen 2. Open either generated ROM in Studio's ROM Lab or an emulator. The proof checks each room from cold boot in JSNES and Mesen, compares full Mesen frames during the inserted rooms and around the return, and verifies that the BPS patch reproduces the target.

To author a different route, edit a copy of [the room project](relay-switchroom.json) and use `--stage`. Each 12×10 room has a single core, an optional on-screen `message`, and an optional horizontal `patrol` on floor cells. The project needs a completion route outside the patrol lane so the generated replay can clear it with any patrol timing. All rooms fit in one PRG bank. Their structure, route, and cartridge are checked locally with zero AI calls.

## Reviewing another ROM

In **ROM Lab → Mesen runtime trace → Find stage transitions**, load a version 2 Studio replay that crosses a stage boundary. Narrow the capture to the transition frames. Add a stage RAM address when you have one. The equivalent command is:

```sh
python3 -m forge scan-host original.nes transition.json report.json --first-frame 300 --last-frame 650
```

The report includes executed JSRs with observed returns, their physical PRG offsets, PPU data writes, optional watched RAM changes, sampled PRG window mappings, and RAM bytes that the capture did not access. These are candidates for review. Confirm storage ownership across the host's broader play and resources, including NMI, IRQ, audio, PPU, OAM, CHR, zero page and the CPU stack. A blank-looking PRG span or a quiet RAM span in one replay needs independent review before reuse.

Once those checks identify a reviewed call, write the integration profile and assemble the scene for its mapper's entry address:

```sh
python3 -m forge assemble scene.asm scene.bin --origin 0x8000
python3 -m forge install-scene original.nes scene.bin reviewed.json extension.bps
```

| Mapper | Scene entry and call window | Required mapper state in the profile |
| --- | --- | --- |
| UxROM (2) | Scene at `$8000`. Call and trampoline in the last 16 KiB at `$C000`. | `resume_bank` holds the old bank selected at `$8000`. The installer finds matching ROM bytes for conflict-safe select writes outside the modified spans. |
| MMC1 (1) | Scene at `$8000`. Call and trampoline in the last 16 KiB at `$C000`. | Use the standard 256 KiB-or-smaller PRG layout in mode 3, at a serial transaction boundary. Set `resume_bank` and the original `prg_ram_disabled` boolean. |
| MMC3 (4) | Scene at `$A000`. Call and trampoline in the last 8 KiB at `$E000`. | Set `resume_bank` for R7 and `bank_select` to the last byte written to the bank-select register. The trampoline restores both. |

All profiles also contain `source_sha256`, `site`, `original` (the original JSR target), and `cave` (the start of a reviewed FF-filled trampoline span). Addresses are JSON integers. The installer validates the hash, the JSR, overlap, available bank space, and the cartridge layout. It doubles PRG while preserving original bank indices, the mapper's final fixed banks, and CHR ROM bytes. The scene returns with RTS, after which the trampoline restores CPU registers and the bank state, then invokes the original call.

Supply a scene built for the host's graphics and memory. Signal Depot owns a reserved CHR RAM tile set, suspends interrupts throughout the scene, and redraws its original screen after the return. Another host needs its own reviewed RAM and graphics handoff before it can use this installer. Keep interrupts that depend on the replaced PRG window or device state inactive during the detour. Run a cold-boot regression before distributing a patch. Physical cartridge and flash-cart verification are pending.

## References

- [UxROM bank windows](https://www.nesdev.org/wiki/UxROM) and [bus-conflict-safe writes](https://www.nesdev.org/wiki/Bus_conflict)
- [MMC1 PRG control](https://www.nesdev.org/wiki/INES_Mapper_001) and [MMC3 PRG windows](https://www.nesdev.org/wiki/MMC3)
- [Mesen Lua API](https://github.com/SourMesen/Mesen2/blob/master/UI/Debugger/Documentation/LuaDocumentation.json)
