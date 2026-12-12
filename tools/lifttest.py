"""lifttest.py [n]: find the gripper's top stop n times (lever.lift) and print the hard and the gentle stop each time."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boardscan as bs, lever
n = int(sys.argv[1]) if len(sys.argv) > 1 else 3; rig = bs.Rig()
try:
    for k in range(n):
        rig.C.cap = 0.3; rig.C.drive(rig.C.pos() + 150, timeout=4); rig.C.coast(); time.sleep(0.3)      # come down 2.5 cm first, as after a press
        rose = lever.lift(rig); ref = json.load(open(bs.GRIP_REF_FILE)); print(k, "rose", round(rose), "hard", round(ref["hard"]), "gentle", ref["gentle"] and round(ref["gentle"]), "kept", round(ref["C_stop"]), "parked at", round(rig.C.pos()), flush=True)
finally: rig.close()
os._exit(0)
