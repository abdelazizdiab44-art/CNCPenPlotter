# PenBot A4 — The Outliers

Desktop control app and hardware files for an A4 pen plotter (Python, PySide6, MATLAB, Arduino Uno).
The interface is in English, with a one-click switch to Arabic.

![The finished drawing](docs/images/the_art.jpeg)

![App screenshot](docs/images/app.png)

## Run

```bash
pip install -r requirements.txt
python main.py
```

Path generation from text uses MATLAB (`matlab` must be in PATH).

## Features

Dashboard, manual control, text writing, A4 drawing area, job execution with pause and stop, job history, settings, and English/Arabic interface.

With simulation on, jobs run on the on-screen model. After **Connect Arduino**, commands are sent over serial (`G1`/`P x y pen`, `PEN:0|1`, `HOME`, `STOP`); the firmware must reply `ok`. The firmware is not included, and the hardware link has not been tested.

## Project structure

| Path | Contents |
|---|---|
| `main.py` | Entry point |
| `ui/` | Window, pages, controller, theme and translations |
| `matlab_bridge.py`, `matlab/` | Path generation |
| `serial_controller.py` | Arduino serial communication |
| `tools/`, `test_images/` | Test image generator and samples |
| `hardware/` | CAD files and circuit diagram |
| `hardware/cad/Cnc_Pen_Holder/` | Servo (SG90) pen holder: SolidWorks parts, assembly and STEP |
| `docs/` | Photos and presentation |
