"""Writes scenes/Walk around.json: a floor with a line at each two meters, a body that the player leads, and one
that follows it.

    python source/make_demo.py
"""

import json
import math
from pathlib import Path

MODEL = "models/walker/walker.glb"
objects = []


def put(name, kind, place, scale=(1.0, 1.0, 1.0), turn=(0.0, 0.0, 0.0, 1.0), color=(1.0, 1.0, 1.0), **more):
    fields = {"name": name, "position": place, "scale": scale, "rotation": turn, "id": len(objects) + 1, "kind": kind, "color": color}
    fields |= {"metallic": 0.0, "roughness": 0.8, "intensity": 0.0, "body": "None", "script": None, "material": None, "tiling": 1.0, "emission": 0.0}
    objects.append(fields | more)


def around_y(degrees):
    half = math.radians(degrees) / 2
    return (0.0, math.sin(half), 0.0, math.cos(half))


def body(name, place, turn, values):
    put(
        name, {"Model": MODEL}, place, turn=around_y(turn), body="Character", script="motion", script_values={"motion": values},
        animation={"Clip": "Idle"}, pose={"moves": True, "turns": True},
    )


put("Sun", "Sun", (0.0, 10.0, 0.0), turn=(-0.3214, 0.3214, 0.117, 0.883), color=(1.0, 0.94, 0.86), intensity=9000.0)
put("Camera", "Camera", (0.0, 3.2, 6.5), turn=(-0.13, 0.0, 0.0, 0.9915), script="follow_camera", script_values={"follow_camera": {"target": "Hero"}})
put("Floor", "Plane", (0.0, 0.0, 0.0), scale=(60.0, 1.0, 60.0), color=(0.32, 0.34, 0.36), body="Static")
for index in range(-15, 16):
    wide = 0.05 if index % 5 == 0 else 0.02
    put(f"Line x {index}", "Cube", (index * 2.0, 0.0, 0.0), scale=(wide, 0.004, 60.0), color=(0.62, 0.64, 0.66), folder="Lines")
    put(f"Line z {index}", "Cube", (0.0, 0.0, index * 2.0), scale=(60.0, 0.004, wide), color=(0.62, 0.64, 0.66), folder="Lines")
for index, (x, z, high) in enumerate([(-6.0, -6.0, 1.0), (7.0, -4.0, 2.0), (-8.0, 5.0, 1.5), (5.0, 8.0, 0.8)]):
    put(f"Block {index + 1}", "Cube", (x, high / 2, z), scale=(1.6, high, 1.6), color=(0.75, 0.42, 0.2), body="Static", folder="Blocks")
body("Hero", (0.0, 0.02, 0.0), 180.0, {"camera": "Camera"})
body("Friend", (-3.0, 0.02, -2.0), 90.0, {"keys": False, "follow": "Hero"})

scene = {"version": 1, "objects": objects}
where = Path(__file__).resolve().parent.parent / "scenes" / "Walk around.json"
where.parent.mkdir(exist_ok=True)
where.write_text(json.dumps(scene, indent=1) + "\n", encoding="utf-8", newline="\n")
print(where, len(objects))
