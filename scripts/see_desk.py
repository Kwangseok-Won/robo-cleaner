"""Show what the robot would see in a photograph of the desk, before anything moves.

The desk has one printed mark, a plain coloured box and white bins without a number, see
docs/one_mark.md. A phone above it takes the photograph. No robot is needed for that.

  1. --print writes the only page to print, at 100% and in black and white.
  2. Lay it on the desk, hang the phone about 60 cm above and take a photograph: 4:3,
     no zoom, the whole mark in the picture. Copy the original file. A messenger makes
     it smaller.
  3. The tool finds the box and the bins, says which of them are empty and draws all of
     it into a copy of the photograph. What it cannot trust is a STOP with its reason.

Without --arm the sheet is the measure: its middle lies x 365 and y 0 mm from the robot.
With --arm the folded arm is in the photograph and tells where it really is.

Usage (from the repository root):
    uv run --locked python scripts/see_desk.py --print results/desk_mark.pdf
    uv run --locked python scripts/see_desk.py results/desk/one.jpg results/desk/two.jpg
    uv run --locked python scripts/see_desk.py results/desk/*.jpg --arm --boxes 2
    uv run --locked python scripts/see_desk.py photo.jpg --lens results/s8/lens
"""

import argparse
from pathlib import Path

import cv2
import numpy as np
from check_camera import measure_lens, read_photos
from pick_poc import default_workspace

from robo_cleaner.config import load_config
from robo_cleaner.io.sim import ArmView
from robo_cleaner.perception import mark, perception
from robo_cleaner.perception.lens import Lens

CONFIG = load_config()
PAGE = 210, 297  # A4, mm
PAPER = 1000 * mark.MARK["side_m"] * CONFIG["plain_desk"]["sheet"]["margin"]
MIDDLE = 105, 190  # of the mark, from the lower left corner of the page
RULER = 100  # length of the line that shows whether the printer kept the size
PINK, GREEN, GREY = (255, 0, 160), (0, 170, 90), (120, 120, 120)


# --- The page. Everything in mm from its lower left corner, and black. ---


def cells():
    """The black squares of the mark: the lower left corner of each, and their side."""
    side = 1000 * mark.MARK["side_m"] / mark.CELLS
    image = cv2.aruco.generateImageMarker(mark.WORDS, mark.MARK["id"], mark.CELLS)
    rows, columns = np.nonzero(image == 0)
    x = MIDDLE[0] + (columns - mark.CELLS / 2) * side
    y = MIDDLE[1] + (mark.CELLS / 2 - 1 - rows) * side
    return np.column_stack((x, y)), side


def page():
    """The drawing commands of a PDF page."""
    corners, side = cells()
    left, low = MIDDLE[0] - PAPER / 2, MIDDLE[1] - PAPER / 2
    # In the white border, on the side of the robot, and not near the black square
    tip, edge = left + 0.8, left + 3.8
    arrow = f"{tip} {MIDDLE[1]} m {edge} {MIDDLE[1] + 4} l {edge} {MIDDLE[1] - 4} l h f"
    end, line, wide = 25 + RULER, 62, f"{1000 * mark.MARK['side_m']:g} mm"
    words = [
        (25, 100, "Print this page at 100%, in black and white, on matt paper."),
        (25, 93, f"The black square is {wide} wide. Measure it after printing."),
        (25, 86, "Cut along the dashed line. The arrow points to the robot."),
        (25, 79, "Nothing may lie on the paper, and the paper lies flat."),
        (end + 4, line - 1.5, f"{RULER} mm"),
    ]
    return "\n".join(
        [
            f"{72 / 25.4:.6f} 0 0 {72 / 25.4:.6f} 0 0 cm 0 g 0 G",
            *(f"{x:.4f} {y:.4f} {side:.4f} {side:.4f} re" for x, y in corners),
            f"f\n{arrow}\n0.2 w",
            f"q [2 2] 0 d {left} {low} {PAPER} {PAPER} re S Q",
            f"25 {line} m {end} {line} l S",
            f"25 {line - 2} m 25 {line + 2} l {end} {line - 2} m {end} {line + 2} l S",
            *(f"BT /F 4.2 Tf {x} {y} Td ({text}) Tj ET" for x, y, text in words),
        ]
    ).encode("ascii")


