// <<<<<<<<<<=== === ===SSD1306: 0x3C=== === ===>>>>>>>>>>
// 0.91inch OLED
bool screenDefaultMode = true;
bool oledOff = false;   // project: panel off, by {"T":156,"oled":0} (sensor_sleep.h) or by the blank timer below

// project: the panel goes dark OLED_BLANK_MS after boot (owner, 2026-12-23). {"T":3} and {"T":-3} light it again for
// the same time, unless it was switched off with {"T":156}; {"T":156,"oled":1} lights it for good (until a reset).
// Picking the rover up counts as well (eyes_emote_ctrl.h): lit while it is held, dark OLED_BLANK_MS after it is set down.
#define OLED_BLANK_MS 60000
bool oledBlankArmed = true;           // the timer is running
bool oledBlanked = false;             // the timer, not {"T":156}, switched the panel off
uint32_t oledBlankAt = OLED_BLANK_MS; // millis() at which it goes dark; millis() starts at boot

unsigned long currentTimeMillis = millis();
unsigned long lastTimeMillis = millis();

// default
String screenLine_0;
String screenLine_1;
String screenLine_2;
String screenLine_3;

// custom
String customLine_0;
String customLine_1;
String customLine_2;
String customLine_3;

// #include <Adafruit_SSD1306.h>
#define SCREEN_WIDTH   128 // OLED display width, in pixels
#define SCREEN_HEIGHT  32 // OLED display height, in pixels
#define OLED_RESET     -1 // Reset pin # (or -1 if sharing Arduino reset pin)
#define SCREEN_ADDRESS 0x3C ///< See datasheet for Address; 0x3D for 128x64, 0x3C for 128x32
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);

// init oled ctrl functions.
void init_oled(){
  if(!display.begin(SSD1306_SWITCHCAPVCC, SCREEN_ADDRESS)) {
    Serial.println(F("SSD1306 allocation failed"));
  }
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0,0);
  display.display();
}

// project: panel and its charge pump on or off (the datasheet's sleep sequence). The display RAM is kept.
void oledPanel(bool on) {
  if (on) {
    display.ssd1306_command(SSD1306_CHARGEPUMP);
    display.ssd1306_command(0x14);
    display.ssd1306_command(SSD1306_DISPLAYON);
  } else {
    display.ssd1306_command(SSD1306_DISPLAYOFF);
    display.ssd1306_command(SSD1306_CHARGEPUMP);
    display.ssd1306_command(0x10);
  }
  oledOff = !on;
}

// project: called every 500 ms by oledInfoUpdate().
void oledBlankTick() {
  if (!oledBlankArmed || (int32_t)(millis() - oledBlankAt) < 0) { return; }
  oledBlankArmed = false;
  if (oledOff) { return; }            // already off with {"T":156}
  oledPanel(false);
  oledBlanked = true;
}

// project: somebody wrote to the screen or is holding the rover: light it if the timer had blanked it, and start the timer over.
void oledBlankRestart() {
  if (oledBlanked) { oledPanel(true); oledBlanked = false; }
  else if (!oledBlankArmed) { return; }   // off, or on for good, by {"T":156}
  oledBlankArmed = true;
  oledBlankAt = millis() + OLED_BLANK_MS;
}


// Updata all data and flash the screen.
void oled_update() {
  display.clearDisplay();
  display.setCursor(0,0);

  display.println(screenLine_0);
  display.println(screenLine_1);
  display.println(screenLine_2);
  display.println(screenLine_3);

  display.display();
}

// dev info update on oled.
void oledInfoUpdate() {
  oledBlankTick();
  currentTimeMillis = millis();
  if (currentTimeMillis - lastTimeMillis > 10000) {
    inaDataUpdate();
    lastTimeMillis = currentTimeMillis;
  } else {
    return;
  }
  if (!screenDefaultMode) {
    return;
  }
  // inaDataUpdate();
  // project: no redraw when the line has not changed; a redraw holds the I2C bus, and loop(), for about 50 ms.
  String voltLine = "V:"+String(loadVoltage_V);
  if (voltLine == screenLine_3) {
    return;
  }
  screenLine_3 = voltLine;
  oled_update();
  
}

// oled ctrl.
void oledCtrl(byte inputLineNum, String inputMegs) {
  screenDefaultMode = false;
  switch (inputLineNum) {
  case 0: customLine_0 = inputMegs;break;
  case 1: customLine_1 = inputMegs;break;
  case 2: customLine_2 = inputMegs;break;
  case 3: customLine_3 = inputMegs;break;
  }
  display.clearDisplay();
  display.setCursor(0,0);

  display.println(customLine_0);
  display.println(customLine_1);
  display.println(customLine_2);
  display.println(customLine_3);

  display.display();
  oledBlankRestart();
}

// set oled as default.
void setOledDefault(){
  screenDefaultMode = true;
  inaDataUpdate();
  screenLine_3 = "V:"+String(loadVoltage_V);
  oled_update();
  oledBlankRestart();
  lastTimeMillis = currentTimeMillis;
}