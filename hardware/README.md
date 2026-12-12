# Hardware files

## ldraw/

LDraw models of the build. Open them with BrickLink Studio, LeoCAD or LDView.

| File | What it is |
|---|---|
| `MOC-172438_3Lego1Math_Chess_Robot.ldr` | The robot as designed: MOC-172438 "Chess Robot" by [3Lego1Math](https://rebrickable.com/users/3Lego1Math/mocs/), exported from the Studio file |
| `MOC-172438_3Lego1Math_Chess_Robot_floor_plates.ldr` | The same model with the floor plates |
| `MOC-172438_3Lego1Math_Chess_Robot_chess_board.ldr` | The same model with the chess board |
| `MOC-172438_3Lego1Math_Chess_Robot_pi.ldr` | **Our modified model**, the Raspberry Pi conversion: the hub replaced by the printed Pi carrier, the camera frame added |
| `rebrickable_parts_moc-172438.csv` | Parts list of the MOC as exported from Rebrickable |

**Credit: the robot is the design of [3Lego1Math](https://rebrickable.com/users/3Lego1Math/mocs/), "Chess Robot",
[MOC-172438 on Rebrickable](https://rebrickable.com/mocs/MOC-172438/3Lego1Math/chess-robot/).** The first three
files are his model as exported. The fourth is our modified version of it. His building instructions are not part of this
repository: get them from the MOC's page. The MIT licence of this repository does not cover his design.

The descriptions above go by the file names and sizes; the three variants differ from the first file by a few dozen added lines.
Changes made to the robot after these files were drawn are not in them: the bridge now travels further back than in the
original build (it has no stop at the back end of its rail any more), and the camera is mounted turned half round and tilted
about 10 degrees toward the basket.

## printed/

3D-printed parts of the Pi conversion (see `docs/Chess_Robot_Pi_Conversion_Instructions.pdf`).

| File | What it is |
|---|---|
| `ChessRobot_Pi_Carrier.stl` | Carrier that takes the place of the LEGO hub on the same 12 pins and holds the Pi 3A+ with the Build HAT. 69 x 89.5 x 70.5 mm as printed |
| `ChessRobot_Battery_Box_2S.stl` | Optional clip-on box for a 2S LiPo. 81.5 x 29.5 x 49.5 mm |
| `ChessRobot_Pin_Fit_Test.stl` | Small test piece to check the fit of the pin holes on your printer before printing the carrier |
| `ChessRobot_Pin_Size_Ladder.stl`, `ChessRobot_Pin_Size_Ladder_guide.png` | Pin holes in a row of sizes, and the guide to reading it |
| `pin_coupler_2x20.stl` | Pin coupler (not described in the conversion instructions; check before relying on it) |

### printed/third_party/

`pi_cam_technic_adaptor_v2.stl` is the "Raspberry Pi Camera to Lego Technic adaptor" by ralphius (published 2022-05-08);
`pi_cam_technic_adaptor_source.pdf` is its model page as downloaded. `pi_cam_technic_adaptor_v2_mm.stl` is the same part
rescaled to millimetres. It is someone else's design and stays under its author's terms; the MIT licence of this repository does not cover it.
