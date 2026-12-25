"""Exercise the OneMoreQuest tracker in Lua 5.1 with synchronous host and Connect callbacks."""
from pathlib import Path

import pytest
from lupa.lua51 import LuaRuntime


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def lua():
    runtime = LuaRuntime(unpack_returned_tuples=True)
    runtime.execute("""
        NS = {}
        setmetatable(_G, {__index=function(_, key) error("early lookup " .. key) end})
    """)
    for path in ("Common.lua", "Adapter.lua"):
        runtime.execute((ROOT / path).read_text(encoding="utf-8"), "NextOneMoreQuest", runtime.globals().NS)
    runtime.execute("""
        setmetatable(_G, nil)
        T, secret, combat, held = NS.Tracker, {}, false, true
        function issecretvalue(v) return rawequal(v, secret) end
        function InCombatLockdown() return combat end
        function IsMouseButtonDown() return held end
        function GetBuildInfo() return "1.60.1", "", "", 16001 end
        function hooksecurefunc(f, name, fn)
            local old = assert(f[name])
            f[name] = function(...) old(...); fn(...) end
        end
        timers = {}
        C_Timer = {After=function(_, fn) timers[#timers+1] = fn end}
        function flush()
            local run = timers
            timers = {}
            for _, fn in ipairs(run) do fn() end
        end
        local methods = {}
        function frame(parent)
            return setmetatable({parent=parent, shown=true, hooks={}, level=8, scale=1,
                x=200, y=300, w=16, h=20}, {__index=methods})
        end
        function methods:GetParent() return self.parent end
        function methods:IsVisible()
            if self.shown ~= true then return self.shown end
            return self.parent == nil or self.parent:IsVisible()
        end
        function methods:GetEffectiveScale() return self.scale end
        function methods:GetWidth() return self.w end
        function methods:GetHeight() return self.h end
        function methods:GetCenter() return self.x, self.y end
        function methods:GetLeft() return self.x - self.w/2 end
        function methods:GetTop() return self.y + self.h/2 end
        function methods:GetBottom() return self.y - self.h/2 end
        function methods:GetFrameLevel() return self.level end
        function methods:GetFrameStrata() return "HIGH" end
        function methods:HookScript(event, fn)
            assert(not self.hooks[event], "duplicated hook")
            self.hooks[event] = fn
        end
        function methods:emit(event, ...)
            if self.hooks[event] then self.hooks[event](self, ...) end
        end
        function methods:SetPoint(x,y) self.x,self.y=x,y end
        function methods:SetScale(n) self.scale=n end
        function methods:StartMoving() end
        function methods:StopMovingOrSizing() end
        function CreateFrame(kind, name, parent, template)
            assert(kind == "Frame" and not template)
            driver = {RegisterEvent=function() end, UnregisterEvent=function() end,
                SetScript=function(self,k,fn) self[k]=fn end}
            return driver
        end
        UIParent = frame()
        UIParent.scale, UIParent.w, UIParent.h = 1.25, 800, 600
        holder = frame(UIParent)
        view = frame(holder)
        view.h, view.offset = 100, 0
        content = frame(view)
        content.h, content.y = 400, 150
        function view:GetScrollChild() return content end
        function view:GetVerticalScroll() return self.offset end
        function view:SetVerticalScroll(n)
            self.offset = n
            self:emit("OnVerticalScroll", n)
        end
        eligible, syncs, rows = {[17]=true, [18]=true}, 0, {}
        ctx = {HasTarget=function(id, turnIn)
            assert(type(turnIn) == "boolean")
            return eligible[id] == true and not turnIn
        end, SyncRows=function()
            assert(not combat)
            syncs = syncs + 1
            rows = T.GetRows()
        end}
        function enable()
            assert(T.IsAvailable() == true)
            assert(T.OnEnable(ctx) == true)
        end
        row = frame(content)
        slot = frame(row)
        row.entry, row.isTitle = {questId=17}, true
        notified, registrations = 0, 0
        version = "0.17.0"
        api = {
            GetKinds=function() return {"tracker","trackerButtons"} end,
            GetVersion=function() return version end,
            RegisterIntegration=function(info)
                assert(info.id=="NextOneMoreQuest" and info.label=="Next!")
                registrations = registrations + 1
                provider = info.providers.trackerButtons
                return true
            end,
            NotifyChanged=function() notified = notified + 1 end,
        }
        function host()
            return {GetInterface=function(v, caller)
                assert(v==1 and caller=="NextOneMoreQuest")
                return api
            end}
        end
        OneMoreQuestAPI = host()
        function placement(id, f)
            return {kind="quest",questId=id,frame=f,x=f:GetLeft(),y=f:GetTop(),
                width=f.w,height=f.h,scale=f.scale/UIParent.scale}
        end
        function publish(id)
            row.entry.questId = id
            assert(provider.wants({kind="quest",questId=id}))
            placed = placement(id,slot)
            provider.place({placed})
        end
    """)
    return runtime