def write_page(path):
    """One page of PDF. It keeps its size, and every edge stays sharp."""
    width, height = np.divide(PAGE, 25.4) * 72
    font = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    show = page()
    parts = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.3f %.3f] /Contents 4 0 R"
        b" /Resources << /Font << /F 5 0 R >> >> >>" % (width, height),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(show), show),
        font,
    ]
    file, table = b"%PDF-1.4\n", b"0000000000 65535 f \n"
    for number, part in enumerate(parts, 1):
        table += b"%010d 00000 n \n" % len(file)
        file += b"%d 0 obj\n%s\nendobj\n" % (number, part)
    end = b"xref\n0 %d\n%strailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(file + end % (len(parts) + 1, table, len(parts) + 1, len(file)))


# --- The photographs ---


def read(path):
    """The photograph as the sensor saw it. It may hang in any direction."""
    data = np.fromfile(path, np.uint8)  # imread cannot open Korean paths on Windows
    how = cv2.IMREAD_COLOR_RGB | cv2.IMREAD_IGNORE_ORIENTATION
    photo = cv2.imdecode(data, how) if data.size else None
    if photo is None:
        raise ValueError("OpenCV cannot read this file")
    return photo


def lens_of(photo, fov):
    """fov: the angle of view across the shorter side, whichever that is."""
    height, width = photo.shape[:2]
    focal = min(height, width) / 2 / np.tan(np.deg2rad(fov) / 2)
    return Lens(focal, width, height)


def straightened(photo, measured):
    """The photograph without the bend of its lens. measured: see check_camera.py."""
    size = photo.shape[1], photo.shape[0]
    factor = size[0] / measured.size[0]
    if abs(size[1] / measured.size[1] - factor) > 0.01:
        raise ValueError("The photographs of the chessboard have another shape")
    half = np.array([[1, 0, 0.5], [0, 1, 0.5], [0, 0, 1]])
    matrix = np.linalg.inv(half) @ np.diag([factor, factor, 1]) @ half @ measured.matrix
    lens = Lens(matrix[0, 0], *size)
    maps = cv2.initUndistortRectifyMap(
        matrix, measured.bend, None, lens.matrix, size, cv2.CV_32FC1
    )
    return cv2.remap(photo, *maps, cv2.INTER_LINEAR), lens


def ring(place, half, height):
    """The corners of a rectangle that lies at this height above the desk."""
    x, y, heading = place
    c, s = np.cos(heading), np.sin(heading)
    flat = np.array([(1, 1), (-1, 1), (-1, -1), (1, -1)]) * half
    flat = flat @ np.array([[c, s], [-s, c]]) + (x, y)
    return np.column_stack((flat, np.full(4, mark.DESK + height)))


def draw(photo, lens, desk, boxes):
    """A copy with lines around everything that was found.

    Pink: the box to pick and the empty bins. Grey: the full ones. Green: the mark.
    """
    picture, thick = photo.copy(), max(round(max(photo.shape) / 500), 1)

    def line(points, color):
        pixels = np.rint(lens.pixels(desk.camera, points)).astype(np.int32)
        cv2.polylines(picture, [pixels], True, color, thick, cv2.LINE_AA)
        return pixels

    inner, wall = CONFIG["bin_inside_m"] / 2, CONFIG["pick_place"]["wall_thickness_m"]
    line(mark.corners_at(desk.sheet), GREEN)
    *sides, height = CONFIG["pick_place"]["box_size_m"]
    line(ring(desk.box, np.divide(sides, 2), boxes * height), PINK)
    for number, one in enumerate(desk.bins, 1):
        color = PINK if number in desk.empty else GREY
        line(ring(one.place, inner + wall, CONFIG["bin_wall_height_m"]), color)
        floor = line(ring(one.place, inner, CONFIG["bin_floor_height_m"]), color)
        spot = floor.mean(axis=0).astype(int) - 8 * thick
        font, scale = cv2.FONT_HERSHEY_SIMPLEX, 0.8 * thick
        cv2.putText(picture, str(number), spot.tolist(), font, scale, color, 2 * thick)
    return picture


