#pragma once
#include <Arduino.h>

// ---------------------------------------------------------------------------
// Pin assignments — 30-pin ESP32 DevKit (DOIT / NodeMCU-32S layout).
//
// CHECK THESE AGAINST YOUR BOARD'S SILKSCREEN BEFORE THE FIRST RUN.
// 30-pin pinouts vary between manufacturers.
// ---------------------------------------------------------------------------

constexpr int PIN_RELAY        = 26;  // relay module IN — 10k pull-down to GND
constexpr int PIN_SENSE_CLOSED = 32;  // limit switch, door closed
constexpr int PIN_SENSE_OPEN   = 33;  // limit switch, door open
constexpr int PIN_CONTROL      = 23;  // HomeSpan pairing / factory reset button
constexpr int PIN_STATUS_LED   = 2;   // onboard LED

// ---------------------------------------------------------------------------
// Polarity
// ---------------------------------------------------------------------------

// Limit switches wired COM + NO, closing to GND when the trolley is at the
// limit. Inputs use INPUT_PULLUP, so "at limit" reads LOW.
constexpr bool SWITCH_ACTIVE_LOW = true;

// Relay module trigger. Set the module's jumper to HIGH-LEVEL TRIGGER and
// leave this true, so the relay energises on a GPIO high and the hardware
// pull-down keeps it off through boot and reset.
//
// If your module is low-level only, set this false — but understand that the
// pull-down then HOLDS THE RELAY ON during boot. Fit a pull-UP instead.
constexpr bool RELAY_ACTIVE_HIGH = true;

// ---------------------------------------------------------------------------
// Timing
// ---------------------------------------------------------------------------

constexpr uint32_t PULSE_MS              = 500;    // wall-button press length
constexpr uint32_t MIN_PULSE_INTERVAL_MS = 1000;   // rate limit
constexpr uint32_t DEBOUNCE_MS           = 50;     // switch bounce and settle
constexpr uint32_t PROGRESS_LOG_MS       = 10000;  // travel progress interval
constexpr uint32_t TRAVEL_TIMEOUT_MS     = 45000;  // past this, either
                                                   // direction, an obstruction
                                                   // is inferred
