#include "GarageDoor.h"

// ---- Switch -----------------------------------------------------------------

void GarageDoor::Switch::begin(int p) {
  pin = p;
  pinMode(pin, INPUT_PULLUP);
  // Let the line rise before reading it. Without this both switches read
  // LOW — "at limit" — and the door reports CLOSED on every boot. The
  // installed circuit is the slow case: R5/R6 (1k) charging C3/C4
  // (100 nF) is ~100 us per time constant, so allow several.
  delay(5);
  stable = raw = sample();
}

bool GarageDoor::Switch::sample() const {
  return digitalRead(pin) == (SWITCH_ACTIVE_LOW ? LOW : HIGH);
}

bool GarageDoor::Switch::poll(uint32_t now) {
  bool s = sample();
  if (s != raw) { raw = s; changedAt = now; return false; }
  if (s != stable && now - changedAt >= DEBOUNCE_MS) { stable = s; return true; }
  return false;
}

// ---- construction -----------------------------------------------------------

GarageDoor::GarageDoor() : Service::GarageDoorOpener() {
  // Drive the relay line inactive before anything else happens. The hardware
  // pull-down holds it through boot; this takes over the instant we run.
  pinMode(PIN_RELAY, OUTPUT);
  relayOff();

  closedSw.begin(PIN_SENSE_CLOSED);
  openSw.begin(PIN_SENSE_OPEN);

  // Both limits active is impossible for a real trolley, so it means a
  // shorted wire or a jammed switch. Start faulted rather than trusting a
  // reading we already know is wrong.
  fault = closedSw.stable && openSw.stable;

  uint8_t s = sensedState();
  current.setVal(s);
  target.setVal(s == CLOSED ? TARGET_CLOSED : TARGET_OPEN);
  // Braces are required: WEBLOG expands to a conditional statement, so a
  // braceless else here binds to the wrong if.
  if (fault) {
    WEBLOG("boot: SENSOR FAULT - both limits active, refusing to act");
  } else {
    WEBLOG("boot: door is %s", s == CLOSED ? "closed" : "not closed");
  }
}

// ---- inbound: HomeKit wrote TargetDoorState ---------------------------------

boolean GarageDoor::update() {
  if (!target.updated()) return true;

  uint8_t want = target.getNewVal();
  uint8_t cur  = current.getVal();

  if ((want == TARGET_CLOSED && cur == CLOSED) ||
      (want == TARGET_OPEN   && cur == OPEN)) {
    return true;                       // already there; HomeKit re-sends often
  }
  if (fault) {
    WEBLOG("refusing command: sensor fault");
    return false;
  }
  if (!canPulse()) {
    WEBLOG("refusing command: rate limited");
    return false;
  }

  pulse();
  current.setVal(want == TARGET_CLOSED ? CLOSING : OPENING);
  travelStart = lastProgressLog = millis();
  WEBLOG("commanded %s", want == TARGET_CLOSED ? "close" : "open");
  return true;
}

// ---- outbound: watch the door -----------------------------------------------

void GarageDoor::loop() {
  uint32_t now = millis();
  endPulse(now);
  bool a = closedSw.poll(now);
  bool b = openSw.poll(now);
  if (a || b) onSwitchChange(now);
  logTravelProgress(now);
  checkTravelTimeout(now);
}

// ---- relay ------------------------------------------------------------------

void GarageDoor::relayOn()  { digitalWrite(PIN_RELAY, RELAY_ACTIVE_HIGH ? HIGH : LOW); }
void GarageDoor::relayOff() { digitalWrite(PIN_RELAY, RELAY_ACTIVE_HIGH ? LOW : HIGH); }

bool GarageDoor::canPulse() const {
  if (pulseStart) return false;
  return lastPulse == 0 || millis() - lastPulse >= MIN_PULSE_INTERVAL_MS;
}

void GarageDoor::pulse() {
  relayOn();
  pulseStart = lastPulse = millis();
}

void GarageDoor::endPulse(uint32_t now) {
  if (pulseStart && now - pulseStart >= PULSE_MS) {
    relayOff();
    pulseStart = 0;
  }
}

// ---- state ------------------------------------------------------------------

