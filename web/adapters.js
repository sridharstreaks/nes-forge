'use strict';

const adapterState = {catalog: [], selected: null, baseROM: null, replayROM: null, trace: null,
  checking: false, previewing: false};
const editorControls = ['adapter-select', 'adapter-title', 'adapter-map', 'adapter-import',
  'adapter-export', 'adapter-reset', 'adapter-validate', 'adapter-build', 'adapter-recheck-compiler', 'adapter-rom'];
const replayControls = ['adapter-proof', 'replay-rom', 'replay-trace', 'replay-run'];

function setDisabled(ids, value) {
  for (const id of ids) $(id).disabled = value;
}

function option(value, label) {
  const node = make('option', label);
  node.value = value;
  return node;
}

function stages() {
  const {variants} = adapterState.selected;
  const {stages: labels} = variants[$('adapter-variant').value];
  $('adapter-start').replaceChildren(...labels.map((label, index) => option(index + 1, label)));
}

function readStage() {
  return {title: $('adapter-title').value, map: $('adapter-map').value.trimEnd().split(/\r?\n/)};
}

function writeStage(stage) {
  $('adapter-title').value = stage.title;
  $('adapter-map').value = stage.map.join('\n');
  $('adapter-downloads').hidden = true;
}

function enableEditor() {
  setDisabled(editorControls, false);
  const ready = adapterState.selected.build_available;
  const needsROM = adapterState.selected.rom_required;
  const button = $('adapter-build');
  const setup = $('adapter-build-setup');
  button.textContent = ready ? 'Build extension' : 'Set up cc65';
  button.disabled = Boolean(needsROM && !adapterState.baseROM);
  button.classList.toggle('primary', ready);
  $('adapter-build-note').textContent = needsROM
    ? (adapterState.baseROM ? 'Original ROM verified by SHA-256. Builds directly from the cartridge.'
      : 'Open the original Stallar 0.1.0 ROM to build this section.')
    : ready
    ? 'Builds the original and extended cartridges and verifies the BPS patch.'
    : 'The Chase compiler (cl65) was not found on Studio’s PATH.';
  if (ready) {
    setup.hidden = true;
    button.removeAttribute('aria-controls');
    button.removeAttribute('aria-expanded');
  } else {
    button.setAttribute('aria-controls', setup.id);
    button.setAttribute('aria-expanded', !setup.hidden);
  }
}

function playAdapterROM(rom, snapshot = null) {
  adapterPlayer.load(rom, snapshot);
  if (adapterPlayer.nes && state.tab === 'adapter') {
    adapterPlayer.node.querySelector('canvas').focus({preventScroll: true});
  }
}

function updateReplayInputs() {
  const {selected, replayROM, trace, checking} = adapterState;
  const available = selected.replay_available;
  setDisabled(replayControls, checking || !available);
  $('replay-run').disabled = checking || !available || !replayROM || !trace;
  $('adapter-proof').disabled = checking || !available || Boolean(selected.rom_required && !adapterState.baseROM);
  $('replay-inputs').textContent = available
    ? (replayROM?.name || 'No ROM selected') + ' · ' + (trace?.name || 'No replay selected')
    : 'Install Node.js 18 or later to run controller replays.';
}

function selectAdapter(id) {
  const adapter = adapterState.catalog.find(item => item.id === id);
  adapterState.selected = adapter;
  writeStage(adapter.manifest);
  stopRecording();
  adapterPlayer.clear();
  $('adapter-recording').hidden = true;
  $('adapter-legend').textContent = adapter.legend;
  $('adapter-map').rows = adapter.manifest.map.length;
  $('adapter-rom-row').hidden = !adapter.rom_required;
  if (adapter.rom_required) {
    $('adapter-rom-label').textContent = adapter.rom_label;
    $('adapter-rom-link').href = adapter.rom_url;
  }
  $('adapter-stage-choices').hidden = Boolean(adapter.rom_required);
  $('adapter-preview-action').hidden = Boolean(adapter.rom_required);
  const variants = Object.entries(adapter.variants).map(([key, variant]) => option(key,
    (key === 'base' ? 'Original · ' : 'Extended · ') + variant.stages.length + ' stages'));
  $('adapter-variant').replaceChildren(...variants);
  if (variants.length) {
    $('adapter-variant').value = 'target';
    stages();
    $('adapter-start').value = String(adapter.variants.target.stages.length);
  }
  setDisabled(['adapter-variant', 'adapter-start', 'adapter-preview'], !adapter.replay_available || !variants.length);
  $('adapter-preview-status').textContent = adapter.rom_required
    ? 'Build the extension, then select Play from title.'
    : adapter.replay_available
    ? 'Stage selection is available for the shipped cartridges.'
    : 'Install Node.js 18 or later to open a shipped stage.';
  enableEditor();
  updateReplayInputs();
}

