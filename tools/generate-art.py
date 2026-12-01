"""Generate watch PNGs and a static preview from the dial geometry and shark SVG."""
import io
import math
import os
from pathlib import Path

import subprocess
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[1]
assets = root / 'assets' / '320x380-bip-5'
scale = 4
width, height = 320, 380
center = (160, 181)
navy = '#070c16'
light = '#f3ffe9'
white = '#ffffff'
cyan = '#00eff4'
green = '#00efa7'
orange = '#ff6900'
font_dir = Path(os.environ.get('HAMMERHEAD_FONT_DIR', '/usr/share/fonts/truetype/dejavu'))

def canvas(w, h, background=None):
    return Image.new('RGBA', (w * scale, h * scale), background)

def point(xy):
    return tuple(round(v * scale) for v in xy)

def rounded(draw, box, radius, fill=None, outline=None, stroke=1):
    draw.rounded_rectangle(point(box), radius=radius * scale, fill=fill,
                           outline=outline, width=round(stroke * scale))

def ellipse(draw, box, fill, outline=None, stroke=1):
    draw.ellipse(point(box), fill, outline, width=round(stroke * scale))

def polygon(draw, vertices, fill):
    draw.polygon([point(v) for v in vertices], fill=fill)

def line(draw, a, b, color, stroke):
    draw.line([point(a), point(b)], fill=color, width=round(stroke * scale))

