"""Check a real camera with printed paper, before there is a real robot.

scripts/find_blocks.py looks at pictures that MuJoCo drew. This script gives the same
functions the photos of a phone, a webcam or any other camera, and says how far off the
blocks are. It needs photo files, a printer and scissors, but no robot. Every camera has
a folder, so several cameras can be compared.

  1. --print writes four pages to print at 100%. One is a chessboard with markers. One
     has four desk markers and the places of three blocks. Two are the blocks, to cut
     out and fold.
  2. Fix the focus of the camera at the distance it will have above the desk. Take about
     20 photos of the chessboard into the folder lens, and at least 10 of the page with
     the blocks on it into the folder blocks.
  3. The photos in lens give the focal length and the distortion. Every photo in blocks
     then gives the camera pose from its markers, and the places of the blocks. The page
     says where they really are.

The photos are turned into the picture of the camera in scenes/desk_v0.xml: 640 x 480
pixels, 50 degrees high, no distortion. Nothing else in find_blocks.py has to change.

Usage (from the repository root):
    uv run --locked python scripts/check_camera.py --print results/camera_check.pdf
    uv run --locked python scripts/check_camera.py results/webcam results/phone
scripts/draw_photos.py draws a folder of such photos, to try this without a camera.
"""

import argparse
import zlib
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import cv2
import numpy as np
from find_blocks import (
    BOX,
    DESK_MARK,
    DESK_TAGS,
    DESK_TOP,
    HEIGHT,
    MAX_ERROR,
    SIZES,
    SURE,
    TAGS,
    WIDTH,
    K,
    box_corners,
    find_markers,
    find_outlines,
    fit_box,
    in_picture,
    look_again,
    paper_color,
    whiten,
)

DOTS = 10  # pixels per mm of a page
PAGE = np.array([297, 210])  # A4, landscape, mm
RULER = 150  # length of the line that shows whether the printer kept the size, mm
SQUARES, SQUARE, MARK = (9, 6), 30, 22  # chessboard, sides in mm
BOARD_TAGS = cv2.aruco.DICT_4X4_50  # not the family of the desk markers
# On the page of the blocks, from its middle: x to the right, y up. Metres and radians.
CORNERS = (-0.112, 0.07), (0.112, 0.07), (-0.112, -0.07), (0.112, -0.07)
SPOTS = dict(zip(DESK_TAGS, CORNERS, strict=True))
PLACES = {
    "red": (-0.098, 0.0, np.deg2rad(8)),
    "green": (0.0, 0.012, np.deg2rad(65)),
    "blue": (0.098, 0.0, np.deg2rad(-10)),
}
INK = {"red": (217, 31, 26), "green": (38, 166, 51), "blue": (38, 89, 217)}
GREY = (120, 120, 120)

KINDS = {".jpg", ".jpeg", ".png", ".bmp"}
LONG = 2000  # a longer photo is made smaller first, pixels
NEAR = 0.04  # a block that is farther from its place counts as missed, metres
SHAKY = 0.5  # corners that are farther off belong to paper that is not flat, pixels


# --- The pages to print. Lengths in mm from the upper left corner. ---


def blank() -> np.ndarray:
    return np.full((*(PAGE[::-1] * DOTS), 3), 255, np.uint8)


def dots(points) -> np.ndarray:
    return np.round(np.asarray(points) * DOTS).astype(np.int32)


def write(page, text, spot, size=4) -> None:
    font, scale = cv2.FONT_HERSHEY_SIMPLEX, size * DOTS / 22
    cv2.putText(page, text, dots(spot).tolist(), font, scale, GREY, 3, cv2.LINE_AA)


def line(page, *points, color=GREY, thick=3) -> None:
    cv2.polylines(page, [dots(points)], False, color, thick)


def on_page(points) -> np.ndarray:
    """Turn metres from the middle of the page into mm from its corner."""
    return PAGE / 2 + np.asarray(points) * [1000, -1000]


