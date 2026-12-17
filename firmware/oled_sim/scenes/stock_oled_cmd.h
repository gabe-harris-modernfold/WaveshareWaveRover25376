// stock_oled_cmd: what the stock JSON OLED commands do, using the firmware's own handlers.
//   {"T":3,"lineNum":n,"Text":"..."} -> oledCtrl(n, text): custom mode, the 4 custom lines
//   {"T":-3}                         -> setOledDefault(): back to the status lines
// Cycles every 8 s: default screen, then two T:3 commands, then T:-3.
#ifdef OLED_SIM

static unsigned long stockCmdStart = 0;
static int stockCmdStep = 0;

static void stockCmdSetup() {
  screenLine_0 = "AP:UGV";
  screenLine_1 = "ST: OFF";
  screenLine_2 = "MAC:24:0A:C4:12:34:56";
  setOledDefault();
  stockCmdStart = millis();
  stockCmdStep = 0;
}

static void stockCmdLoop() {
  unsigned long t = millis() - stockCmdStart;
  if (stockCmdStep == 0 && t >= 2000) {
    Serial.println("{\"T\":3,\"lineNum\":0,\"Text\":\"Hello from T:3\"}");
    oledCtrl(0, "Hello from T:3");
    stockCmdStep = 1;
  } else if (stockCmdStep == 1 && t >= 3500) {
    Serial.println("{\"T\":3,\"lineNum\":2,\"Text\":\"line 2, 21 chars max\"}");
    oledCtrl(2, "line 2, 21 chars max");
    stockCmdStep = 2;
  } else if (stockCmdStep == 2 && t >= 6000) {
    Serial.println("{\"T\":-3}");
    setOledDefault();
    stockCmdStep = 3;
  } else if (stockCmdStep == 3 && t >= 8000) {
    // Custom lines persist in the firmware until overwritten; clear them for the next cycle.
    customLine_0 = customLine_1 = customLine_2 = customLine_3 = "";
    stockCmdStart = millis();
    stockCmdStep = 0;
  }
  oledInfoUpdate();
}

OLED_SIM_SCENE(stock_oled_cmd, "Stock T:3 / T:-3 OLED commands (firmware oledCtrl, setOledDefault)",
               stockCmdSetup, stockCmdLoop);
#endif
