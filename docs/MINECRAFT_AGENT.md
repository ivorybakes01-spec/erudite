# Minecraft agent bridge

The Fabric telemetry adapter sends one JSON snapshot per POST to the local
Eru receiver. The bridge is deliberately loopback-only and preserves the full
original payload in SQLite before deriving event summaries.

## Start the receiver

From the repository root:

```bash
.venv/bin/python -m eru.runtime.minecraft_agent
```

The default receiver is:

```text
http://127.0.0.1:25580/
```

The mod should send an HTTP POST with a JSON body. The bridge also accepts
`/snapshot`. A successful payload receives HTTP 204. Invalid JSON, invalid
coordinates, oversized requests, and unexpected types receive an HTTP error.
The server refuses non-loopback bind addresses.

If the mod uses a different transport (for example raw TCP or UDP rather than
HTTP POST), this receiver is not the matching transport and the mod adapter
must be adjusted. The receiver does not silently guess a protocol.

## What Eru records

The bridge validates the fields needed for event comparison while retaining
the entire original JSON object—including inventory, block state strings,
entity UUIDs, screen data, chat, and fields added by later mod versions—in
`data/minecraft_agent.sqlite`.

Each new sample is compared with the previous sample:

- Player position, view direction, health, hunger, armor, air, XP, dimension,
  biome, light, time, selected slot, inventory, and effects.
- Block IDs and state strings at coordinates present in both samples.
- Entity positions for UUIDs present in both samples.
- Chat entries appended since the prior sample.

The block/entity arrays are visibility samples, not complete world maps.
A block or entity entering/leaving the sample is recorded as a visibility
change, not as proof that a block was placed, a mob died, or an entity despawned.
A changed block is reported only when the same coordinate is present in both
consecutive samples and its ID/state differs.

## Attribution rules

- A player-state change observed while an Eru action is active is labelled
  `ERU_ACTION_CORRELATED` and carries that action ID, unless a distinct
  non-Eru keypress is detected during the same action; then it is labelled
  `MIXED_OR_EXTERNAL_INPUT`. These are attribution clues, not proof of
  causation. Simultaneous physical and synthetic presses of the exact same key
  cannot be distinguished reliably by the OS-level listener.
- A player-state change with no active Eru action is labelled
  `OUTSIDE_ERU_ACTION`.
- Block/entity changes are `WORLD_CHANGE_UNATTRIBUTED`; the snapshot alone
  cannot establish who or what caused them.
- New chat is labelled `EXTERNAL_MESSAGE`.
- Changes caused only by an object entering/leaving the mod's sampled view are
  labelled `VISIBILITY_WINDOW`.

The first snapshot is a baseline and does not generate change claims.

Action attempts are separately recorded with their action ID, requested keys,
duration, reason, expected planner effects, start/end times, and status.
`COMPLETED_INPUT` means the
keyboard input finished; it does **not** mean Minecraft accepted the input or
that the intended world effect occurred. The next snapshots are the evidence
used to assess whether an expected change followed.

## Keyboard safety

Keyboard injection is disabled by default. The observation receiver does not
need `pynput`.

For local keyboard-control development on Linux Mint/X11, install the
optional Python dependency and the window-focus utility:

```bash
.venv/bin/pip install -r requirements-minecraft.txt
sudo apt install xdotool
```

The controller checks that the focused window title contains "Minecraft"
before sending keys and keeps checking while keys are held. If focus changes,
it triggers the emergency stop. If `xdotool` is missing or the focused window
cannot be verified, it refuses to send input.

Then start with:

```bash
.venv/bin/python -m eru.runtime.minecraft_agent --enable-actions
```

The controller accepts only the small allowlist `W A S D SPACE SHIFT E 1-9`.
Each key hold is limited to one second, only one action can run at once, and
all held keys are released in a `finally` path. Press **F8** for an independent
emergency stop. **Ctrl+C** in the terminal also shuts the bridge down and
releases held keys. An emergency stop is latched for that process; restart
Eru to re-arm it.

The `MinecraftPlanExecutor` accepts an existing Eru `PlanResult` plus explicit
action-name-to-key bindings. It executes **only the first plan step**. The
caller must wait for a fresh Minecraft snapshot, assess the observed result,
and replan before any next step; it never blindly runs a multi-step plan.

## Integrated reasoning console

A new session adapter connects the actual Fabric payload to Eru's existing
`TripleReasoner` and least-cost planner:

```bash
.venv/bin/python -m eru.runtime.minecraft_reasoning
```

This starts the loopback receiver and an interactive terminal console. Every
received sample becomes direct `OBSERVATION` evidence in a unique
world/dimension/sample context. The console exposes:

- `status` — latest player position, biome, and visible object counts.
- `action NAME (PRECONDITION) => (EFFECT) [DELETE (OLD_FACT)]` — register an
  explicit planning action schema.
- `bind ACTION key[,key] seconds` — register a guarded keyboard mapping.
- `goal (SUBJECT PREDICATE OBJECT)` — ask Eru to plan for a grounded CBit goal.
- `explain` — inspect the plan, costs, effects, and search count.
- `execute` — separately approve and execute only the first step.
- `assess` — compare the expected effects with the next telemetry sample.
- `quit` — stop the bridge and release held keys.

The console is read-only by default. Keyboard execution requires starting with
`--enable-actions`, a valid Minecraft-focused window, and typing `YES` for
each execution. F8 and Ctrl+C remain available as emergency stops.

A planning schema is an explicit model, not a discovered game mechanic. For
example, a deliberately simple one-block movement model can be registered with:

```text
action STEP_EAST (MINECRAFT_PLAYER PLAYER_AT MC_POS_XP0_YP64_ZP0) => (MINECRAFT_PLAYER PLAYER_AT MC_POS_XP1_YP64_ZP0) DELETE (MINECRAFT_PLAYER PLAYER_AT MC_POS_XP0_YP64_ZP0)
bind STEP_EAST d 0.15
goal (MINECRAFT_PLAYER PLAYER_AT MC_POS_XP1_YP64_ZP0)
```

That example only demonstrates the planner interface. It does not check for
walls, hazards, movement speed, or whether the player is facing the intended
direction. Do not enable its keyboard binding as a general navigation policy.

Planning uses only the latest sample's context, so old player positions do not
remain current facts when a new sample arrives. Observations carry explicit
source IDs and `EvidenceOrigin.OBSERVATION`; they are not promoted to timeless
truth. A plan is a proposal based on the registered action schemas, not proof
that the action is possible in the live world. The first-step execution guard
and next-sample assessment are mandatory.

The integrated planner is intentionally not an autonomous Minecraft player
yet. It does not invent action schemas, discover all game mechanics, or choose
its own long-term goals. An operator must define the available actions and
goal. It is now a working telemetry-to-evidence-to-plan-to-approved-input
path, ready for local-world validation and iterative expansion.

Use this only in a local test world initially. Do not enable keyboard control
on a public server until the action policy and its stop behavior have been
tested.

## Current implementation boundary

This milestone supplies the live HTTP receiver, full-snapshot archive,
change/event tracker, attribution labels, and guarded keyboard controller.
It does not yet autonomously choose goals or invoke Eru's planner. The existing
Eru planner is proposal-only; the remaining reasoning integration must convert
supported Minecraft observations into attributed evidence, supply an explicit
goal, and invoke that planner. The plan-to-keyboard adapter is present, but no
plan is generated automatically yet. No action is inferred from a raw snapshot
and no keyboard input is generated merely because telemetry arrived.
