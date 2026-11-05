// Garage door controller — native HomeKit accessory on an ESP32.
//
// First run:
//   1. pio run -t upload
//   2. pio device monitor
//   3. Type 'W' at the HomeSpan CLI to join your Wi-Fi.
//   4. Type 'S <code>' to set YOUR OWN 8-digit pairing code. Do this — the
//      HomeSpan default is published and this device opens a door.
//   5. Add the accessory in the Home app using that code.

#include "HomeSpan.h"
#include "Config.h"
#include "GarageDoor.h"

void setup() {
  Serial.begin(115200);

  homeSpan.setStatusPin(PIN_STATUS_LED);
  homeSpan.setControlPin(PIN_CONTROL);
  homeSpan.setLogLevel(1);
  // 100 entries: a door cycle writes about six, so this holds roughly a day's
  // worth rather than the last few operations.
  homeSpan.enableWebLog(100, "pool.ntp.org", "NZST-12NZDT,M9.5.0,M4.1.0/3", "log");

  // Category::GarageDoorOpeners is what makes the Home app render a garage
  // door and makes Siri ask for confirmation before acting.
  homeSpan.begin(Category::GarageDoorOpeners, "Garage Door");

  new SpanAccessory();
    new Service::AccessoryInformation();
      new Characteristic::Identify();
      new Characteristic::Name("Garage Door");
      new Characteristic::Manufacturer("DIY");
      new Characteristic::Model("DoorWorks Controller");
      new Characteristic::FirmwareRevision("0.1.0");
    new GarageDoor();
}

void loop() {
  homeSpan.poll();
}
