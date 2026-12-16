"""Compose five phone-sized map frames and encode a 20-second status video."""

import argparse
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont

from palette import STOPS, COLORS

WIDTH, HEIGHT = 1080, 1920
PAPER = "#f9f6f0"
INK = "#29231e"
OVERVIEW = ["Bukoba", "Mwanza", "Kigoma", "Mpanda", "Arusha", "Dodoma",
            "Zanzibar City", "Dar es Salaam", "Mbeya", "Songea", "Mtwara"]
VIEWS = [
    ("Population density", OVERVIEW),
    ("Lake Victoria and the northwest", ["Bukoba", "Musoma", "Mwanza", "Kigoma", "Mpanda"]),
    ("Dar es Salaam and Zanzibar", ["Tanga", "Chake Chake", "Zanzibar City", "Dar es Salaam", "Morogoro"]),
    ("Southern highlands and coast", ["Mbeya", "Songea", "Lindi", "Mtwara"]),
    ("Population density", OVERVIEW),
]


def crop_for(scene, anchors, names, index):
    if index in (0, 4):
        return (0, 0, scene.width, scene.height)
    x, y = zip(*(anchors[name] for name in names))
    margin = scene.width * 0.095
    width = min(scene.width, max(max(x) - min(x) + 2 * margin, max(y) - min(y) + 3 * margin))
    height = min(scene.height, width / 0.95)
    left = max(0, min((min(x) + max(x) - width) / 2, scene.width - width))
    top = max(0, min((min(y) + max(y) - height - margin) / 2, scene.height - height))
    return tuple(round(v) for v in (left, top, left + width, top + height))


def draw_labels(draw, points, font):
    used = []
    offsets = [(26, -27), (-26, -27), (26, 28), (-26, 30),
               (35, -61), (-35, 62), (47, -101), (-50, 105),
               (68, 138), (-71, -137)]
    for name, (x, y) in points.items():
        w = draw.textlength(name, font=font)
        for dx, dy in offsets:
            sign = 1 if dx > 0 else -1
            end = min(x + dx, WIDTH - 24 - w) if sign > 0 else max(x + dx, 24 + w)
            ey = y + dy
            left = end if sign > 0 else end - w
            box = (left - 4, ey - 20, left + w + 4, ey + 20)
            overlaps = any(box[0] < r and l < box[2] and box[1] < b and t < box[3]
                           for l, t, r, b in used)
            covers_dot = any(box[0] < px < box[2] and box[1] < py < box[3]
                             for px, py in points.values())
            if not overlaps and not covers_dot:
                break
        else:
            raise ValueError(f"No label placement available for {name}")
        used.append(box)
        draw.line((x, y, end - 7 * sign, ey), fill=PAPER, width=5)
        draw.line((x, y, end - 7 * sign, ey), fill=INK, width=2)
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=INK, outline=PAPER)
        draw.text((end, ey), name, font=font, anchor="lm" if sign > 0 else "rm",
                  fill=INK, stroke_width=2, stroke_fill=PAPER)


def draw_legend(draw, y, font):
    draw.text((68, y), "People per square km", font=font(31), fill=INK)
    for i in range(940):
        value = i / 939 * STOPS[-1]
        for j in range(len(STOPS) - 1):
            if value <= STOPS[j + 1]:
                fraction = (value - STOPS[j]) / (STOPS[j + 1] - STOPS[j])
                color = tuple(round(a + (b - a) * fraction) for a, b in zip(COLORS[j], COLORS[j + 1]))
                draw.line((70 + i, y + 48, 70 + i, y + 68), fill=color)
                break
    for value, label in enumerate(["1 or less", "10", "100", "1,000", "10,000+"]):
        x = 70 + 939 * value / STOPS[-1]
        draw.line((x, y + 70, x, y + 78), fill=INK, width=2)
        draw.text((x, y + 83), label, font=font(25), fill=INK, anchor="ma")
    draw.text((68, y + 127), "Kontur Population (CC BY 4.0) · Natural Earth · GeoNames",
              font=font(22), fill=INK)
    draw.text((68, y + 158), "3D rendering adapted from Stamen Design and Alan McConchie",
              font=font(22), fill=INK)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=Path("work"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--font", type=Path, help="Optional TrueType font for titles and labels")
    args = parser.parse_args()
    args.output = args.output or args.work / "Tanzania_Population_Status.mp4"
    args.output.parent.mkdir(parents=True, exist_ok=True)

    def font(size):
        if args.font:
            return ImageFont.truetype(str(args.font), size)
        return ImageFont.load_default(size=size)

    scene = Image.open(args.work / "scene.png").convert("RGB")
    anchors = json.loads((args.work / "anchors.json").read_text(encoding="utf-8"))
    for i, (subtitle, names) in enumerate(VIEWS):
        x0, y0, x1, y1 = crop_for(scene, anchors, names, i)
        art = scene.crop((x0, y0, x1, y1))
        scale = min(WIDTH / art.width, 1135 / art.height)
        art = art.resize((round(art.width * scale), round(art.height * scale)), Image.Resampling.LANCZOS)
        left = (WIDTH - art.width) // 2
        top = 470 + (1135 - art.height) // 2
        page = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
        draw = ImageDraw.Draw(page)
        draw.text((62, 222), "Tanzania", font=font(112), fill=INK)
        draw.text((68, 368), subtitle, font=font(47), fill=INK)
        page.paste(art, (left, top))
        points = {name: ((anchors[name][0] - x0) * scale + left,
                         (anchors[name][1] - y0) * scale + top) for name in names}
        draw_labels(draw, points, font(31 if i in (0, 4) else 38))
        draw_legend(draw, 1640, font)
        page.save(args.work / f"frame_{i}.png")

    manifest = "".join(f"file frame_{i}.png\nduration 4\n" for i in range(5)) + "file frame_4.png\n"
    (args.work / "frames.txt").write_text(manifest, encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "frames.txt",
        "-vf", "fps=30", "-t", "20", "-c:v", "libx264", "-preset", "fast", "-crf", "15",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(args.output.resolve())
    ], cwd=args.work, check=True)
    print(args.output.resolve())


if __name__ == "__main__":
    main()
