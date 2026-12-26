# PenBot A4 — The Outliers

**An A4 CNC Pen Plotter with an Interactive Desktop GUI**

PenBot A4 is an automated writing and drawing machine designed to convert digital inputs into physical drawings on A4 paper.

The project combines mechanical design, electronics, embedded systems, MATLAB, and Python to create a complete CNC plotting system controlled through an intuitive Graphical User Interface (GUI).

![PenBot A4 CAD Assembly](docs/images/solidworks_assembly.jpeg)

## Project Overview

The main goal of this project is to build a complete CNC Pen Plotter with a user-friendly GUI that allows users to control the machine without needing to interact directly with the source code.

Through the desktop application, users can enter commands, prepare drawings, control the pen, and manage the entire plotting process from one interface.

## How It Works

1. **Launch the GUI** — Open the desktop application.
2. **Choose Your Operation** — Select text writing, image drawing, or manual control.
3. **Enter Your Input** — Provide the required text, drawing, or movement commands through the interface.
4. **Generate the Path** — MATLAB processes the input and generates the required movement path.
5. **Preview the Job** — Use the built-in simulation to visualize the plotting process.
6. **Control the Machine** — Connect the Arduino Uno and send commands to the physical hardware.

## Main Features

- Interactive Desktop GUI built with Python and PySide6.
- English and Arabic interface support.
- Manual machine control.
- Text-to-path generation using MATLAB.
- A4 drawing workspace.
- On-screen machine simulation.
- Job execution with Pause and Stop controls.
- Job history and application settings.
- Arduino serial communication.
- Mechanical CAD design and electronic circuit documentation.

## Software & Technologies

- Python
- PySide6
- MATLAB
- Arduino Uno
- Serial Communication
- SolidWorks

## Project Structure

| Path | Description |
|---|---|
| `main.py` | Application entry point |
| `ui/` | GUI pages, window, controller, themes, and translations |
| `matlab/` | MATLAB path generation |
| `matlab_bridge.py` | Python-MATLAB integration |
| `serial_controller.py` | Arduino serial communication |
| `hardware/` | Mechanical CAD files and circuit diagrams |
| `tools/` | Development and testing tools |
| `test_images/` | Sample drawing images |
| `docs/` | Project documentation, images, and presentation |

## Installation & Setup

Install the required Python packages:

```bash
pip install -r requirements.txt
```

Run the application:

```bash
python main.py
```

**MATLAB Requirement:** MATLAB must be installed and accessible through the system PATH for text-to-path generation.

## Hardware Communication

The application communicates with Arduino Uno through serial communication.

Supported commands include:

- `G1` / `P x y pen` — Movement commands.
- `PEN:0|1` — Pen control.
- `HOME` — Return to home position.
- `STOP` — Stop the current operation.

The Arduino firmware must respond with `ok`.

**Note:** The firmware is not included in this repository, and the physical hardware communication has not yet been tested.

## Project Team

**The Outliers**

An engineering project combining software, electronics, mechanical design, and automation to bring digital drawings into the physical world.