def tell(desk, arm):
    """What the robot knows after this photograph, in mm and degrees."""

    def at(place):
        x, y, heading = *np.multiply(place[:2], 1000), np.rad2deg(place[2])
        return f"x {x:4.0f}  y {y:4.0f}  turned {heading:4.0f}"

    height = 1000 * (desk.camera[2, 3] - mark.DESK)
    tilt = np.rad2deg(np.arccos(-desk.camera[2, 2]))
    lines = [
        f"phone  {height:.0f} mm above the desk, tilted {tilt:.1f} degrees",
        f"sheet  {at(desk.sheet)}" + ("" if arm else "  (told, not measured)"),
        f"box    {at((*desk.box[:2], desk.box[2] % np.pi))}",
    ]
    for number, one in enumerate(desk.bins, 1):
        state = f"not used: {one.why}" if one.why else "empty"
        lines.append(f"bin {number}  {at(one.place)}  {state}")
    if not desk.bins:
        lines.append("bin    none")
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("photos", type=Path, nargs="*", help="JPEG or PNG files")
    parser.add_argument(
        "--print", type=Path, dest="page", help="write the page to print, as PDF"
    )
    parser.add_argument(
        "--arm", action="store_true", help="the folded arm is in the photograph"
    )
    parser.add_argument(
        "--boxes",
        type=int,
        choices=(1, 2),
        default=1,
        help="how many stand on each other. The upper one is the one to pick",
    )
    parser.add_argument(
        "--fov",
        type=float,
        default=perception.PHONE["fovy_deg"],
        help="angle of view of the phone across the shorter side of the photograph",
    )
    parser.add_argument(
        "--lens",
        type=Path,
        help="folder with photographs of the chessboard of scripts/check_camera.py."
        " They give the angle of view and straighten what the lens bends",
    )
    parser.add_argument(
        "--out", type=Path, default=Path("results/see_desk"), help="for the pictures"
    )
    args = parser.parse_args()
    if not args.photos and not args.page:
        parser.error("give a photograph, or --print")
    if not 20 <= args.fov <= 100:
        parser.error("--fov is not from 20 to 100 degrees")
    if args.page:
        write_page(args.page)
        print(f"Wrote {args.page}")
    try:
        measured = measure_lens(read_photos(args.lens)) if args.lens else None
    except ValueError as fault:
        parser.error(f"--lens: {fault}")
    arm = ArmView().bend(CONFIG["posture_rad"]["standby"]) if args.arm else None
    area, stopped = default_workspace(), False
    edges = area.lower[:2], area.upper[:2]
    for path in args.photos:
        print(path)
        try:
            photo = read(path)
            if measured:
                photo, lens = straightened(photo, measured)
            else:
                lens = lens_of(photo, args.fov)
            desk = perception.detect(photo, lens, arm, edges, args.boxes)
        except (OSError, ValueError) as fault:
            print(f"  STOP   {fault}")
            stopped = True
            continue
        print(*(f"  {line}" for line in tell(desk, arm)), sep="\n")
        args.out.mkdir(parents=True, exist_ok=True)
        new = args.out / f"{path.stem}.png"
        picture = cv2.cvtColor(draw(photo, lens, desk, args.boxes), cv2.COLOR_RGB2BGR)
        new.write_bytes(cv2.imencode(".png", picture)[1].tobytes())
        print(f"  drawn into {new}")
    if arm:
        arm.close()
    return int(stopped)


if __name__ == "__main__":
    raise SystemExit(main())
