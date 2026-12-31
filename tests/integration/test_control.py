"""docs/control.md: how the arm is controlled, and what the guide says it does not do.

The numbers come from the guide, so neither the guide nor the code can change alone.
Only the medians over twenty layouts are not compared here, because that takes a minute.
scripts/check_control.py measures them again.
"""

import ast
import os
import re
import subprocess
import sys
from functools import partial

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT, load_config

needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
GUIDE = (ROOT / "docs/control.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


def law():
    """kp, kv and the limit from the only text block of the guide."""
    ((kp, kv, limit),) = re.findall(
        r"```text\n"
        r"토크 = ([\d.]+) \u00d7 \(목표 각도 \u2212 지금 각도\)"
        r" \u2212 ([\d.]+) \u00d7 지금 속도\n"
        r"한계 = ±([\d.]+)\n"
        r"```",
        GUIDE,
    )
    return float(kp), float(kv), float(limit)


def number(words):
    """The only number of the guide between these words, as it is written there.

    A search for the number alone would also find it at the end of a longer one.
    """
    before, after = words.split("_")
    (found,) = re.findall(rf"{re.escape(before)}([\d.,]*\d){re.escape(after)}", GUIDE)
    return found


def rates():
    """Seconds between two targets and between two torques, from the diagram."""
    target, servo, guard = re.findall(r"<br/>([\d.]+)초마다", GUIDE)
    assert guard == servo
    # The README says it in a table: first the angle, then the force.
    assert re.findall(r"\| ([\d.]+)초마다 \|", README) == [target, servo]
    return float(target), float(servo)


def stage_table():
    """The folded table: stage, seconds and the numbers behind them.

    A row with another unit is no row of it. The text above it says that lengths are mm.
    """
    assert "실제 손끝 사이를 잰 것이고 단위는 mm입니다." in GUIDE
    rows = re.findall(
        r"^\| `(\w+)` \|[^|]*"
        r"\| (\d+\.\d)초 "
        r"\| (\d+\.\d\d), (\d+\.\d\d) \| (\d+\.\d\d), (\d+\.\d\d) "
        r"\| (\d+) / (\d+) "
        r"\| (?:(\d+\.\d)rad/s\u00b2|0) \|$",
        GUIDE,
        re.MULTILINE,
    )
    return {name: [float(word or 0) for word in words] for name, *words in rows}


@pytest.fixture
def bins(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import multi_bin

    return multi_bin


def scene(bins):
    return bins.build("apriltag", bins.BIN_IDS, True, False)


def test_every_joint_has_the_pd_servo_of_the_guide(bins):
    kp, kv, limit = law()
    model = scene(bins)
    assert model.nu == 6
    for i in range(model.nu):
        servo = model.actuator(i)
        assert servo.trntype == mj.mjtTrn.mjTRN_JOINT and servo.gear[0] == 1
        assert servo.gaintype == mj.mjtGain.mjGAIN_FIXED
        assert servo.biastype == mj.mjtBias.mjBIAS_AFFINE
        assert list(servo.gainprm[:3]) == [kp, 0, 0]
        assert list(servo.biasprm[:3]) == [0, -kp, -kv]
        assert list(servo.forcerange) == [-limit, limit] and servo.forcelimited
    assert model.na == 0  # an integral part would need a state for the past errors
    # jnt_actgravcomp only says which force would count it, if there were any.
    assert not model.body_gravcomp.any()


def test_a_waiting_arm_stays_below_its_target(bins):
    """An integral part or gravity compensation would close the gap."""
    model = scene(bins)
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("ready").id)
    mj.mj_forward(model, data)
    asked, gaps = data.site("gripperframe").xpos[2], []
    for _ in range(2):
        mj.mj_step(model, data, nstep=round(1 / model.opt.timestep))
        error = data.ctrl[1] - data.qpos[1]
        gaps.append(abs(np.rad2deg(error)))
        mj.mj_kinematics(model, data)  # a step ends with new angles and old places
        assert data.site("gripperframe").xpos[2] < asked
    # docs/drive.md: the shoulder needs 0.3552 N m there.
    kp, _, _ = law()
    assert gaps == pytest.approx([np.rad2deg(0.3552 / kp)] * 2, abs=0.0005)
    assert number("내야 하는데, _°만 벌어지면") == f"{gaps[1]:.3f}"


@needs_camera
def test_targets_follow_the_plan_and_nothing_else(bins):
    """The arm is never quite where it should be, and no target reacts to that."""
    plans, targets = [], []

    def keep(moves):
        # A copy, or a goal that somebody changes later would change here as well.
        plans.append([(stage, seconds, goal.copy()) for stage, seconds, goal in moves])
        return moves

    def sample(stage, model, data):
        targets.append(data.ctrl.copy())

    model, _, _ = bins.run(
        tower=True, occupied=(6,), log=True, sample=sample, change_moves=keep
    )
    period, step = rates()
    assert model.opt.timestep == step
    assert load_config()["control_period_s"] == period
    (moves,) = plans
    at = model.key("standby").ctrl
    expected = [at]
    for _, seconds, goal in moves:
        cycles = round(seconds / period)
        u = np.arange(1, cycles + 1)[:, None] / cycles
        curve = at + (3 * u**2 - 2 * u**3) * (goal - at)
        expected.extend(np.repeat(curve, round(period / step), axis=0))
        at = goal
    np.testing.assert_allclose(targets, expected, rtol=0, atol=1e-12)


def test_every_row_of_the_table_is_possible():
    _, step = rates()
    for name, row in stage_table().items():
        seconds, end, end_max, lag, lag_max, limited, steps, _ = row
        assert steps == round(seconds / step), name
        assert 0 <= limited <= steps, name
        assert end <= end_max and lag <= lag_max, name
        # The last step of a stage is one of those during it.
        assert end <= lag and end_max <= lag_max, name


def test_the_totals_of_the_guide_fit_its_table():
    table, (_, step) = stage_table(), rates()
    total = sum(seconds for seconds, *_ in table.values())
    assert len(table) == 12 and number("모두 _초입니다") == f"{total:.1f}"
    assert number("스텝 _개인데") == f"{round(total / step):,}"
    ((boxes, ends),) = re.findall(r"상자를 옮긴 (\d+)회, (\d+)단계", GUIDE)
    assert int(ends) == int(boxes) * len(table)


def test_the_guide_names_the_stages_that_are_too_fast_for_a_real_servo():
    """The curve needs 6 d / t^2 at its ends, and two equal halves need 4 d / t^2."""
    (text,) = [line for line in GUIDE.splitlines() if "[권하는 가속도 설정 50]" in line]
    limit = float(re.search(r"([\d.]+)rad/s\u00b2", text)[1])
    named = [set(re.findall(r"`(\w+)`", sentence)) for sentence in text.split(". ")]
    fast, halves, longer = filter(None, named)
    needs = {name: row[-1] for name, row in stage_table().items()}
    assert fast == {name for name, most in needs.items() if most > limit}
    assert longer == {name for name, most in needs.items() if most * 4 / 6 > limit}
    assert halves == fast - longer


def tries():
    """Empty grasps, photographs, plans and the end, from the small table."""
    rows = re.findall(
        r"^\| (\d)번 \| (\d)장 \| (\d)번 \| (\S+) \|$", GUIDE, re.MULTILINE
    )
    return [(*map(int, numbers), end) for *numbers, end in rows]


def test_the_guide_tells_every_number_of_empty_grasps():
    most = load_config()["decision"]["attempts_per_object"]
    assert [(misses, end) for misses, _, _, end in tries()] == [
        (misses, "놓음" if misses < most else "멈춤") for misses in range(most + 1)
    ]


@needs_camera
@pytest.mark.parametrize(("misses", "shots", "paths", "end"), tries())
def test_photographs_and_plans_of_every_try(
    bins, monkeypatch, misses, shots, paths, end
):
    """The first photograph chooses the bin. The next ones only look at it again."""
    views, photos, plans = {}, [], []
    look, shoot = mj.Renderer.update_scene, mj.Renderer.render
    think = bins.plan

    def watched_look(renderer, data, camera=-1, **options):
        """What the next photograph will show. It is none yet."""
        arm = data.qpos[:6].copy(), abs(data.qvel[:6]).max()
        views[renderer] = camera, data.ctrl.copy(), *arm
        return look(renderer, data, camera=camera, **options)

    def watched_shot(renderer, **options):
        picture = shoot(renderer, **options)
        assert picture.dtype == np.uint8 and picture.shape[2:] == (3,)  # colours
        photos.append(views.pop(renderer))  # every one looks anew
        return picture

    def watched_plan(*seen):
        plans.append(seen)
        return think(*seen)

    def miss(moves):
        """The jaws stay open, so the first try holds nothing."""
        if len(plans) > misses:
            return moves
        opened = next(goal for stage, _, goal in moves if stage == "descend")
        return [
            (stage, seconds, opened if stage in ("close", "hold") else goal)
            for stage, seconds, goal in moves
        ]

    monkeypatch.setattr(mj.Renderer, "update_scene", watched_look)
    monkeypatch.setattr(mj.Renderer, "render", watched_shot)
    monkeypatch.setattr(bins, "plan", watched_plan)
    if end == "놓음":
        _, _, result = bins.run(tower=True, occupied=(6,), change_moves=miss)
        assert result["target"] == 8
    else:
        with pytest.raises(bins.MotionError, match="empty_grasp"):
            bins.run(tower=True, occupied=(6,), change_moves=miss)
    assert (len(photos), len(plans)) == (shots, paths) and not views
    assert [wanted for _, wanted, *_ in plans] == [None, *[8] * (paths - 1)]
    standby = scene(bins).key("standby").ctrl
    for camera, target, angle, speed in photos:
        assert camera == "top"
        np.testing.assert_allclose(target, standby, rtol=0, atol=1e-12)
        # The arm waits there. After the way back it still swings by 0.02 rad/s.
        np.testing.assert_allclose(angle, standby, rtol=0, atol=0.001)
        assert speed < 0.05


def is_number(index):
    """An index that takes one number out of an array, such as 0 or -1."""
    try:
        return isinstance(ast.literal_eval(index), int)
    except ValueError:
        return False


def has_targets(mask):
    """Whether a mask such as mjSTATE_QPOS | mjSTATE_CTRL has the targets.

    One that is not known before the code runs counts as well.
    """
    if isinstance(mask, ast.BinOp) and isinstance(mask.op, ast.BitOr):
        return has_targets(mask.left) or has_targets(mask.right)
    name = getattr(mask, "attr", "")
    bits = getattr(mj.mjtState, name) if name.startswith("mjSTATE_") else -1
    return bool(bits & mj.mjtState.mjSTATE_CTRL)


def last_name(node):
    """b of a.b, and also of b alone."""
    return getattr(node, "attr", getattr(node, "id", ""))


def writers(tree):
    """The functions of a file in which a target could change.

    Only a copy, one number and a sum are safe ways to read the array. Every other name
    for it, such as a slice, may share its memory. So may what getattr() finds. MuJoCo
    can also set a whole state. Another name for one of these functions counts, whatever
    is done with it. mj_resetData() and its like do not count: they begin an episode and
    put the arm there at once, which no servo does.

    A name that the code puts together while it runs is not found, nor is code inside a
    text. test_targets_follow_the_plan_and_nothing_else() sees every target of an
    episode, wherever it comes from.
    """
    found = set()
    finders = (
        "getattr",
        "setattr",
        "attrgetter",
        "methodcaller",
        "__getattribute__",
        "__setattr__",
    )
    setters = ("mj_setState", "mj_copyState", "mj_copyData")

    def is_read(node, parent, above):
        copied = isinstance(parent, ast.Attribute) and parent.attr == "copy"
        one = isinstance(parent, ast.Subscript) and is_number(parent.slice)
        return isinstance(node.ctx, ast.Load) and (
            (copied and isinstance(above, ast.Call))
            or (one and isinstance(parent.ctx, ast.Load))
            or isinstance(parent, (ast.BinOp, ast.Compare))
        )

    def is_renamed(node, parent):
        """Nothing but a direct call shows what such a function is used for."""
        if isinstance(node, ast.alias):  # from mujoco import mj_setState as put
            return node.asname is not None and node.name in (*finders, *setters)
        called = isinstance(parent, ast.Call) and parent.func is node
        return last_name(node) in (*finders, *setters) and not called

    def sets_a_state(node, parent):
        if last_name(node) not in setters or not isinstance(parent, ast.Call):
            return False
        if last_name(node) == "mj_copyData":
            return True
        given = [*parent.args, *(option.value for option in parent.keywords)]
        return has_targets(given[-1])

    def search(node, names, parent=None, above=None):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names = [*names, node.name]
        targets = isinstance(node, ast.Attribute) and node.attr == "ctrl"
        named = isinstance(node, ast.Constant) and node.value in ("ctrl", *setters)
        if (
            (targets and not is_read(node, parent, above))
            or (named and last_name(getattr(parent, "func", None)) in finders)
            or is_renamed(node, parent)
            or sets_a_state(node, parent)
        ):
            found.add(".".join(names))
        for child in ast.iter_child_nodes(node):
            search(child, names, node, parent)

    search(tree, [])
    return found


@pytest.mark.parametrize(
    ("line", "writes"),
    [
        ("data.ctrl = goal", True),
        ("data.ctrl[:] = goal", True),
        ("data.ctrl[0] = 1", True),
        ("data.ctrl[0] += 1", True),
        ("data.ctrl += 1", True),
        ("seen, data.ctrl[0] = 1, 2", True),
        ("data.actuator('gripper').ctrl = 1", True),
        ("view = data.ctrl", True),
        ("view = data.ctrl[:5]", True),
        ("view = data.ctrl[...]", True),
        ("view = data.ctrl[None]", True),
        ("view = data.ctrl[:, None]", True),
        ("view = data.ctrl[part]", True),
        ("view = data.ctrl.T", True),
        ("view = data.ctrl.reshape(2, 3)", True),
        ("view = np.asarray(data.ctrl)", True),
        ("view = [data.ctrl]", True),
        ("(view := data.ctrl)[0] = 1", True),
        ("np.copyto(data.ctrl, goal)", True),
        ("np.add(goal, 1, out=data.ctrl)", True),
        ("data.ctrl.fill(0)", True),
        ("copy = data.ctrl.copy", True),
        ("getattr(data, 'ctrl')[:] = goal", True),
        ("setattr(data, 'ctrl', goal)", True),
        ("operator.attrgetter('ctrl')(data)[0] = 1", True),
        ("operator.methodcaller('__setattr__', 'ctrl', goal)(data)", True),
        ("object.__setattr__(data, 'ctrl', goal)", True),
        ("builtins.getattr(data, 'ctrl')[:] = goal", True),
        ("from builtins import getattr as read", True),
        ("from builtins import setattr as put", True),
        ("from operator import itemgetter, attrgetter as get", True),
        ("read = getattr", True),
        ("read = builtins.getattr", True),
        ("move(setattr)", True),
        ("move(put=setattr)", True),
        ("from operator import attrgetter", False),
        ("from operator import itemgetter as get", False),
        ("near = getattr(error, 'episode_id', None)", False),
        ("mj.mj_setState(model, data, goal, mj.mjtState.mjSTATE_CTRL)", True),
        ("mj_setState(model, data, goal, mjtState.mjSTATE_INTEGRATION)", True),
        ("mj.mj_setState(model, data, goal, S.mjSTATE_QPOS | S.mjSTATE_CTRL)", True),
        ("mj.mj_setState(model, data, goal, S.mjSTATE_CTRL | S.mjSTATE_QPOS)", True),
        ("mj.mj_setState(model, data, goal, S.mjSTATE_QPOS | more)", True),
        ("mj.mj_setState(model, data, goal, sig=mask)", True),
        ("mj.mj_setState(model, data, goal, 64)", True),
        ("move = mj.mj_setState", True),
        ("move(mj.mj_setState)", True),
        ("from mujoco import mj_setState as put", True),
        ("from mujoco import mj_step, mj_copyData as put", True),
        ("getattr(mj, 'mj_setState')(model, data, goal, 64)", True),
        ("from mujoco import mj_setState", False),
        ("from mujoco import mj_step as step", False),
        ("mj.mj_copyState(model, other, data, mj.mjtState.mjSTATE_CTRL)", True),
        ("mj.mj_copyData(data, model, other)", True),
        ("mj.mj_setState(model, data, goal, S.mjSTATE_QPOS | S.mjSTATE_QVEL)", False),
        ("mj.mj_getState(model, data, seen, mj.mjtState.mjSTATE_CTRL)", False),
        ("seen = {'ctrl': data.ctrl.copy()}", False),
        ("print('ctrl', data.ctrl[0])", False),
        ("copy = data.ctrl.copy()", False),
        ("jaw = data.ctrl[-1]", False),
        ("error = angle - data.ctrl[-1]", False),
        ("error = data.ctrl - angle", False),
        ("near = data.ctrl < 1", False),
        ("data.xfrc_applied[1, 2] = 0", False),
    ],
)
def test_the_search_for_writers_knows_every_way(line, writes):
    try:
        tree = ast.parse(f"def move():\n    {line}")
    except SyntaxError:  # Python knows no such line
        pytest.fail(line)
    assert writers(tree) == ({"move"} if writes else set())


def test_only_these_files_write_targets():
    """Nobody else sends a command to the servos, and the guide names them all."""
    found = {
        (path.relative_to(ROOT).as_posix(), name)
        for folder in ("src", "scripts", "docker")
        for path in ROOT.glob(f"{folder}/**/*.py")
        for name in writers(ast.parse(path.read_text(encoding="utf-8")))
    }
    assert found == {
        ("scripts/pick_poc.py", "drive_stage"),
        ("scripts/find_blocks.py", "World.start"),
        ("scripts/find_blocks.py", "World.move"),
        ("scripts/web_control.py", "Robot.blocked"),
        ("scripts/web_control.py", "Robot.move"),
    }
    assert all(f"(../{path})" in GUIDE for path, _ in found)


def test_script_sums_up_every_stage_of_every_episode(bins, capsys):
    import check_control as check

    def episode(centre, **stages):
        """Per stage: seconds, steps, steps at the limit, the lag and the end in mm."""
        made = {
            name: check.Stage(
                seconds, centre, 2 * centre, steps, limited, lag / 1000, np.array(end)
            )
            for name, (seconds, steps, limited, lag, end) in stages.items()
        }
        for stage in made.values():
            stage.end /= 1000
        # A first try with an empty hand must not come into the sums.
        empty = dict.fromkeys(made, check.Stage(0, 99, 99, 1, 1, 99, np.full(3, 99)))
        return check.Result(0, 7, centre_mm=centre, tries=[empty, made])

    check.report(
        [
            episode(
                1,
                unfold=(1.5, 300, 100, 5, [0, 0, -0.1]),
                carry=(1.2, 240, 50, 2, [0.3, 0, -0.4]),
            ),
            episode(
                2,
                unfold=(1.5, 300, 120, 7, [0, 0, -0.2]),
                carry=(1.2, 240, 80, 1, [0, 0, 0.1]),
            ),
            episode(
                6,
                unfold=(1.5, 300, 140, 6, [0, 0, -0.3]),
                carry=(1.2, 240, 160, 5, [0, 0.8, -0.6]),
            ),
        ]
    )
    lines = [" ".join(line.split()) for line in capsys.readouterr().out.splitlines()]
    # Seconds, the distance at the end (median, most, lower), the lag (median, most),
    # the steps at the limit, and the fastest target of all episodes.
    assert lines[-6:] == [
        "unfold 1.5 0.20 0.30 0.20 6.00 7.00 120/300 6.00 12.0",
        "carry 1.2 0.50 1.00 0.40 2.00 5.00 80/240 6.00 12.0",
        "",
        (
            "Below the target at the end of 5 of 6 stages,"
            " 0.25 mm (median), 0.60 mm at most"
        ),
        ("A servo at its limit in 200 of the 540 steps of a try (median), 150 to 300"),
        "Boxes 2.00 mm from the middle of the bin (median), 6.00 mm at most",
    ]
    # With two tries the median may lie between two whole numbers.
    check.report([episode(1, hold=(0.1, 20, n, 1, [0, 0, -0.1])) for n in (0, 1)])
    printed = capsys.readouterr().out
    assert "0.5/20" in printed
    assert "A servo at its limit in 0.5 of the 20 steps of a try (median)" in printed


def run_script(folder, *options):
    path = ROOT / "scripts/check_control.py"
    done = subprocess.run(
        [sys.executable, str(path), *options],
        cwd=folder,
        check=False,
        capture_output=True,
        text=True,
        timeout=300,
    )
    return done.returncode, done.stdout.splitlines()


@needs_camera
def test_script_prints_the_law_and_the_stages_of_the_guide(tmp_path):
    kp, kv, limit = law()
    # Seed 1008 fills every bin, so the arm has to stay where it is.
    code, lines = run_script(tmp_path, "--seeds", "1007", "1008")
    assert code == 0 and lines[-1].startswith("PASS")
    assert lines[-1].endswith("placed: 1. Stopped because every bin was full: 1")
    joints = [line.split() for line in lines if line.endswith(" no             no")]
    assert [words[0] for words in joints] == [
        "shoulder_pan",
        "shoulder_lift",
        "elbow_flex",
        "wrist_flex",
        "wrist_roll",
        "gripper",
    ]
    for words in joints:
        *numbers, low, high = map(float, words[1:7])
        assert numbers == [kp, kv, -limit, limit] and low == -high
        assert number("멈춰 있을 때는 _°만") == f"{high:.2f}"  # it takes all the torque
    # Without any error, the damping alone takes it at this speed.
    assert number(
        "멀어지는 중이면 둘이 같은 쪽으로 밀어 덜 벌어져도 닿고, _rad/s보다"
    ) == (f"{limit / kv:.2f}")
    assert any(
        line.startswith("Below the target at the end of 12 of 12") for line in lines
    )
    table = stage_table()
    printed = {}
    for line in lines:
        if re.search(r"\d/\d", line):  # steps at the limit, only the stages have them
            name, *words = line.replace("/", " ").split()
            printed[name] = [float(word) for word in words]
    assert list(printed) == list(table)
    assert [row[0] for row in printed.values()] == [row[0] for row in table.values()]
    # The arm unfolds in the same way whatever the layout is, so this row is the same.
    seconds, end, end_max, _, lag, lag_max, limited, steps, _, bend = printed["unfold"]
    assert table["unfold"] == pytest.approx(
        [seconds, end, end_max, lag, lag_max, limited, steps, bend], rel=0.01
    )
    # So are the targets of the gripper. Those of the arm go farther in some layouts.
    same = ("unfold", "close", "hold", "release", "settle")
    for name, (*_, bend) in printed.items():
        if name in same:
            assert table[name][-1] == bend, name
        else:
            assert table[name][-1] >= bend > 0, name


@needs_camera
def test_finer_targets_keep_every_servo_below_its_limit(tmp_path):
    _, step = rates()
    code, lines = run_script(tmp_path, "--seeds", "1007", "1007", "--every-step")
    assert code == 0 and lines[-1].startswith("PASS")
    assert lines[0].startswith(f"A new target every {step:g} s")
    assert any(
        line.startswith("A servo at its limit in 0 of the 1660") for line in lines
    )


OTHER_TORQUE = "the law does not give the torque of MuJoCo"
LESS_TORQUE = "gives more torque than its joint takes"
FEWER_TARGETS = "does not take every target of the planner"


def soften(model):
    """The servos of docs/pilot.md with which v1.0 moved no box."""
    model.actuator_gainprm[:5, 0] /= 55
    model.actuator_biasprm[:5, 1] /= 55


def carry_the_forearm(model):
    model.body_gravcomp[model.body("lower_arm").id] = 1


def carry_the_camera_mount(model):
    """It has no joint of its own, and every joint but that of the jaw carries it."""
    model.body_gravcomp[model.body("camera_mount").id] = 1


def cross_two_joints(model):
    """Every servo keeps its own law, but the path means another joint."""
    model.actuator_trnid[:2, 0] = model.actuator_trnid[1::-1, 0]


def add_a_gear(model):
    model.actuator_gear[1, 0] = 2


def limit_the_joint(model, low=-2, high=2):
    """The servo gives up to 2.94 N m, and its joint gets less."""
    model.jnt_actfrclimited[0] = 1
    model.jnt_actfrcrange[0] = low, high


def soften_and_limit_the_joint(model):
    soften(model)
    limit_the_joint(model)


def shift_the_zero(model):
    model.actuator_biasprm[2, 0] = 1


def take_the_stiffness(model):
    model.actuator_gainprm[1, 0] = model.actuator_biasprm[1, 1] = 0


def take_the_damping(model):
    model.actuator_biasprm[1, 2] = 0


def spoil_a_number(model):
    """The law gives no number for this joint any more. The others stay as they are."""
    model.actuator_biasprm[5, 2] = np.nan


def clamp_a_target(model, low=-0.3, high=0.3):
    """MuJoCo cuts the target, and the law of the guide does not know that."""
    model.actuator_ctrlrange[0] = low, high


def clamp_but_switch_it_off(model):
    """MuJoCo has one switch for all of these limits."""
    clamp_a_target(model)
    model.opt.disableflags |= mj.mjtDisableBit.mjDSBL_CLAMPCTRL


def damp_beside_the_law(model):
    """MuJoCo takes this from the joint, so the torque of the servo does not show it."""
    model.actuator_damping[0] = 1


def damp_faster_turns_more(model):
    model.actuator_dampingpoly[0, 1] = 1


def slide_the_jaw(model):
    """Then the limit is a force in N, and the error a way in m."""
    model.jnt_type[model.joint("gripper").id] = mj.mjtJoint.mjJNT_SLIDE


@needs_camera
@pytest.mark.parametrize(
    ("change", "seed", "reason"),
    [
        (soften, 1007, "seed 1007: Upper box turned"),
        (
            carry_the_forearm,
            1008,
            (
                "elbow_flex has gravity compensation;"
                " shoulder_lift has gravity compensation;"
                " shoulder_pan has gravity compensation"
            ),
        ),
        (
            carry_the_camera_mount,
            1008,
            "; ".join(
                f"{joint} has gravity compensation"
                for joint in (
                    "elbow_flex",
                    "shoulder_lift",
                    "shoulder_pan",
                    "wrist_flex",
                    "wrist_roll",
                )
            ),
        ),
        (
            cross_two_joints,
            1008,
            "; ".join(
                f"{joint} turns another joint than the planner means"
                for joint in ("shoulder_lift", "shoulder_pan")
            ),
        ),
        (
            add_a_gear,
            1008,
            f"shoulder_lift does not turn its joint one to one; {OTHER_TORQUE}",
        ),
        *(
            (change, 1008, f"shoulder_pan {LESS_TORQUE}; {OTHER_TORQUE}")
            for change in (
                limit_the_joint,
                partial(limit_the_joint, high=2.94),
                partial(limit_the_joint, low=-2.94),
            )
        ),
        # The softer servo needs a larger error before its joint cuts the torque.
        (
            soften_and_limit_the_joint,
            1008,
            f"shoulder_pan {LESS_TORQUE}; {OTHER_TORQUE}",
        ),
        (
            shift_the_zero,
            1008,
            f"elbow_flex is no PD position servo; {OTHER_TORQUE}",
        ),
        (take_the_stiffness, 1008, "shoulder_lift is no PD position servo"),
        (take_the_damping, 1008, "shoulder_lift is no PD position servo"),
        (damp_beside_the_law, 1008, "shoulder_pan is no PD position servo"),
        (damp_faster_turns_more, 1008, "shoulder_pan is no PD position servo"),
        (spoil_a_number, 1008, f"gripper is no PD position servo; {OTHER_TORQUE}"),
        (slide_the_jaw, 1008, "gripper does not turn its joint one to one"),
        (
            clamp_a_target,
            1007,
            (
                f"shoulder_pan {FEWER_TARGETS}; {OTHER_TORQUE};"
                " seed 1007: Not a vertical lift"
            ),
        ),
        # Where the arm stays, no target shows that a range is too narrow.
        *(
            (change, 1008, f"shoulder_pan {FEWER_TARGETS}")
            for change in (
                partial(clamp_a_target, high=9),
                partial(clamp_a_target, low=-9),
            )
        ),
    ],
)
def test_script_fails_for_another_control(
    bins, monkeypatch, capsys, change, seed, reason
):
    import check_control

    build = bins.build

    def changed(*fixture):
        model = build(*fixture)
        change(model)
        return model

    monkeypatch.setattr(bins, "build", changed)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", *[str(seed)] * 2])
    assert check_control.main() == 1
    assert capsys.readouterr().out.splitlines()[-1] == f"FAIL {reason}"


def without_limit(model):
    """The range may still be there. MuJoCo does not use it then."""
    model.actuator_forcelimited[0] = 0


def without_range(model):
    """The numbers may still be there. MuJoCo does not use them then."""
    model.actuator_ctrllimited[0] = 0
    model.actuator_ctrlrange[0] = 0


def weaken_one_direction(model):
    model.actuator_forcerange[0, 0] = -1


def only_say_where_compensation_counts(model):
    """This moves a compensation to the servo. There is none, so nothing changes."""
    model.jnt_actgravcomp[:] = 1


@needs_camera
@pytest.mark.parametrize(
    ("change", "first"),
    [
        (without_limit, ["-inf", "inf", "-inf", "inf"]),
        (without_range, ["-2.94", "2.94", "-0.169", "0.169"]),
        (clamp_but_switch_it_off, ["-2.94", "2.94", "-0.169", "0.169"]),
        (weaken_one_direction, ["-1.00", "2.94", "-0.057", "0.169"]),
        (
            # The servo never gives that much, so nothing changes.
            partial(limit_the_joint, low=-2.94, high=5),
            ["-2.94", "2.94", "-0.169", "0.169"],
        ),
        (only_say_where_compensation_counts, ["-2.94", "2.94", "-0.169", "0.169"]),
    ],
)
def test_script_passes_what_is_still_pd(bins, monkeypatch, capsys, change, first):
    import check_control

    build = bins.build

    def changed(*fixture):
        model = build(*fixture)
        change(model)
        return model

    monkeypatch.setattr(bins, "build", changed)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1008", "1008"])
    assert check_control.main() == 0
    printed = capsys.readouterr().out.splitlines()
    joints = [line.split() for line in printed if line.endswith(" no             no")]
    others = [["-2.94", "2.94", "-0.169", "0.169"]] * 5
    assert [words[3:7] for words in joints] == [first, *others]


@needs_camera
@pytest.mark.parametrize("error", [ValueError(), ValueError("No empty bin")])
def test_script_fails_when_the_robot_stops_beside_an_empty_bin(
    bins, monkeypatch, capsys, error
):
    import check_control

    def blind(*photograph):
        raise error

    monkeypatch.setattr(bins, "sense", blind)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1007", "1008"])
    assert check_control.main() == 1
    # Seed 1008 has no empty bin, so there only the right reason is fine.
    seeds = [1007] if str(error) else [1007, 1008]
    reason = str(error) or "ValueError"
    assert capsys.readouterr().out.splitlines()[-1] == "FAIL " + "; ".join(
        f"seed {seed}: {reason}" for seed in seeds
    )


@needs_camera
def test_script_fails_for_an_error_without_words_and_for_a_farther_bin(
    bins, monkeypatch, capsys
):
    import check_control

    trial = bins.trial

    def stumble(*task, **options):
        raise bins.MotionError

    def told(change, *task, **options):
        """The runner says something else about an episode that went well."""
        return trial(*task, **options) | change

    argv = ["check_control.py", "--seeds", "1007", "1007"]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(check_control, "asked", lambda layout: [8])
    assert check_control.main() == 1
    farther = "FAIL seed 1007: not the nearest empty bin"
    assert capsys.readouterr().out.splitlines()[-1] == farther
    # The first try chose bin 6. A second one must not end anywhere else.
    monkeypatch.setattr(bins, "trial", partial(told, {"target": 8}))
    monkeypatch.setattr(check_control, "asked", lambda layout: [6, 8])
    assert check_control.main() == 1
    other = "FAIL seed 1007: bin 6 was chosen, not 8"
    assert capsys.readouterr().out.splitlines()[-1] == other
    for away in (5.001, np.nan, np.inf, -np.inf, -1):  # the limit is 5 mm
        monkeypatch.setattr(bins, "trial", partial(told, {"max_error_mm": away}))
        assert check_control.main() == 1
        far = f"FAIL seed 1007: {away} mm from the middle of the bin"
        assert capsys.readouterr().out.splitlines()[-1] == far
    monkeypatch.setattr(bins, "trial", stumble)
    assert check_control.main() == 1
    assert capsys.readouterr().out.splitlines()[-1] == "FAIL seed 1007: MotionError"


@needs_camera
def test_script_looks_at_the_servos_of_every_episode(bins, monkeypatch, capsys):
    import check_control as check

    arrange = check.bin_layout.arrange

    def change(model, layout):
        arrange(model, layout)
        take_the_damping(model)

    monkeypatch.setattr(check.bin_layout, "arrange", change)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1008", "1008"])
    assert check.main() == 1
    fault = "FAIL shoulder_lift is no PD position servo"
    assert capsys.readouterr().out.splitlines()[-1] == fault


@needs_camera
def test_script_shows_the_servos_of_an_episode_that_has_others(
    bins, monkeypatch, capsys
):
    """A softer servo is still PD, so no fault would tell of it."""
    import check_control as check

    arrange, full = check.bin_layout.arrange, check.bin_layout.draw(1008)

    def draw(seed):
        """The arm stays in every episode, and the first one has other servos."""
        monkeypatch.setattr(
            check.bin_layout, "arrange", soft_arrange if seed == 1 else arrange
        )
        return full

    def soft_arrange(model, layout):
        arrange(model, layout)
        soften(model)

    monkeypatch.setattr(check.bin_layout, "draw", draw)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1", "3"])
    assert check.main() == 0
    printed, (kp, *_) = capsys.readouterr().out.splitlines(), law()
    heads = [line for line in printed if "torque = " in line or "  bin -  " in line]
    assert [line.split("torque")[0].split("  ")[0] for line in heads] == [
        "",
        "seed 1 has other servos: ",
        "seed 1",
        "seed 2 has other servos: ",
        "seed 2",
        "seed 3",
    ]
    rows = [line.split() for line in printed if line.endswith(" no             no")]
    soft = [f"{kp / 55:.2f}"] * 5
    assert [row[1] for row in rows] == [
        *[f"{kp:.2f}"] * 6,
        *[*soft, f"{kp:.2f}"],
        *[f"{kp:.2f}"] * 6,
    ]


@needs_camera
def test_script_fails_when_a_place_is_no_number(bins, monkeypatch, capsys):
    """A maximum overlooks it, and the next step writes over the end of the stage."""
    import check_control as check

    tip, calls, blind = check.fingertip(), [], np.array([0, np.nan, 0])

    def place(angles):
        calls.append(angles)
        return tip(angles) + (blind if len(calls) == 900 else 0)

    monkeypatch.setattr(check, "fingertip", lambda: place)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1007", "1007"])
    assert check.main() == 1 and len(calls) == 900
    fault = "FAIL seed 1007: The place of the fingertip is no number"
    assert capsys.readouterr().out.splitlines()[-1] == fault


@needs_camera
@pytest.mark.parametrize("seed", [1007, 1008])
@pytest.mark.parametrize("when", ["before", "after"])
def test_script_fails_when_the_arm_moves_while_nobody_watches(
    bins, monkeypatch, capsys, seed, when
):
    """Seed 1008 fills every bin, so there the arm must not move at all."""
    import check_control as check

    start, run, scenes = bins.start, bins.run, []

    def move():
        model, data = scenes[0]
        list(check.pick_poc.drive_stage(model, data, 0.02, data.ctrl + 0.01, 4))

    def watched_start(model):
        scenes.append((model, start(model)))
        if when == "before":
            move()
        return scenes[0][1]

    def watched_run(**task):
        try:
            return run(**task)
        finally:
            if when == "after":  # with the judge gone, or without one at all
                move()

    monkeypatch.setattr(bins, "start", watched_start)
    monkeypatch.setattr(bins, "run", watched_run)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", *[str(seed)] * 2])
    assert check.main() == 1
    fault = f"FAIL seed {seed}: The arm moved while the judge did not watch"
    assert capsys.readouterr().out.splitlines()[-1] == fault


@needs_camera
@pytest.mark.parametrize(
    ("stage", "looks", "fault"),
    [
        ("settle", lambda step: step < 100, "99 of 100 steps seen at settle"),
        ("hold", lambda step: 0, "0 of 20 steps seen at hold"),
        ("lift", lambda step: 1 + (step == 7), "121 of 120 steps seen at lift"),
    ],
)
def test_script_fails_when_the_judge_does_not_look_once_at_every_step(
    bins, monkeypatch, capsys, stage, looks, fault
):
    """The end of a stage would be an earlier one, or there would be none at all."""
    import check_control as check

    trial = bins.trial

    def blink(*task, observe, **options):
        steps = []

        def look(name, model, data):
            steps.append(name)
            for _ in range(looks(steps.count(stage)) if name == stage else 1):
                observe(name, model, data)

        return trial(*task, observe=look, **options)

    monkeypatch.setattr(bins, "trial", blink)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1007", "1007"])
    assert check.main() == 1
    assert capsys.readouterr().out.splitlines()[-1] == f"FAIL seed 1007: {fault}"


@needs_camera
def test_script_fails_when_two_stages_have_each_others_names(bins, monkeypatch, capsys):
    """Both take 200 steps, so their numbers alone do not tell it."""
    import check_control as check

    trial, other = bins.trial, {"prepare": "approach", "approach": "prepare"}

    def confused(*task, observe, **options):
        def look(name, model, data):
            observe(other.get(name, name), model, data)

        return trial(*task, observe=look, **options)

    monkeypatch.setattr(bins, "trial", confused)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1007", "1007"])
    assert check.main() == 1
    fault = "FAIL seed 1007: a step of prepare was seen as approach"
    assert capsys.readouterr().out.splitlines()[-1] == fault


@needs_camera
@pytest.mark.parametrize("options", [(), ("--every-step",)])
def test_script_fails_when_an_episode_has_another_period(
    bins, monkeypatch, capsys, options
):
    """The first line tells the one of the model without an episode."""
    import check_control as check

    arrange = check.bin_layout.arrange

    def faster(model, layout):
        arrange(model, layout)
        model.opt.timestep = 0.0025

    monkeypatch.setattr(check.bin_layout, "arrange", faster)
    words = ["check_control.py", "--seeds", "1008", "1008", *options]
    monkeypatch.setattr(sys, "argv", words)
    assert check.main() == 1
    first, *_, last = capsys.readouterr().out.splitlines()
    assert first.endswith("a new torque every 0.005 s")
    assert last == "FAIL seed 1008 has a new torque every 0.0025 s"


def one_more_step(model, data):
    mj.mj_step(model, data)


def the_same_in_two_halves(model, data):
    """Another way to step. The script does not replace these functions."""
    mj.mj_step1(model, data)
    mj.mj_step2(model, data)


def several_steps_at_once(model, data):
    mj.mj_step(model, data, nstep=3)


@needs_camera
@pytest.mark.parametrize(
    ("step", "steps"),
    [(one_more_step, 1), (the_same_in_two_halves, 1), (several_steps_at_once, 3)],
)
@pytest.mark.parametrize("when", ["before", "after"])
def test_script_fails_for_a_step_whose_torque_it_did_not_compare(
    bins, monkeypatch, capsys, step, steps, when
):
    """The runner makes it while the judge is there, outside every stage."""
    import check_control as check

    trial = bins.trial

    def restless(model, data, *task, **options):
        if when == "before":
            step(model, data)
        result = trial(model, data, *task, **options)
        if when == "after":
            step(model, data)
        return result

    monkeypatch.setattr(bins, "trial", restless)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1007", "1007"])
    assert check.main() == 1
    # The first compared step finds those before it, and nothing follows the last one.
    counts = (steps + 1, 1) if when == "before" else (steps, 0)
    fault = "physics steps: {}, compared torques: {}".format(*counts)
    assert capsys.readouterr().out.splitlines()[-1] == f"FAIL seed 1007: {fault}"


@needs_camera
@pytest.mark.parametrize("field", ["xfrc_applied", "qfrc_applied"])
def test_script_fails_when_a_hand_carries_the_arm(bins, monkeypatch, capsys, field):
    """The servos still follow their law then, and no part has a compensation."""
    import check_control

    start = bins.start

    def carried(model):
        data = start(model)
        forearm = model.body("lower_arm")
        weight = -model.opt.gravity[2] * model.body_mass[forearm.id]
        if field == "xfrc_applied":
            data.xfrc_applied[forearm.id, 2] = weight
        else:
            mj.mj_applyFT(
                model,
                data,
                np.array([0, 0, weight]),
                np.zeros(3),
                data.xipos[forearm.id],
                forearm.id,
                data.qfrc_applied,
            )
        return data

    monkeypatch.setattr(bins, "start", carried)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1007", "1007"])
    assert check_control.main() == 1
    last = capsys.readouterr().out.splitlines()[-1]
    assert last == "FAIL seed 1007: A force from outside moves the arm"


@needs_camera
def test_a_force_that_cannot_reach_the_arm_is_no_fault(bins, monkeypatch, capsys):
    """The table and the foot of the arm do not move, whatever pushes them."""
    import check_control

    start = bins.start

    def pushed(model):
        data = start(model)
        for part in ("world", "base"):
            data.xfrc_applied[model.body(part).id, 2] = 1
        return data

    monkeypatch.setattr(bins, "start", pushed)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1007", "1007"])
    assert check_control.main() == 0, capsys.readouterr().out


@needs_camera
@pytest.mark.parametrize("carried", [False, True])
def test_script_fails_when_a_stage_makes_its_steps_in_parts(
    bins, monkeypatch, capsys, carried
):
    """Between the parts a hand could carry the arm, and the clock would not tell."""
    import bin_motion
    import check_control

    drive_stage = bin_motion.drive_stage

    def in_parts(model, data):
        forearm = model.body("lower_arm")
        mj.mj_step1(model, data)
        if carried:
            weight = -model.opt.gravity[2] * model.body_mass[forearm.id]
            data.xfrc_applied[forearm.id, 2] = weight
        mj.mj_step2(model, data)
        data.xfrc_applied[:] = 0

    def drive(*stage, **options):
        stepping = drive_stage(*stage, **options)
        while True:
            with monkeypatch.context() as patch:
                patch.setattr(mj, "mj_step", in_parts)
                if next(stepping, "end") == "end":
                    return
            yield

    monkeypatch.setattr(bin_motion, "drive_stage", drive)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1007", "1007"])
    assert check_control.main() == 1
    last = capsys.readouterr().out.splitlines()[-1]
    assert last == "FAIL seed 1007: A step went past the look for outside forces"


def test_script_fails_when_the_planner_knows_another_arm(bins, monkeypatch, capsys):
    import check_control

    other = mj.MjModel.from_xml_string(
        """<mujoco><worldbody><body><joint name="one"/><geom size="1"/></body>
           </worldbody><actuator><position joint="one"/></actuator></mujoco>"""
    )
    monkeypatch.setattr(bins.pick, "arm_model", lambda *_: other)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1008", "1008"])
    assert check_control.main() == 1
    last = capsys.readouterr().out.splitlines()[-1]
    assert last == "FAIL 6 actuators, and the planner knows 1"
    # The path has six angles, however many servos there are.
    with pytest.raises(bins.MotionError, match=r"^1 actuators, and a target has 6$"):
        check_control.Servos.of(other)


def test_script_fails_when_the_planner_misses_a_joint(bins, monkeypatch, capsys):
    """Six actuators are not enough. The path means each joint by its name."""
    import check_control

    xml = "".join(
        f'<body><joint name="{name}"/><geom size="1"/>'
        for name in (*check_control.pick_poc.ARM_JOINTS, "jaw")
    )
    servos = "".join(
        f'<position joint="{name}"/>'
        for name in (*check_control.pick_poc.ARM_JOINTS, "jaw")
    )
    other = mj.MjModel.from_xml_string(
        f"<mujoco><worldbody>{xml}{'</body>' * 6}</worldbody>"
        f"<actuator>{servos}</actuator></mujoco>"
    )
    monkeypatch.setattr(bins.pick, "arm_model", lambda *_: other)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1008", "1008"])
    assert check_control.main() == 1
    last = capsys.readouterr().out.splitlines()[-1]
    assert last == "FAIL the planner has no joint gripper"


def test_the_order_of_a_target_is_that_of_the_path(bins, monkeypatch):
    """Not that of the actuators. Two of them may have changed places everywhere."""
    import check_control as check

    angles = np.array([0.4, -0.3, 0.5, 0.2, -0.6, 0.1])
    tip, arm = check.fingertip()(angles), bins.pick.arm_model()
    assert tuple(check.turned(arm)) == check.PATH
    arm.actuator_trnid[:2, 0] = arm.actuator_trnid[1::-1, 0]
    monkeypatch.setattr(bins.pick, "arm_model", lambda *_: arm)
    np.testing.assert_allclose(check.fingertip()(angles), tip, atol=1e-12)
    servos = check.Servos.of(arm)  # the scene has the same arm
    wrong = "turns another joint than the planner means"
    assert servos.faults() == [f"shoulder_pan {wrong}", f"shoulder_lift {wrong}"]


@pytest.mark.parametrize("where", ["both", "scene", "planner"])
def test_a_servo_without_a_joint_is_told_and_breaks_nothing(bins, monkeypatch, where):
    """The jaws could hang on a tendon, in the scene or in the arm of the planner."""
    import check_control as check

    scene, planner = bins.pick.arm_model(), bins.pick.arm_model()
    assert scene is not planner
    for arm, name in ((scene, "scene"), (planner, "planner")):
        if where in ("both", name):
            arm.actuator_trntype[5] = mj.mjtTrn.mjTRN_TENDON
    monkeypatch.setattr(bins.pick, "arm_model", lambda *_: planner)
    servos = check.Servos.of(scene)
    assert "gripper turns another joint than the planner means" in servos.faults()
    assert servos.table().splitlines()[-1].startswith("gripper ")


def test_the_table_has_the_servos_as_they_were_compared(bins):
    """The runner may change the model behind the last look at it."""
    import check_control as check

    arm = bins.pick.arm_model()
    servos = check.Servos.of(arm)
    table = servos.table()
    arm.actuator_gainprm[:], arm.actuator_biasprm[:] = 0, 0
    arm.actuator_forcerange[:], arm.actuator_ctrlrange[:] = 0, 0
    assert servos.table() == table and "998.22" in table


def test_script_adds_up_only_stages_of_the_same_length(bins, monkeypatch, capsys):
    """30 steps are half of one episode and more than all of another one."""
    import check_control as check

    def episode(seed, place):
        stage = check.Stage(0.1, 0, 0, steps=20 * seed, limited=20 * seed, end=place(0))
        return check.Result(seed, 7, centre_mm=1, tries=[{"hold": stage}])

    monkeypatch.setattr(check, "fingertip", lambda: lambda _: np.zeros(3))
    monkeypatch.setattr(check, "episode", episode)
    assert check.check([1, 1]) == 0
    assert "20/20" in capsys.readouterr().out
    assert check.check([1, 2]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert not any("/20" in line for line in lines)
    fault = "the stages do not take as many steps in every episode"
    assert lines[-1] == f"FAIL {fault}"


@needs_camera
def test_script_goes_on_after_an_episode_without_a_scene(bins, monkeypatch, capsys):
    """Nobody has seen its servos then, and the error of the runner must stay."""
    import check_control

    run, seen = bins.run, []

    def stumble(**task):
        seen.append(task)
        if len(seen) == 1:
            raise bins.MotionError("No scene")
        return run(**task)

    monkeypatch.setattr(bins, "run", stumble)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1007", "1008"])
    assert check_control.main() == 1
    printed = capsys.readouterr().out.splitlines()
    assert printed[-1] == "FAIL seed 1007: No scene"
    assert "seed 1008  bin -  every bin is full, so the arm stays" in printed


@needs_camera
@pytest.mark.parametrize("misses", [1, 2])
def test_script_keeps_every_try_apart(bins, monkeypatch, capsys, misses):
    import check_control as check

    think, plans, results = bins.plan, [], []

    def miss(*seen):
        """The jaws stay open in the first tries, so they hold nothing."""
        number, moves = think(*seen)
        plans.append(number)
        if len(plans) > misses:
            return number, moves
        opened = next(goal for stage, _, goal in moves if stage == "descend")
        return number, [
            (stage, seconds, opened if stage in ("close", "hold") else goal)
            for stage, seconds, goal in moves
        ]

    episode = check.episode

    def kept(*args):
        results.append(episode(*args))
        return results[-1]

    monkeypatch.setattr(bins, "plan", miss)
    monkeypatch.setattr(check, "episode", kept)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1007", "1007"])
    code, printed = check.main(), capsys.readouterr().out.splitlines()
    (result,) = results
    table, (_, step) = stage_table(), rates()
    steps = {name: round(row[0] / step) for name, row in table.items()}
    begun = {n: steps[n] for n in ("unfold", "prepare", "approach", "descend")}
    begun |= {name: steps[name] for name in ("close", "hold")}
    empty = dict.fromkeys(steps, 0) | begun
    tries = [{n: stage.steps for n, stage in stages.items()} for stages in result.tries]
    assert tries == ([empty, steps] if misses == 1 else [empty, empty])
    assert result.law_error < check.NOISE  # also on the way back
    if misses == 2:
        assert code == 1 and printed[-1] == "FAIL seed 1007: empty_grasp"
        return
    assert code == 0 and printed[-1].startswith("PASS")
    (line,) = [line for line in printed if line.startswith("seed 1007")]
    assert line.endswith("placed in the second try, after an empty grasp")
    assert any(f"of the {sum(steps.values())} steps of a try" in p for p in printed)


def follow_late(servo, *_):
    """Every target comes a tenth of a second late, so the servo keeps the last ones."""
    servo.delay, servo.nsample = 0.1, 30


@needs_camera
@pytest.mark.parametrize(
    ("change", "fault", "integral"),
    [
        (
            lambda servo, kp, kv, limit: servo.set_to_pid(
                kp=kp, kv=kv, ki=kp, imax=limit / kp, ctrlspec=1
            ),
            "has an integral part",
            "yes",
        ),
        (
            lambda servo, kp, kv, limit: servo.set_to_position(
                kp=kp, kv=kv, timeconst=0.05
            ),
            "has a state, such as a filter or a delay",
            "no",
        ),
        (follow_late, "has a state, such as a filter or a delay", "no"),
    ],
    ids=["integral", "filter", "delay"],
)
def test_script_fails_for_a_servo_with_a_memory(
    bins, monkeypatch, capsys, change, fault, integral
):
    import check_control

    compiled, numbers = mj.MjSpec.compile, law()

    def with_memory(spec):
        for servo in spec.actuators:
            change(servo, *numbers)
        return compiled(spec)

    monkeypatch.setattr(mj.MjSpec, "compile", with_memory)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1008", "1008"])
    assert check_control.main() == 1
    printed = capsys.readouterr().out.splitlines()
    assert printed[-1].startswith(f"FAIL elbow_flex {fault}; ")
    joints = [line.split() for line in printed if line.endswith(" no")]
    assert [words[-2:] for words in joints] == [[integral, "no"]] * 6


@needs_camera
def test_another_name_of_an_actuator_is_no_wrong_joint(bins, monkeypatch, capsys):
    """The path gives its targets by their order. The box still gets into its bin."""
    import check_control

    load = bins.pick.load_spec

    def renamed(scene):
        spec = load(scene)
        spec.actuators[0].name = "turntable"
        return spec

    monkeypatch.setattr(bins.pick, "load_spec", renamed)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1007", "1007"])
    assert check_control.main() == 0
    printed = capsys.readouterr().out.splitlines()
    joints = [
        line.split()[0] for line in printed if line.endswith(" no             no")
    ]
    assert joints[0] == "shoulder_pan" and len(joints) == 6
    (note,) = [line for line in printed if "another name" in line]
    assert note.startswith("The actuator of shoulder_pan has another name, turntable.")


@needs_camera
def test_the_law_is_compared_with_the_torque_that_moved_the_arm(bins, monkeypatch):
    """After a step trial() computes the torque of the new state, which is another."""
    import check_control as check

    drive_stage = check.bin_motion.drive_stage

    def disturbed(model, data, *stage, **options):
        for count, step in enumerate(drive_stage(model, data, *stage, **options)):
            data.qfrc_actuator[0] += count == 5
            yield step

    # The runner has this function under a name of its own.
    monkeypatch.setattr(check.bin_motion, "drive_stage", disturbed)
    result = check.episode(1007, check.fingertip())
    assert not result.fault and result.law_error == pytest.approx(1)


@needs_camera
def test_a_torque_that_is_no_number_hides_no_error(bins, monkeypatch):
    import check_control as check

    torque = check.Servos.torque

    def spoiled(*moment):
        values = torque(*moment)
        values[0] = np.nan
        return values

    monkeypatch.setattr(check.Servos, "torque", spoiled)
    result = check.episode(1007, check.fingertip())
    assert result.law_error == np.inf


@needs_camera
def test_script_fails_when_the_runner_has_two_periods(bins, monkeypatch, capsys):
    """Seed 1008 fills every bin, so no stage shows that its steps do not fit."""
    import bin_motion
    import check_control

    target, step = rates()
    monkeypatch.setattr(bin_motion, "PERIOD", target / 2)
    monkeypatch.setattr(sys, "argv", ["check_control.py", "--seeds", "1008", "1008"])
    assert check_control.main() == 1
    first, *_, last = capsys.readouterr().out.splitlines()
    both = f"{target / 2:g} s and {target:g} s"
    assert first == f"A new target every {both}, a new torque every {step:g} s"
    assert last == f"FAIL the runner has two periods, {both}"


def test_only_every_step_changes_the_periods(bins, monkeypatch):
    import bin_motion
    import check_control as check
    import pick_poc

    seen = []

    def look(seeds):
        seen.append((pick_poc.PERIOD, bin_motion.PERIOD))
        return 0

    target, servo = rates()
    monkeypatch.setattr(check, "check", look)
    monkeypatch.setattr(bin_motion, "PERIOD", target / 2)
    for options in ([], ["--every-step"]):
        monkeypatch.setattr(sys, "argv", ["check_control.py", *options])
        assert check.main() == 0
    look(None)
    assert seen == [(target, target / 2), (servo, servo), (target, target / 2)]


def test_the_targets_of_v1_0_come_back_after_a_run(bins, monkeypatch):
    import bin_motion
    import check_control as check
    import pick_poc

    seen = []

    def stop(seeds):
        seen.append((list(seeds), pick_poc.PERIOD, bin_motion.PERIOD))
        raise RuntimeError

    monkeypatch.setattr(check, "check", stop)
    options = ["--seeds", "3", "4", "--every-step"]
    monkeypatch.setattr(sys, "argv", ["check_control.py", *options])
    with pytest.raises(RuntimeError):
        check.main()
    target, servo = rates()
    assert seen == [([3, 4], servo, servo)]
    assert pick_poc.PERIOD == bin_motion.PERIOD == target
