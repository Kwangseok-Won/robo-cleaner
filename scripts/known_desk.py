"""What the robot knows of its desk, and where a person may turn its joints.

The simulator knows where everything stands, but a real arm could not ask it. This robot
knows what the camera above the desk has shown, what its joints and its jaws tell, and
what it has done since then: which box it has taken, and where it has put it down. Only
tests compare that with the truth.

All of this stands around the arm in a second model. Before scripts/web_control.py turns
a joint, objection() looks there where the arm would be:

- The arm and the box in its jaws keep clear_m away from everything. What is nearer
  already may only go away.
- Only the jaws may touch a box, and only while they close.
- When a box may lie anywhere, no part comes lower than the tower was. What is there
  already may only rise.
- What is deep inside of something, such as a full bin, may only take the shortest way
  out.
"""

from functools import cache
from typing import NamedTuple

import mujoco as mj
import multi_bin as bins
import numpy as np
import pick_place as pick
import stack_boxes as stack
from pick_poc import PAN, TIP

from robo_cleaner.config import load_config
from robo_cleaner.io.sim import ARM

SETUP = load_config()["web_control"]
JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")
JOINTS = (*JOINTS, "gripper")
JAW = "moving_jaw_so101_v1"
UPPER, LOWER = "box", "lower box"  # of the tower. Only the upper one has a mark
UNSEEN = "unseen"
# sense() refuses a bin that stands more askew. It does not tell the heading, so a bin
# takes the room here of any that may stand so.
C, S = np.cos(limit := np.deg2rad(stack.STACK["alignment_max_deg"])), np.sin(limit)
OUTSIDE, INSIDE = bins.HALF * (C + S), pick.CONFIG["bin_inside_m"] / 2 / (C + S)


class Box(NamedTuple):
    place: np.ndarray  # its middle on the desk
    foot: float  # above the desk
    yaw: float

    @property
    def middle(self):
        return np.array([*self.place, pick.DESK + self.foot + stack.HEIGHT / 2])


