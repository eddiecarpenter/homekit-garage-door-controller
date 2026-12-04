# Firmware Design

## Toolchain

PlatformIO rather than the Arduino IDE: a real project structure, pinned
dependency versions, and it works under CLion if you would rather stay in a
JetBrains IDE.

```
platformio.ini          # board, framework, HomeSpan dependency
src/main.cpp            # HomeSpan init, accessory tree
src/GarageDoor.h / .cpp  # Service subclass and state machine
src/Config.h            # pin assignments and timing constants
```

## HomeKit mapping

One accessory in the `GarageDoorOpeners` category, carrying an
`AccessoryInformation` service and a `GarageDoorOpener` service.

| Characteristic | Values | Role |
|---|---|---|
| `CurrentDoorState` | 0 Open, 1 Closed, 2 Opening, 3 Closing, 4 Stopped | What we report from the sensors |
| `TargetDoorState` | 0 Open, 1 Closed | What HomeKit asks us for |
| `ObstructionDetected` | bool | Inferred — see below |

Declaring the correct category matters: it is what makes the Home app render a
garage door rather than a toggle, and what makes Siri demand confirmation
before acting.

## The central problem: the opener is a toggle

The opener has one input — a momentary contact — and its behaviour depends
entirely on what the door is currently doing:

| Door state | One pulse does |
|---|---|
| Fully closed | Opens |
| Fully open | Closes |
| Moving | Stops |
| Stopped mid-travel | Reverses from where it stopped |

So the firmware cannot command "close". It can only say "do the next thing",
and must work out whether that next thing is what HomeKit asked for.

From fully open or fully closed this is unambiguous and always correct. From a
stopped mid-travel position it is not: a single pulse reverses, and which
direction that is depends on which way the door was travelling when it stopped
— information that is unavailable if a handheld remote or the wall button was
responsible.

**Decision: do not be clever.** From `STOPPED`, pulse once and report whatever
the sensors subsequently show. Attempting to predict direction leads to
multi-pulse sequences that can leave the door somewhere worse than where it
started. In practice the door is almost always fully open or fully closed, so
this edge case is rare and a wrong guess is more harmful than an honest one.

## Sensor interpretation

| `closedSw` | `openSw` | Meaning |
|---|---|---|
| true | false | Door fully closed |
| false | true | Door fully open |
| false | false | Somewhere in between — moving or stopped |
| true | true | Impossible — sensor or wiring fault |

Both sensors read the trolley's position on the rail. The trolley stays bolted
to the door arm even when the emergency release decouples it from the chain, so
this tracks the door in every normal mode, manual operation included.

Both-true is a fault condition. Report the last known good state, flag it in
the web log, and refuse to pulse until it clears. A controller that acts on
contradictory sensor data is worse than one that refuses to act.

### Reporting a partially open door

Two switches tell us the door is not at either limit. They cannot tell us how
far open it is — and neither can HomeKit, whose `CurrentDoorState` is an enum
with no position value. So the question is only which enum value an idle
mid-travel door should report.

**Decision: report `OPEN`, not `STOPPED`. `STOPPED` is never used at all.**

`STOPPED` is more literally truthful, but it breaks the automation that matters
most. An alert built on "garage door is Open for 20 minutes" will not fire for
a door reporting `STOPPED` — so a door left half up overnight, exactly the case
the alert exists for, would be missed in silence.

So the rule is absolute: **anything that is not fully closed reports as
`OPEN`**, including a door stalled halfway after a travel timeout. The nuance
goes to the web log instead, where it is visible without being load-bearing.

## State machine

```
                 ┌──────────┐  pulse   ┌──────────┐  openSw  ┌──────────┐
                 │  CLOSED  │─────────►│ OPENING  │─────────►│   OPEN   │
                 └──────────┘          └──────────┘          └──────────┘
                      ▲                     │                     │
                      │ closedSw            │ timeout             │ pulse
                      │                     ▼                     ▼
                 ┌──────────┐          ┌──────────┐          ┌──────────┐
                 │ CLOSING  │◄─────────│ STOPPED  │          │ CLOSING  │
                 └──────────┘  pulse   └──────────┘          └──────────┘
```

### Transitions

**On boot.** Read both sensors after debounce settles, before arming the relay
output. `closedSw` gives `CLOSED`, `openSw` gives `OPEN`, neither gives
`STOPPED`. Set `TargetDoorState` to match so HomeKit does not immediately
think a command is outstanding.

