local addonName, NS = ...
local Tracker = {}
NS.Tracker = Tracker

local active, driver
local installed = setmetatable({}, {__mode="k"})
local function object(v)
    return NS.Readable(v) and type(v) == "table"
end

local function callable(v)
    return NS.Readable(v) and type(v) == "function"
end

local function visible(frame)
    if not object(frame) then return false end
    local shown = frame:IsVisible()
    return NS.Readable(shown) and shown == true
end

local function parent(frame)
    if object(frame) and frame ~= UIParent and callable(frame.GetParent) then
        local p = frame:GetParent()
        if object(p) and p ~= UIParent then return p end
    end
end

-- API 1 returns a fresh facade for every GetInterface call. Its integration
-- registry is permanent, so key the provider by the public host instance.
local registrations = setmetatable({}, {__mode="k"})
local function probe()
    local public = _G.OneMoreQuestAPI
    if not object(public) or not callable(public.GetInterface) then return end
    local api = public.GetInterface(1, addonName)
    if not object(api) or not callable(api.RegisterIntegration) or not callable(api.GetKinds)
        or not callable(api.NotifyChanged) then return end
    if not NS.Readable(api.GetVersion) then return end
    local metadata = object(C_AddOns) and C_AddOns.GetAddOnMetadata or GetAddOnMetadata
    if callable(api.GetVersion) or callable(metadata) then
        local v
        if callable(api.GetVersion) then v = api.GetVersion()
        else v = metadata("OneMoreQuest", "Version") end
        if not NS.Readable(v) or type(v) ~= "string" then return end
        local major, minor = v:match("^v?(%d+)%.(%d+)%.%d+$")
        if not major or (tonumber(major) == 0 and tonumber(minor) < 17) then return end
    end
    local kinds = api.GetKinds()
    if not object(kinds) then return end
    for _, kind in ipairs(kinds) do
        if NS.Readable(kind) and kind == "trackerButtons" then return public, api end
    end
end

function Tracker.IsAvailable()
    local ok, public = pcall(probe)
    return ok and public ~= nil
end

local function live(state)
    return state ~= nil and state == active and not state.combat and not InCombatLockdown()
        and NS.Readable(_G.OneMoreQuestAPI) and state.public == _G.OneMoreQuestAPI
end

local function sync(state)
    if live(state) then state.ctx.SyncRows() end
end

local function watchScreen(state)
    if not callable(CreateFrame) then return end
    driver = driver or CreateFrame("Frame", nil, UIParent)
    driver:SetScript("OnEvent", function() sync(state) end)
    driver:RegisterEvent("UI_SCALE_CHANGED")
    driver:RegisterEvent("DISPLAY_SIZE_CHANGED")
end

local function stopDrag(state)
    if state.drag then
        state.drag = nil
        driver:SetScript("OnUpdate", nil)
    end
end

-- Native movement does not report intermediate SetPoint calls.
local function startDrag(holder)
    local state = active
    if not live(state) or not state.watching[holder] or state.drag then return end
    local function step()
        if state.drag ~= step then return end
        if not live(state) then stopDrag(state); return end
        local held = not IsMouseButtonDown or IsMouseButtonDown("LeftButton")
        if not NS.Readable(held) or not held or not visible(holder) then stopDrag(state) end
        sync(state)
    end
    state.drag = step
    driver:SetScript("OnUpdate", step)
end

local function changed(frame)
    local state = active
    if state and state.watching[frame] then sync(state) end
end

local function finishDrag(holder)
    local state = active
    if not state or not state.watching[holder] then return end
    stopDrag(state)
    sync(state)
end

local function scroll(view, offset)
    local state = active
    if not live(state) or not state.watching[view] then return end
    state.awaiting = nil
    state.offset = offset
    sync(state)
    state.offset = nil
end

-- Permanent relays hold no activation or quest. Only current frames can publish.
local function watch(state, frame, kind)
    if not frame then return end
    state.watching[frame] = true
    if installed[frame] then return end
    installed[frame] = true
    local function hook(name, fn)
        if callable(hooksecurefunc) and callable(frame[name]) then hooksecurefunc(frame, name, fn) end
    end
    if callable(frame.HookScript) then
        frame:HookScript("OnShow", changed)
        frame:HookScript("OnHide", kind == "holder" and finishDrag or changed)
        frame:HookScript("OnSizeChanged", changed)
        if kind == "view" then frame:HookScript("OnVerticalScroll", scroll) end
    end
    hook("SetPoint", changed)
    hook("SetScale", changed)
    if kind == "holder" then
        hook("StartMoving", startDrag)
        hook("StopMovingOrSizing", finishDrag)
    elseif kind == "view" then
        hook("SetScrollChild", changed)
        hook("SetVerticalScroll", scroll)
    end
