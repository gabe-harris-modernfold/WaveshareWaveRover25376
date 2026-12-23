void led_pin_init(){
#if REAR_BRIDGE_PINS
  // project: motor-card inputs AIN1, AIN2, BIN1, BIN2. Level first, then output, so they never pulse high.
  const uint8_t rearPins[] = {BENCB, IO5_PIN, BENCA, IO4_PIN};
  for (uint8_t pin : rearPins) {
    digitalWrite(pin, LOW);
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }
  return;
#endif
  pinMode(IO4_PIN, OUTPUT);
  pinMode(IO5_PIN, OUTPUT);

  ledcSetup(IO4_CH, FREQ, ANALOG_WRITE_BITS);
  ledcSetup(IO5_CH, FREQ, ANALOG_WRITE_BITS);

  ledcAttachPin(IO4_PIN, IO4_CH);
  ledcAttachPin(IO5_PIN, IO5_CH);
}

void led_pwm_ctrl(int io4Input, int io5Input) {
#if REAR_BRIDGE_PINS
  return;   // project: IO4/IO5 are motor inputs, never lights (ugv_config.h)
#endif
  ledcWrite(IO4_CH, constrain(io4Input, 0, 255));
  ledcWrite(IO5_CH, constrain(io5Input, 0, 255));
}