**On HomeKit writing `TargetDoorState`.** If the target already matches the
current state, do nothing — HomeKit re-writes the same value more often than
you would expect. Otherwise pulse the relay, move to `OPENING` or `CLOSING`,
and start the travel timer.

**On sensor change while moving.** Reaching the expected sensor completes the
transition: report `OPEN` or `CLOSED`, stop the timer, clear any obstruction
flag.

**On travel timeout.** The expected sensor did not arrive within
`TRAVEL_TIMEOUT_MS`. Report what the sensors actually say — anything that is
not fully closed is reported as `OPEN`, never `STOPPED`, so that "garage left
open" automations still fire. If the door was moving under a command and has not
reached the limit it was heading for, also set `ObstructionDetected`.

**On external operation.** This one is easy to forget and important. If a
sensor changes while we are idle and issued no pulse, somebody used the wall
button, a handheld remote or the Bluetooth unit. Detect it and follow along:
`closedSw` going false while idle means the door is opening, so report
`OPENING` and set the target to `OPEN`. Without this, the Home app silently
drifts out of step with reality.

### Obstruction detection

There is no current sensor and no obstruction output from the opener, so this
is inferred: a door told to move that has not reached the limit it was heading
for within `TRAVEL_TIMEOUT_MS` was interrupted by something. Clear the flag on
the next successful arrival at either limit.

Testing arrival needs the limit switches directly, not `sensedState()` — that
reports anything not fully closed as `OPEN`, so a door stopped mid-travel and a
door standing fully open are indistinguishable to it.

**This opener does not fully reverse.** On hitting an obstacle it stops, backs
off roughly 10 cm, and stops again — so the door comes to rest mid-travel with
neither limit switch active. A narrower test for "has returned to the open
limit" would never fire on this hardware. Do not simplify it back to one.

Both directions count. A door told to open that never arrives is in as much
trouble as one that failed to close, and the `GarageDoorOpener` service has no
separate fault characteristic — `ObstructionDetected` is the only error signal
it offers, so it carries both.

It will produce false positives. Someone stopping the door deliberately with the
wall button looks exactly like an obstruction from here, because the only
evidence either way is that the door did not arrive. `TRAVEL_TIMEOUT_MS` is set
to 45 s to keep those rare; measuring the real travel time would let it come
down, and with it the delay before a genuine obstruction is reported.

It is a heuristic, not a measurement. It will catch the common case — someone
left a bin under the door — and will not catch everything.

## Timing constants

| Constant | Value | Reasoning |
|---|---|---|
| `PULSE_MS` | 500 | Comfortably longer than a human press. Reduce to 250 if the opener double-triggers |
| `MIN_PULSE_INTERVAL_MS` | 1000 | Refuse pulses closer than this, so a stuck automation cannot machine-gun the opener |
| `DEBOUNCE_MS` | 50 | Microswitch contacts bounce, and they chatter as the door settles. Measured holding cleanly on real hardware 2026-11-21 — presses of 1.9 to 5.5 s gave single clean transitions |
| `TRAVEL_TIMEOUT_MS` | 45000 | Generous against a typical 12-20 s travel. Tune once measured. This table said 30000 until 2026-11-28; `src/Config.h` has always been the authority |

## Safety

