# Hardware files

## ldraw/

LDraw models of the build. Open them with BrickLink Studio, LeoCAD or LDView.

| File | What it is |
|---|---|
| `MOC-172438_3Lego1Math_Chess_Robot.ldr` | The robot as designed: MOC-172438 "Chess Robot" by 3Lego1Math (author in the file: Bert Lindeman), exported from the Studio file |
| `MOC-172438_3Lego1Math_Chess_Robot_floor_plates.ldr` | The same model with the floor plates |
| `MOC-172438_3Lego1Math_Chess_Robot_chess_board.ldr` | The same model with the chess board |
| `MOC-172438_3Lego1Math_Chess_Robot_pi.ldr` | The Raspberry Pi conversion: the hub replaced by the printed Pi carrier, the camera frame added |
| `rebrickable_parts_moc-172438.csv` | Parts list of the MOC as exported from Rebrickable |

The LEGO design is the work of its designer. The building instructions are his and are not part of this repository: get them
from the MOC's page on Rebrickable. **Before this repository is made public, check the terms under which the MOC was obtained**:
if they do not allow the model files to be shared, leave the first three files (and anything derived from them) out of the
public history.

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
rescaled to millimetres. It is someone else's design: keep the credit, and check its licence on the model page before the
repository is made public.