def paste(page, picture, middle) -> None:
    height, width = picture.shape
    left, top = dots(middle) - [width // 2, height // 2]
    page[top : top + height, left : left + width] = picture[..., None]


def chessboard() -> cv2.aruco.CharucoBoard:
    words = cv2.aruco.getPredefinedDictionary(BOARD_TAGS)
    return cv2.aruco.CharucoBoard(SQUARES, SQUARE / 1000, MARK / 1000, words)


def board_page() -> np.ndarray:
    page, (across, down) = blank(), SQUARES
    size = across * SQUARE * DOTS, down * SQUARE * DOTS
    paste(page, chessboard().generateImage(size), PAGE / 2)
    write(page, f"Print at 100%. The side of a square is {SQUARE} mm.", (14, 202))
    return page


def blocks_page() -> np.ndarray:
    page, words = blank(), cv2.aruco.getPredefinedDictionary(TAGS["apriltag"])
    side = round(1000 * DESK_MARK * DOTS)
    for tag, spot in SPOTS.items():
        marker = cv2.aruco.generateImageMarker(words, tag, side)
        paste(page, marker, on_page(spot))
    for name in PLACES:
        foot = box_corners(true_box(name))[BOX[:, 2] == 0][[0, 1, 3, 2, 0], :2]
        line(page, *on_page(foot))
        x, y = on_page(PLACES[name][:2])
        write(page, name, (x - 6, y + 2), 5)
    start, end = (PAGE[0] - RULER) / 2, (PAGE[0] + RULER) / 2
    line(page, (start, 192), (end, 192))
    line(page, (start, 189), (start, 195))
    line(page, (end, 189), (end, 195))
    write(page, f"Print at 100%. This line is {RULER} mm long.", (start + 25, 201))
    return page


def net(page, name, spot) -> None:
    """A block to cut out and fold: its top in the middle, four sides and four flaps."""
    (a, b, h), f = 1000 * np.array(SIZES[name]), 12
    side = [(0, 0), (-h, 0), (-h, b), (0, b)]
    side += [(-f, b + f), (-f, b + h - f), (0, b + h)]  # flap, then the next side
    side += [(a, b + h), (a + f, b + h - f), (a + f, b + f)]
    # The other half looks the same, turned by 180 degrees.
    shape = np.concatenate([side, np.array([a, b]) - side]) + spot
    cv2.fillPoly(page, [dots(shape)], INK[name])
    top = np.array([(0, 0), (a, 0), (a, b), (0, b), (0, 0)]) + spot
    line(page, *top, color=(255, 255, 255), thick=2)
    for x, y in np.array([(0, -h), (a, -h), (0, b), (a, b)]) + spot:
        line(page, (x, y), (x, y + h), color=(255, 255, 255), thick=2)


def net_pages() -> list:
    pages = blank(), blank()
    net(pages[0], "red", np.array([52, 80]))
    net(pages[0], "blue", np.array([202, 75]))
    net(pages[1], "green", np.array([124, 80]))
    for page in pages:
        text = "Print at 100%. Cut out, fold along the white lines, glue the flaps."
        write(page, text, (14, 202))
    return list(pages)


def write_pdf(path, pages) -> None:
    """One picture for each A4 page. A PDF keeps its size when it is printed."""
    width, height = PAGE / 25.4 * 72
    parts = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    for page in pages:
        number, pixels = len(parts) + 1, zlib.compress(page.tobytes(), 9)
        show = b"%.3f 0 0 %.3f 0 0 cm /P Do" % (width, height)
        parts += [
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.3f %.3f] /Contents %d 0 R"
            b" /Resources << /XObject << /P %d 0 R >> >> >>"
            % (width, height, number + 1, number + 2),
            b"<< /Length %d >>\nstream\n%s\nendstream" % (len(show), show),
            b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /BitsPerComponent"
            b" 8 /ColorSpace /DeviceRGB /Filter /FlateDecode /Length %d >>\nstream\n%s"
            b"\nendstream" % (page.shape[1], page.shape[0], len(pixels), pixels),
        ]
    kids = b" ".join(b"%d 0 R" % number for number in range(3, len(parts) + 1, 3))
    parts[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(pages))
    file, table = b"%PDF-1.4\n", b"0000000000 65535 f \n"
    for number, part in enumerate(parts, 1):
        table += b"%010d 00000 n \n" % len(file)
        file += b"%d 0 obj\n%s\nendobj\n" % (number, part)
    end = b"xref\n0 %d\n%strailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(file + end % (len(parts) + 1, table, len(parts) + 1, len(file)))


