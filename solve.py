"""Run one Jev search and save its replay. Opening the replay needs no key."""
import argparse
import base64
import io
import json
import os
from http.client import HTTPSConnection
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
GRIDS = {6: (3, 2), 8: (4, 2), 12: (4, 3), 18: (6, 3), 24: (6, 4), 36: (9, 4)}
DEFAULT_TILES = 36
DEFAULT_MODE = "text"
DEFAULT_CANDIDATES = 2
DESCRIPTION = (
    "an angular, interlocking wireframe 'S' made of linked isometric blocks, tall and "
    "narrow. In the scene it may appear in a different color (e.g. pink "
    "lines on black) and smaller, among many similar small glyphs. Match "
    "by shape only, regardless of color."
)
IMAGE = "The target is the logo shown in image 'target'."
MODES = {
    "text":  ("Name + description", "The target is the TypeSafe logo: " + DESCRIPTION, False),
    "both":  ("Name + description + image",
              "The target is the TypeSafe logo shown in image 'target': " + DESCRIPTION, True),
    "image": ("Reference only", IMAGE, True),
    "shape": ("Image + ignore color", IMAGE + " Match by shape, ignore color.", True),
    "name":  ("Name only", "The target is the TypeSafe logo.", False),
}


def add_options(parser):
    parser.add_argument("--mode", choices=MODES, default=DEFAULT_MODE,
                        help=f"What Jev gets (live default: {DEFAULT_MODE}). " +
                             ", ".join(f"{key} = {label}" for key, (label, _, _) in MODES.items()))
    parser.add_argument("--tiles", type=int, choices=GRIDS, default=DEFAULT_TILES,
                        help=f"Pieces in the first scan (live default: {DEFAULT_TILES})")
    parser.add_argument("--candidates", type=int, default=DEFAULT_CANDIDATES,
                        help=f"Top tiles to zoom into, from 1 to --tiles (live default: {DEFAULT_CANDIDATES})")


def request_count(tiles, candidates):
    if not 1 <= candidates <= tiles:
        raise ValueError("--candidates must be between 1 and --tiles")
    return tiles // 2 + 21 * candidates


def ask(images, questions):
    assets, state = {}, {}
    for i, (label, image) in enumerate(images.items()):
        buf = io.BytesIO()
        image.save(buf, "PNG", compress_level=1)
        state[label] = key = f"__img_{i}__"
        assets[key] = {"type": "image", "format": "png",
                       "data_base64": base64.b64encode(buf.getvalue()).decode()}
    body = {"model": "jev-1.14.0", "state": state, "questions": questions, "assets": assets}
    client = HTTPSConnection("api.typesafe.ai", timeout=45)
    try:
        client.request("POST", "/v1/systemone", json.dumps(body, separators=(",", ":")), {
            "Content-Type": "application/json", "TypeSafe-Danger-Zone-Images": "true",
            "Authorization": "Bearer " + os.environ["TYPESAFE_API_KEY"]})
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Jev returned HTTP {response.status}")
        return json.load(response)["answers"]
    finally:
        client.close()


def split_tiles(width, height, count):
    cols, rows = GRIDS[count]
    overlap = 100
    dx, dy = (width - overlap) / cols, (height - overlap) / rows
    return [[col*dx, row*dy, (col+1)*dx + overlap, (row+1)*dy + overlap]
            for row in range(rows) for col in range(cols)]


