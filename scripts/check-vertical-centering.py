#!/usr/bin/env python3
"""Browser regression test for vertical mixed-script Mongolian centering.

Uses the exact mixed-script sample and font-face space coverage from upstream
notofonts/mongolian#57. The selected Mongolian word's ink should be balanced
inside the browser's selection rectangle in both Chromium and Firefox.
"""
from __future__ import annotations

import argparse
from base64 import b64encode
from io import BytesIO
from pathlib import Path
import sys

from PIL import Image
from fontTools.ttLib import TTFont
from playwright.sync_api import sync_playwright


SAMPLE = "MONGOL mongol ᠮᠣᠩᠭᠣᠯ 123"


def measure(browser_type, font_data: str, tolerance: int) -> bool:
    html = f"""<!doctype html>
<meta charset="utf-8">
<style>
@font-face {{
  font-family: "Noto Sans Mongolian QA";
  src: url(data:font/ttf;base64,{font_data}) format("truetype");
  unicode-range: U+0020, U+1800-18AF;
}}
body {{ margin: 8px; background: #fff; }}
textarea {{
  box-sizing: border-box;
  display: block;
  width: 180px;
  height: 1600px;
  margin: 0;
  padding: 0;
  border: 0;
  writing-mode: vertical-lr;
  font-family: "Noto Sans Mongolian QA", serif;
  font-size: 32px;
  line-height: 1.8;
  white-space: pre;
  color: #111;
  background: #fff;
  resize: none;
}}
textarea::selection {{
  background: rgb(38, 115, 217);
  color: rgb(255, 255, 255);
}}
</style>
<textarea id="sample" spellcheck="false">{SAMPLE}</textarea>
<script>
const sample = document.getElementById("sample");
const start = sample.value.indexOf("ᠮ");
sample.focus();
sample.setSelectionRange(start, start + 6);
document.fonts.ready.then(() => document.documentElement.dataset.ready = "yes");
</script>
"""
    browser = browser_type.launch(headless=True)
    try:
        page = browser.new_page(viewport={"width": 400, "height": 1700}, device_scale_factor=2)
        page.set_content(html, wait_until="load")
        page.wait_for_function('document.documentElement.dataset.ready === "yes"')
        if not page.evaluate("""document.fonts.check('32px "Noto Sans Mongolian QA"', 'ᠮᠣᠩᠭᠣᠯ')"""):
            raise RuntimeError("Noto Sans Mongolian QA font did not load")
        image = Image.open(BytesIO(page.screenshot(full_page=True))).convert("RGB")
    finally:
        browser.close()

    blue = []
    for y in range(image.height):
        for x in range(image.width):
            r, g, b = image.getpixel((x, y))
            if r < 100 and 65 < g < 180 and b > 150 and b - r > 70:
                blue.append((x, y))
    if not blue:
        print(f"FAIL {browser_type.name}: selection highlight not found", file=sys.stderr)
        return False

    x_min = min(x for x, _ in blue)
    x_max = max(x for x, _ in blue)
    y_min = min(y for _, y in blue)
    y_max = max(y for _, y in blue)

    # Selected glyphs are white against the known blue selection background.
    ink = []
    for y in range(y_min, y_max + 1):
        for x in range(x_min, x_max + 1):
            r, g, b = image.getpixel((x, y))
            if r > 220 and g > 220 and b > 220:
                ink.append((x, y))
    if not ink:
        print(f"FAIL {browser_type.name}: selected glyph ink not found", file=sys.stderr)
        return False

    ink_min = min(x for x, _ in ink)
    ink_max = max(x for x, _ in ink)
    left = ink_min - x_min
    right = x_max - ink_max
    difference = abs(left - right)
    print(
        f"{browser_type.name}: left={left}px right={right}px "
        f"difference={difference}px (tolerance={tolerance}px)"
    )
    if difference > tolerance:
        print(f"FAIL {browser_type.name}: Mongolian word is not visually centered", file=sys.stderr)
        return False
    print(f"PASS {browser_type.name}: vertical mixed-script centering")
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--font", type=Path, required=True)
    parser.add_argument("--tolerance", type=int, default=10,
                        help="maximum allowed left/right ink-margin difference in screenshot pixels")
    parser.add_argument("--browsers", nargs="+", default=["chromium", "firefox"],
                        choices=["chromium", "firefox"])
    args = parser.parse_args()

    if not args.font.is_file():
        parser.error(f"font not found: {args.font}")
    built_font = TTFont(str(args.font))
    metrics = {
        "hhea": (built_font["hhea"].ascent, built_font["hhea"].descent),
        "OS/2 typo": (built_font["OS/2"].sTypoAscender, built_font["OS/2"].sTypoDescender),
    }
    for table, values in metrics.items():
        print(f"{table} metrics: {values}")
        if values != (1207, -543):
            print(f"FAIL: {table} metrics do not match the vertical-centering fix", file=sys.stderr)
            return 1
    font_data = b64encode(args.font.read_bytes()).decode("ascii")

    success = True
    with sync_playwright() as playwright:
        for name in args.browsers:
            browser_type = getattr(playwright, name)
            success = measure(browser_type, font_data, args.tolerance) and success
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
