// Hardware bring-up test — no HomeKit, no Wi-Fi, no HomeSpan.
//
// Proves four things about the breadboard before any protocol work:
//
//   1. The LED on PIN_RELAY can be driven high and low from firmware.
//   2. The closed-limit input reads its jumper.
//   3. The open-limit input reads its jumper.
//   4. The control button registers a press and a release.
//
// The LED follows the limits, so you can watch it rather than the console:
//   open limit active   -> LED on
//   closed limit active -> LED off
//   both active         -> LED blinks (impossible on a real door, so a fault)
//   neither active      -> LED holds its last state (door mid-travel)
//
//   pio run -e hwtest -t upload
//   pio device monitor
//
// Nothing here writes to NVS or touches the radio, so it cannot disturb the
// HomeSpan pairing or Wi-Fi credentials stored by the real firmware.

#include <Arduino.h>
#include <esp_system.h>
#include "../Config.h"

// Survives a reset but not a power cycle, so it distinguishes "the board
// rebooted" from "someone pulled the USB lead".
RTC_DATA_ATTR uint32_t bootCount = 0;

namespace {

constexpr uint32_t BLINK_MS     = 200;    // fault indication
constexpr uint32_t HEARTBEAT_MS = 10000;  // proof of life when nothing moves

// Why the chip last restarted. BROWNOUT means the 3V3 rail sagged below the
// detector threshold — a power problem, not a firmware one.
const char *resetReason() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON:   return "power-on";
    case ESP_RST_EXT:       return "external reset pin";
    case ESP_RST_SW:        return "software restart";
    case ESP_RST_PANIC:     return "PANIC - exception in firmware";
    case ESP_RST_INT_WDT:   return "interrupt watchdog";
    case ESP_RST_TASK_WDT:  return "task watchdog";
    case ESP_RST_WDT:       return "watchdog";
    case ESP_RST_BROWNOUT:  return "BROWNOUT - the 3V3 rail sagged";
    case ESP_RST_DEEPSLEEP: return "woke from deep sleep";
    case ESP_RST_SDIO:      return "sdio";
    default:                return "unknown";
  }
}

// A debounced active-low input. Deliberately a separate copy of
// GarageDoor::Switch rather than a reuse of it, so this test depends on
// nothing but Config.h — a bug in the real firmware cannot hide a wiring
// fault here, which is the entire point of the exercise.
struct Input {
  int pin = -1;
  bool stable = false;    // true = pulled low = at limit / pressed
  bool raw = false;
  uint32_t changedAt = 0;

  void begin(int p) {
    pin = p;
    pinMode(pin, INPUT_PULLUP);
    delay(5);             // let the line rise before the first reading
    stable = raw = read();
  }

  bool read() const { return digitalRead(pin) == LOW; }

  bool poll(uint32_t now) {
    bool s = read();
    if (s != raw) { raw = s; changedAt = now; return false; }
    if (s != stable && now - changedAt >= DEBOUNCE_MS) { stable = s; return true; }
    return false;
  }
};

Input closedSw, openSw, button;

bool ledOn = false;
uint32_t pressedAt  = 0;
uint32_t lastReport = 0;
uint32_t pulseStart = 0;   // 0 = not pulsing

void led(bool on) {
  ledOn = on;
  digitalWrite(PIN_RELAY, on == RELAY_ACTIVE_HIGH ? HIGH : LOW);
}

void report(const char *why) {
  lastReport = millis();
  Serial.printf("[%5lus] %-18s closed=%d open=%d button=%d  LED %s\n",
                lastReport / 1000, why,
                closedSw.stable, openSw.stable, button.stable,
                ledOn ? "ON" : "off");
}

}  // namespace

void setup() {
  Serial.begin(115200);
  delay(300);             // let the USB serial come up before printing

  pinMode(PIN_RELAY, OUTPUT);
  led(false);

  closedSw.begin(PIN_SENSE_CLOSED);
  openSw.begin(PIN_SENSE_OPEN);
  button.begin(PIN_CONTROL);

  ++bootCount;

  Serial.println();
  Serial.println("=== garage door hardware test — no HomeKit ===");
  Serial.printf("  boot #%lu   last reset: %s\n",
                (unsigned long)bootCount, resetReason());
  Serial.printf("  LED     D%-2d  output\n", PIN_RELAY);
  Serial.printf("  closed  D%-2d  jumper to GND -> LED off\n", PIN_SENSE_CLOSED);
  Serial.printf("  open    D%-2d  jumper to GND -> LED on\n", PIN_SENSE_OPEN);
  Serial.printf("  button  D%-2d  press to GND\n", PIN_CONTROL);
  Serial.println("  1 = active (jumper closed / button pressed)");
  Serial.println("  send 'l' to toggle the output, 'p' for one timed pulse");
  Serial.println();
  report("start");
}

void loop() {
  uint32_t now = millis();

  // Console override, so the LED can be driven without reaching the jumpers.
  if (Serial.available()) {
    int c = Serial.read();
    if (c == 'l' || c == 'L') {
      pulseStart = 0;
      led(!ledOn);
      report(ledOn ? "LED forced ON" : "LED forced off");
    }
    // The same pulse the real firmware sends the opener, so the bench test
    // measures the contact closure the DoorWorks will actually receive.
    if (c == 'p' || c == 'P') {
      led(true);
      pulseStart = now;
      report("pulse start");
    }
  }

  if (pulseStart && now - pulseStart >= PULSE_MS) {
    pulseStart = 0;
    led(false);
    report("pulse end");
  }

  if (closedSw.poll(now)) {
    if (closedSw.stable) led(false);
    report(closedSw.stable ? "closed limit hit" : "left closed limit");
  }

  if (openSw.poll(now)) {
    if (openSw.stable) led(true);
    report(openSw.stable ? "open limit hit" : "left open limit");
  }

  if (button.poll(now)) {
    if (button.stable) {
      pressedAt = now;
      report("button DOWN");
    } else {
      report("button UP");
      Serial.printf("          held %lu ms\n", now - pressedAt);
    }
  }

  // Both limits active at once means a shorted wire or a jammed switch.
  // Blink so it is visible without reading the console.
  if (closedSw.stable && openSw.stable && !pulseStart) {
    bool phase = (now / BLINK_MS) & 1;
    if (phase != ledOn) led(phase);
  }

  if (now - lastReport >= HEARTBEAT_MS) report("heartbeat");
}