class KnownDesk:
    """At first nothing is known but the desk itself."""

    def __init__(self, area):
        self.area = area
        self.bins = {}  # the middle of every bin, by its number
        self.empty = ()  # the bins whose floor the camera has seen
        self.boxes = {}  # those of the tower that stand somewhere, by their names
        self.held = None  # the one in the jaws: name, middle and half its size there
        self.lost = {UPPER, LOWER}  # those that may lie anywhere
        self.arm = self.data = None  # the second model, made when it is needed

    # What the robot sees, feels and does

    def see(self, observation, tower=True):
        """What sense() has read in a photograph. It finds the mark of the upper box,
        on the lower one or on the desk. Nobody sees the lower one. It stays where it
        was, but when it carries the other one, it cannot be far from there."""
        self.bins, self.empty = observation.bins, observation.empty
        box = Box(observation.spot, tower * stack.HEIGHT, observation.yaw)
        found = {UPPER: box}
        if tower:
            lower = self.boxes.get(LOWER)
            if not lower or np.linalg.norm(lower.place - box.place) > stack.SIZE[1] / 2:
                lower = box._replace(foot=0.0)
            found[LOWER] = lower
        self._stand(found)

    def feel(self, holds, angles):
        """Whether the jaws hold a box after a movement. None: that is not clear."""
        if holds is None:
            self.held = None
            self.lose(UPPER, LOWER)
        elif holds and not self.held:
            self.grip(angles)
        elif self.held and not holds:
            self.let_go(angles)
        elif not holds:
            self.push(angles)

    def push(self, angles):
        """The jaw that closes pushes a box before it, towards the other one."""
        *_, gaps = self._at(angles)
        jaw, (_, axes) = self.arm.body(JAW).id, self._hand()
        gaps = {self._name(thing): gap for (p, thing), gap in gaps.items() if p == jaw}
        for name, box in self.boxes.items():
            if (gap := gaps.get(name, 0.0)) < 0:
                box = box._replace(place=box.place + gap * axes[:2, 0])
                self._stand({name: box})

    def lose(self, *names):
        """These boxes may lie anywhere from now on."""
        self.boxes = {n: box for n, box in self.boxes.items() if n not in names}
        self.lost, self.arm = self.lost | {*names}, None

    def grip(self, angles):
        """The jaws have closed at these angles. The box between them goes where the
        hand goes from now on. Another one that they touch may come along."""
        tip, _, gaps = self._at(angles)
        touched = {self._name(thing) for (_, thing), gap in gaps.items() if gap < 0}
        far = {n: np.linalg.norm(box.middle - tip) for n, box in self.boxes.items()}
        name = min(far, key=far.get, default=UPPER)
        if far.get(name, np.inf) > np.linalg.norm(stack.SIZE) / 2:
            self.lose(UPPER, LOWER)  # nobody knows what this is
            return
        self.lose(*touched & self.boxes.keys() - {name})
        box, (place, axes) = self.boxes[name], self._hand()
        # The jaw that closes comes along the first axis of the hand and has pushed the
        # box against the other. The tip lies in the middle of 40 mm, its short side.
        middle = axes.T @ (box.middle - place)
        long = abs(axes.T @ [np.cos(box.yaw), np.sin(box.yaw), 0]).argmax()
        half = stack.SIZE[[0, 1, 2] if long == 0 else [1, 0, 2]] / 2
        middle[0] = (axes.T @ (tip - place))[0] + half[0] - stack.SIZE[1] / 2
        self.boxes = {n: other for n, other in self.boxes.items() if n != name}
        self.held, self.arm = (name, middle, half), None

    def let_go(self, angles, number=None):
        """The jaws hold it no more. It stands in the bin with this number, or where the
        hand is. From too high it may have fallen anywhere."""
        self._at(angles)
        place, axes = self._hand()
        name, middle, half = self.held
        x, y, z = place + axes @ middle
        spot = np.array([x, y])
        if number:
            spot, z = self.bins[number], pick.DESK + stack.HEIGHT / 2
        inside = [abs(other - spot).max() < INSIDE for other in self.bins.values()]
        under = [
            box.foot + stack.HEIGHT
            for box in self.boxes.values()
            if np.linalg.norm(box.place - spot) < stack.SIZE[1] / 2
        ]
        foot = max([any(inside) * bins.FLOOR, *under])
        long = axes[:, half.argmax()]
        box = Box(spot, foot, np.arctan2(long[1], long[0]))
        self.held = self.arm = None
        if z - box.middle[2] <= SETUP["drop_max_m"]:
            self._stand({name: box})
        else:
            self.lose(name)

    def _stand(self, boxes):
        """These stand there now. The second model has to be made again."""
        self.boxes, self.lost = self.boxes | boxes, self.lost - boxes.keys()
        self.arm = None

    def _hand(self):
        hand = self.data.body("gripper")
        return hand.xpos.copy(), hand.xmat.reshape(3, 3).copy()

    # What a joint may do

    def objection(self, joint, now, goal):
        """Why this joint may not turn the arm from its angles now to these, or an empty
        text."""
        _, places, gaps = self._at(now)
        low, high = self.arm.jnt_range[joint]
        if not low <= goal[joint] <= high:
            return "End of the joint"
        tip, new_places, new_gaps = self._at(goal)
        out = (tip[:2] - PAN) / np.linalg.norm(tip[:2] - PAN)
        for way in (out, [1, 0], [-1, 0], [0, 1], [0, -1]):  # it goes on for a little
            if not self.area.contains(tip + SETUP["nearer_m"] * np.array([*way, 0])):
                return "End of the workspace"
        closes = joint == len(JOINTS) - 1 and goal[joint] < now[joint]
        wrong = set()
        for (part, thing), gap in new_gaps.items():
            name, before = self._name(thing), gaps.get((part, thing), np.inf)
            if closes and "box" in name:
                continue
            least = before - SETUP["nearer_m"]
            if before < -SETUP["clear_m"]:  # deep inside: it has to leave, not to slide
                ways = (new_places - places)[self.arm.geom_bodyid == part]
                least = before + np.linalg.norm(ways, axis=1).max() / np.sqrt(2)
            if gap < least:
                wrong.add(name)
        if wrong == {UNSEEN}:
            return "The camera has not shown what stands there"
        return f"Touches the {min(wrong - {UNSEEN})}" if wrong else ""

    def _at(self, angles):
        """The arm at these angles: where its tip and all shapes are, and how near every
        part of it is to a thing, when that is nearer than it should be."""
        if self.arm is None:
            self.arm = self._built()
            self.data = mj.MjData(self.arm)
        self.data.qpos[:] = angles
        mj.mj_kinematics(self.arm, self.data)
        mj.mj_comPos(self.arm, self.data)
        mj.mj_collision(self.arm, self.data)
        gaps = {}
        for contact in self.data.contact:
            thing, shape = sorted(contact.geom)  # the desk and all on it come first
            part = self.arm.geom_bodyid[shape]
            if part == self.foot and self._name(thing) != "arm":
                continue  # nothing else can stand where the arm stands
            gaps[part, thing] = min(contact.dist, gaps.get((part, thing), np.inf))
        return self.data.site(TIP).xpos.copy(), self.data.geom_xpos.copy(), gaps

    def _name(self, geom):
        """What stands there. The arm may also meet itself."""
        name, sign, _ = self.arm.geom(geom).name.partition("/")
        return name if sign else "arm"

    def _built(self):
        """The arm, the box in its jaws and all that stands around it."""
        spec = _arm().copy()
        for name, high in ("desk", 0), (UNSEEN, 2 * stack.HEIGHT):
            if name != UNSEEN or self.lost:
                spec.worldbody.add_geom(
                    name=f"{name}/",
                    type=mj.mjtGeom.mjGEOM_PLANE,
                    pos=[0, 0, pick.DESK + high],
                    size=[0, 0, 1],  # as wide as anything
                    margin=SETUP["clear_m"],
                )
        for count, (name, middle, half, yaw) in enumerate(self._things()):
            spec.worldbody.add_geom(
                name=f"{name}/{count}",
                type=mj.mjtGeom.mjGEOM_BOX,
                pos=middle,
                size=half,
                quat=[np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)],
                margin=SETUP["clear_m"],
            )
        if self.held:
            (_, middle, half), slip = self.held, np.array([0, 0, SETUP["slip_m"] / 2])
            spec.body("gripper").add_geom(
                type=mj.mjtGeom.mjGEOM_BOX, pos=middle - slip, size=half + slip
            )
        arm = spec.compile()
        self.foot = arm.body("shoulder").id
        return arm

    def _things(self):
        """The bins and the boxes as upright blocks: name, middle, half of the size and
        heading."""

        def block(name, place, half, low, high, yaw=0.0):
            middle = [*place, pick.DESK + (low + high) / 2]
            return name, middle, [*half, (high - low) / 2], yaw

        for number, place in self.bins.items():
            name, half = f"bin {number}", np.full(2, OUTSIDE)
            if number in self.empty:
                yield block(name, place, half, 0, bins.FLOOR)
                for way in np.array([[1, 0], [-1, 0], [0, 1], [0, -1]]):
                    wall = np.where(way, (OUTSIDE - INSIDE) / 2, OUTSIDE)
                    beside = place + way * (OUTSIDE + INSIDE) / 2
                    yield block(name, beside, wall, 0, bins.RIM)
            else:  # a box may stand anywhere in it
                yield block(name, place, half, 0, bins.FLOOR + stack.HEIGHT)
            tab = bins.TASK["tab_m"] / 2 * (C + S)
            half = tab, tab + bins.OFFSET * S
            yield block(name, place - [bins.OFFSET, 0], half, 0, bins.RIM)
        for name, (place, foot, yaw) in self.boxes.items():
            half = stack.SIZE[:2] / 2
            yield block(name, place, half, foot, foot + stack.HEIGHT, yaw)


@cache
def _arm():
    """The arm on the desk, without the shapes that nothing can touch."""
    spec = mj.MjSpec.from_file(str(ARM))
    spec.body("base").pos[2] += pick.DESK
    for geom in spec.geoms:
        if not geom.contype and not geom.conaffinity:
            spec.delete(geom)
    return spec
