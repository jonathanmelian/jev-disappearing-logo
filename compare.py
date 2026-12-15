"""Filter saved boxes offline, or run one configuration with --live."""
import argparse
import csv
import math
import os
from statistics import mean

from PIL import Image, ImageChops

from solve import (DEFAULT_CANDIDATES, DEFAULT_MODE, DEFAULT_TILES, GRIDS, HERE,
                   add_options, request_count, solve)


def grade(box, dx, dy):
    # Only the evaluator knows where the logo was before shifting the puzzle.
    left, top, right, bottom = 1176 + dx, 599 + dy, 1197 + dx, 629 + dy
    x, y, r, b = box
    x, y, r, b = math.floor(x), math.floor(y), math.ceil(r), math.ceil(b)
    inside = left <= (x+r)/2 < right and top <= (y+b)/2 < bottom
    intersection = max(0, min(r, right)-max(x, left)) * max(0, min(b, bottom)-max(y, top))
    union = (r-x)*(b-y) + (right-left)*(bottom-top) - intersection
    iou = intersection / union
    return inside and iou >= .5, iou


# Every comparison uses the same positions. The solver sees only the puzzle.
SHIFTS = [(0, 0), (-679, -321), (236, -441), (-955, 136), (93, 219)]


def recorded(args):
    groups = {}
    with (HERE/"results.csv").open() as file:
        for row in csv.DictReader(file):
            key = row["mode"], int(row["pieces"]), int(row["candidates"])
            filters = args.mode, args.tiles, args.candidates
            if any(want is not None and want != got for want, got in zip(filters, key)):
                continue
            box = [int(row[field]) for field in ("left", "top", "right", "bottom")]
            score = grade(box, int(row["dx"]), int(row["dy"]))
            groups.setdefault(key, []).append(score)
    return groups


def live(mode, tiles, candidates):
    board = Image.open(HERE/"puzzle.jpg").convert("RGB")
    scores = []
    for dx, dy in SHIFTS:
        run = solve(ImageChops.offset(board, dx, dy), count=tiles, mode=mode, candidates=candidates)
        scores.append(grade(run["box"], dx, dy))
    return {(mode, tiles, candidates): scores}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    add_options(parser)
    parser.set_defaults(mode=None, tiles=None, candidates=None)
    parser.add_argument("--live", action="store_true",
                        help="Run one configuration on five positions. Without this flag, filter saved results.")
    args = parser.parse_args()
    if args.candidates is not None and not 1 <= args.candidates <= (args.tiles or max(GRIDS)):
        parser.error("--candidates must be between 1 and the number of tiles")
    if args.live:
        if not os.getenv("TYPESAFE_API_KEY"):
            parser.error("Set TYPESAFE_API_KEY for a live comparison.")
        tiles = args.tiles or DEFAULT_TILES
        candidates = args.candidates or DEFAULT_CANDIDATES
        print(f"{len(SHIFTS) * request_count(tiles, candidates)} billable Jev requests", flush=True)
        groups = live(args.mode or DEFAULT_MODE, tiles, candidates)
    else:
        groups = recorded(args)
        if not groups:
            parser.error("No saved results for these settings. Use --live for a new comparison.")

    print("Mode    Tiles  Candidates  Hits  Mean overlap  Calls/search")
    for (mode, tiles, candidates), scores in groups.items():
        hits, overlaps = zip(*scores)
        print(f"{mode:<7} {tiles:>5} {candidates:>11}   {sum(hits)}/{len(hits)}"
              f"  {mean(overlaps):>12.1%}  {request_count(tiles, candidates):>12}")
