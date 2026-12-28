# Third-party notices

The [MIT license](LICENSE) covers the project's own work: the code, documentation and CAD written for this repository.
It does **not** cover the material below, which belongs to other people and stays under their terms.

## Firmware: GPL-3.0, not MIT

Everything in `firmware/wave_rover/` is under the [GNU GPL v3](firmware/wave_rover/LICENSE), including the files this
project added. It is a modified version of Waveshare's WAVE ROVER v0.9 firmware. That download has no license file of
its own; Waveshare publishes the same code base as
[ugv_base_general](https://github.com/waveshareteam/ugv_base_general) under GPL-3.0. What was changed, and when, is in
[CHANGES.md](firmware/wave_rover/CHANGES.md).

The PC tools in `firmware/eyes_sim/`, `firmware/oled_sim/` and `firmware/host_tests/` are MIT as source files,
except `firmware/oled_sim/scenes/stock_boot.h`: it is transcribed from Waveshare's `setup()`, so it is GPL-3.0. The tools
compile code from `firmware/wave_rover/`, so a program built from them is under GPL-3.0 as a whole.

Parts of the firmware come from other projects under their own licenses:

| Files in `firmware/wave_rover/` | From | License |
|---|---|---|
| `AK09918.cpp`, `AK09918.h` | Seeed Technology Inc. | MIT, text in the files |
| `as7341.h` (register map, SMUX tables) | [Adafruit_AS7341](https://github.com/adafruit/Adafruit_AS7341) | BSD 3-clause, [text below](#adafruit_as7341) |
| `c4001.h` (register map) | [DFRobot_C4001](https://github.com/DFRobot/DFRobot_C4001) | MIT, © 2020 DFRobot |
| `tof_eyes.h` (ToF protocol) | [DFRobot_MatrixLidar](https://github.com/DFRobot/DFRobot_MatrixLidar) | MIT, © 2024 DFRobot Co.Ltd |
| `speech.h` (wire protocol) | [DFRobot_SpeechSynthesis_V2](https://github.com/DFRobot/DFRobot_SpeechSynthesis_V2) | MIT, © 2010 DFRobot Co.Ltd |

## Vendor files: no license granted here

These are copies kept for reference. They are © their makers, and nothing in this repository gives you permission to
reuse or redistribute them. Get them from the maker instead.

| Path | Owner |
|---|---|
| `reference/vendor-code/` | Waveshare, with parts by Seeed (MIT) and Espressif (Apache-2.0). The v0.9 firmware is GPL-3.0 as described above; the other demos came with no stated license, except where a file says otherwise |
| `hardware/datasheets/` | The chip and module makers named in each file |
| `hardware/schematics/*.pdf` | Waveshare |
| `geometry/`, except `README.md` and `dimensions.md` | Waveshare and DFRobot |
| `docs/images/wave-rover/`, `general-driver-for-robots/`, `ups-module-3s/`, `dcgm-n20-12v-en-200rpm/` | Waveshare. The source of `battery-compartment-underside.webp` was not recorded |
| `docs/images/huskylens2/` | DFRobot |
| `docs/images/amg8833/`, `docs/images/as7341/` | Adafruit (`adafruit-*`) and the Amazon sellers (`owned-board-amazon-*`). The other `owned-board-*` photos are the project's own |

Some dimensions and outlines in `cad/` were measured from Waveshare's and DFRobot's published drawings and models.

Product and company names are trademarks of their owners. This project is not affiliated with or endorsed by them.

## License texts

### Adafruit_AS7341

```text
Software License Agreement (BSD License)

Copyright (c) 2019 Bryan Siepert for Adafruit Industries
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:
1. Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright
notice, this list of conditions and the following disclaimer in the
documentation and/or other materials provided with the distribution.
3. Neither the name of the copyright holders nor the
names of its contributors may be used to endorse or promote products
derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS ''AS IS'' AND ANY
EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER BE LIABLE FOR ANY
DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND
ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

### DFRobot libraries

DFRobot_C4001 (Copyright (c) 2020 DFRobot), DFRobot_MatrixLidar (Copyright 2024 DFRobot Co.Ltd) and
DFRobot_SpeechSynthesis_V2 (Copyright 2010 DFRobot Co.Ltd) are each under the MIT license:

```text
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

```