# --- The photos ---


def read_photos(folder) -> dict:
    """Every photo of a folder by its name, as the sensor saw it, never turned."""
    photos, how = {}, cv2.IMREAD_COLOR_RGB | cv2.IMREAD_IGNORE_ORIENTATION
    for path in sorted(folder.glob("*")):
        if path.suffix.lower() not in KINDS:
            continue
        # On Windows, imread cannot open a path with Korean letters in it.
        data = np.fromfile(path, np.uint8)
        photo = cv2.imdecode(data, how) if data.size else None
        if photo is None:
            raise ValueError(f"OpenCV cannot read {path}.")
        photos[path.name] = shrink(photo, LONG / max(photo.shape))[0]
    if not photos:
        raise ValueError(
            f"There are no photos ({', '.join(sorted(KINDS))}) in {folder}."
        )
    sizes = {"{1} x {0}".format(*photo.shape) for photo in photos.values()}
    if len(sizes) > 1:
        raise ValueError(
            f"The photos in {folder} differ in size: {' and '.join(sorted(sizes))}."
            " Copy the original files. A messenger can turn or shrink them."
        )
    return photos


def shrink(photo, scale, matrix=None):
    """A smaller photo with its intrinsic matrix. A scale above 1 changes nothing."""
    if scale >= 1:
        return photo, matrix
    small = cv2.resize(photo, None, None, scale, scale, cv2.INTER_AREA)
    if matrix is not None:  # its middle counts from the centre of the first pixel
        half = np.array([[1, 0, 0.5], [0, 1, 0.5], [0, 0, 1]])
        matrix = np.linalg.inv(half) @ np.diag([scale, scale, 1]) @ half @ matrix
    return small, matrix


@dataclass(frozen=True, eq=False)
class Lens:
    size: tuple  # width and height of the photos, pixels
    matrix: np.ndarray  # focal lengths and middle, pixels
    bend: np.ndarray  # distortion k1, k2, p1, p2
    error: float  # how far off the corners of the chessboard are, pixels
    doubt: float  # standard deviation of the focal length, percent
    used: int  # photos that show enough of the chessboard
    cover: float  # part of the photo in which the chessboard was seen, percent

    def view(self) -> np.ndarray:
        """What the lens sees at a distance of 1 m, metres."""
        (width, height), (x, y) = self.size, (np.array(self.size) - 1) / 2
        ends = np.array([[0, y], [width - 1, y], [x, 0], [x, height - 1]])
        ends = cv2.undistortPoints(ends[:, None], self.matrix, self.bend)[:, 0]
        return np.array([ends[1, 0] - ends[0, 0], ends[3, 1] - ends[2, 1]])

    @cached_property
    def window(self) -> np.ndarray:
        """True where the straightened picture shows a part of the photo."""
        white = np.full((self.size[1], self.size[0], 3), 255, np.uint8)
        return straighten(white, self)[..., 0] == 255


def unexplained(part, by) -> np.ndarray:
    """What is left of part after the best fit with the columns of by."""
    return part - by @ np.linalg.lstsq(by, part)[0]


def measure_lens(photos) -> Lens:
    """Focal length and distortion from photos of the chessboard."""
    paper, solid, flat = chessboard(), [], []
    finder = cv2.aruco.CharucoDetector(paper)
    for photo in photos.values():
        gray = cv2.cvtColor(photo, cv2.COLOR_RGB2GRAY)
        corners, ids, _, _ = finder.detectBoard(gray)
        if ids is not None and len(ids) >= 12:
            real, seen = paper.matchImagePoints(corners, ids)
            solid.append(real)
            flat.append(seen)
    if len(solid) < 8:
        raise ValueError(
            f"Only {len(solid)} of the {len(photos)} photos in lens show the chessboard"
            " clearly enough. At least 8 are needed."
        )
    size = gray.shape[::-1]
    # A third radial term would follow the noise at the edge of the photo.
    error, matrix, bend, turns, moves = cv2.calibrateCamera(
        solid, flat, size, None, None, flags=cv2.CALIB_FIX_K3
    )
    # OpenCV leaves out of its standard deviation what the photos do not show at all.
    # If nobody tilted the chessboard, that is the focal length: +-0.00 % comes out.
    # So look for what the focal length does to the corners and nothing else can do.
    parts = []  # columns: two focal lengths, middle, bend
    for points, turn, move in zip(solid, turns, moves, strict=True):
        slope = cv2.projectPoints(points, turn, move, matrix, bend)[1]
        parts.append(unexplained(slope[:, 6:14], by=slope[:, :6]))  # by the pose
    parts = np.concatenate(parts)
    alone = np.linalg.norm(unexplained(parts[:, 0], by=parts[:, 1:]))
    doubt = 100 * error / np.sqrt(2) / alone / matrix[0, 0]
    seen = cv2.contourArea(cv2.convexHull(np.concatenate(flat)))
    cover = 100 * seen / np.prod(size)
    return Lens(size, matrix, bend.ravel()[:4], error, doubt, len(solid), cover)