@pytest.mark.parametrize("change", [
    "api.GetKinds = error", "api.GetKinds = function() return {'tracker'} end",
    "api.NotifyChanged = nil", "api.RegisterIntegration = nil", "secret = api",
    "secret = 'trackerButtons'", "version = '0.16.9'", "secret = version",
    "OneMoreQuestAPI.GetInterface = error", "OneMoreQuestAPI = nil", "secret = api.GetVersion",
    "api.GetVersion = nil; C_AddOns = {GetAddOnMetadata=function() return '0.16.0' end}",
])
def test_unavailable_or_incompatible_host_is_inert(lua, change):
    lua.execute(change)
    lua.execute("assert(T.IsAvailable() == false and T.OnEnable(ctx) == false and registrations == 0)")


def test_late_load_scoped_registration_and_newly_eligible_quests(lua):
    lua.execute("""
        OneMoreQuestAPI = nil
        assert(T.IsAvailable() == false and #T.GetRows() == 0)
        OneMoreQuestAPI, version = host(), "0.21.1"
        enable()
        assert(registrations == 1 and provider.width == 16)
        assert(provider.wants({kind="line",questId=17}) == false)
        assert(provider.wants({kind="quest",questId=secret}) == false)
        assert(provider.wants({kind="quest",questId=99}) == false)
        eligible[99] = true
        local n = notified
        T.OnTargetsChanged()
        assert(notified > n and provider.wants({kind="quest",questId=99}) == true)
        publish(17)
        placed.questId, placed.frame = 99, nil
    """)
    rows = lua.eval("T.GetRows()")
    assert set(rows) == {1}
    assert dict(rows[1]) == dict(rowId=rows[1].rowId, questID=17, x=160, y=240,
                                 size=12.8, level=8, strata="HIGH")


def test_same_position_recycle_and_redraw_without_changed_signature(lua):
    lua.execute("""
        enable(); publish(17)
        local id = rows[1].rowId
        assert(provider.wants({kind="quest",questId=17}))
        assert(T.IsCurrent(id,17) == false)
        view:SetVerticalScroll(0) -- fitHeight after drawing, no new place for unchanged slots
        assert(T.IsCurrent(id,17) == true)
        row.entry.questId = 18
        assert(T.IsCurrent(id,17) == false)
        view:SetVerticalScroll(0)
        assert(#rows == 0)
        publish(18)
        assert(rows[1].questID == 18 and not T.IsCurrent(id,17))
        row.isTitle = nil
        assert(T.IsCurrent(rows[1].rowId,18) == false)
        provider.place({})
        assert(#rows == 0)
    """)


