"""Writes models/walker/walker.glb: a body made of simple shapes, and its animations.

    python source/make_walker.py [where.glb]

Nothing is recorded: each animation is a way on the ground (a speed and a turn at each moment), steps that follow
it, and legs that reach these steps. A foot that is on the ground does not move at all until it leaves it.
Python alone is enough. The model looks towards +z, and +x is its left.
"""

import json
import math
import struct
import sys
from pathlib import Path

RATE = 30
FINE = 240
WALK, RUN = 1.5, 3.6
THIGH = SHIN = 0.46
ANKLE = 0.08
SIDE = 0.1
STAND = 0.985
TOE = 0.17
FAR = 0.41

# ---------------------------------------------------------------- numbers


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def scale(a, k):
    return tuple(x * k for x in a)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(a):
    return scale(a, 1.0 / math.sqrt(dot(a, a)))


def around(axis, angle):
    half = math.sin(angle / 2)
    return (axis[0] * half, axis[1] * half, axis[2] * half, math.cos(angle / 2))


def times(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def back(q):
    return (-q[0], -q[1], -q[2], q[3])


def turned(q, v):
    x, y, z, _ = times(times(q, (*v, 0.0)), back(q))
    return (x, y, z)


def of_axes(x, y, z):
    """The turn whose axes are these three."""
    trace = x[0] + y[1] + z[2]
    if trace > 0:
        s = math.sqrt(trace + 1) * 2
        q = ((y[2] - z[1]) / s, (z[0] - x[2]) / s, (x[1] - y[0]) / s, s / 4)
    elif x[0] > y[1] and x[0] > z[2]:
        s = math.sqrt(1 + x[0] - y[1] - z[2]) * 2
        q = (s / 4, (y[0] + x[1]) / s, (z[0] + x[2]) / s, (y[2] - z[1]) / s)
    elif y[1] > z[2]:
        s = math.sqrt(1 + y[1] - x[0] - z[2]) * 2
        q = ((y[0] + x[1]) / s, s / 4, (z[1] + y[2]) / s, (z[0] - x[2]) / s)
    else:
        s = math.sqrt(1 + z[2] - x[0] - y[1]) * 2
        q = ((z[0] + x[2]) / s, (z[1] + y[2]) / s, s / 4, (x[1] - y[0]) / s)
    size = math.sqrt(sum(part * part for part in q))
    return tuple(part / size for part in q)


X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)


