# tools/make_demo_gif.py
# Records the terminal demo as an animated GIF for the README (docs/demo.gif).
#   python tools/make_demo_gif.py

import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMAND = "python main.py --demo --ml --docs docs/sample_2m"
OUT = os.path.join(ROOT, "docs", "demo.gif")

WIDTH, ROWS = 1060, 30
FONT_SIZE = 15
LINE_H = 21
PAD = 18
BG, FG, PROMPT, ACCENT, DIM = (22, 28, 25), (222, 232, 225), (111, 207, 151), (240, 183, 90), (140, 158, 146)

font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", FONT_SIZE)
bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", FONT_SIZE)


def color_for(line):
    if line.startswith("==="):
        return ACCENT, bold
    if "TAX SAVED" in line or "Doing all of them" in line:
        return PROMPT, bold
    if line.strip().startswith("?") or line.strip().startswith("-"):
        return DIM, font
    return FG, font


def frame(lines, cursor=False):
    height = PAD * 2 + LINE_H * ROWS + 26
    image = Image.new("RGB", (WIDTH, height), BG)
    draw = ImageDraw.Draw(image)
    for i, c in enumerate([(237, 106, 94), (245, 191, 79), (98, 197, 84)]):   # window buttons
        draw.ellipse([PAD + i * 20, 10, PAD + i * 20 + 11, 21], fill=c)
    y = PAD + 22
    for line in lines[-ROWS:]:
        if line.startswith("$ "):
            draw.text((PAD, y), "$", fill=PROMPT, font=bold)
            draw.text((PAD + 18, y), line[2:] + ("█" if cursor else ""), fill=FG, font=font)
        else:
            fill, face = color_for(line)
            draw.text((PAD, y), line[:118], fill=fill, font=face)
        y += LINE_H
    return image


def main():
    output = subprocess.run([sys.executable, "main.py", "--demo", "--yes", "--ml", "--docs", "docs/sample_2m"],
                            cwd=ROOT, capture_output=True, text=True).stdout
    output_lines = output.splitlines()
    stop = next((i for i, l in enumerate(output_lines) if l.startswith("=== STEP 4")), len(output_lines))
    output_lines = output_lines[:stop]
    for leftover in ["reports/tax_report.md", "data/paper_account.json", "data/signal_log.csv"]:
        path = os.path.join(ROOT, leftover)
        if os.path.exists(path):
            os.remove(path)

    frames, durations = [], []
    typed = ""
    for ch in COMMAND:                       # type the command
        typed += ch
        frames.append(frame(["$ " + typed], cursor=True))
        durations.append(45)
    frames.append(frame(["$ " + typed]))
    durations.append(500)

    shown = ["$ " + COMMAND]
    i = 0
    while i < len(output_lines):              # print output in small chunks
        chunk = 1 if output_lines[i].startswith("===") else 3
        shown.extend(output_lines[i:i + chunk])
        i += chunk
        frames.append(frame(shown))
        pause = 700 if any(l.startswith("===") for l in output_lines[i - chunk:i]) else 160
        if any("TAX SAVED" in l or "Doing all" in l for l in output_lines[i - chunk:i]):
            pause = 1800
        durations.append(pause)
    durations[-1] = 4000

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    frames[0].save(OUT, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    print(f"Wrote {OUT} ({len(frames)} frames)")


if __name__ == "__main__":
    main()
