"""Generate the Hammerhead PNGs, watchface/layout.js and the static preview.

Everything is drawn at 4x and downsampled, so edges stay smooth at 320 x 380.
Requires Pillow and the DejaVu Sans Bold font. The font is looked up in
HAMMERHEAD_FONT_DIR, /usr/share/fonts/truetype/dejavu and matplotlib's bundled fonts.
"""
import json
import math
import os
import re
import shutil
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

root = Path(__file__).resolve().parents[1]
assets = root / 'assets' / '320x380-bip-5'

S = 4
W, H = 320, 380
# Status row on top, the 300 x 300 dial centred on the 380 px screen, the calendar below it.
DY = 36                        # dial offset from the top; the dial art below is drawn for DY = 0
C = (160, 154 + DY)            # hand axis = screen centre (160, 190)
DIAL = (10, 4 + DY, 310, 304 + DY)  # square dial, rounded
DIAL_R = 44                    # keeps the top corners clear of the screen's rounded cut-off

# "Ocean" theme: blue dial, white lume, signal-orange minute hand.
T = dict(
    case='#040b16', dial_in='#10365e', dial_out='#081d38', rehaut='#2a5a8a',
    lume='#f5f9fb', rim_hi='#e2e8ee', rim_lo='#6f8296', rim_w=1.4, shadow=0.55,
    minute_tick='#b8cbe0', five_tick='#f5f9fb', quarter_tick='#ff9a2e',
    hour='#f5f9fb', minute='#ff9a2e',
    # Two-facet ridge: (white mixed into the lit half, black mixed into the shaded half).
    # Orange is mostly lightened so its shaded half keeps contrast against the blue dial.
    facet={'hour': (0.0, 0.18), 'minute': (0.25, 0.06)},
    hand_rim='#0b1c31', hand_rim_w=1.5, hand_halo=0.6,
    collet='#c3ccd6', collet_edge='#3d4d60',
    second='#f5f9fb', second_w=2.0, hub_dot='#ff9a2e',
    shark='#cfe0f0', shark_box=(124, 76 + DY, 196, 102 + DY),
    win_frame='#c3ccd6', win_bg='#f5f9fb', win_ink='#0a2445', win_shadow=0.30,
    batt_outline='#f5f9fb', batt_fill='#ff9a2e', batt_low='#ff4b3a', batt_low_level=20,
    digits='#f5f9fb', pct_sign='#b8cbe0', label='#ff9a2e',
)

# Readout layout in screen pixels. The status row sits above the dial (y < 40) and the
# calendar window below it (y > 340), both outside every hand sweep.
L = dict(
    win=(96, 344, 224, 375), win_split=160,
    weekday=(98, 346, 60, 27), date=(162, 346, 60, 27),
    row_y=9, row_h=25,
    batt_body=(34, 15, 63, 30), batt_fill=(37, 18, 60, 27),
    pct_x=[72, 87, 102], pct_sign_x=119, label_right=208,
    time_x=[214, 229, 244, 252, 267],
)
DIGIT_SIZE, DIGIT_SQUEEZE, DIGIT_W, COLON_W = 26, 0.84, 16, 8
WEEKDAY_SIZE, DATE_SIZE = 20, 27


def find_font_dir():
    candidates = [os.environ.get('HAMMERHEAD_FONT_DIR'), '/usr/share/fonts/truetype/dejavu']
    try:
        import matplotlib
        candidates.append(str(Path(matplotlib.__file__).parent / 'mpl-data' / 'fonts' / 'ttf'))
    except ImportError:
        pass
    for c in candidates:
        if c and (Path(c) / 'DejaVuSans-Bold.ttf').exists():
            return Path(c)
    raise SystemExit('DejaVuSans-Bold.ttf not found; set HAMMERHEAD_FONT_DIR')


FONT = find_font_dir() / 'DejaVuSans-Bold.ttf'


# ---------- raster helpers (all coordinates in screen pixels, scaled by S) ----------

def rgba(h, a=255):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (a,)


def P(v):
    return round(v * S)


def new(w, h, color=(0, 0, 0, 0)):
    return Image.new('RGBA', (P(w), P(h)), color)


def mask(w, h):
    return Image.new('L', (P(w), P(h)), 0)


