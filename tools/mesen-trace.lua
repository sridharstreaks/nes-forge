-- Inputs and limits are validated and supplied by forge.mesen.
local frame, inputIndex, mask = 0, 1, 0
local buttons = {"a", "b", "select", "start", "up", "down", "left", "right"}
local readCount = 0

if capture then
    local start, length, limit = table.unpack(capture)
    local romType, cpuType = emu.memType.nesPrgRom, emu.memType.nesMemory
    emu.addMemoryCallback(function(address, value)
        if frame + 1 < firstFrame or frame >= lastFrame then return end
        local source = emu.convertAddress(address, cpuType)
        if source.memType ~= romType or source.address < start or source.address >= start + length then return end
        readCount = readCount + 1
        if readCount > limit then return end
        local pc = emu.getState()["cpu.pc"]
        local reader = emu.convertAddress(pc, cpuType)
        local offset = reader.memType == romType and reader.address or -1
        print(string.format("SNT read %d %d %d %d %d %d", frame + 1, source.address, address, value, pc, offset))
    end, emu.callbackType.read, 0x8000, 0xffff)
end

emu.addEventCallback(function()
    while inputs[inputIndex] and inputs[inputIndex][1] <= frame do
        mask = inputs[inputIndex][2]
        inputIndex = inputIndex + 1
    end
    local pad = {}
    for bit, name in ipairs(buttons) do
        pad[name] = (mask & (1 << (bit - 1))) ~= 0
    end
    emu.setInput(pad, 0)
end, emu.eventType.inputPolled)

emu.addEventCallback(function()
    frame = frame + 1
    if frame < firstFrame or frame > lastFrame then return end
    if frame == firstFrame or frame == lastFrame or (frame - firstFrame) % sampleEvery == 0 then
        local values = {frame}
        for _, address in ipairs(watches) do
            values[#values + 1] = emu.read(address, emu.memType.nesDebug)
        end
        print("SNT sample " .. table.concat(values, " "))
    end
    if frame ~= lastFrame then return end

    local romType = emu.memType.nesPrgRom
    local ok, reads = pcall(emu.getAccessCounters, romType, emu.counterType.readCount)
    local execs
    if ok then
        execs = emu.getAccessCounters(romType, emu.counterType.execCount)
    else
        reads = emu.getAccessCounters(emu.counterType.readCount, romType)
        execs = emu.getAccessCounters(emu.counterType.execCount, romType)
    end
    local length = #reads + 1
    local function emit(first, finish, mode)
        if mode ~= 0 then print(string.format("SNT prg %d %d %d", first, finish - first, mode)) end
    end
    local first, last = 0, 0
    for i = 0, length - 1 do
        local mode = (reads[i] > 0 and 1 or 0) | (execs[i] > 0 and 2 or 0)
        if mode ~= last then
            emit(first, i, last)
            first, last = i, mode
        end
    end
    emit(first, length, last)
    if capture then print("SNT read_count " .. readCount) end
    print("SNT complete " .. length)
    emu.stop(0)
end, emu.eventType.endFrame)

emu.addEventCallback(function()
    if frame == firstFrame - 1 then emu.resetAccessCounters() end
end, emu.eventType.startFrame)