**The opener cannot be triggered on boot or brownout.** The 10 k hardware
pull-down is the primary defence, holding Q1's base low while the GPIO is
high-impedance during reset. Since 2026-11-28 it sits base-to-emitter rather
than on the GPIO node, which removes one way for the base to end up floating -
see [circuit design](circuit.md#opener-drive). Firmware then **drives the pin low as its very first action** in the
`GarageDoor` constructor, before reading sensors or starting HomeSpan — an
actively driven low is stronger than a pull-down, so the sooner it takes over
the better.

(An earlier draft of this document said to leave the pin unconfigured until
after init. That was wrong: it leaves the line dependent on the pull-down for
longer than necessary.)

**Rate limiting.** `MIN_PULSE_INTERVAL_MS` protects the opener from a runaway
automation or a HomeKit retry storm.

**No pre-close warning.** Commercial openers beep before closing on a remote
command, because closing a door with nobody watching is a genuine hazard. This
build has no buzzer, so a HomeKit-initiated close happens silently. The
opener's own photo-eyes remain the safety mechanism. Worth revisiting if you
later add automations that close the door without you asking.

**Do not touch the photo-eyes.** The opener's safety reversing sensors stay
exactly as they are. This controller is a second wall button, nothing more.

**Fault states fail closed.** On contradictory sensors, refuse to pulse.

## Skeleton

Shape only — check against the current HomeSpan docs before relying on the API.

```cpp
struct GarageDoor : Service::GarageDoorOpener {
  Characteristic::CurrentDoorState    current{CLOSED};
  Characteristic::TargetDoorState     target{CLOSED};
  Characteristic::ObstructionDetected obstruction{false};

  boolean update() override {
    // HomeKit wrote TargetDoorState
    if (target.getNewVal() == current.getVal()) return true;  // no-op
    if (!canPulse()) return false;                            // rate limited
    pulse();
    return true;
  }

  void loop() override {
    readSensors();        // debounced
    detectExternalOp();   // sensors moved without us asking
    checkTravelTimeout();
    publishState();       // only on change
  }
};
```

`update()` is the inbound path — HomeKit telling us to do something.
`loop()` is the outbound path — observing reality and reporting it back.
Everything else is the state machine between them.

## Verification

What has actually run on hardware, as distinct from what compiles. The
difference matters more than usual here, because this opens a door.

### Verified 2026-11-05

Breadboard, with an LED standing in for the relay and jumpers standing in for
the limit switches.

| Behaviour | How it was shown |
|---|---|
| `update()` inbound path | Tile tapped in the Home app; `commanded open` / `commanded close` logged |
| `settle()` outbound path | Limit closed; `arrived open` / `arrived closed` logged and the tile followed |
| External operation | Limit left while idle; `external operation detected` logged |
| Debouncing | Jumpers worked repeatedly with no spurious transitions |
| Travel timeout | Close commanded, limits left alone, verdict at 45 s |
| Obstruction inference | Same run — `ObstructionDetected` set, and rendered in the Home app |
| Obstruction clears | Next arrival at a limit cleared it, 56 s later |
| Sensor fault and recovery | Both limits briefly active; refused to act, then cleared itself |
| Travel progress log | Lines at exactly 10, 20, 30 and 40 s |
| Control button | 3 s hold entered command mode; option 2 executed a restart |
| Wi-Fi, NTP, web log | Connected, clock correct in NZDT, log served over HTTP |
| HomeKit pairing | Paired from an iPhone; survived reboots and reflashes |

One gotcha worth recording: re-pairing after removing the accessory failed with
an out-of-sequence error until `H` was run. The controller had cached keys for
the old Device ID and was attempting pair-verify instead of pair-setup. `H`
regenerates the Device ID and keeps the Wi-Fi credentials.

### Verified 2026-11-06 — relay bench test (superseded hardware)

**The relay is gone as of 2026-11-28** and Q1 now switches the opener directly,
so this run tested a drive stage that no longer exists. It is kept because what
it actually proved — the firmware's pulse timing, rate limit and reset
behaviour — is unchanged, and because the reset test is the one that has to be
repeated against the transistor before the opener is connected.

CW-025 opto-isolated module, jumper on high-level trigger, 10 k pull-down on
`IN`, opener terminals disconnected, meter across `COM` and `NO`.

| Behaviour | Result |
|---|---|
| Contacts at rest | Open |
| Contacts through repeated resets | Stayed open |
| Timed pulse (`p`) | Contacts closed for `PULSE_MS`, then released |
| Contact polarity | Continuity only while the output is driven — `NO`, not `NC` |
| Tile tap to contact closure | Full chain: Home app, HAP, `update()`, 500 ms pulse, relay click |
| `canPulse()` rate limit | Two commands arrived in the same second; the second was refused |

The reset test is the one that justifies the whole arrangement: it proves a
reboot, a brownout or a reflash cannot operate the opener. Until it was run,
the claim that the 10 k pull-down holds `IN` down through the boot window was
only an argument on paper.

### Not yet exercised

| Behaviour | Why it matters | What it needs |
|---|---|---|
| Opening-direction timeout | Same condition as closing with a different value, but has never run | An open command left to time out |
| Boot-time sensor fault | Decides whether a shorted wire is trusted at power-on | Both limits active while the board boots |
| Real travel time | Sets how long before an obstruction is reported | Measuring the installed door |
