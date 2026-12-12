# Chess robot

> **A modified design.** This is the LEGO "Chess Robot" by **[3Lego1Math](https://rebrickable.com/users/3Lego1Math/mocs/)**
> ([MOC-172438 on Rebrickable](https://rebrickable.com/mocs/MOC-172438/3Lego1Math/chess-robot/)), rebuilt to run on a
> **Raspberry Pi 3 Model A+ with a Build HAT** instead of the LEGO hub, with a camera added. The mechanical design is his;
> the conversion, the printed parts and the software are in this repository.

A LEGO gantry robot that plays chess against a person on a real board. The robot plays black. It sees the board with the
camera, picks its move with the Stockfish engine, moves the pieces with a gripper, puts captured pieces in a basket and presses
a turn handle when it has moved.

Everything is deterministic: rules from python-chess, moves from Stockfish at a fixed depth, and plain picture arithmetic for
seeing. No language model or other learned model is involved.

![The robot with board and basket, rendered from the LDraw model (two views)](docs/images/chess_board_render.png)

## The design and what was changed

All pictures here are renders of the models in `hardware/`.

**The LEGO hub is replaced by a Raspberry Pi 3 Model A+ with a Build HAT.** The hub was part of the carriage frame, held by 12
pins. A printed carrier takes its place on the same 12 pins and holds the Pi and the HAT; the four LEGO motors plug into the
HAT. No other part of the gripper module is rebuilt.

| Before: the LEGO hub in the carriage | After: Pi 3A+ and Build HAT on the printed carrier |
|:---:|:---:|
| ![The carriage with the LEGO hub](docs/images/carriage_before_hub.jpg) | ![The carriage with the Pi on its carrier](docs/images/carriage_after_pi.jpg) |

| The same from the other side | The gantry with the conversion in place |
|:---:|:---:|
| ![The converted carriage from the other side](docs/images/carriage_after_pi_other_side.jpg) | ![The gantry with the Pi](docs/images/gantry_with_pi.jpg) |

**A camera is added.** A Camera Module 3 in a printed adaptor hangs from one extra Technic 5x7 frame on top of the fixed cage
and looks down on the board.

<img src="docs/images/camera_mount.jpg" alt="The camera under its frame" width="420">

**A floor and a chess board are added.** The original model has an open floor. A layer of 22 plates closes it, and on
top of it sits the chess board: 64 tiles of 4x4 studs, 32 black and 32 white, so every square is 32 mm. How to build both is
in `docs/Chess_Robot_Floor_and_Board_Instructions.pdf`.

| The chess board on the new plate layer | Plan: the plates (left) and the 64 tiles (right) |
|:---:|:---:|
| ![The chess board of 64 black and white tiles on the plate layer](docs/images/chess_board_added.png) | ![Plan of the plate layer and of the board](docs/images/chess_board_plan.png) |

![The robot before and after the new plate layer](docs/images/floor_plates_before_after.png)
![The new plates highlighted, top and front view](docs/images/floor_plates_highlighted.png)

### Printed parts

Made for this conversion; the STL files are in `hardware/printed/`, how they are fitted is in
`docs/Chess_Robot_Pi_Conversion_Instructions.pdf`.

| Pi carrier | Pi 3A+ and Build HAT going onto the carrier |
|:---:|:---:|
| ![Pi carrier](docs/images/printed_pi_carrier.jpg) | ![Pi and Build HAT above the carrier](docs/images/printed_pi_carrier_with_pi.jpg) |

Battery box for a 2S LiPo (optional):

<img src="docs/images/printed_battery_box.jpg" alt="Battery box" width="420">

The camera sits in a printed adaptor that is not ours: the "Raspberry Pi Camera to Lego Technic adaptor" by ralphius
(`hardware/printed/third_party/`).

<img src="docs/images/camera_on_adaptor.jpg" alt="The camera in its adaptor" width="320">

## How a game goes

1. Power up. The arm goes to the turn handle behind the h8 corner and waits. Handle **up** means it is the robot's turn,
   **down** the human's.
2. Set up the pieces, play white's first move, lift the handle.
3. The robot scans the board, works out which legal move was played, thinks, makes its move (a captured piece goes to the
   basket first; castling moves king and rook), scans again to check, and presses the handle down.
4. If the board is not what it should be (a fallen piece, an unclear move, a robot move gone wrong) the robot does not play. It
   says on the web page what is wrong, presses the handle, and carries on from what it finds when the handle is lifted again.

The web page at `http://<robot>:8080` shows the position, the robot's messages, who is playing, the engine settings (level 0 to
20, fixed depth or seconds per move), "New game" and "Reset robot", and every game ever played for review and PGN download.

Not built yet: a robot pawn promoting. The robot needs light to see the board and the handle.

**Empty the basket during the game.** It holds only a handful of pieces, and the arm passes right above it: pieces standing up in
a full basket, or lying beside it, stop the carriage. The web page reminds you once four pieces have been taken.

## Hardware

| Part | Role |
|---|---|
| Raspberry Pi 3 Model A+ with Build HAT | on a printed carrier in place of the LEGO hub; Raspberry Pi OS 12 (bookworm), Python 3.11 |
| Motor A | the bridge: toward the front of the board (+) or toward the basket (-), about 7 motor degrees per mm |
| Motor B | the carriage on the bridge: toward the a-file (+) or toward the h-file (-) |
| Motor C | the gripper lift: up is minus, about 6 motor degrees per mm |
| Motor D | the gripper fingers |
| Camera Module 3 | on the carriage, looking down, turned half round and tilted about 10 degrees toward the basket |

Model files and printed parts are in `hardware/` (see `hardware/README.md`); how the Pi is fitted is in
`docs/Chess_Robot_Pi_Conversion_Instructions.pdf`, the floor and the chess board in
`docs/Chess_Robot_Floor_and_Board_Instructions.pdf`.

**Take care:** the bridge has no stop at the back end of its rail. Pushed past it, it twists and comes off. The software
never drives it there by feel, only to positions found by camera; do not push it there by hand either.

## The board as the programs see it

Row 0 is white's first rank (the front), row 7 the eighth rank (next to the basket). Column 0 is the h-file (the side where the
carriage has its end stop), column 7 the a-file. Pictures are shown the same way: front on top, h-file on the left.

## What is in this repository

```
robot/        everything that runs on the Pi, all in one folder there (~/chessbot)
  chess_server.py    the service: game flow, web interface, game database (SQLite)
  chess_page.html    the web page
  robot_worker.py    the hardware program that stays running; carries out the steps the service asks for
  boardscan.py       finds the board, sweeps the camera over it in 8 stops, says what is on every square
  grid.py            finds the lines between the squares in a picture
  mover.py           picks a piece up and puts it down on another square, on a route clear of other pieces
  capture.py         takes a captured piece to the basket
  revgrab.py         the reverse grip used for that
  lever.py           the turn handle: go there, read it, press it, wait for it
  toboard.py         from the handle corner onto the board after power-up
  motion.py          closed-loop motor moves
  csicam.py          the camera
  chess-robot.service   systemd unit
tools/        calibration and test helpers, run by hand on the Pi (they are copied into the same folder)
archive/      one-off experiment scripts from building the robot; kept for the record, not maintained, may no longer run
hardware/     LDraw models and printed parts
docs/         building instructions for the two additions: floor and chess board, Pi conversion
deploy.sh     copies robot/ and tools/ to the Pi
VERSION, CHANGELOG.md
```

Each robot program can still be run by itself on the Pi for tests, for example `python3 boardscan.py scan` or
`python3 lever.py state`, but only while the service is stopped: one program at a time can hold the motor board and the camera.

## Setting up a Pi

Packages (Raspberry Pi OS 12): `python3-opencv`, `python3-numpy`, `python3-picamera2`, `python3-build-hat`, `stockfish`, and
python-chess 2.0.0 (`pip install chess`, or unpack its wheel into `~/.local/lib/python3.11/site-packages`). The serial port must
be enabled for the Build HAT and the camera connected to the ribbon port.

```
./deploy.sh                                   # copy the programs to ~/chessbot on the Pi
scp robot/chess-robot.service <pi>:           # then, on the Pi:
sudo cp chess-robot.service /etc/systemd/system/ && sudo systemctl enable --now chess-robot
```

Once, with the board **empty**: stop the service and run `python3 boardscan.py reference`. This stores a picture of every empty
square (`scan_ref.npz`), which later scans compare against. It has to be repeated if the camera or the lighting changes much.
The position of the board is found by camera after every power-up; nothing else needs calibrating by hand.

## Deploying a change

```
CHESS_ROBOT_KEY=/path/to/key ./deploy.sh --restart
```

`CHESS_ROBOT_HOST` (default `lior@chess-robot`) and `CHESS_ROBOT_DIR` (default `chessbot`) can be set the same way. The files are
syntax-checked on the Pi before they replace the running ones. The game in progress is in the database and carries on after
the restart: the arm goes to the handle, scans the board and presses the handle if it is white's turn.

What the robot writes while it runs stays on the Pi and is not in git: the game database `games.db`, the calibration of the
current power-up, the empty-board reference, the last pictures (`frames/`), and the output of the last run of each step
(`last_*.out`, the first place to look when something went wrong; `server.log` has the service's own messages).

## Versions

`VERSION` holds the release number; `CHANGELOG.md` says what changed; every release is a git tag. The web page shows the
installed version and commit under the engine settings.

## Credits

- **The robot itself is the design of [3Lego1Math](https://rebrickable.com/users/3Lego1Math/mocs/): "Chess Robot",
  [MOC-172438 on Rebrickable](https://rebrickable.com/mocs/MOC-172438/3Lego1Math/chess-robot/).** The gantry, the
  gripper, the board and the basket are his work, and so are the building instructions, which are not part of this
  repository: get them from the MOC's page (link above). This project would not exist without his model.
- `hardware/ldraw/MOC-172438_3Lego1Math_Chess_Robot.ldr` is his model as exported, kept for reference. The other LDraw files
  in that folder are our modified versions of it: with the plate layer, with the chess board, and with the Raspberry Pi
  conversion.
- The camera adaptor in `hardware/printed/third_party/` is the "Raspberry Pi Camera to Lego Technic adaptor" by ralphius.
- Chess rules: python-chess. Moves: Stockfish.

## Licence

MIT, see `LICENSE`: Copyright (c) 2026 Lior Zimmerman. It covers the software, the documentation and the conversion parts made
for this project. It does not cover the original LEGO design by [3Lego1Math](https://rebrickable.com/users/3Lego1Math/mocs/) or the camera adaptor by ralphius, which remain
their authors' work under their own terms.