def straighten(photo, lens) -> np.ndarray:
    """The photo as the camera of the scene file would have taken it."""
    photo, matrix = shrink(photo, 1.5 * K[0, 0] / lens.matrix[0, 0], lens.matrix)
    maps = cv2.initUndistortRectifyMap(
        matrix, lens.bend, None, K, (WIDTH, HEIGHT), cv2.CV_32FC1
    )
    return cv2.remap(photo, *maps, cv2.INTER_LINEAR)


# --- The check ---


def true_box(name) -> list:
    """A block in its place on the page."""
    return [*PLACES[name], *SIZES[name]]


def marker_corners() -> dict:
    """Corners of every marker on the page, clockwise from the upper left, metres."""
    square = np.array([[-1, 1], [1, 1], [1, -1], [-1, -1]]) * DESK_MARK / 2
    return {
        tag: np.c_[square + spot, np.full(4, DESK_TOP)] for tag, spot in SPOTS.items()
    }


def top_color(picture, camera, box) -> np.ndarray:
    """Hue and saturation in the middle of the top of a block that stands there."""
    top = in_picture(camera, box_corners(box)[BOX[:, 2] == 1][[0, 1, 3, 2]])
    top = top.mean(axis=0) + 0.7 * (top - top.mean(axis=0))
    mask = np.zeros(picture.shape[:2], np.uint8)
    cv2.fillConvexPoly(mask, np.round(top).astype(np.int32), 1)
    return np.median(cv2.cvtColor(picture, cv2.COLOR_RGB2HSV)[mask > 0], axis=0)[:2]


def own_limits(colors) -> dict:
    """Colour limits around the colours that the blocks have in this photo."""
    limits = {}
    for name, (hue, saturation) in colors.items():
        low, high = hue - 9, hue + 9  # OpenCV counts the hues from 0 to 179, round
        ranges = (low, high), (low + 180, high + 180), (low - 180, high - 180)
        limits[name] = ranges, 0.7 * saturation, 0.4 * saturation
    return limits


@dataclass(eq=False)
class Result:
    """What one photo shows."""

    height: float  # of the camera above the page, metres
    markers: int
    corners: float  # how far off the corners of the markers are, pixels
    paper: float  # brightness of the white paper, 0 to 255
    colors: dict  # hue and saturation of every block that is not cut off
    picture: np.ndarray  # with the true boxes in pink and the found ones in black
    # How far off the blocks are, mm. NaN when the robot would not be sure of the block.
    # A block that the edge of the photo cuts off is left out.
    gaps: dict = field(default_factory=dict)
    tuned: set = field(default_factory=set)  # blocks found only with own_limits
    wrong: int = 0  # other things taken for a block, with either limits

    def cell(self, name) -> str:
        gap = self.gaps.get(name)
        if gap is None:
            return "edge"
        return "missed" if np.isnan(gap) else f"{gap:.1f}{'*' * (name in self.tuned)}"


