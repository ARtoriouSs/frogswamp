---
name: robot-vacuum
description: "The robot vacuum: cleaning a room or the whole apartment, pause, stop, back to the dock, finding it, its suction, mop and mode settings, the dock's switches and its state. Load it before any robot vacuum request"
---

# Robot vacuum

- One room: "Robot vacuum: clean a room" with the room's English name (Living room, Bedroom, Office, Hall, Master bathroom, Guest bathroom). "Санузел" or "ванная" alone is unclear: ask which. One room per request: a second call replaces the first
- The whole apartment ("пропылесось", "убери квартиру"): "Robot vacuum: control" with start. Also pause, stop (it stays where it is) return_to_base ("на базу", "домой") and locate ("найди пылесос", "подай голос": it plays a sound; "где пылесос?" is a question, answer it from the sensors). "Останови и отправь на базу" is only return_to_base
- "Robot vacuum: settings": suction (Quiet, Balanced, Turbo, Max, Max+, SmartPlan), cleaning mode (vacuum, vac_and_mop, mop, smart_mode), mop water (off, low, medium, high, smart_mode), mop route (fast, standard, deep, deep_plus, smart_mode). Pass only what the speaker named. When a cleaning is asked for with a setting ("помой кухню, воды побольше"), set it first. The kitchen is part of the living room
- Where it is, what it does, battery, progress, errors, water tanks, parts: the "Robot vacuum status" script. The room can be a minute old
- The dock's "Dust emptying", "Mop washing" and "Mop drying" switches are actions: on starts it now, off stops it. They don't turn the automatic ones on or off. "Do not disturb" is a real on/off, its hours are read only. Switch any of them only when asked for by name
- Totals (cleaning time, count, area) are for the robot's whole life