end

-- One measurement per viewport per pass. During OnVerticalScroll, the scroll
-- child may already have travelled some or all of the reported distance.
local function bounds(state, slot, areas)
    local view = slot.view
    if not view then return 0, math.huge, 0 end
    local area = areas[view]
    if not area then
        local child = slot.child
        local attached = view:GetScrollChild()
        if not object(attached) or attached ~= child or not visible(view) or not visible(child) then return end
        local scale, childScale = NS.Scale(view), NS.Scale(child)
        local top, bottom, childTop = view:GetTop(), view:GetBottom(), child:GetTop()
        local offset = state.offset
        if offset == nil then offset = view:GetVerticalScroll() end
        if not scale or not childScale or not NS.Number(top) or not NS.Number(bottom)
            or not NS.Number(childTop) or not NS.Number(offset) then return end
        local shift = (top + offset) * scale - childTop * childScale
        top, bottom = top * scale, bottom * scale
        area = {top=top, bottom=bottom, shift=shift}
        areas[view] = area
    end
    return area.bottom, area.top, area.shift
end

-- The host can reuse a title at the exact same point before the next place.
-- Its pooled title's entry and slot list are extra identity checks when present.
local function matches(slot)
    local row = slot.row
    if not row then return true end
    local entry = row.entry
    if not NS.Readable(entry) then return false end
    if entry ~= nil or slot.titled then
        if not object(entry) or not NS.Integer(entry.questId) or entry.questId ~= slot.id
            or not NS.Readable(row.isTitle) or row.isTitle ~= true then return false end
    end
    if slot.provider then
        local list = object(row.want) and row.want.slots
        if not object(list) or not NS.Integer(list.questId) or list.questId ~= slot.id
            or not object(list.frames) or not object(list.providers) then return false end
        local index = slot.column
        local frame, provider = list.frames[index], list.providers[index]
        return object(frame) and frame == slot.frame and object(provider) and provider == slot.provider
    end
    return true
end

local function measure(state, slot, areas)
    local frame = slot.frame
    if not NS.Integer(slot.id) or parent(slot.row) ~= slot.child or parent(slot.child) ~= slot.view then return end
    if not visible(frame) or parent(frame) ~= slot.row or not matches(slot)
        or not state.ctx.HasTarget(slot.id, false) then return end
    local left, top = frame:GetLeft(), frame:GetTop()
    local w, h = slot.width, slot.height
    if callable(frame.GetWidth) then w = frame:GetWidth() end
    if callable(frame.GetHeight) then h = frame:GetHeight() end
    local scale = NS.Scale(frame)
    if not scale or not NS.Number(left) or not NS.Number(top) or not NS.Number(w) or not NS.Number(h) then return end
    local x, y, size = (left + w/2)*scale, (top - h/2)*scale, math.min(w,h)*scale
    local bottom, top, shift = bounds(state, slot, areas)
    if not bottom then return end
    y = y + shift
    if not NS.InBounds(x,y,size) or size < 8 or size > 64
        or y - size/2 < bottom - 0.001 or y + size/2 > top + 0.001 then return end
    local level, strata = frame:GetFrameLevel(), frame:GetFrameStrata()
    if not NS.Integer(level,0,10000) or not NS.Readable(strata) or type(strata) ~= "string" then return end
    return {rowId=slot.key, questID=slot.id, x=x, y=y, size=size, level=level, strata=strata}
end