async function editStage(action) {
  setDisabled(editorControls, true);
  try {
    return await action();
  } finally {
    enableEditor();
  }
}

function showBuild(build) {
  const title = build.report.title;
  const name = filename(adapterState.selected.name + ' ' + title);
  const baseName = filename(adapterState.selected.name + ' base') + '.nes';
  const box = $('adapter-downloads');
  const playBuild = actionButton('Play from title', () => {
    $('adapter-preview-status').textContent = title + ' · starts at the title screen.';
    playAdapterROM(build.rom);
  });
  playBuild.id = 'play-build-title';
  box.replaceChildren(
    playBuild,
    actionButton('Use build for replay', () => {
      if (!adapterState.selected.replay_available || adapterState.checking) return;
      adapterState.replayROM = {data: build.rom, name: name + '.nes'};
      updateReplayInputs();
      $('replay-trace').focus();
    }),
    actionButton('Base ROM', () => download(baseName, build.base, true)),
    actionButton('Extended ROM', () => download(name + '.nes', build.rom, true)),
    actionButton('BPS patch', () => download(name + '.bps', build.patch, true)),
    actionButton('Build receipt', () => download(name + '-build.json', build.report)),
  );
  if (build.recording) {
    const jump = actionButton('Jump to Stage 6 & record', () => startRecording(build, name));
    jump.id = 'record-build';
    box.prepend(jump);
  }
  if (build.preview && adapterState.selected.replay_available) {
    const preview = actionButton('Jump to Ridge Crossing', task('adapter', async () => {
      const selected = adapterState.selected;
      preview.disabled = true;
      status('adapter', 'Replaying to Ridge Crossing…');
      try {
        const {snapshot} = await api('replay-preview', {rom: build.rom, trace: build.preview});
        if (selected !== adapterState.selected) return;
        playAdapterROM(build.rom, snapshot);
        $('adapter-preview-status').textContent = 'Ridge Crossing · replay checkpoint verified.';
        $('adapter-preview-heading').scrollIntoView({block: 'nearest'});
        status('adapter', 'Ridge Crossing is ready to play.');
      } finally {
        preview.disabled = false;
      }
    }));
    box.prepend(preview);
  }
  updateRecordingControls();
  box.hidden = false;
}

function replayReport(label, report) {
  const section = make('details');
  const summary = make('summary', label + ' · ' + report.checks.length + ' checkpoints passed');
  const checks = make('ul');
  for (const check of report.checks) checks.append(make('li', check.label + ' (frame ' + check.frame + ')'));
  section.append(summary, checks);
  return section;
}

async function checkReplay(message, run) {
  adapterState.checking = true;
  updateReplayInputs();
  status('replay', message);
  $('replay-results').replaceChildren();
  try {
    await run();
  } finally {
    adapterState.checking = false;
    updateReplayInputs();
  }
}