def check_photo(photo, lens) -> Result | None:
    """Compare the blocks in one photo with the page. None without two markers."""
    picture, page = straighten(photo, lens), marker_corners()
    markers = find_markers(picture, TAGS["apriltag"])
    markers = {tag: markers[tag] for tag in SPOTS if tag in markers}
    if len(markers) < 2:
        return None
    camera = look_again(markers, page)
    off = [in_picture(camera, page[tag]) - markers[tag] for tag in markers]
    paper = max(paper_color(picture, corners).max() for corners in markers.values())
    picture = whiten(picture, picture, markers)
    places = {name: true_box(name) for name in PLACES}
    places = {name: box for name, box in places.items() if in_window(lens, camera, box)}
    colors = {name: top_color(picture, camera, box) for name, box in places.items()}
    result = Result(
        height=camera[2, 3] - DESK_TOP,
        markers=len(markers),
        corners=np.sqrt(2 * np.mean(np.square(off))),
        paper=paper,
        colors=colors,
        picture=picture.copy(),
    )
    free = np.zeros((HEIGHT, WIDTH), bool)  # no arm hides anything
    usual = find_outlines(picture, camera, free)
    tuned = find_outlines(picture, camera, free, own_limits(colors))
    for name, place in places.items():
        # The robot would believe its usual limits, so all that they show stays.
        boxes = sure_boxes(usual[name], name)
        seen = list(boxes)  # what either look takes for this block, every thing once
        if min(distances(place, boxes), default=NEAR) > MAX_ERROR:
            # The nearest may be another thing, while the block itself is missed.
            more = sure_boxes(tuned[name], name)
            seen += [box for box in more if not is_among(box, boxes, name)]
        gaps = distances(place, seen)
        found = min(gaps, default=NEAR) < NEAR
        result.gaps[name] = 1000 * min(gaps) if found else np.nan
        result.wrong += len(seen) - found
        if found and np.argmin(gaps) >= len(boxes):
            result.tuned.add(name)
        outline_box(result.picture, camera, place, (255, 0, 160))
        for box in seen:
            outline_box(result.picture, camera, box, (0, 0, 0))
    return result


def sure_boxes(outlines, name) -> list:
    """The boxes that the robot would be sure of, one for each outline that fits."""
    fits = [fit_box([outline], SIZES[name]) for outline in outlines]
    return [box for box, _, confidence in fits if confidence >= SURE]


def distances(box, others) -> list:
    """How far the middle of a box is from those of the others, metres."""
    return [np.linalg.norm(np.subtract(box[:2], other[:2])) for other in others]


def is_among(box, others, name) -> bool:
    """Whether the other boxes hold the same thing, seen with other colour limits.

    Two blocks stand at least their shorter side apart. Other limits move one block by
    less than 1 mm in the photos of draw_photos.py. Half of that side parts the two.
    """
    return min(distances(box, others), default=np.inf) < min(SIZES[name][:2]) / 2


def in_window(lens, camera, box) -> bool:
    """Whether the photo shows all of a box."""
    x, y = np.round(in_picture(camera, box_corners(box))).astype(int).T
    inside = (x > 0) & (y > 0) & (x < WIDTH - 1) & (y < HEIGHT - 1)
    return bool(inside.all() and lens.window[y, x].all())


def outline_box(picture, camera, box, color) -> None:
    pixels = np.round(in_picture(camera, box_corners(box))).astype(np.int32)
    cv2.polylines(picture, [cv2.convexHull(pixels)], True, color, 1, cv2.LINE_AA)