function Tracker.GetRows()
    local state, rows = active, {}
    if not live(state) then return rows end
    local areas, current = {}, {}
    state.current = nil
    for _, slot in ipairs(state.slots) do
        local ok, r = pcall(measure, state, slot, areas)
        if ok and r then
            rows[#rows+1] = r
            current[r.rowId] = {slot=slot, x=r.x, y=r.y, size=r.size, level=r.level, strata=r.strata}
            if #rows == 32 then break end
        end
    end
    if not live(state) then return {} end
    state.current = current
    return rows
end

function Tracker.IsCurrent(rowId, questID)
    local state = active
    if not live(state) or not state.current or not NS.Readable(rowId) or not NS.Integer(questID) then return false end
    local old = state.current[rowId]
    if not old or old.slot.id ~= questID or state.awaiting then return false end
    local ok, r = pcall(measure, state, old.slot, {})
    return ok and r ~= nil and live(state) and r.size == old.size and r.level == old.level
        and r.strata == old.strata and math.abs(r.x-old.x) < 0.001 and math.abs(r.y-old.y) < 0.001
end

local function bind(state, p, index)
    if not object(p) or not NS.Readable(p.kind) or p.kind ~= "quest" or not NS.Integer(p.questId)
        or not object(p.frame) or not NS.Number(p.x) or not NS.Number(p.y)
        or not NS.Number(p.scale) or p.scale <= 0 or not NS.Number(p.width) or p.width <= 0
        or not NS.Number(p.height) or p.height <= 0 then return end
    local row = parent(p.frame)
    local child = parent(row)
    local view = parent(child)
    local slot = {frame=p.frame, row=row, child=child, view=view, id=p.questId,
        width=p.width, height=p.height, key="omq:" .. index}
    if row then
        slot.titled = object(row.entry)
        local list = object(row.want) and row.want.slots
        if object(list) and object(list.frames) and object(list.providers) then
            for i, f in ipairs(list.frames) do
                if object(f) and f == p.frame then
                    slot.column, slot.provider = i, list.providers[i]
                    break
                end
            end
            if not object(slot.provider) then return end
        end
    end
    watch(state, p.frame)
    watch(state, row)
    watch(state, child)
    watch(state, view, "view")
    watch(state, parent(view), "holder")
    return slot
end

local function place(link, slots)
    local state = active
    if not live(state) or state.link ~= link or state.needsDraw then return end
    state.current, state.awaiting, state.slots, state.watching = nil, nil, {}, {}
    if object(slots) then
        for i = 1, 60 do
            local p = rawget(slots, i)
            if not NS.Readable(p) or p == nil then break end
            local ok, slot = pcall(bind, state, p, i)
            if ok and slot then state.slots[#state.slots+1] = slot end
        end
    end
    if #state.slots == 0 then stopDrag(state) end
    sync(state)
end

local function wants(link, row)
    local state = active
    if not live(state) or state.link ~= link or not object(row) or not NS.Readable(row.kind)
        or row.kind ~= "quest" or not NS.Integer(row.questId) then return false end
    -- fitHeight sets the scroll after every redraw, including unchanged
    -- layouts for which the host deliberately omits the next place call.
    state.needsDraw, state.awaiting = nil, true
    return state.ctx.HasTarget(row.questId, false) == true
end

function Tracker.OnEnable(ctx)
    if InCombatLockdown() or not callable(ctx.HasTarget) or not callable(ctx.SyncRows) then return false end
    local ok, public, api = pcall(probe)
    if not ok or not public then return false end
    local link = registrations[public]
    local reused = link ~= nil
    if not link then
        link = {}
        local accepted, result = pcall(api.RegisterIntegration, {
            id=addonName, label="Next!", providers={trackerButtons={
                width=16,
                wants=function(row) return wants(link, row) end,
                place=function(slots) place(link, slots) end,
            }},
        })
        if not accepted or not NS.Readable(result) or result ~= true then return false end
        registrations[public] = link
    end
    local state = {public=public, api=api, link=link, ctx=ctx, slots={}, watching={}, needsDraw=reused}
    active = state
    if not pcall(api.NotifyChanged) then Tracker.OnDisable(); return false end
    watchScreen(state)
    return true
end

function Tracker.OnDisable()
    local state = active
    active = nil
    if not state then return end
    stopDrag(state)
    if driver then
        driver:UnregisterEvent("UI_SCALE_CHANGED")
        driver:UnregisterEvent("DISPLAY_SIZE_CHANGED")
        driver:SetScript("OnEvent", nil)
    end
    if not InCombatLockdown() then pcall(state.api.NotifyChanged) end
end

function Tracker.OnTargetsChanged()
    local state = active
    if not live(state) then return end
    state.current = nil
    state.api.NotifyChanged()
end

function Tracker.OnCombatStart()
    if not active then return end
    stopDrag(active)
    active.combat, active.slots, active.watching, active.current = true, {}, {}, nil
    active.needsDraw = true
end

function Tracker.OnCombatEnd()
    if not active or InCombatLockdown() then return end
    active.combat = nil
    Tracker.OnTargetsChanged()
end