def test_one_registration_per_api_and_retired_callbacks(lua):
    lua.execute("""
        enable(); publish(17)
        holder:StartMoving()
        local tick, old = driver.OnUpdate, provider
        T.OnDisable()
        local n = syncs
        assert(not driver.OnUpdate and not old.wants({kind="quest",questId=17}))
        old.place({placed}); tick(); flush()
        assert(n == syncs and #T.GetRows() == 0)
        enable()
        assert(registrations == 1)
        publish(17)
        T.OnDisable()
        OneMoreQuestAPI = host()
        enable()
        assert(registrations == 2)
        n = syncs
        old.place({placed}); tick(); flush()
        assert(syncs == n and #T.GetRows() == 0)
        publish(18)
        assert(rows[1].questID == 18)
    """)


def test_combat_discards_placements_until_fresh_layout(lua):
    lua.execute("""
        enable(); publish(17)
        holder:StartMoving()
        local tick, id, n = driver.OnUpdate, rows[1].rowId, notified
        combat = true
        T.OnCombatStart()
        assert(not driver.OnUpdate)
        row.entry.questId = 18
        provider.place({placement(18,slot)})
        assert(#T.GetRows()==0 and not T.IsCurrent(id,17))
        combat = false
        T.OnCombatEnd()
        tick(); flush()
        assert(notified > n and #T.GetRows()==0)
        publish(18)
        assert(rows[1].questID == 18)
    """)


@pytest.mark.parametrize("bad", [
    "placed.x = secret", "placed.scale = 0", "placed.height = 0", "placed.width = 0/0",
    "placed.questId = -1", "placed.kind = 'line'", "placed.frame = secret",
])
def test_invalid_placement_replaces_old_data(lua, bad):
    lua.execute("enable(); publish(17)")
    lua.execute(bad)
    lua.execute("provider.place({placed}); assert(#rows == 0)")


def test_limits_the_sixty_slot_batch_and_drops_retired_frames(lua):
    lua.execute("""
        enable(); publish(17)
        local batch = {}
        for i=1,60 do
            eligible[i] = true
            batch[i] = placement(i, frame(frame(content)))
        end
        provider.place(batch)
        assert(#rows == 32)
        local seen = {}
        for i,r in ipairs(rows) do
            assert(not seen[r.rowId] and r.questID == i)
            seen[r.rowId] = true
        end
        local n = syncs
        slot:emit("OnShow")
        assert(syncs == n)
    """)


@pytest.mark.parametrize("result", ["return false", "error('failed')"])
def test_failed_registration_cannot_leave_live_callbacks(lua, result):
    lua.execute("api.RegisterIntegration = function(d) provider=d.providers.trackerButtons; " + result + " end")
    lua.execute("""
        assert(T.OnEnable(ctx)==false)
        provider.place({placement(17,slot)})
        assert(not provider.wants({kind="quest",questId=17}) and syncs == 0)
    """)


def test_scroll_before_and_after_child_motion_and_both_clip_edges(lua):
    lua.execute("""
        enable(); publish(17)
        view:SetVerticalScroll(20)
        assert(#rows == 1 and rows[1].y == 256)
        slot.y, content.y = 320, 170
        view:emit("OnVerticalScroll", 20)
        assert(rows[1].y == 256)
        view:SetVerticalScroll(43)
        assert(#rows == 0)
        view:SetVerticalScroll(8)
        assert(math.abs(rows[1].y - 246.4) < 0.001)
        slot.y = 277
        view:SetVerticalScroll(0)
        assert(#rows == 0)
        slot.y, content.y = 300, 150
        view:SetVerticalScroll(0)
        assert(rows[1].y == 240)
        flush(); flush()
        assert(rows[1].y == 240)
    """)


