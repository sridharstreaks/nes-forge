-- Estimate sprite pressure from primary OAM and visible PPU register changes.
local frame, inputIndex, mask = 0, 1, 0
local buttons = {"a", "b", "select", "start", "up", "down", "left", "right"}
local oam = emu.memType.nesSpriteRam
local sampled, spriteFrames, overflowFrames, maxSprites = 0, 0, 0, 0
local enabled, height, nextLine, rowsByHeight
local peak, peakLine, over, active

local function captureFrame()
    return frame + 1 >= firstFrame and frame < lastFrame
end

local function scanlinesForSize()
    local rows = rowsByHeight[height]
    if rows then return rows end
    rows = {}
    for address = 0, 252, 4 do
        local top = emu.read(address, oam) + 1
        if top < 240 then
            rows[top] = (rows[top] or 0) + 1
            local bottom = top + height
            rows[bottom] = (rows[bottom] or 0) - 1
        end
    end
    local count = 0
    for y = 1, 239 do
        count = count + (rows[y] or 0)
        rows[y] = count
    end
    rowsByHeight[height] = rows
    return rows
end

local function countUntil(line)
    if enabled and nextLine < line then
        active = true
        local rows = scanlinesForSize()
        for y = nextLine, line - 1 do
            local count = rows[y]
            if count > peak then peak, peakLine = count, y end
            if count > 8 then over = over + 1 end
        end
    end
    nextLine = line
end

local function start(state)
    enabled = state["ppu.mask.spritesEnabled"]
    local large = state["ppu.control.largeSprites"]
    if type(enabled) ~= "boolean" or type(large) ~= "boolean" then
        emu.stop(0)
        return
    end
    height, nextLine, rowsByHeight = large and 16 or 8, 1, {}
    peak, peakLine, over, active = 0, -1, 0, false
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
    if captureFrame() then start(emu.getState()) end
end, emu.eventType.startFrame)

emu.addMemoryCallback(function(address, value)
    local register = address & 7
    if not captureFrame() or not nextLine or register > 1 then return end
    local newEnabled, newHeight = enabled, height
    if register == 0 then
        newHeight = (value & 0x20) ~= 0 and 16 or 8
    else
        newEnabled = (value & 0x10) ~= 0
    end
    if newEnabled == enabled and newHeight == height then return end
    local scanline = emu.getState()["ppu.scanline"]
    if type(scanline) ~= "number" then
        emu.stop(0)
        return
    end
    if scanline >= 240 then return end
    -- Resolve changes at scanline boundaries. The current scanline can contain both settings.
    countUntil(math.max(nextLine, scanline + 1))
    enabled, height = newEnabled, newHeight
end, emu.callbackType.write, 0x2000, 0x3fff)

emu.addEventCallback(function()
    if captureFrame() and not nextLine then start(emu.getState()) end
    local capture = captureFrame() and nextLine ~= nil
    frame = frame + 1
    if not capture then return end
    countUntil(240)
    nextLine = nil
    sampled = sampled + 1
    if active then
        spriteFrames = spriteFrames + 1
        maxSprites = math.max(maxSprites, peak)
        if over > 0 then
            overflowFrames = overflowFrames + 1
            if overflowFrames <= 24 then
                print(string.format("QUALITY hotspot %d %d %d %d", frame, peakLine, peak, over))
            end
        end
    end
    if frame == lastFrame then
        print(string.format("QUALITY complete %d %d %d %d %d", frame, sampled, spriteFrames, overflowFrames, maxSprites))
        emu.stop(0)
    end
end, emu.eventType.endFrame)
