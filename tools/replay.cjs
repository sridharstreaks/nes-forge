#!/usr/bin/env node
'use strict';

const {createHash} = require('node:crypto');
const {readFileSync} = require('node:fs');
const assert = require('node:assert/strict');
const {NES, Controller} = require('../web/vendor/jsnes.js');

const sha256 = data => createHash('sha256').update(data).digest('hex');
const buttons = new Set(['A', 'B', 'SELECT', 'START', 'UP', 'DOWN', 'LEFT', 'RIGHT']);

function replay(rom, trace, callbacks = {}) {
  assert.equal(trace.version, 1, 'Replay version');
  const digest = sha256(rom);
  assert.equal(digest, trace.rom_sha256, 'Replay cartridge SHA-256');
  assert.ok(Number.isInteger(trace.frames) && trace.frames > 0, 'Replay frame count');
  assert.ok(Array.isArray(trace.inputs) && Array.isArray(trace.checks) && trace.checks.length, 'Replay lists');

  const nes = new NES({
    emulateSound: Boolean(callbacks.onAudioSample),
    sampleRate: 44100,
    onFrame: callbacks.onFrame,
    onAudioSample: callbacks.onAudioSample,
  });
  nes.loadROM(rom.toString('latin1'));

  const checks = [];
  let input = 0;
  let check = 0;
  let pressed = null;
  for (let frame = 0; frame <= trace.frames; frame++) {
    while (trace.checks[check]?.frame === frame) {
      const event = trace.checks[check++];
      for (const [address, expected] of event.memory || []) {
        assert.equal(nes.cpu.mem[address], expected, event.label + ' RAM $' + address.toString(16));
      }
      if (event.nametable_sha256) {
        const visibleTiles = Buffer.from(nes.ppu.nameTable[0].tile.slice(0, 960));
        assert.equal(sha256(visibleTiles), event.nametable_sha256, event.label + ' PPU nametable');
      }
      checks.push({frame, label: event.label});
    }
    while (trace.inputs[input]?.[0] === frame) {
      const [, button] = trace.inputs[input++];
      assert.ok(button === null || buttons.has(button), 'Controller button');
      if (pressed) nes.buttonUp(1, Controller['BUTTON_' + pressed]);
      if (button) nes.buttonDown(1, Controller['BUTTON_' + button]);
      pressed = button;
    }
    if (frame < trace.frames) nes.frame();
  }

  assert.equal(input, trace.inputs.length, 'All controller events consumed');
  assert.equal(check, trace.checks.length, 'All checkpoints visited');
  return {result: 'pass', rom_sha256: digest, frames: trace.frames, checks};
}

if (require.main === module) {
  const [, , rom, trace] = process.argv;
  if (!rom || !trace) {
    console.error('Usage: node tools/replay.cjs GAME.nes REPLAY.json');
    process.exitCode = 2;
  } else {
    console.log(JSON.stringify(replay(readFileSync(rom), JSON.parse(readFileSync(trace, 'utf8'))), null, 2));
  }
}

module.exports = {replay};