def small(img):
    return img.resize((img.width // S, img.height // S), Image.Resampling.LANCZOS)


def paint(dst, m, color, alpha=1.0):
    layer = Image.new('RGBA', dst.size, rgba(color))
    layer.putalpha(m if alpha == 1.0 else m.point(lambda v: round(v * alpha)))
    dst.alpha_composite(layer)


def paint_img(dst, m, src):
    layer = src.copy()
    layer.putalpha(m)
    dst.alpha_composite(layer)


def erode(m, px):
    return m.filter(ImageFilter.MinFilter(2 * max(1, round(px * S)) + 1))


def dilate(m, px):
    return m.filter(ImageFilter.MaxFilter(2 * max(1, round(px * S)) + 1))


def shift(m, dx, dy):
    out = Image.new('L', m.size, 0)
    out.paste(m, (P(dx), P(dy)))
    return out


def blur(m, px):
    return m.filter(ImageFilter.GaussianBlur(px * S))


def union(*ms):
    out = ms[0]
    for m in ms[1:]:
        out = ImageChops.lighter(out, m)
    return out


def diagonal_gradient(size, c1, c2):
    """c1 at the top-left, c2 at the bottom-right: light falling on applied metal."""
    g = Image.linear_gradient('L').rotate(45, expand=True, resample=Image.Resampling.BILINEAR)
    g = g.crop((g.width // 4, g.height // 4, 3 * g.width // 4, 3 * g.height // 4)).resize(size)
    return Image.composite(Image.new('RGBA', size, rgba(c2)), Image.new('RGBA', size, rgba(c1)), g)


def radial_gradient(size, center, radius, c_in, c_out):
    w, h = size[0] // 8, size[1] // 8
    m = Image.new('L', (w, h))
    px = m.load()
    cx, cy, r = center[0] / 8, center[1] / 8, radius / 8
    for y in range(h):
        for x in range(w):
            d = min(1.0, math.hypot(x - cx, y - cy) / r)
            px[x, y] = round(255 * d * d)
    m = m.resize(size, Image.Resampling.BICUBIC)
    return Image.composite(Image.new('RGBA', size, rgba(c_out)), Image.new('RGBA', size, rgba(c_in)), m)


def rrect_mask(w, h, box, r):
    m = mask(w, h)
    ImageDraw.Draw(m).rounded_rectangle([P(v) for v in box], radius=P(r), fill=255)
    return m


def poly_mask(w, h, vertices):
    m = mask(w, h)
    ImageDraw.Draw(m).polygon([(P(x), P(y)) for x, y in vertices], fill=255)
    return m


def circle_mask(w, h, c, r):
    m = mask(w, h)
    ImageDraw.Draw(m).ellipse([P(c[0] - r), P(c[1] - r), P(c[0] + r), P(c[1] + r)], fill=255)
    return m


def line_mask(w, h, a, b, width):
    m = mask(w, h)
    ImageDraw.Draw(m).line([(P(a[0]), P(a[1])), (P(b[0]), P(b[1]))], fill=255, width=P(width))
    return m


# ---------- shark (art/hammerhead.svg uses only absolute M, L, Q and Z) ----------

def shark_polygon(box):
    svg = (root / 'art' / 'hammerhead.svg').read_text()
    view = [float(v) for v in re.search(r'viewBox="([^"]+)"', svg).group(1).split()]
    tokens = re.findall(r'[MLQZ]|-?\d*\.?\d+', re.search(r' d="([^"]+)"', svg).group(1))
    out, i, cmd, cur = [], 0, None, (0.0, 0.0)
    while i < len(tokens):
        if tokens[i] in 'MLQZ':
            cmd = tokens[i]
            i += 1
            continue
        if cmd in 'ML':
            cur = (float(tokens[i]), float(tokens[i + 1]))
            out.append(cur)
            i += 2
        elif cmd == 'Q':
            c1 = (float(tokens[i]), float(tokens[i + 1]))
            end = (float(tokens[i + 2]), float(tokens[i + 3]))
            for k in range(1, 13):
                t = k / 12
                out.append(tuple((1 - t) ** 2 * cur[j] + 2 * (1 - t) * t * c1[j] + t * t * end[j]
                                 for j in (0, 1)))
            cur = end
            i += 4
        else:
            raise ValueError('unsupported SVG path command ' + str(cmd))
    x0, y0, x1, y1 = box
    sx, sy = (x1 - x0) / view[2], (y1 - y0) / view[3]
    return [(x0 + x * sx, y0 + y * sy) for x, y in out]


# ---------- text ----------

def font(size):
    return ImageFont.truetype(str(FONT), P(size))


def cap_height(size):
    top, bottom = font(size).getbbox('H', anchor='ls')[1::2]
    return (bottom - top) / S


def place_text(dst, txt, size, color, x, baseline, align='center', squeeze=1.0, tracking=0.0):
    f = font(size)
    asc, desc = f.getmetrics()
    widths = [f.getlength(ch) for ch in txt]
    img = Image.new('RGBA', (math.ceil(sum(widths) + P(tracking) * (len(txt) - 1)) + P(4),
                             asc + desc + P(2)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pen = P(2)
    for ch, wch in zip(txt, widths):
        d.text((pen, P(1) + asc), ch, font=f, fill=rgba(color), anchor='ls')
        pen += wch + P(tracking)
    if squeeze != 1.0:
        img = img.resize((round(img.width * squeeze), img.height), Image.Resampling.LANCZOS)
    left, _, right, _ = img.getbbox()
    ox = {'center': P(x) - (left + right) / 2, 'right': P(x) - right, 'left': P(x) - left}[align]
    dst.alpha_composite(img, (round(ox), P(baseline) - P(1) - asc))


# ---------- hands ----------
# Pivots are whole pixels so the system rotation axis matches the drawing axis.

HANDS = {
    #          w   h   pivot      right-hand outline as (half width, radius from axis)
    'hour':   (34, 104, (17, 92), [(6.6, 6), (7.4, 34), (14.0, 53), (0, 86)], 11, 14.5),
    'minute': (26, 130, (13, 126), [(3.8, 6), (8.6, 92), (0, 121)], 8.5, 13),
}
SECOND = (18, 162, (9, 129))


def build_hand(kind):
    w, h, (px, py), right, boss_r, lume_from = HANDS[kind]
    outline = [(px + dx, py - r) for dx, r in right]
    outline += [(px - dx, py - r) for dx, r in reversed(right) if dx]
    img = new(w, h)
    body = poly_mask(w, h, outline)
    boss = circle_mask(w, h, (px, py), boss_r)
    full = union(body, boss)
    # A dark halo keeps the hand separate from the white markers it crosses.
    paint(img, blur(dilate(full, 0.6), 1.1), '#000000', T['hand_halo'])
    paint(img, full, T['hand_rim'])
    lume = erode(body, T['hand_rim_w'])
    cut = mask(w, h)
    ImageDraw.Draw(cut).rectangle([0, P(py - lume_from), P(w), P(h)], fill=255)
    lume = ImageChops.subtract(lume, cut)
    paint(img, lume, T[kind])
    half = mask(w, h)
    ImageDraw.Draw(half).rectangle([P(px), 0, P(w), P(h)], fill=255)
    light, dark = T['facet'][kind]
    lit = ImageChops.subtract(lume, half)
    if light:
        paint(img, lit, '#ffffff', light)
    paint(img, ImageChops.multiply(lume, half), '#000000', dark)
    paint(img, boss, T['collet'])
    paint(img, ImageChops.subtract(boss, erode(boss, 1.0)), T['collet_edge'])
    return img


def build_second():
    w, h, (px, py) = SECOND
    img = new(w, h)
    lolly = (px, py - 88)
    shape = union(line_mask(w, h, (px, 3), (px, py + 26), T['second_w']),
                  circle_mask(w, h, lolly, 6.4),
                  rrect_mask(w, h, (px - 3.2, py + 14, px + 3.2, py + 30), 2.2))
    paint(img, blur(dilate(shape, 0.4), 0.9), '#000000', T['hand_halo'] * 0.8)
    paint(img, shape, T['second'])
    paint(img, circle_mask(w, h, lolly, 3.6), T['quarter_tick'])
    return img


def build_hub():
    img = new(24, 24)
    paint(img, circle_mask(24, 24, (12, 12), 6.2), T['second'])
    paint(img, circle_mask(24, 24, (12, 12), 1.9), T['hub_dot'])
    return img


# ---------- dial and static readouts ----------

HOUR_DOTS = [(x, y + DY) for x, y in
             [(102, 54), (218, 54), (60, 96), (260, 96), (60, 212), (260, 212), (102, 254), (218, 254)]]


def tick_radii():
    """Distance from the axis to the dial edge for each minute, so ticks follow the rounded square."""
    def inside(x, y):
        x0, y0, x1, y1 = DIAL[0] + 2, DIAL[1] + 2, DIAL[2] - 2, DIAL[3] - 2
        cx = max(0, x0 + DIAL_R - x, x - (x1 - DIAL_R))
        cy = max(0, y0 + DIAL_R - y, y - (y1 - DIAL_R))
        return cx * cx + cy * cy <= DIAL_R * DIAL_R and x0 <= x <= x1 and y0 <= y <= y1

    for tick in range(60):
        a = math.tau * tick / 60
        dx, dy = math.sin(a), -math.cos(a)
        lo, hi = 0, 260
        for _ in range(18):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if inside(C[0] + mid * dx, C[1] + mid * dy) else (lo, mid)
        yield tick, lo, dx, dy


def applied(dst, m):
    """Applied index: soft shadow, metal surround lit from the top-left, white lume plot."""
    paint(dst, blur(shift(m, 0.7, 1.2), 0.9), '#000000', T['shadow'])
    x0, y0, x1, y1 = m.getbbox()
    metal = Image.new('RGBA', dst.size, (0, 0, 0, 0))
    metal.paste(diagonal_gradient((x1 - x0, y1 - y0), T['rim_hi'], T['rim_lo']), (x0, y0))
    paint_img(dst, m, metal)
    paint(dst, erode(m, T['rim_w']), T['lume'])


def build_dial():
    img = new(W, H, rgba(T['case']))
    dm = rrect_mask(W, H, DIAL, DIAL_R)
    paint_img(img, dm, radial_gradient(img.size, (P(C[0]), P(C[1] - 14)), P(215), T['dial_in'], T['dial_out']))
    paint(img, ImageChops.subtract(dm, erode(dm, 1.2)), T['rehaut'])

    for tick, lo, dx, dy in tick_radii():
        if tick % 15 == 0:
            length, width, color = 15, 5.0, T['quarter_tick']
        elif tick % 5 == 0:
            length, width, color = 15, 4.6, T['five_tick']
        else:
            length, width, color = 8, 2.0, T['minute_tick']
        s, e = lo - length - 3, lo - 3
        m = line_mask(W, H, (C[0] + s * dx, C[1] + s * dy), (C[0] + e * dx, C[1] + e * dy), width)
        if tick % 5 == 0:
            paint(img, blur(shift(m, 0.6, 1.0), 0.7), '#000000', T['shadow'] * 0.8)
        paint(img, m, color)

    applied(img, poly_mask(W, H, [(135, 24 + DY), (185, 24 + DY), (160, 67 + DY)]))
    for x0, y0, x1, y1 in [(26, 147, 64, 161), (256, 147, 294, 161), (153, 250, 167, 288)]:
        applied(img, rrect_mask(W, H, (x0, y0 + DY, x1, y1 + DY), 2.5))
    for x, y in HOUR_DOTS:
        applied(img, circle_mask(W, H, (x, y), 12.5))

    sm = poly_mask(W, H, shark_polygon(T['shark_box']))
    paint(img, blur(shift(sm, 0.6, 1.0), 0.8), '#000000', T['shadow'] * 0.7)
    paint(img, sm, T['shark'])

    # Readout statics. Hands stay inside y = 64..316, so nothing here is overdrawn.
    # No divider lines: the blue dial against the dark case already separates the blocks.
    x0, y0, x1, y1 = L['win']
    wm = rrect_mask(W, H, L['win'], 4)
    paint(img, blur(shift(wm, 0, 1.0), 1.0), '#000000', 0.6)
    paint(img, wm, T['win_frame'])
    inner = erode(wm, 1.5)
    paint(img, inner, T['win_bg'])
    paint(img, blur(ImageChops.subtract(inner, shift(inner, 0, 2.2)), 0.8), '#000000', T['win_shadow'])
    paint(img, line_mask(W, H, (L['win_split'], y0 + 1.5), (L['win_split'], y1 - 1.5), 1.5), T['win_frame'])

    body = rrect_mask(W, H, L['batt_body'], 3)
    bx0, by0, bx1, by1 = L['batt_body']
    paint(img, ImageChops.subtract(body, erode(body, 1.5)), T['batt_outline'])
    paint(img, rrect_mask(W, H, (bx1, by0 + 4, bx1 + 3, by1 - 4), 1.2), T['batt_outline'])

    base = L['row_y'] + (L['row_h'] + cap_height(DIGIT_SIZE)) / 2
    place_text(img, '%', 17, T['pct_sign'], L['pct_sign_x'], base, 'left', 0.92)
    place_text(img, 'CLUJ', 14, T['label'], L['label_right'], base, 'right', 1.0, 1.4)
    return img


# ---------- dynamic glyphs ----------

def text_box(txt, w, h, size, color, squeeze=1.0, tracking=0.0, nudge=0.0):
    g = new(w, h)
    if txt.strip():
        place_text(g, txt, size, color, w / 2 + nudge, (h + cap_height(size)) / 2, 'center', squeeze, tracking)
    return g


def save(img, name):
    path = assets / name
    path.parent.mkdir(parents=True, exist_ok=True)
    small(img).save(path, optimize=True)


def main():
    # Start from a clean asset tree so retired files (e.g. per-letter weekdays) disappear.
    for sub in ['weekday', 'day', 'readout']:
        shutil.rmtree(assets / sub, ignore_errors=True)
    for stale in ['readouts.png']:
        (assets / stale).unlink(missing_ok=True)

    dial = build_dial()
    save(dial, 'dial.png')
    hands = {k: build_hand(k) for k in HANDS}
    hands['second'] = build_second()
    for k, img in hands.items():
        save(img, k + '.png')
    hub = build_hub()
    save(hub, 'hub.png')

    glyphs = {}
    for ch, name in [(str(d), str(d)) for d in range(10)] + [('-', 'dash'), (' ', 'blank'), (':', 'colon')]:
        w = COLON_W if ch == ':' else DIGIT_W
        glyphs[ch] = text_box(ch, w, L['row_h'], DIGIT_SIZE, T['digits'], 1.0 if ch == ':' else DIGIT_SQUEEZE)
        save(glyphs[ch], f'readout/{name}.png')

    wx, wy, ww, wh = L['weekday']
    weekdays = {}
    for word in ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', '---']:
        weekdays[word] = text_box(word, ww, wh, WEEKDAY_SIZE, T['win_ink'], 0.94, 1.3, 0.5)
        save(weekdays[word], f"weekday/{'none' if word == '---' else word}.png")

    dx, dy, dw, dh = L['date']
    days = {}
    for day in ['--'] + [str(n) for n in range(1, 32)]:
        days[day] = text_box(day, dw, dh, DATE_SIZE, T['win_ink'], 0.92, 0.4)
        save(days[day], f'day/{day}.png')

    hand_layout = {}
    for k in ['hour', 'minute', 'second']:
        pivot = HANDS[k][2] if k in HANDS else SECOND[2]
        hand_layout[k] = {'path': k + '.png', 'x': pivot[0], 'y': pivot[1]}
    fx0, fy0, fx1, fy1 = L['batt_fill']
    layout = {
        'axis': {'x': C[0], 'y': C[1]},
        'hands': hand_layout,
        'hub': {'x': C[0] - 12, 'y': C[1] - 12},
        'battery': {'x': fx0, 'y': fy0, 'w': fx1 - fx0, 'h': fy1 - fy0,
                    'color': int(T['batt_fill'][1:], 16), 'lowColor': int(T['batt_low'][1:], 16),
                    'lowLevel': T['batt_low_level']},
        'percent': {'x': L['pct_x'], 'y': L['row_y']},
        'time': {'x': L['time_x'], 'y': L['row_y']},
        'weekday': {'x': wx, 'y': wy},
        'date': {'x': dx, 'y': dy},
    }
    (root / 'watchface' / 'layout.js').write_text(
        '// Generated by tools/generate-art.py. Edit the generator, not this file.\n'
        'export const layout = ' + json.dumps(layout, indent=2) + '\n')

    # Preview: UTC+05:00 Saturday 22:08:39, Cluj 19:08, battery 78 %.
    out = dial.copy()
    for k, angle in [('hour', 30 * (22 % 12) + 8 * .5), ('minute', 6 * 8 + 39 * .1), ('second', 6 * 39)]:
        layer = new(W, H)
        px, py = hand_layout[k]['x'], hand_layout[k]['y']
        layer.alpha_composite(hands[k], (P(C[0] - px), P(C[1] - py)))
        out.alpha_composite(layer.rotate(-angle, center=(P(C[0]), P(C[1])), resample=Image.Resampling.BICUBIC))
    out.alpha_composite(hub, (P(C[0] - 12), P(C[1] - 12)))
    ImageDraw.Draw(out).rectangle([P(fx0), P(fy0), P(fx0 + round(78 * (fx1 - fx0) / 100)), P(fy1)],
                                  fill=rgba(T['batt_fill']))
    for xs, text in [(L['pct_x'], ' 78'), (L['time_x'], '19:08')]:
        for x, ch in zip(xs, text):
            out.alpha_composite(glyphs[ch], (P(x), P(L['row_y'])))
    out.alpha_composite(weekdays['SAT'], (P(wx), P(wy)))
    out.alpha_composite(days['14'], (P(dx), P(dy)))
    small(out).save(root / 'preview-320x380.png', optimize=True)
    out.resize((200, 238), Image.Resampling.LANCZOS).save(assets / 'icon.png', optimize=True)


if __name__ == '__main__':
    main()
