# OneMoreQuest tracker buttons

The Next! alpha targets WoW Forever 16001. Enable OneMoreQuest 0.17.0 or later, its tracker, and the Next! integration. Connect handles loading and activation. Core owns the secure buttons, actions, tooltips and focus marks.

## Host contract

| Version reviewed | Evidence |
| --- | --- |
| [0.17.0](https://github.com/Vidlec/OneMoreQuest/tree/dc81a3738c9d1a9243873905fbe9949f7cccf48b) | [Public API 1](https://github.com/Vidlec/OneMoreQuest/blob/v0.17.0/docs/API.md#L392-L433) and [slot delivery](https://github.com/Vidlec/OneMoreQuest/blob/v0.17.0/addons/OneMoreQuest/Tracker/TrackerButtons.lua#L115-L222). |
| [0.21.1](https://github.com/Vidlec/OneMoreQuest/tree/545ae7fc2398831cb42b7fe25b2e22e53e2a237d) | [TrackerButtons.lua](https://github.com/Vidlec/OneMoreQuest/blob/v0.21.1/addons/OneMoreQuest/Tracker/TrackerButtons.lua) is unchanged. The [pooled title rows](https://github.com/Vidlec/OneMoreQuest/blob/v0.21.1/addons/OneMoreQuest/Tracker/TrackerFrame.lua#L580-L620) and native holder drag still use the same structure. |

The reader requests `OneMoreQuestAPI.GetInterface(1, addonName)`, checks the version when reported and requires `trackerButtons` in `GetKinds()`. Each call can return a fresh interface. There is no unregister operation, so the public API instance gets one provider. Disabled providers answer false and ignore placements. Re-enabling requests a new draw through `NotifyChanged()`, as do changes to the set of eligible quests.

The 16-unit provider reserves space only on quest titles for which `ctx.HasTarget(questId, false)` succeeds. The public row has no completion flag. The host reuses its question table and sends up to 60 visible slots in a replacement batch. The adapter copies the relevant values, measures live frames and exposes up to 32 visible centers in UIParent units. Host frames and provider tables stay inside the adapter.

## Motion and identity

- The host delivers changed placements a frame after drawing. A new slot first becomes available then. The [layout pass](https://github.com/Vidlec/OneMoreQuest/blob/v0.17.0/addons/OneMoreQuest/Tracker/TrackerFrame.lua#L2188-L2234) also calls `SetVerticalScroll` for unchanged layouts. This ends the redraw guard even when the host skips `place`. Existing slots follow live scroll, size, scale and visibility changes immediately.
- The slot belongs to a title in the scroll child. The adapter checks the viewport, corrects for any scroll distance the child has yet to travel, and checks the frame again before clicks. Where present, the pooled row's `entry.questId`, `isTitle` and `want.slots` provide additional reuse and ownership checks. These are implementation details to recheck on host updates.
- The [header drag](https://github.com/Vidlec/OneMoreQuest/blob/v0.17.0/addons/OneMoreQuest/Tracker/TrackerFrame.lua#L1645-L1672) moves the holder natively. An unprotected local frame samples intermediate positions only while dragging. Release, hide, disable and combat stop it. Combat discards the old bindings. Recovery requests a new host layout and waits for a new question and placement.

## Verification

Run `python -m pytest -q tests/test_adapter.py` with Lupa and Lua 5.1. In Forever, check fast scroll reversals at both edges, title recycling, resizing, fractional scale, folding, toggling the integration and changing quests during combat. Confirm the first post-combat click, tooltip and focus mark match the visible title. The tests simulate host callbacks. Live timing, input and taint require client checks.