$('adapter-select').addEventListener('change', event => selectAdapter(event.target.value));
$('adapter-variant').addEventListener('change', stages);
$('adapter-editor').addEventListener('input', () => { $('adapter-downloads').hidden = true; });
$('adapter-editor').addEventListener('submit', task('adapter', async event => {
  event.preventDefault();
  const stage = readStage();
  await editStage(async () => {
    await api('adapter-stage', {adapter: adapterState.selected.id, stage});
    status('adapter', 'Stage manifest passed validation.');
  });
}));
onFile('adapter-import', 'adapter', file => editStage(async () => {
  const {stage} = await api('adapter-stage', {adapter: adapterState.selected.id, stage: await fileJSON(file)});
  writeStage(stage);
  status('adapter', 'Loaded ' + file.name + '.');
}));
click('adapter-export', task('adapter', async () => {
  const {stage} = await api('adapter-stage', {adapter: adapterState.selected.id, stage: readStage()});
  download(filename(stage.title) + '.json', stage);
}));
click('adapter-reset', () => {
  writeStage(adapterState.selected.manifest);
  status('adapter', 'Restored the example stage.');
});
click('adapter-build', task('adapter', async () => {
  if (!adapterState.selected.build_available) {
    const setup = $('adapter-build-setup');
    setup.hidden = !setup.hidden;
    $('adapter-build').setAttribute('aria-expanded', !setup.hidden);
    return;
  }
  const stage = readStage();
  await editStage(async () => {
    $('adapter-downloads').hidden = true;
    status('adapter', 'Building cartridges and verifying the BPS patch…');
    const {selected, baseROM} = adapterState;
    const build = await api('adapter-build', {adapter: selected.id, stage,
      rom: selected.rom_required ? baseROM : undefined});
    showBuild(build);
    const added = build.report.added_columns;
    status('adapter', 'Built ' + stage.title + '. ' + (added ? added + ' columns appended. ' : '') + 'BPS patch verified.');
  });
}));
onFile('adapter-rom', 'adapter', file => editStage(async () => {
  const rom = await binary(file);
  const match = await api('identify-adapter', {rom});
  if (match.adapter !== adapterState.selected.id || match.variant !== 'base') {
    throw new Error('Choose the original Stallar 0.1.0 ROM from the linked release.');
  }
  adapterState.baseROM = rom;
  updateReplayInputs();
  status('adapter', 'Matched Stallar 0.1.0 by SHA-256.');
}));
click('adapter-recheck-compiler', benchTask('adapter-compiler-status', async () => {
  note('adapter-compiler-status', 'Checking for cl65…');
  await editStage(async () => {
    const {adapters} = await api('adapters');
    const {build_available: available} = adapters.find(item => item.id === adapterState.selected.id);
    adapterState.selected.build_available = available;
  });
  if (adapterState.selected.build_available) {
    note('adapter-compiler-status', '');
    status('adapter', 'cc65 detected. You can build the extension.');
    $('adapter-build').focus();
  } else {
    note('adapter-compiler-status', 'Studio still cannot find cl65. Restart Studio if you changed Path.', true);
  }
}));
click('adapter-preview', async () => {
  const selected = adapterState.selected;
  adapterState.previewing = true;
  const controls = ['adapter-preview', 'adapter-variant', 'adapter-start'];
  setDisabled(controls, true);
  updateRecordingControls();
  const variant = $('adapter-variant').value;
  const stage = Number($('adapter-start').value);
  const label = $('adapter-start').selectedOptions[0].textContent;
  const note = $('adapter-preview-status');
  note.textContent = 'Replaying to ' + label + '…';
  try {
    const {rom, snapshot} = await api('adapter-preview', {adapter: selected.id, variant, stage});
    if (selected !== adapterState.selected) return;
    note.textContent = label + ' · entry checkpoint verified.';
    playAdapterROM(rom, snapshot);
  } catch (error) {
    note.textContent = error.message;
  } finally {
    adapterState.previewing = false;
    if (selected === adapterState.selected) setDisabled(controls, false);
    updateRecordingControls();
  }
});
onFile('replay-rom', 'replay', async file => {
  const data = await binary(file);
  const match = await api('identify-adapter', {rom: data});
  adapterState.replayROM = {data, name: file.name};
  updateReplayInputs();
  status('replay', match.adapter
    ? 'Matched ' + match.game + ' (' + match.variant + ') by SHA-256.'
    : 'ROM loaded. Supply a replay with the same SHA-256.');
});
onFile('replay-trace', 'replay', async file => {
  adapterState.trace = {data: await fileJSON(file), name: file.name};
  updateReplayInputs();
  status('replay', 'Replay loaded.');
});
click('replay-run', task('replay', () => checkReplay('Running controller replay…', async () => {
  const {replayROM, trace} = adapterState;
  const report = await api('replay', {rom: replayROM.data, trace: trace.data});
  $('replay-results').append(replayReport(replayROM.name, report));
  status('replay', 'Replay passed at ' + report.frames.toLocaleString() + ' frames.');
})));
click('adapter-proof', task('replay', () => checkReplay('Verifying the base and extended playthroughs…', async () => {
  const {selected, baseROM} = adapterState;
  const proof = await api('adapter-verify', {adapter: selected.id, rom: selected.rom_required ? baseROM : undefined});
  $('replay-results').append(replayReport('Original', proof.base), replayReport('Extended', proof.target));
  status('replay', selected.rom_required ? 'Two opening screens matched. Ridge Crossing and the BPS patch verified.' :
    proof.shared_checkpoints + ' original checkpoints matched through the Stage 5 clear. ' +
    'Both endings and the BPS patch verified.');
})));

$('show-adapter').addEventListener('click', task('adapter', async () => {
  if (adapterState.selected) return;
  const result = await api('adapters');
  if (adapterState.selected) return;
  adapterState.catalog = result.adapters;
  $('adapter-select').replaceChildren(...result.adapters.map(adapter => option(adapter.id, adapter.name)));
  selectAdapter(result.adapters[0].id);
}));