def ease(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * u * (u * (6 * u - 15) + 10)


def mix(a, b, part):
    return a + (b - a) * part


# ---------------------------------------------------------------- the way on the ground


def ramp(*points):
    """A number that goes softly from one moment to the next: (time, value), (time, value)..."""

    def at(time):
        if time <= points[0][0]:
            return points[0][1]
        for (t0, v0), (t1, v1) in zip(points, points[1:]):
            if time <= t1:
                part = (time - t0) / (t1 - t0)
                return mix(v0, v1, part * part * (3 - 2 * part))
        return points[-1][1]

    return at


class Way:
    """Where the body is and where it looks, from long before the animation until long after."""

    AROUND = 4.0

    def __init__(self, length, speed, yaw):
        self.speed, self.yaw = speed, yaw
        count = int((length + 2 * self.AROUND) * FINE)
        self.places = [(0.0, 0.0)]
        for index in range(count):
            time = (index + 0.5) / FINE - self.AROUND
            x, z = self.places[-1]
            step = speed(time) / FINE
            self.places.append((x + math.sin(yaw(time)) * step, z + math.cos(yaw(time)) * step))
        start = self.at(0.0)
        self.places = [(x - start[0], z - start[1]) for x, z in self.places]

    def at(self, time):
        place = min(max((time + self.AROUND) * FINE, 0.0), len(self.places) - 1.001)
        index = int(place)
        (x0, z0), (x1, z1) = self.places[index], self.places[index + 1]
        return (mix(x0, x1, place - index), mix(z0, z1, place - index))

    def under(self, time, side):
        """Where a foot wants to be, for a body that is there at this moment."""
        (x, z), yaw = self.at(time), self.yaw(time)
        return (x + math.cos(yaw) * SIDE * side, z - math.sin(yaw) * SIDE * side, yaw + 0.1 * side)


# ---------------------------------------------------------------- the steps


def gait(speed):
    """How long two steps last, and which part of it a foot stays on the ground."""
    fast = min(max((speed - WALK) / (RUN - WALK), 0.0), 1.0)
    return mix(0.92, 0.66, fast), mix(0.58, 0.33, fast)


class Feet:
    """The steps of both feet: (leaves at, lands at, place where it lands)."""

    def __init__(self, way, begins=None, first=1, ends=None):
        """`first` is 1 for the left foot. Without `begins`, the steps never started; without `ends`, they never stop."""
        self.way = way
        self.steps = {1: [], -1: []}
        until = way.AROUND * 0.5
        length = len(way.places) / FINE - 2 * way.AROUND
        # the time where the foot lands
        side = first
        if begins is None:
            cycle, _ = gait(way.speed(0.0))
            count = math.ceil(until / (cycle / 2))
            count += count % 2
            time = -count * cycle / 2
        else:
            cycle, stay = gait(way.speed(begins + 0.3))
            time = begins + (1 - stay) * cycle
        self.rest = {foot: way.under(-way.AROUND, foot) for foot in (1, -1)}
        placed = dict(self.rest)
        final = {foot: way.under(length + way.AROUND, foot) for foot in (1, -1)}
        while time < length + until:
            cycle, stay = gait(max(way.speed(time), way.speed(time + 0.1)))
            if ends is not None and time > ends - 0.2:
                near = [math.dist(placed[foot][:2], final[foot][:2]) < 0.02 and abs(placed[foot][2] - final[foot][2]) < 0.05 for foot in (1, -1)]
                if all(near):
                    break
                place = final[side] if time > ends - 0.12 else way.under(time + stay * cycle / 2, side)
            else:
                place = way.under(time + stay * cycle / 2, side)
            self.steps[side].append((time - (1 - stay) * cycle, time, place))
            placed[side] = place
            time += cycle / 2
            side = -side
        for foot in (1, -1):
            self.leave_in_time(foot)

    def leave_in_time(self, side):
        """A foot leaves the ground before its leg is too short for it."""
        since, place = -self.way.AROUND, self.rest[side]
        for index, (leaves, lands, next_place) in enumerate(self.steps[side]):
            time = max(since + 0.08, leaves - 0.4)
            while time < leaves:
                hip = self.way.under(time, side)
                if math.dist(hip[:2], place[:2]) > FAR and math.dist(self.way.under(time + 0.02, side)[:2], place[:2]) > math.dist(hip[:2], place[:2]):
                    break
                time += 1 / 120
            self.steps[side][index] = (min(time, leaves), lands, next_place)
            since, place = lands, next_place

    def at(self, time, side):
        """x, z, yaw, how high the ankle is, how much the toes go down, and whether it is on the ground."""
        before = self.rest[side]
        for leaves, lands, place in self.steps[side]:
            if time < leaves:
                break
            if time < lands:
                u = (time - leaves) / (lands - leaves)
                part = ease(u)
                fast = min(max((self.way.speed(time) - WALK) / (RUN - WALK), 0.0), 1.0)
                far = min(math.dist(before[:2], place[:2]) / 0.8 + abs(place[2] - before[2]) * 0.3, 1.0)
                rise = (u ** 0.8) * (1 - u) * 2.1 * mix(0.3 + 0.7 * far, 1.0, fast)
                pitch = math.sin(math.pi * u / 0.55) * mix(0.7, 1.2, fast) if u < 0.55 else -math.sin(math.pi * (u - 0.55) / 0.45) * 0.25
                pitch *= mix(far, 1.0, fast)
                high = ANKLE + rise * mix(0.09, 0.3, fast) + max(math.sin(pitch), 0.0) * TOE * 0.6
                x, z, yaw = (mix(a, b, part) for a, b in zip(before, place))
                return x, z, yaw, high, pitch, False
            before = place
        return *before, ANKLE, 0.0, True


# ---------------------------------------------------------------- the body

BONES = [
    # name, parent, place from its parent
    ("Hips", None, (0.0, STAND, 0.0)),
    ("Spine", "Hips", (0.0, 0.08, 0.0)),
    ("Chest", "Spine", (0.0, 0.18, 0.0)),
    ("Neck", "Chest", (0.0, 0.26, 0.0)),
    ("Head", "Neck", (0.0, 0.08, 0.0)),
    ("LeftArm", "Chest", (0.2, 0.2, 0.0)),
    ("LeftForeArm", "LeftArm", (0.0, -0.28, 0.0)),
    ("LeftHand", "LeftForeArm", (0.0, -0.25, 0.0)),
    ("RightArm", "Chest", (-0.2, 0.2, 0.0)),
    ("RightForeArm", "RightArm", (0.0, -0.28, 0.0)),
    ("RightHand", "RightForeArm", (0.0, -0.25, 0.0)),
    ("LeftUpLeg", "Hips", (SIDE, 0.0, 0.0)),
    ("LeftLeg", "LeftUpLeg", (0.0, -THIGH, 0.0)),
    ("LeftFoot", "LeftLeg", (0.0, -SHIN, 0.0)),
    ("RightUpLeg", "Hips", (-SIDE, 0.0, 0.0)),
    ("RightLeg", "RightUpLeg", (0.0, -THIGH, 0.0)),
    ("RightFoot", "RightLeg", (0.0, -SHIN, 0.0)),
]
INDEX = {name: index for index, (name, _, _) in enumerate(BONES)}


def soft(values, wide, around_it):
    """The same values, each mixed with its neighbours. `around_it` tells whether the end meets the start."""
    reach = max(int(wide * 3), 1)
    weights = [math.exp(-0.5 * (step / wide) ** 2) for step in range(-reach, reach + 1)]
    count = len(values)
    out = []
    for index in range(count):
        total = 0.0
        for weight, step in zip(weights, range(-reach, reach + 1)):
            at = (index + step) % (count - 1) if around_it else min(max(index + step, 0), count - 1)
            total += values[at] * weight
        out.append(total / sum(weights))
    return out


def reach(hip, ankle, ahead):
    """The turns of a thigh and of a shin that bring the ankle there, the knee going ahead."""
    way = sub(ankle, hip)
    far = min(math.sqrt(dot(way, way)), (THIGH + SHIN) * 0.9995)
    way = unit(way)
    left = unit(cross(scale(way, -1.0), ahead))
    front = cross(left, scale(way, -1.0))
    bend = math.acos(min(max((THIGH**2 + far**2 - SHIN**2) / (2 * THIGH * far), -1.0), 1.0))
    knee = add(scale(way, math.cos(bend) * THIGH), scale(front, math.sin(bend) * THIGH))
    turns = []
    for part in (knee, sub(scale(way, far), knee)):
        up = scale(unit(part), -1.0)
        turns.append(of_axes(left, up, cross(left, up)))
    return turns, math.sqrt(dot(sub(ankle, hip), sub(ankle, hip))) - far


def poses(clip):
    """The place of the hips and the turn of each bone, for each picture of the animation."""
    way, feet, length, loops = clip["way"], clip["feet"], clip["length"], clip["loops"]
    count = round(length * RATE)
    moments = [length * index / count for index in range(count + 1)]
    seen = [{side: feet.at(time, side) for side in (1, -1)} for time in moments]
    fast = [min(max((way.speed(time) - WALK) / (RUN - WALK), 0.0), 1.0) for time in moments]
    # the hips: low enough for the legs to reach the ground, and thrown up between the steps of a run
    highs = []
    for time, both, quick in zip(moments, seen, fast):
        (x, z), yaw = way.at(time), way.yaw(time)
        high = STAND - 0.045 * min(way.speed(time) / WALK, 1.0) - 0.035 * quick
        for side, (fx, fz, _, up, _, down) in both.items():
            far = math.dist((x + math.cos(yaw) * SIDE * side, z - math.sin(yaw) * SIDE * side), (fx, fz))
            if down:
                high = min(high, up + math.sqrt(max((0.985 * (THIGH + SHIN)) ** 2 - far**2, 0.3)))
        if not any(both[side][5] for side in (1, -1)):
            high += 0.07 * quick
        highs.append(high)
    highs = soft(highs, 1.3, loops)
    for index, (time, both) in enumerate(zip(moments, seen)):
        for side, (fx, fz, _, up, _, down) in both.items():
            if down:
                far = math.dist(way.under(time, side)[:2], (fx, fz))
                highs[index] = min(highs[index], up + math.sqrt(max((0.998 * (THIGH + SHIN)) ** 2 - far**2, 0.3)))
    # how far the right foot is before the left one: the arms and the chest go with it
    strides = []
    for time, both in zip(moments, seen):
        yaw = way.yaw(time)
        strides.append(((both[-1][0] - both[1][0]) * math.sin(yaw) + (both[-1][1] - both[1][1]) * math.cos(yaw)) / 2)
    strides = soft(strides, 1.5, loops)
    step = 1 / FINE
    faster = soft([(way.speed(time + step) - way.speed(time - step)) / (2 * step) for time in moments], 3, loops)
    round_it = soft([(way.yaw(time + step) - way.yaw(time - step)) / (2 * step) * way.speed(time) for time in moments], 3, loops)
    out, short = [], 0.0
    for index, (time, both, quick) in enumerate(zip(moments, seen, fast)):
        (x, z), yaw = way.at(time), way.yaw(time)
        hips = (x, highs[index], z)
        whole = around(Y, yaw)
        turns = {"Hips": whole}
        calm = 1.0 - min(way.speed(time) / 0.5, 1.0)
        breath = math.sin(time / length * math.tau * round(max(length / 2.4, 1))) * 0.02 * calm if loops else 0.0
        lean = 0.02 + 0.04 * min(way.speed(time) / WALK, 1.0) + 0.12 * quick + min(max(faster[index] * 0.035, -0.25), 0.25) + breath
        side_lean = -min(max(round_it[index] * 0.03, -0.25), 0.25)
        twist = -strides[index] * mix(0.35, 0.55, quick)
        spine = times(around(Z, side_lean / 2), times(around(X, lean / 2), around(Y, twist / 2)))
        turns["Spine"] = turns["Chest"] = spine
        turns["Neck"] = back(spine)
        turns["Head"] = back(spine)
        swing = strides[index] * mix(0.95, 1.7, quick)
        for name, sign in (("Left", 1), ("Right", -1)):
            open_ = around(Z, sign * mix(0.12, 0.2, quick))
            turns[name + "Arm"] = times(open_, around(X, -swing * sign + 0.35 * quick))
            turns[name + "ForeArm"] = around(X, -mix(0.2 + 0.25 * min(way.speed(time) / WALK, 1.0), 1.6, quick) - max(swing * sign, 0.0) * 0.4)
            turns[name + "Hand"] = (0.0, 0.0, 0.0, 1.0)
        for name, side in (("Left", 1), ("Right", -1)):
            fx, fz, foot_yaw, up, pitch, _ = both[side]
            hip = add(hips, turned(whole, (SIDE * side, 0.0, 0.0)))
            middle = mix(yaw, foot_yaw, 0.5)
            (thigh, shin), missing = reach(hip, (fx, up, fz), (math.sin(middle), 0.0, math.cos(middle)))
            if both[side][5]:
                short = max(short, missing)
            foot = times(around(Y, foot_yaw), around(X, pitch))
            turns[name + "UpLeg"] = times(back(whole), thigh)
            turns[name + "Leg"] = times(back(thigh), shin)
            turns[name + "Foot"] = times(back(shin), foot)
        out.append((hips, turns))
    if short > 0.001:
        print(f"{clip['name']}: a leg is {short * 100:.1f} cm too short")
    return moments, out


# ---------------------------------------------------------------- the animations


def clip(name, length, speed, yaw=lambda time: 0.0, loops=False, **steps):
    way = Way(length, speed, yaw)
    return {"name": name, "length": length, "loops": loops, "way": way, "feet": Feet(way, **steps)}


def animations():
    still = lambda time: 0.0
    walk, run = lambda time: WALK, lambda time: RUN
    turn = math.radians
    yield clip("Idle", 2.4, still, loops=True, begins=-3.0, ends=-3.0)
    yield clip("Walk", gait(WALK)[0], walk, loops=True)
    yield clip("Run", gait(RUN)[0], run, loops=True)
    for name, side in (("left", 1), ("right", -1)):

        def bend(degrees, side=side):
            return lambda time: side * turn(degrees) * time

        def corner(begins, ends, degrees, side=side):
            return ramp((begins, 0.0), (ends, side * turn(degrees)))

        yield clip(f"Walk {name}", gait(WALK)[0], lambda time: 1.4, bend(80), loops=True)
        yield clip(f"Run {name}", gait(RUN)[0], lambda time: 3.4, bend(105), loops=True)
        yield clip(f"Walk start, {name} foot", 1.6, ramp((0.15, 0.0), (0.7, WALK)), begins=0.15, first=side)
        yield clip(f"Run start, {name} foot", 1.7, ramp((0.12, 0.0), (0.85, RUN)), begins=0.12, first=side)
        yield clip(f"Walk stop, {name} foot", 1.7, ramp((0.1, WALK), (0.75, 0.0)), first=side, ends=0.75)
        yield clip(f"Run stop, {name} foot", 2.0, ramp((0.1, RUN), (1.0, 0.0)), first=side, ends=1.0)
        for degrees, long in ((90, 0.75), (180, 1.05)):
            yield clip(f"Turn {name} {degrees}", long + 0.85, still, corner(0.1, 0.1 + long, degrees), begins=0.08, first=side, ends=0.1 + long)
            late = 0.1 + long * 0.45
            yield clip(
                f"Walk start {name} {degrees}", long + 1.35, ramp((late, 0.0), (long + 0.35, WALK)), corner(0.08, 0.08 + long, degrees), begins=0.1, first=side
            )
            yield clip(
                f"Run start {name} {degrees}", long + 1.5, ramp((late, 0.0), (long + 0.6, RUN)), corner(0.06, 0.06 + long * 0.9, degrees), begins=0.08, first=side
            )
        for foot, first in (("left", 1), ("right", -1)):
            which = f"{name}, {foot} foot"
            yield clip(f"Walk about {which}", 2.3, ramp((0.1, WALK), (0.6, 0.15), (0.85, 0.15), (1.4, WALK)), corner(0.3, 1.15, 180), first=first)
            yield clip(f"Run about {which}", 2.6, ramp((0.05, RUN), (0.65, 0.3), (0.85, 0.3), (1.65, RUN)), corner(0.4, 1.15, 180), first=first)
            for degrees, long, slow in ((45, 0.3, 1.35), (90, 0.45, 1.05), (135, 0.6, 0.7)):
                speed = ramp((0.0, WALK), (0.1 + long / 2, slow), (0.2 + long, WALK))
                yield clip(f"Walk corner {degrees} {which}", long + 1.1, speed, corner(0.08, 0.08 + long, degrees), first=first)
            for degrees, long, slow in ((45, 0.3, 3.1), (90, 0.5, 2.1)):
                speed = ramp((0.0, RUN), (0.1 + long / 2, slow), (0.35 + long, RUN))
                yield clip(f"Run corner {degrees} {which}", long + 1.2, speed, corner(0.08, 0.08 + long, degrees), first=first)
        yield clip(f"Walk to run, {name} foot", 1.6, ramp((0.05, WALK), (0.7, RUN)), first=side)
        yield clip(f"Run to walk, {name} foot", 1.7, ramp((0.05, RUN), (0.75, WALK)), first=side)


# ---------------------------------------------------------------- the shapes

LIGHT, DARK, MARK = 0, 1, 2
COLORS = [("Shell", (0.78, 0.76, 0.7)), ("Joints", (0.05, 0.055, 0.065)), ("Mark", (0.9, 0.32, 0.05))]


def capsule(a, b, r0, r1, flat=1.0, sides=14, rings=4):
    """A round stick from one place to another, thinner at one end if asked. `flat` makes it less deep than wide."""
    way = sub(b, a)
    long = math.sqrt(dot(way, way))
    up = unit(way) if long > 1e-6 else Y
    left = unit(cross(up, Z)) if abs(up[2]) < 0.9 else X
    front = cross(left, up)
    rows = [(a, r0, -math.pi / 2 + math.pi / 2 * ring / rings) for ring in range(rings + 1)]
    rows += [(b, r1, math.pi / 2 * ring / rings) for ring in range(rings + 1)]
    points, normals, faces = [], [], []
    for middle, radius, slope in rows:
        for side in range(sides):
            angle = math.tau * side / sides
            out = add(scale(left, math.cos(angle)), scale(front, math.sin(angle)))
            normal = add(scale(out, math.cos(slope)), scale(up, math.sin(slope)))
            place = scale(normal, radius)
            points.append(add(middle, (place[0], place[1], place[2] * flat)))
            normals.append(unit((normal[0], normal[1], normal[2] / flat)))
    for row in range(len(rows) - 1):
        for side in range(sides):
            a0, a1 = row * sides + side, row * sides + (side + 1) % sides
            b0, b1 = a0 + sides, a1 + sides
            faces += [(a0, b0, a1), (a1, b0, b1)]
    p, q, r = (points[index] for index in faces[len(faces) // 2])
    if dot(cross(sub(q, p), sub(r, p)), normals[faces[len(faces) // 2][0]]) < 0:
        faces = [(a, c, b) for a, b, c in faces]
    return points, normals, faces


def shapes():
    """(bone, color, shape), each shape seen from its bone."""
    yield "Hips", DARK, capsule((-0.07, 0.02, 0.0), (0.07, 0.02, 0.0), 0.095, 0.095)
    yield "Spine", LIGHT, capsule((0.0, 0.03, 0.0), (0.0, 0.14, 0.0), 0.1, 0.11, 0.85)
    yield "Chest", LIGHT, capsule((-0.085, 0.12, 0.0), (0.085, 0.12, 0.0), 0.13, 0.13, 0.85)
    yield "Chest", MARK, capsule((-0.05, 0.12, 0.105), (0.05, 0.12, 0.105), 0.02, 0.02)
    yield "Neck", DARK, capsule((0.0, -0.02, 0.0), (0.0, 0.06, 0.0), 0.05, 0.05)
    yield "Head", LIGHT, capsule((0.0, 0.06, 0.0), (0.0, 0.14, 0.0), 0.095, 0.105)
    yield "Head", DARK, capsule((-0.05, 0.12, 0.068), (0.05, 0.12, 0.068), 0.042, 0.042)
    for name in ("Left", "Right"):
        yield name + "Arm", DARK, capsule((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.065, 0.065)
        yield name + "Arm", LIGHT, capsule((0.0, -0.05, 0.0), (0.0, -0.24, 0.0), 0.05, 0.042)
        yield name + "ForeArm", DARK, capsule((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.045, 0.045)
        yield name + "ForeArm", LIGHT, capsule((0.0, -0.04, 0.0), (0.0, -0.21, 0.0), 0.042, 0.034)
        yield name + "Hand", DARK, capsule((0.0, -0.02, 0.0), (0.0, -0.08, 0.01), 0.038, 0.03)
        yield name + "UpLeg", DARK, capsule((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.085, 0.085)
        yield name + "UpLeg", LIGHT, capsule((0.0, -0.06, 0.0), (0.0, -THIGH + 0.05, 0.0), 0.08, 0.06)
        yield name + "Leg", DARK, capsule((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.06, 0.06)
        yield name + "Leg", LIGHT, capsule((0.0, -0.05, 0.0), (0.0, -SHIN + 0.06, 0.0), 0.056, 0.042)
        yield name + "Foot", MARK if name == "Left" else DARK, capsule((0.0, -0.04, -0.03), (0.0, -0.045, 0.12), 0.04, 0.035)


# ---------------------------------------------------------------- the file


class File:
    def __init__(self):
        self.data = bytearray()
        self.views, self.accessors = [], []

    def put(self, rows, kind, component=5126, target=None, bounds=False):
        wide = {"SCALAR": 1, "VEC3": 3, "VEC4": 4, "MAT4": 16}[kind]
        flat = [part for row in rows for part in (row if wide > 1 else (row,))]
        letter = {5126: "f", 5123: "H", 5125: "I", 5121: "B"}[component]
        while len(self.data) % 4:
            self.data.append(0)
        view = {"buffer": 0, "byteOffset": len(self.data), "byteLength": len(flat) * struct.calcsize(letter)}
        if target:
            view["target"] = target
        self.data += struct.pack(f"<{len(flat)}{letter}", *flat)
        accessor = {"bufferView": len(self.views), "componentType": component, "count": len(rows), "type": kind}
        if bounds:
            columns = [flat[index::wide] for index in range(wide)]
            exact = [struct.unpack("<f", struct.pack("<f", value))[0] for value in [*map(min, columns), *map(max, columns)]]
            accessor["min"], accessor["max"] = exact[:wide], exact[wide:]
        self.views.append(view)
        self.accessors.append(accessor)
        return len(self.accessors) - 1


def write(where):
    file = File()
    rest = {}
    for name, parent, place in BONES:
        rest[name] = add(rest[parent], place) if parent else place
    nodes = [{"name": "Walker", "children": [1, 1 + len(BONES)]}]
    for name, _, place in BONES:
        node = {"name": name, "translation": list(place)}
        children = [1 + INDEX[own] for own, parent, _ in BONES if parent == name]
        if children:
            node["children"] = children
        nodes.append(node)
    nodes.append({"name": "Shapes", "mesh": 0, "skin": 0})

    parts = {color: ([], [], [], [], []) for color in range(len(COLORS))}
    for bone, color, (points, normals, faces) in shapes():
        all_points, all_normals, joints, weights, corners = parts[color]
        first = len(all_points)
        all_points += [add(rest[bone], point) for point in points]
        all_normals += normals
        joints += [(INDEX[bone], 0, 0, 0)] * len(points)
        weights += [(1.0, 0.0, 0.0, 0.0)] * len(points)
        corners += [first + index for face in faces for index in face]
    primitives = []
    for color, (points, normals, joints, weights, corners) in parts.items():
        attributes = {
            "POSITION": file.put(points, "VEC3", target=34962, bounds=True),
            "NORMAL": file.put(normals, "VEC3", target=34962),
            "JOINTS_0": file.put(joints, "VEC4", 5121, target=34962),
            "WEIGHTS_0": file.put(weights, "VEC4", target=34962),
        }
        primitives.append({"attributes": attributes, "indices": file.put(corners, "SCALAR", 5125, target=34963), "material": color})
    binds = [(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, *scale(rest[name], -1.0), 1) for name, _, _ in BONES]
    skins = [{"joints": [1 + index for index in range(len(BONES))], "inverseBindMatrices": file.put(binds, "MAT4"), "skeleton": 1}]

    movements = []
    for own in animations():
        moments, frames = poses(own)
        clock = file.put(moments, "SCALAR", bounds=True)
        samplers, channels = [], []

        def track(bone, path, rows, kind):
            channels.append({"sampler": len(samplers), "target": {"node": 1 + INDEX[bone], "path": path}})
            samplers.append({"input": clock, "output": file.put(rows, kind), "interpolation": "LINEAR"})

        track("Hips", "translation", [hips for hips, _ in frames], "VEC3")
        for name, _, _ in BONES:
            turns = [turns[name] for _, turns in frames]
            for index in range(1, len(turns)):
                if sum(a * b for a, b in zip(turns[index - 1], turns[index])) < 0:
                    turns[index] = tuple(-part for part in turns[index])
            if not name.endswith("Hand"):
                track(name, "rotation", turns, "VEC4")
        movements.append({"name": own["name"], "samplers": samplers, "channels": channels})

    document = {
        "asset": {"version": "2.0", "generator": "make_walker.py"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": nodes,
        "meshes": [{"name": "Shapes", "primitives": primitives}],
        "skins": skins,
        "materials": [
            {"name": name, "pbrMetallicRoughness": {"baseColorFactor": [*color, 1.0], "metallicFactor": 0.0, "roughnessFactor": 0.55}} for name, color in COLORS
        ],
        "animations": movements,
        "accessors": file.accessors,
        "bufferViews": file.views,
        "buffers": [{"byteLength": len(file.data)}],
    }
    text = json.dumps(document, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    file.data += b"\0" * (-len(file.data) % 4)
    whole = 12 + 8 + len(text) + 8 + len(file.data)
    where.parent.mkdir(parents=True, exist_ok=True)
    with where.open("wb") as out:
        out.write(struct.pack("<4sII", b"glTF", 2, whole))
        out.write(struct.pack("<I4s", len(text), b"JSON") + text)
        out.write(struct.pack("<I4s", len(file.data), b"BIN\0") + file.data)
    seconds = sum(own["length"] for own in animations())
    print(f"{where}: {len(movements)} animations, {seconds:.1f} s, {whole // 1024} KB")


if __name__ == "__main__":
    own = Path(__file__).resolve().parent.parent / "models" / "walker" / "walker.glb"
    write(Path(sys.argv[1]) if len(sys.argv) > 1 else own)
