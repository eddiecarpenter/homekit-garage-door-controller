#pragma once
#include "HomeSpan.h"
#include "Config.h"

// A HomeKit GarageDoorOpener driving a dry-contact opener.
//
// update() is the inbound path — HomeKit asking for something.
// loop()   is the outbound path — observing reality and reporting it.
//
// The opener is a TOGGLE: one contact closure means "do the next thing", and
// what that is depends on what the door is doing. From a limit it is
// unambiguous. From mid-travel it is not, so we pulse once and report whatever
// actually happens rather than guessing.
struct GarageDoor : Service::GarageDoorOpener {

  // HomeKit CurrentDoorState values.
  enum : uint8_t { OPEN = 0, CLOSED = 1, OPENING = 2, CLOSING = 3, STOPPED = 4 };
  // HomeKit TargetDoorState values.
  enum : uint8_t { TARGET_OPEN = 0, TARGET_CLOSED = 1 };

  Characteristic::CurrentDoorState    current{CLOSED};
  Characteristic::TargetDoorState     target{TARGET_CLOSED};
  Characteristic::ObstructionDetected obstruction{false};

  // A limit switch, debounced.
  struct Switch {
    int pin = -1;
    bool stable = false;   // true = trolley is at this limit
    bool raw = false;
    uint32_t changedAt = 0;

    void begin(int p);
    bool sample() const;
    bool poll(uint32_t now);   // true when the debounced value changes
  };

  Switch closedSw, openSw;
  uint32_t pulseStart  = 0;   // 0 = relay not energised
  uint32_t lastPulse   = 0;
  uint32_t travelStart = 0;   // 0 = not travelling
  uint32_t lastProgressLog = 0;
  bool fault = false;         // both limits active — impossible, so refuse to act

  GarageDoor();

  boolean update() override;   // inbound: HomeKit wrote TargetDoorState
  void loop() override;        // outbound: watch the door

private:
  void relayOn();
  void relayOff();

  bool canPulse() const;
  void pulse();
  void endPulse(uint32_t now);

  // What the switches say right now.
  //
  // Note there is deliberately no STOPPED: anything that is not fully closed
  // reports as OPEN, so "garage left open" automations fire for a door stuck
  // halfway. See docs/firmware.md.
  uint8_t sensedState() const;

  void onSwitchChange(uint32_t now);
  void logTravelProgress(uint32_t now);
  void settle(uint8_t state, uint8_t tgt, const char *name);
  void checkTravelTimeout(uint32_t now);
};