def check_camera(folder) -> dict:
    """Print what the photos of one camera say. Returns a line for the comparison."""
    print(folder.name)
    lens = measure_lens(read_photos(folder / "lens"))
    (width, height), focal, (wide, high) = lens.size, lens.matrix[0, 0], lens.view()
    across, up = np.rad2deg(2 * np.arctan([wide / 2, high / 2]))
    print(
        f"  lens: {lens.used} photos, read at {width} x {height} pixels, corners"
        f" {lens.error:.2f} px off, focal length {focal:.0f} px +-{lens.doubt:.2f} %\n"
        f"  sees {across:.0f} x {up:.0f} degrees. From 0.70 m above the desk these are"
        f" {0.7 * wide:.2f} x {0.7 * high:.2f} m"
    )
    if lens.error > SHAKY:
        print("  HINT The chessboard does not fit. Is it flat, and the zoom the same?")
    elif lens.doubt > 1:
        print(
            "  HINT The focal length is not sure. Tilt the chessboard more, both ways."
        )
    if lens.cover < 40:
        print("  HINT The chessboard never came near the corners of the photo.")
    results, photos = [], read_photos(folder / "blocks")
    if next(iter(photos.values())).shape[1::-1] != lens.size:
        raise ValueError(
            "The photos in lens and in blocks do not have the same size. Use the same"
            " ratio and resolution for both, and copy the original files."
        )
    print(f"  {'photo':20} {'height':7} markers  corners", end="")
    print("".join(f"{name:>8}" for name in PLACES), "  (mm off, * see below)")
    for name, photo in photos.items():
        result = check_photo(photo, lens)
        if result is None:
            print(
                f"  {name[-20:]:20} fewer than two of the four markers can be read"
                " in the middle 64 x 50 degrees"
            )
            continue
        results.append(result)
        print(
            f"  {name[-20:]:20} {result.height:.2f} m {result.markers:8}"
            f" {result.corners:5.2f} px"
            + "".join(f"{result.cell(block):>8}" for block in PLACES)
        )
        save_picture(folder / "checked" / f"{Path(name).stem}.png", result.picture)
    if len(results) < 8:
        raise ValueError(
            f"Only {len(results)} of the {len(photos)} photos in blocks show two"
            " markers clearly enough. At least 8 are needed."
        )
    return {"camera": folder.name, "view": f"{up:.0f} deg", **sum_up(results)}


def sum_up(results) -> dict:
    """Print what all photos of the blocks say together."""
    for name in PLACES:
        seen = [result.colors[name] for result in results if name in result.colors]
        if not seen:
            continue
        hues, full = np.array(seen).T
        # Red lies on both sides of hue 0, so 179 and 1 are neighbours.
        hue, full = (np.median((hues + 90) % 180) - 90) % 180, np.median(full)
        tuned = sum(name in result.tuned for result in results)
        print(f"  {name}: hue {hue:.0f}, saturation {full:.0f}", end="")
        print(f", * in {tuned} photos: the limits of the robot miss it" * (tuned > 0))
    corners = np.median([result.corners for result in results])
    if corners > SHAKY:
        print("  HINT The markers do not fit. Is the page flat?")
    burnt = sum(result.paper >= 254 for result in results)
    if burnt:
        print(f"  HINT White paper is burnt out in {burnt} photos. Expose them less.")
    gaps = np.array([gap for result in results for gap in result.gaps.values()])
    found, wrong = gaps[np.isfinite(gaps)], sum(result.wrong for result in results)
    worst = max(found, default=np.inf)
    good = len(found) == len(gaps) > 0 and not wrong and worst <= 1000 * MAX_ERROR
    line = {
        "corners": f"{corners:.2f} px",
        "median": f"{np.median(found):.1f} mm" if len(found) else "-",
        "worst": f"{worst:.1f} mm",
        "found": f"{len(found)} of {len(gaps)}",
        "with *": str(sum(len(result.tuned) for result in results)),
        "wrong": str(wrong),
        "result": "PASS" if good else "FAIL",
    }
    print(
        f"  {line['result']} found {line['found']} blocks, {line['with *']} only with *"
        f", median {line['median']} and at worst {line['worst']} off,"
        f" {wrong} other things taken for a block"
    )
    return line


def save_picture(path, picture) -> None:
    path.parent.mkdir(exist_ok=True)  # imwrite has the same trouble as imread
    cv2.imencode(".png", cv2.cvtColor(picture, cv2.COLOR_RGB2BGR))[1].tofile(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cameras", type=Path, nargs="*", help="one folder per camera")
    parser.add_argument("--print", type=Path, dest="paper", help="write the pages here")
    args = parser.parse_args()
    if args.paper:
        write_pdf(args.paper, [board_page(), blocks_page(), *net_pages()])
        print(f"Wrote {args.paper}. Print it at 100% and measure the line on page 2.")
    elif not args.cameras:
        parser.error("give --print or the folder of a camera")
    try:
        lines = [check_camera(folder) for folder in args.cameras]
    except ValueError as error:
        raise SystemExit(f"FAIL {error}") from None
    if len(lines) > 1:
        for line in ({key: key for key in lines[0]}, *lines):
            name, *cells = line.values()
            print(f"{name:16}" + "".join(f"{cell:>10}" for cell in cells))
    if any(line["result"] == "FAIL" for line in lines):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
