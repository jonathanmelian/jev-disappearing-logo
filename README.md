# Finding the TypeSafe logo with Jev

I cut [the puzzle](puzzle.jpg) into 36 overlapping crops and sent [Jev](https://typesafe.ai/) two at a time as Base64 PNGs in JSON. I described the @typesafeai logo as a tall wireframe S made of linked blocks. Jev picked where to zoom in. I kept covering patches to see which one made the score drop.

![Jev checks 36 crops with a written description, zooms in, then scores the same close-up with the symbol visible and covered.](demo.gif)

In this run, covering the logo dropped Jev’s score from **87% to 2%**. Green marks what Jev is checking. Dashed orange marks the part I covered.

[Download the ZIP](https://github.com/jonathanmelian/jev-disappearing-logo/archive/refs/heads/main.zip), unzip it and open `index.html`. Pick the clues, number of pieces and how many candidates to follow. **Hide pick** jumps to the last check. **What Jev received** shows the exact target instructions and the command for that run. All 16 [recordings](replay.js) work offline without a key.

## Which clues worked?

I tried all five ways of telling Jev what to look for. **Text is my pick.** Giving Jev a photo of the logo felt a bit like cheating. The written description found it in all five positions. Adding the photo gave the tightest boxes. Text alone used about 19% fewer input tokens.

Every row below uses 36 pieces and follows the top two candidates. “Text” describes the target. Jev still sees the puzzle crops in every mode.

| `--mode` | Clues sent to Jev | Found | Mean box overlap |
| --- | --- | ---: | ---: |
| `text` (default) | Name and written description | 5/5 | 95.7% |
| `both` | Name, description and [reference image](logo.png) | 5/5 | 97.7% |
| `shape` | Reference image and “Match by shape, ignore color.” | 4/5 | 76.0% |
| `image` | Reference image alone | 0/5 | 0.0% |
| `name` | “The target is the TypeSafe logo.” | 0/5 | 0.0% |

The most interesting miss was `shape`. The right crop ranked fifth on the original puzzle. Keeping **six candidates** rescued it and brought that mode to **5/5 with 95.4% mean overlap**. That cost 144 requests per search. Text got 5/5 in 60.

The cover test can fool you. With just the name, Jev picked the wrong symbol and the score still fell from 90% to 3%. I checked the boxes against the known location separately.

## How it works

1. **Scan.** Neighboring crops overlap by 100 pixels. Jev scores each crop for the presence of the whole logo. The highest-scoring crops become the candidates.
2. **Zoom.** For each candidate, I try nine overlapping patches. I show Jev each patch on its own and the larger crop with that patch blacked out. I add the standalone score to the drop caused by covering it and zoom into the best patch. This repeats three times.
3. **Locate.** Jev draws a box around its pick, then tightens the box in a closer crop.
4. **Check.** Jev scores the same close-up twice, once visible and once covered. I rank candidates by the visible score plus the drop, with a quarter of the first scan score added.

[The solver](solve.py) uses Pillow to crop, resize and cover regions. Jev makes all the visual decisions. There’s no OpenCV or local template matching.

### What goes in a request?

The solver encodes each PNG in memory. It sends the Base64 text and questions in a JSON `POST` to `https://api.typesafe.ai/v1/systemone` using `jev-1.14.0` and the `TypeSafe-Danger-Zone-Images: true` header. Each name in `state` points to an image in `assets` with a `data_base64` field. No image hosting needed.

The final check sends `scene_a` (the close-up) and `scene_b` (the same view with the pick covered). Only `both`, `image` and `shape` also send `target`, the 640 × 640 reference PNG. Each `noul` question returns a presence score. A `box` question returns coordinates.

## Run it

With Python 3.9 or newer, you can score the saved boxes offline.

```sh
python -m pip install Pillow
python compare.py
python compare.py --tiles 36 --candidates 2
```

For a new search, set `TYPESAFE_API_KEY` in your environment. These are two separate live runs.

```sh
python solve.py --mode text --tiles 36 --candidates 2
python solve.py --mode shape --tiles 36 --candidates 6
```

| Setting | Choices | Default |
| --- | --- | --- |
| `--mode` | `text`, `both`, `shape`, `image`, `name` | `text` |
| `--tiles` | 6, 8, 12, 18, 24, 36 | 36 |
| `--candidates` | Any whole number from 1 to the tile count | 2 |

One search makes `tiles / 2 + 21 × candidates` billable [Jev requests](https://docs.typesafe.ai/images). It saves that combination in `replay.js` and selects it on reload. The menus show recorded combinations only. A fresh run shows Jev’s pick without claiming it was correct.

To try one configuration on all five positions, use `python compare.py --live --mode text --tiles 36 --candidates 2`. That example makes **300 billable requests** and leaves the recordings unchanged.

## Crop sizes and scoring

I also tried all six crop counts with two candidates. The text column is for the original puzzle. The last column includes four shifted copies as well.

| Pieces | Grid | Calls per search | Text overlap, original | Text + image mean overlap, five positions |
| ---: | :---: | ---: | ---: | ---: |
| 6 | 3 × 2 | 45 | 96.7% | 91.1% |
| 8 | 4 × 2 | 46 | 89.4% | 94.5% |
| 12 | 4 × 3 | 48 | 92.4% | 95.3% |
| 18 | 6 × 3 | 51 | 90.9% | 96.0% |
| 24 | 6 × 4 | 54 | 100% | 95.9% |
| 36 | 9 × 4 | 60 | 96.7% | 97.7% |

These are five positions on one puzzle. The shifts wrap at the edges and keep the logo intact. The [scoring script](compare.py) rounds predicted boxes outward to whole pixels. A hit requires the center to land inside the known logo box and at least 50% overlap. Overlap is the area the boxes share divided by the area they cover together (IoU). Averages include misses.

The [60 results](results.csv) include each shift, box, score and input token count. Identical requests reused saved Jev replies, including the first two candidates in the six-candidate test. The counts show the full cost of repeating each search from scratch.

[Original puzzle by @prodnotgod](https://x.com/prodnotgod/status/2132626327610278035) · [Reference icon from TypeSafe](https://typesafe.ai/)
