# Changelog

Release numbers follow MAJOR.MINOR.PATCH. The number lives in the file `VERSION`; every release is a git tag `vX.Y.Z`.
`deploy.sh` writes the number and the git commit to `VERSION` on the Pi, and the web page shows it under the engine settings.

## 0.2.8 - 2026-12-12

The carriage was stopped dead behind the board twice (2026-12-11 and 2026-12-12). The camera showed why: captured pieces
standing upright in the full basket, and the white queen lying beside it, in the path of the gripper.

- **The arm no longer travels sideways along the back of the board**, over the basket, on its way to the turn handle or to
  its parking place: the bridge comes forward first, the carriage travels, then the bridge goes back (`boardscan.cross_to`).
  Moves of pieces to and from the back rank still pass there.
- **Captured pieces are let go nearer the middle of the basket** (within a third of a square of it, not up to a square off).
- **The web page reminds you to empty the basket** once four white pieces have been taken.

- README: the chess board that was added on top of the original design is shown and described (64 tiles of 4x4 studs on a new
  plate layer); the building instructions for the floor and the board are in `docs/`.

## 0.2.7 - 2026-12-12

- **Lever: the carriage is checked by camera to stand on its end stop before a press**, and pushed on if it is short. Until now
  it was taken to be there when a soft step did not go through, which can also be a stiff spot of the drive: the carriage
  then stood 3 to 8 mm short, the gripper came down that much toward the king side, and the press missed. This is why first
  presses failed.

## 0.2.6 - 2026-12-12

- Lever: the gripper comes down 5 mm from the carriage end stop (was 6), 1 mm further toward the lever.
- A changed program file now takes effect at the next hardware step without restarting the service: the service starts the
  hardware program afresh when a file is newer than it (22 s, once).

## 0.2.5 - 2026-12-12

- **The robot takes queens to the basket again.** Watched tries showed that the wider finger opening for queen and king (0.2.4)
  is what was needed: with it and the usual grip height she is lifted and held. Gripping her lower made her slip.
- The "empty grip" check of 0.2.4 is removed. It read the fingers closing past their empty meeting point as "holding nothing",
  but that is exactly what a good queen grip looks like, and it refused two good grips.
- `tools/revtry.py`: one slow, watched try at the reverse grab, with the position, opening, depth and squeeze adjustable, for
  tuning by eye. The piece is lifted and put back, not carried away.

## 0.2.4 - 2026-12-12

- **The robot does not take a queen to the basket itself for now**: it asks for her to be taken off by hand, then makes its
  move. The reversed fingers failed three times to take the white queen from d3 (common opening, wider opening, deeper grip):
  they meet her and close on past, pushing her about 5 mm sideways. The probable cause and what was tried are written down at
  `capture.HAND_ONLY`; it needs a tuning session with someone watching.
- Reverse grab: the fingers come down 100 motor degrees wider open (about 5 mm more on each side) for the queen and the king.
  This was asked for and is kept, but did not by itself make the queen grip work.
- Capture: an empty grip is noticed. If the fingers go on closing well past the point where they meet with nothing between
  them, the gripper opens, rises and reports it, instead of carrying nothing to the basket.

## 0.2.3 - 2026-12-12

- Superseded within the hour by 0.2.4 (first version of the wider opening and the empty-grip check).

## 0.2.2 - 2026-12-12

Documentation and hardware files only; the programs are the same as in 0.2.0.

- README: says up front that this is a modified design for the Raspberry Pi 3 Model A+ and Build HAT; pictures of the design,
  of what was changed and of the printed parts (`docs/images/`). The designer is credited with links to his pages.
- The pin test prints (fit test, size ladder) are no longer in the repository: only parts of the design are.
- The conversion instructions (`docs/Chess_Robot_Pi_Conversion_Instructions.pdf`) are now really in the repository: an ignore
  rule meant for the SSH key had kept the file out. It is the latest revision (2026-11-20, hole sizes 4.8 / 5.1 / 5.2 mm by
  print direction) with the pin test prints taken out: the row in the parts list, the picture and caption on the printing
  page, and the sentences that pointed to the test piece and the ladder print.
- `ChessRobot_Pi_Carrier.stl` and the Pi conversion LDraw file replaced by their latest revision (2026-11-20), the one those
  instructions describe. The copies taken from the Downloads folder were one revision older (2026-11-19, all holes 4.80 mm).

## 0.2.1 - 2026-12-12

- MIT licence (`LICENSE`).
- Credit to the designer of the original robot, [3Lego1Math](https://rebrickable.com/users/3Lego1Math/mocs/), in the README and in `hardware/README.md`.
- No change to the programs.

## 0.2.0 - 2026-12-12

Faster turns. Measured on the robot: a scan of the whole board takes about 20 s instead of about 50 s, a press about 30 s
instead of about 60 s.

- **One hardware program that stays running** (`robot/robot_worker.py`). Until now every step (home, scan, move, capture, press,
  wait) was its own program and spent about 24 s loading libraries and starting the motor board and the camera before anything
  moved. The service now starts that program once and hands it the steps. If it cannot be started, each step falls back to
  running as its own program, as before. `chess_server.py --no-worker` forces the old way.
- **Scan: no separate position check, no trip across the board.** After the handle is lifted the arm goes to the scan stop next to
  the handle, and the sweep starts there; its first picture doubles as the check of the stored calibration. A scan that is
  followed by a press runs the other way round and ends next to the handle.
- **Scan: finding the board again only when the picture disagrees.** A gantry that was not at its parking place (a move that
  ended early) used to mean 18 s of finding the board again. Now the stored calibration is tried first.
- **Scan: the picture is prepared once per stop** instead of once per check.
- **Setting "After the robot's own move"** (web page, Engine card): look at the whole board again (default), or only at the stops
  that hold the squares the move touched. Captures and castling always get the whole board.
- **Lever:** the gripper comes down 6 mm from the carriage end stop (was 8 mm); every press is recorded in
  `press_history.jsonl` on the Pi; while waiting, the bridge is set again by camera if the handle reads neither up nor down.
- The command line of every robot program is now a function (`cli`) that the worker and the stand-alone program share.
- `deploy.sh`, `VERSION`, this file.

## 0.1.0 - 2026-12-12

The code as it ran on the robot when the repository was started: game service with web page and game database, board scan by
camera, moves, captures to the basket, castling, the turn lever. See the README for what it does.