def test_native_drag_intermediate_positions_scale_hide_and_release(lua):
    lua.execute("""
        enable(); publish(17)
        local id = rows[1].rowId
        holder:StartMoving()
        local tick = assert(driver.OnUpdate)
        slot.x = 250
        tick()
        assert(rows[1].x == 200 and T.IsCurrent(id,17) == true)
        slot.x = 275
        tick()
        assert(rows[1].x == 220)
        holder:StopMovingOrSizing()
        assert(not driver.OnUpdate)
        slot.scale = 1.125
        holder:SetScale(1.125)
        assert(rows[1].x == 247.5 and rows[1].size == 14.4)
        slot.scale = 1
        holder:SetScale(1)
        holder:StartMoving()
        held = false
        driver.OnUpdate()
        assert(not driver.OnUpdate)
        held = true
        holder:StartMoving()
        holder.shown = false
        holder:emit("OnHide")
        assert(not driver.OnUpdate and #rows == 0)
        holder.shown = true
        holder:emit("OnShow")
        assert(#rows == 1)
        slot.shown = false
        slot:emit("OnHide")
        assert(#rows == 0 and T.IsCurrent(id,17) == false)
        slot.shown = true
        slot:emit("OnShow")
        assert(#rows == 1)
    """)


def test_fresh_descriptors_and_live_click_checks(lua):
    lua.execute("""
        enable(); publish(17)
        local id = rows[1].rowId
        local copy = T.GetRows()
        assert(copy ~= rows and copy[1] ~= rows[1])
        copy[1].x = 0
        assert(T.IsCurrent(id,17) == true and T.IsCurrent(id,18) == false)
        slot.x = 220
        assert(T.IsCurrent(id,17) == false)
        slot.x, slot.level = 200, 10
        assert(T.IsCurrent(id,17) == false)
        slot.level, slot.y = 8, 0
        assert(#T.GetRows() == 0)
        slot.y = 300
        assert(#T.GetRows() == 1)
        eligible[17] = nil
        assert(T.IsCurrent(id,17) == false and #T.GetRows() == 0)
    """)


@pytest.mark.parametrize("change", [
    "secret = slot", "secret = 17", "secret = slot.level", "secret = slot.scale",
    "secret = 'HIGH'", "slot.shown = secret", "slot.level = 0/0", "slot.scale = math.huge",
    "slot.GetEffectiveScale = error", "slot.x = 0/0", "slot.h = 0", "slot.x = 9999",
    "view.GetScrollChild = function() return frame(view) end",
])
def test_unreadable_malformed_or_detached_slot_fails_closed(lua, change):
    lua.execute("enable(); publish(17); id = rows[1].rowId")
    lua.execute(change)
    lua.execute("assert(T.IsCurrent(id,17) == false and #T.GetRows() == 0)")


def test_parent_scale_events_remeasure_and_do_not_outlive_activation(lua):
    lua.execute("""
        enable(); publish(17)
        local event = assert(driver.OnEvent)
        UIParent.scale = 1
        event(driver,"UI_SCALE_CHANGED")
        assert(rows[1].x==200 and rows[1].y==300 and rows[1].size==16)
        UIParent.w = 180
        event(driver,"DISPLAY_SIZE_CHANGED")
        assert(#rows==0)
        T.OnDisable()
        local n = syncs
        event(driver,"UI_SCALE_CHANGED")
        assert(n==syncs)
    """)


def test_changing_row_containers_invalidates_old_geometry(lua):
    lua.execute("""
        enable(); publish(17)
        row.parent = frame(UIParent)
        assert(not T.IsCurrent(rows[1].rowId,17) and #T.GetRows()==0)
    """)


def test_expired_batches_cannot_repopulate_a_new_activation_or_combat_epoch(lua):
    lua.execute("""
        enable(); publish(17)
        T.OnDisable()
        enable()
        provider.place({placed})
        assert(#T.GetRows()==0)
        publish(17)
        T.OnCombatStart()
        T.OnCombatEnd()
        provider.place({placed})
        assert(#T.GetRows()==0)
        publish(18)
        assert(rows[1].questID==18)
    """)


def test_slot_reassigned_to_another_provider_on_the_same_quest(lua):
    lua.execute("""
        row.want = {slots={questId=17, frames={slot}, providers={{}}}}
        enable(); publish(17)
        local id = rows[1].rowId
        row.want.slots.providers[1] = {}
        assert(not T.IsCurrent(id,17) and #T.GetRows()==0)
    """)