uint8_t GarageDoor::sensedState() const {
  // A fault means we do not know where the door is. "Not closed" is the only
  // honest answer, and it is the one that makes notifications fire.
  if (closedSw.stable && openSw.stable) return OPEN;
  if (closedSw.stable) return CLOSED;
  return OPEN;
}

void GarageDoor::onSwitchChange(uint32_t now) {
  if (closedSw.stable && openSw.stable) {
    if (!fault) WEBLOG("SENSOR FAULT: both limits active — refusing to act");
    fault = true;
    return;
  }
  if (fault) { fault = false; WEBLOG("sensor fault cleared"); }

  if (closedSw.stable) {                 // arrived closed
    settle(CLOSED, TARGET_CLOSED, "closed");
    return;
  }
  if (openSw.stable) {                   // arrived open
    settle(OPEN, TARGET_OPEN, "open");
    return;
  }

  // A limit was just left, so the door is moving.
  uint8_t cur = current.getVal();
  if (cur == OPENING || cur == CLOSING) return;   // we asked for this

  // Nobody asked us — the wall button, a handheld remote or the old
  // Bluetooth unit. Follow along so HomeKit stays truthful.
  if (cur == CLOSED) { current.setVal(OPENING); target.setVal(TARGET_OPEN); }
  else               { current.setVal(CLOSING); target.setVal(TARGET_CLOSED); }
  travelStart = lastProgressLog = now;
  WEBLOG("external operation detected");
}

void GarageDoor::settle(uint8_t state, uint8_t tgt, const char *name) {
  current.setVal(state);
  target.setVal(tgt);
  travelStart = 0;
  if (obstruction.getVal()) obstruction.setVal(false);
  WEBLOG("arrived %s", name);
}

// A heartbeat while the door is moving, so a travel that ends in a timeout
// leaves a trail showing where it got to rather than 45 seconds of silence.
void GarageDoor::logTravelProgress(uint32_t now) {
  if (!travelStart) return;
  if (now - lastProgressLog < PROGRESS_LOG_MS) return;
  lastProgressLog = now;

  uint8_t cur = current.getVal();
  WEBLOG("%s, %us elapsed — closed=%d open=%d",
         cur == CLOSING ? "closing" : cur == OPENING ? "opening" : "travelling",
         (unsigned)((now - travelStart) / 1000),
         closedSw.stable, openSw.stable);
}

void GarageDoor::checkTravelTimeout(uint32_t now) {
  if (!travelStart || now - travelStart < TRAVEL_TIMEOUT_MS) return;
  travelStart = 0;

  uint8_t cur = current.getVal();
  uint8_t s   = sensedState();

  // Did the door reach the limit it was heading for? sensedState() cannot
  // answer this: it reports anything not fully closed as OPEN, so a door
  // stopped mid-travel and a door standing fully open look identical to it.
  // Only the limit switches themselves tell the two apart.
  bool arrived = (cur == CLOSING && closedSw.stable) ||
                 (cur == OPENING && openSw.stable);

  // Told to move, and it did not arrive. We cannot distinguish an obstruction
  // from a mechanical fault, and the GarageDoorOpener service has no
  // characteristic for the difference — ObstructionDetected is the only error
  // signal it offers, so it carries both, in either direction.
  //
  // Inferred, not measured: we have no obstruction sensor, only the door's
  // failure to arrive. A door stopped deliberately with the wall button will
  // report the same thing.
  if ((cur == CLOSING || cur == OPENING) && !arrived) {
    obstruction.setVal(true);
    current.setVal(s);
    target.setVal(s == CLOSED ? TARGET_CLOSED : TARGET_OPEN);
    WEBLOG("%s did not complete in %us — obstruction inferred (door is %s)",
           cur == CLOSING ? "close" : "open",
           (unsigned)(TRAVEL_TIMEOUT_MS / 1000),
           closedSw.stable ? "at the closed limit"
                           : openSw.stable ? "at the open limit"
                                           : "stopped mid-travel");
    return;
  }

  current.setVal(s);
  target.setVal(s == CLOSED ? TARGET_CLOSED : TARGET_OPEN);
  WEBLOG("travel timed out — door is %s", s == CLOSED ? "closed" : "not closed");
}