def small(image):
    w, h = image.size
    return image.resize((w // scale, h // scale), Image.Resampling.LANCZOS)

def save(image, name):
    path = assets / name
    path.parent.mkdir(parents=True, exist_ok=True)
    small(image).save(path, optimize=True)

def text(draw, text_value, xy, size, family='DejaVuSans-Bold.ttf'):
    font = ImageFont.truetype(str(font_dir / family), size * scale)
    draw.text(point(xy), text_value, font=font, fill=white, anchor='mm')

dial = canvas(width, height, 'black')
d = ImageDraw.Draw(dial)
rounded(d, (2, 2, 317, 377), 37, navy)

# The 60 ticks are aligned radially, even across the corners of the rounded rectangle.
def inside(x, y):
    cx = min(40, max(0, 46 - x, x - 274))
    cy = min(40, max(0, 46 - y, y - 334))
    return cx * cx + cy * cy <= 40 * 40 and 6 <= x <= 314 and 6 <= y <= 374

for tick in range(60):
    angle = math.tau * tick / 60
    dx, dy = math.sin(angle), -math.cos(angle)
    lo, hi = 0, 260
    for _ in range(16):
        mid = (lo + hi) / 2
        if inside(center[0] + mid * dx, center[1] + mid * dy):
            lo = mid
        else:
            hi = mid
    length = 13 if tick % 15 == 0 else 16 if tick % 5 == 0 else 9
    start, end = lo - length - 2, lo - 2
    line(d, (center[0] + start * dx, center[1] + start * dy),
         (center[0] + end * dx, center[1] + end * dy),
         cyan if tick % 15 == 0 else white, 5 if tick % 5 == 0 else 1.7)

polygon(d, [(132, 25), (188, 25), (160, 73)], '#293740')
polygon(d, [(135, 28), (185, 28), (160, 69)], light)
for box in [(24, 172, 66, 188), (254, 172, 296, 188), (152, 306, 168, 351)]:
    rounded(d, box, 2, light, '#42514f', 1.3)
for x, y in [(77, 51), (243, 51), (41, 110), (279, 110),
             (41, 252), (279, 252), (77, 317), (243, 317)]:
    ellipse(d, (x-12, y-12, x+12, y+12), light, '#42514f', 1.3)
shark = subprocess.check_output([
    'inkscape', str(root / 'art' / 'hammerhead.svg'), '--export-type=png',
    '--export-filename=-', f'--export-width={60*scale}', f'--export-height={22*scale}'
])
dial.alpha_composite(Image.open(io.BytesIO(shark)).convert('RGBA'), point((130, 91)))
save(dial, 'dial.png')

hands = {}
for name, w, h, pivot, color in [
    ('hour', 25, 111, (12, 106), light),
    ('minute', 21, 145, (10, 140), cyan),
    ('second', 15, 148, (7, 143), orange),
]:
    hand = canvas(w, h)
    hd = ImageDraw.Draw(hand)
    x, y = pivot
    if name == 'second':
        line(hd, (x, 2), (x, y), orange, 1.6)
        ellipse(hd, (x-6, 46, x+6, 58), orange)
        ellipse(hd, (x-4, 48, x+4, 56), light)
    else:
        polygon(hd, [(x, 1), (w-2, 22), (w-3, y-24), (x+4, y),
                     (x-4, y), (2, y-24), (1, 22)], '#3d4a54')
        polygon(hd, [(x, 5), (w-4, 24), (w-6, y-24), (x+2, y-7),
                     (x-2, y-7), (5, y-24), (4, 24)], color)
    hands[name] = (hand, pivot)
    save(hand, name + '.png')

hub = canvas(24, 24)
hd = ImageDraw.Draw(hub)
ellipse(hd, (0.5, .5, 23.5, 23.5), '#1b2531', '#6b7274', 1)
ellipse(hd, (4, 4, 20, 20), orange)
ellipse(hd, (6, 6, 18, 18), '#222a33')
ellipse(hd, (10, 10, 14, 14), '#10151d')
save(hub, 'hub.png')

readouts = canvas(width, height)
rd = ImageDraw.Draw(readouts)
for box in [(116, 71, 213, 89), (103, 216, 219, 235), (106, 240, 214, 261)]:
    rounded(rd, box, 4, '#070c16')
rounded(rd, (120, 73, 153, 87), 3, navy, white, 1.4)
rounded(rd, (153, 77, 157, 83), 1, navy, white, 1.2)
text(rd, '%', (206, 80), 18)
text(rd, 'CLUJ', (126, 225), 18)
line(rd, (107, 250), (129, 250), cyan, 2)
line(rd, (191, 250), (213, 250), cyan, 2)
rounded(rd, (133, 266, 187, 300), 6, navy, light, 2)
save(readouts, 'readouts.png')

glyphs = {}
for prefix, chars, w, h, size in [
    ('readout', '0123456789:- ', 13, 20, 19),
    ('weekday', 'ADEFINMORSTUHW- ', 15, 20, 19),
    ('date', '0123456789- ', 19, 28, 28),
]:
    for char in chars:
        glyph = canvas(w, h)
        if char != ' ':
            text(ImageDraw.Draw(glyph), char, (w / 2, h / 2), size, 'DejaVuSansMono-Bold.ttf')
        filename = {' ': 'blank', ':': 'colon', '-': 'dash'}.get(char, char)
        glyphs[(prefix, char)] = glyph
        save(glyph, f'{prefix}/{filename}.png')

def preview(hour, minute, second):
    result = dial.copy()
    for name, angle in [('hour', 30 * (hour % 12) + minute * .5),
                        ('minute', 6 * minute), ('second', 6 * second)]:
        hand, pivot = hands[name]
        rotating = canvas(width, height)
        rotating.alpha_composite(hand, point((center[0]-pivot[0], center[1]-pivot[1])))
        result.alpha_composite(rotating.rotate(-angle, center=point(center),
                                               resample=Image.Resampling.BICUBIC))
    result.alpha_composite(hub, point((148, 169)))
    result.alpha_composite(readouts)
    ImageDraw.Draw(result).rectangle(point((123, 76, 143, 83)), fill=green)
    for prefix, string, x, y, step in [
        ('readout', ' 78', 159, 69, 13), ('readout', '19:08', 156, 216, 13),
        ('weekday', 'SAT', 138, 240, 15), ('date', '14', 141, 269, 19)
    ]:
        for i, char in enumerate(string):
            result.alpha_composite(glyphs[(prefix, char)], point((x+i*step, y)))
    return result

# A coherent snapshot: UTC+05:00 Saturday 22:08 and Saturday 19:08 in Cluj.
full = preview(22, 8, 39)
small(full).save(root / 'preview-320x380.png', optimize=True)
full.resize((200, 238), Image.Resampling.LANCZOS).save(assets / 'icon.png', optimize=True)