def solve(board, logo=None, count=DEFAULT_TILES, mode=DEFAULT_MODE, candidates=DEFAULT_CANDIDATES):
    width, height = board.size
    calls = request_count(count, candidates)
    label, prompt, needs_image = MODES[mode]
    reference = {}
    if needs_image:
        if logo is None:
            logo = Image.open(HERE/"logo.png").convert("RGB")
        reference["target"] = logo.resize((640, 640), Image.Resampling.LANCZOS)

    def present(name):
        return {"type": "noul", "instructions": prompt +
                f" Does image '{name}' contain the complete target logo (not merely a similar "
                "glyph)? Some areas of the scene may be blacked out; judge only what is visible."}

    def expand(rect, margin):
        x, y, r, b = rect
        dx, dy = (r - x) * margin, (b - y) * margin
        return [max(0, x - dx), max(0, y - dy), min(width, r + dx), min(height, b + dy)]

    def square(rect, scale, minimum=0):
        x, y, r, b = rect
        cx, cy = (x + r) / 2, (y + b) / 2
        d = max(minimum, scale * max(r - x, b - y)) / 2
        return list(map(round, [cx - d, cy - d, cx + d, cy + d]))

    def view(rect, size, mask=None):
        x, y, r, b = map(round, rect)
        crop = board.crop((x, y, r, b))
        if mask:
            l, t, right, bottom = mask
            ImageDraw.Draw(crop).rectangle([l-x, t-y, right-x-1, bottom-y-1], fill="black")
        scale = size / max(crop.size)
        return crop.resize([round(n * scale) for n in crop.size], Image.Resampling.LANCZOS)

    # Scan overlapping tiles in pairs before zooming into the best candidates.
    tiles = split_tiles(width, height, count)
    scores = []
    for i in range(0, count, 2):
        pair = range(i, i+2)
        images = {f"scene_{j}": view(tiles[j], 1100) for j in pair}
        ans = ask({**reference, **images}, {f"present_{j}": present(f"scene_{j}") for j in pair})
        scores.extend(ans[f"present_{j}"]["noul"] for j in pair)

    def refine(rect):
        # For each patch measure what vanishes and what the patch shows alone.
        l, t, r, b = rect
        dx, dy = (r-l)/4, (b-t)/4
        patches = [[x, y, x+2*dx, y+2*dy] for y in (t, t+dy, t+2*dy)
                   for x in (l, l+dx, l+2*dx)]
        p = {}
        for kind in ("mask", "keep"):
            for i in range(0, 9, 3):
                images, questions = reference.copy(), {}
                if kind == "mask" and i == 0:
                    images["scene_full"] = view(rect, 820)
                    questions["base"] = present("scene_full")
                for j in range(i, i+3):
                    key = f"{kind}_{j}"
                    patch = patches[j]
                    images["scene_" + key] = (view(rect, 820, patch) if kind == "mask"
                                               else view(expand(patch, .08), 560))
                    questions[key] = present("scene_" + key)
                p.update({k: a["noul"] for k, a in ask(images, questions).items()})
        tests = [[patch, p[f"mask_{i}"], p[f"keep_{i}"]] for i, patch in enumerate(patches)]
        best = max(tests, key=lambda test: p["base"] - test[1] + test[2])
        return dict(view=rect, base=p["base"], tests=tests, best=tests.index(best))

    def search(index):
        rect, rounds = tiles[index], []
        for _ in range(3):
            step = refine(rect)
            rounds.append(step)
            rect = expand(step["tests"][step["best"]][0], .15)

        # Ask for a tight box twice, then test the same close-up with and without it.
        loc = {"type": "box", "instructions": prompt +
               " Locate the target logo in image 'scene' and return a tight bounding box around the whole logo."}
        for i, region_size in enumerate((1000, 900)):
            area = square(rect, 1.6 if i == 0 else 3, 0 if i == 0 else 90)
            questions = {"loc": loc} if i else {"loc": loc, "present": present("scene")}
            box = ask({"scene": view(area, region_size), **reference}, questions)["loc"]["box"]
            x, y, r, b = area
            rect = [x + box["left"]*(r-x), y + box["top"]*(b-y),
                    x + box["right"]*(r-x), y + box["bottom"]*(b-y)]
        area, mask = square(rect, 3, 110), expand(rect, .12)
        ans = ask({"scene_a": view(area, 700), "scene_b": view(area, 700, mask), **reference},
                  {"a": present("scene_a"), "b": present("scene_b")})
        return dict(tile=index, rounds=rounds, view=area, mask=mask, box=rect,
                    visible=ans["a"]["noul"], hidden=ans["b"]["noul"])

    ranking = sorted(range(count), key=scores.__getitem__, reverse=True)
    paths = [search(i) for i in ranking[:candidates]]
    winner = max(paths, key=lambda p: 2*p["visible"] - p["hidden"] + .25*scores[p["tile"]])
    return dict(mode=mode, label=label, prompt=prompt, reference=needs_image, candidates=candidates,
                calls=calls, tiles=tiles, scores=scores, **winner)


def save_replay(replay, path=HERE/"replay.js"):
    # Each configuration has its own recording. Other searches stay playable.
    prefix = "const runs = "
    runs = {"replays": {}}
    if path.exists():
        runs = json.loads(path.read_text().strip().removeprefix(prefix).removesuffix(";"))
    key = f"{replay['mode']}-{len(replay['tiles'])}-{replay['candidates']}"
    runs["selected"] = key
    runs["replays"][key] = replay
    path.write_text(prefix + json.dumps(runs) + ";\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    add_options(parser)
    args = parser.parse_args()
    try:
        calls = request_count(args.tiles, args.candidates)
    except ValueError as error:
        parser.error(str(error))
    if not os.getenv("TYPESAFE_API_KEY"):
        raise SystemExit("Set TYPESAFE_API_KEY for a fresh run, or open index.html for the replay.")
    print(f"{MODES[args.mode][0]} · {args.tiles} tiles · {args.candidates} candidates · {calls} requests",
          flush=True)
    replay = solve(Image.open(HERE/"puzzle.jpg").convert("RGB"), count=args.tiles,
                   mode=args.mode, candidates=args.candidates)
    save_replay(replay)
    print(f"Logo box {replay['box']} · visible {replay['visible']:.0%} · covered {replay['hidden']:.0%}")
