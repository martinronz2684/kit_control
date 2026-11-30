"""Erzeugt die Bilder der Baukammergrafik (app/assets/kammer-*.png) aus SVG.

Koordinaten wie app/Chamber.qml: 660 × 440 Zeichnungseinheiten, Pulverebene y = 224,
Baukammer x 104–296, Vorrat x 298–490, Boden y = 418. Bilder in doppelter Auflösung.
Aufruf: python3 design/chamber_gen.py   (braucht google-chrome oder chromium zum Rendern)
"""
import os, random, shutil, subprocess, sys, tempfile

TOP, B0, W, FLOOR = 224, 104, 192, 418
R0 = B0 + W + 2
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "assets")

DEFS = """<defs>
<linearGradient id="innen" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#15181c"/><stop offset="1" stop-color="#0b0d10"/></linearGradient>
<linearGradient id="blech" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#7d8792"/><stop offset=".25" stop-color="#4c545e"/><stop offset="1" stop-color="#2c3238"/></linearGradient>
<linearGradient id="deck" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8a94a0"/><stop offset=".2" stop-color="#4f5761"/><stop offset="1" stop-color="#2a3036"/></linearGradient>
<linearGradient id="platte" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#b8c0c9"/><stop offset=".3" stop-color="#7e8792"/><stop offset="1" stop-color="#4a525b"/></linearGradient>
<linearGradient id="spindel" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#3a4048"/><stop offset=".4" stop-color="#a6aeb8"/><stop offset="1" stop-color="#3a4048"/></linearGradient>
<linearGradient id="eloxal" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#2a2f36"/><stop offset=".35" stop-color="#4a525c"/><stop offset=".6" stop-color="#2f353c"/><stop offset="1" stop-color="#1c2025"/></linearGradient>
<linearGradient id="eloxalv" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4a525c"/><stop offset="1" stop-color="#22272d"/></linearGradient>
<linearGradient id="linse" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#5b636d"/><stop offset=".45" stop-color="#c9d0d8"/><stop offset="1" stop-color="#3b4249"/></linearGradient>
<linearGradient id="reflektor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5a626c"/><stop offset="1" stop-color="#1e2328"/></linearGradient>
<linearGradient id="reflinnen" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#c7cdd3"/><stop offset="1" stop-color="#6b737c"/></linearGradient>
<linearGradient id="licht" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff8a55" stop-opacity=".26"/><stop offset="1" stop-color="#ff8a55" stop-opacity=".03"/></linearGradient>
<linearGradient id="klinge" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#e8edf2"/><stop offset="1" stop-color="#7f8892"/></linearGradient>
<linearGradient id="pulver" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#c3c7cc"/><stop offset="1" stop-color="#a5aab0"/></linearGradient>
<radialGradient id="spot"><stop offset="0" stop-color="#fff"/><stop offset=".2" stop-color="#c8f0ff"/><stop offset=".5" stop-color="#2fa6cc" stop-opacity=".45"/><stop offset="1" stop-color="#2fa6cc" stop-opacity="0"/></radialGradient>
<radialGradient id="glut"><stop offset="0" stop-color="#ffd2a8"/><stop offset=".35" stop-color="#ff7a45" stop-opacity=".8"/><stop offset="1" stop-color="#ff7a45" stop-opacity="0"/></radialGradient>
<filter id="weich" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.4"/></filter>
<filter id="schatten" x="-20%" y="-20%" width="140%" height="160%"><feDropShadow dx="0" dy="3" stdDeviation="3" flood-color="#000" flood-opacity=".55"/></filter>
</defs>"""


def coil(cx):
    return " ".join(f"{'L' if i else 'M'}{cx-23+i*2:.1f} {98 if i % 2 else 101}" for i in range(24))


def back():
    s = []
    for x in (B0, R0):
        cx = x + W / 2
        s.append(f'<rect x="{x}" y="{TOP}" width="{W}" height="{FLOOR-TOP}" fill="url(#innen)"/>')
        s.append(f'<rect x="{x+18}" y="{TOP}" width="3" height="{FLOOR-TOP}" fill="#2a3036"/><rect x="{x+W-21}" y="{TOP}" width="3" height="{FLOOR-TOP}" fill="#2a3036"/>')
        s.append(f'<rect x="{cx-3.5}" y="{TOP}" width="7" height="{FLOOR-TOP}" fill="url(#spindel)"/>')
        for yy in range(TOP + 2, FLOOR, 4):
            s.append(f'<line x1="{cx-3.5}" y1="{yy}" x2="{cx+3.5}" y2="{yy+1.6}" stroke="#2a2f35" stroke-width=".7" opacity=".7"/>')
    return s


def heater_cold(cx):
    return [
        '<g filter="url(#schatten)">',
        f'<rect x="{cx-2}" y="74" width="4" height="10" fill="#4a525c"/>',
        f'<path d="M{cx-34} 84 h68 l-7 17 h-54 z" fill="url(#reflektor)"/>',
        f'<path d="M{cx-29} 88 h58 l-5 12 h-48 z" fill="url(#reflinnen)" opacity=".55"/>',
        '</g>',
        f'<rect x="{cx-26}" y="96.5" width="52" height="6" rx="3" fill="#dfe6ec" opacity=".35"/>',
        f'<path d="{coil(cx)}" stroke="#6a4a3c" stroke-width="1" fill="none"/>',
        f'<rect x="{cx-26}" y="96.5" width="52" height="1.2" rx=".6" fill="#ffffff" opacity=".35"/>',
    ]


def laser_head():
    s = ['<g filter="url(#schatten)">',
         '<rect x="176" y="18" width="48" height="9" rx="2" fill="url(#eloxalv)" stroke="#69727d" stroke-width=".6"/>']
    for i in range(5):
        s.append(f'<line x1="{181+i*9.5}" y1="20.5" x2="{181+i*9.5}" y2="24.5" stroke="#15181c" stroke-width="2"/>')
    s.append('<rect x="174" y="27" width="52" height="34" rx="2" fill="url(#eloxal)"/>')
    for i in range(11):
        s.append(f'<rect x="{176.5+i*4.7:.1f}" y="27" width="2.2" height="34" fill="#5b646f" opacity=".55"/>')
    s += ['<rect x="174" y="27" width="52" height="1" fill="#8a94a0"/>',
          '<rect x="182" y="61" width="36" height="8" rx="1.5" fill="url(#eloxalv)"/>',
          '<rect x="193" y="69" width="14" height="9" fill="url(#linse)"/>',
          '<rect x="191" y="72" width="18" height="2" fill="#2a2f35"/>',
          '<rect x="195" y="78" width="10" height="2.5" rx="1" fill="#1a1d21"/>',
          '<circle cx="213" cy="65" r="1.6" fill="#34505a"/>', '</g>']
    return s


def front():
    s = []
    for x, w in ((B0 - 7, 7), (B0 + W, 2), (R0 + W, 7)):
        s.append(f'<rect x="{x}" y="{TOP}" width="{w}" height="{FLOOR-TOP+7}" fill="url(#blech)"/>')
    s.append(f'<rect x="{B0-7}" y="{FLOOR}" width="{R0+W+7-(B0-7)}" height="7" fill="#22272d"/>')
    s.append(f'<rect x="80" y="{TOP}" width="{B0-7-80}" height="7" fill="url(#deck)"/>')
    s.append(f'<rect x="{R0+W+7}" y="{TOP}" width="{584-R0-W-7}" height="7" fill="url(#deck)"/>')
    s.append(f'<rect x="80" y="{TOP-3}" width="504" height="1.4" fill="#59626c" opacity=".7"/>')
    for a, b in ((80, B0 - 7), (R0 + W + 7, 584)):
        s.append(f'<rect x="{a}" y="{TOP-3}" width="{b-a}" height="3" fill="#7a838e"/><rect x="{a}" y="{TOP-3}" width="{b-a}" height=".8" fill="#b5bdc6"/>')
    k = (408 - 226) / 110
    for mm in range(0, 111, 10):
        y = 226 + mm * k
        L = 7 if mm % 50 == 0 else 4
        s.append(f'<line x1="{B0-7-L}" y1="{y:.1f}" x2="{B0-7}" y2="{y:.1f}" stroke="#5b636e" stroke-width="1"/>')
    s += heater_cold(150) + heater_cold(250) + laser_head()
    return s


def heater_hot():   # um cx = 40
    cx = 40
    return [f'<path d="M{cx-29} 88 h58 l-5 12 h-48 z" fill="url(#reflinnen)" opacity=".5"/>',
            f'<ellipse cx="{cx}" cy="99.5" rx="34" ry="9" fill="url(#glut)"/>',
            f'<path d="{coil(cx)}" stroke="#ffe3c4" stroke-width="1.1" fill="none"/>',
            f'<rect x="{cx-25}" y="97.2" width="50" height="4.6" rx="2.3" fill="#ff7a45" opacity=".55" filter="url(#weich)"/>']


def cone():         # um cx = 60, y 103 … 224
    return [f'<path d="M34 103 L0 224 L120 224 L86 103 z" fill="url(#licht)"/>']


def platform():     # 190 × 14: Platte + Spindelmutter
    return ['<rect x="87" y="8" width="16" height="6" rx="1" fill="#5a636d"/>',
            '<rect x="0" y="0" width="190" height="8" rx="1.5" fill="url(#platte)"/>']


def coater():       # Wagen links oben bei (24, 0), Pulverebene bei y = 36
    x, t = 24, 36
    return ['<g filter="url(#schatten)">',
            f'<rect x="{x}" y="{t-36}" width="52" height="24" rx="5" fill="url(#eloxalv)" stroke="#6f7883" stroke-width=".7"/>',
            f'<rect x="{x+4}" y="{t-33}" width="44" height="2" rx="1" fill="#7d8792" opacity=".7"/>',
            *[f'<circle cx="{wx}" cy="{t-8}" r="5" fill="#2a2f35" stroke="#8a94a0" stroke-width="1"/><circle cx="{wx}" cy="{t-8}" r="1.6" fill="#8a94a0"/>' for wx in (x + 12, x + 40)],
            f'<path d="M{x+2} {t-14} h10 l-4 11 h-8 z" fill="#3a4148"/>',
            f'<path d="M{x-1} {t-4} h9 l-1 4 h-9 z" fill="url(#klinge)"/>', '</g>']


def wulst():        # Pulverwulst vor der Klinge, 26 × 16, unten = Pulverebene
    return ['<path d="M0 16 q 10 0 15 -8 q 4 -6 10 -7 l 0 15 z" fill="url(#pulver)"/>']


def spot():
    return ['<circle cx="16" cy="16" r="16" fill="url(#spot)"/>']


ASSETS = {   # Name: (viewBox x, y, w, h, Inhalt)
    "kammer-hinten": (0, 0, 660, 440, back),
    "kammer-vorne": (0, 0, 660, 440, front),
    "kammer-glut": (0, 80, 80, 32, heater_hot),
    "kammer-licht": (0, 103, 120, 121, cone),
    "kammer-platte": (0, 0, 190, 14, platform),
    "kammer-beschichter": (0, -6, 86, 46, coater),
    "kammer-wulst": (0, 0, 26, 16, wulst),
    "kammer-fleck": (0, 0, 32, 32, spot),
}


def grain_tile(path, n=128, seed=7):
    """Pulverkorn als nahtlose Kachel: helle und dunkle Körner plus leichte Wolken, damit das Pulver
    nicht wie eine feste Fläche wirkt."""
    from PIL import Image, ImageFilter
    rnd = random.Random(seed)
    cells = 10
    s = Image.new("L", (cells, cells))
    s.putdata([int(rnd.random() * 255) for _ in range(cells * cells)])
    big = Image.new("L", (cells * 3, cells * 3))
    for i in range(3):
        for j in range(3):
            big.paste(s, (i * cells, j * cells))
    clouds = big.resize((n * 3, n * 3), Image.BICUBIC).filter(ImageFilter.GaussianBlur(n / cells / 2)).crop((n, n, 2 * n, 2 * n)).load()
    im = Image.new("RGBA", (n, n))
    p = im.load()
    for y in range(n):
        for x in range(n):
            u = rnd.random()
            v = (clouds[x, y] - 128) / 128 * 30
            if u < 0.3:
                p[x, y] = (20, 22, 26, int(rnd.uniform(.3, 1) * 80))
            elif u < 0.6:
                p[x, y] = (255, 255, 255, int(rnd.uniform(.3, 1) * 50))
            else:
                p[x, y] = (255, 255, 255, int(v)) if v > 0 else (10, 12, 14, int(-v))
    im.save(path)


def render():
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    if not chrome:
        sys.exit("google-chrome oder chromium nötig")
    tmp = tempfile.mkdtemp()
    for name, (vx, vy, vw, vh, fn) in ASSETS.items():
        w, h = vw * 2, vh * 2
        svg = f'<svg viewBox="{vx} {vy} {vw} {vh}" width="{w}" height="{h}" xmlns="http://www.w3.org/2000/svg">{DEFS}{"".join(fn())}</svg>'
        html = os.path.join(tmp, name + ".html")
        open(html, "w").write(f'<html><body style="margin:0;background:transparent">{svg}</body></html>')
        subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                        "--default-background-color=00000000", f"--window-size={w},{h}",
                        f"--screenshot={os.path.join(OUT, name + '.png')}", "file://" + html],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    grain_tile(os.path.join(OUT, "kammer-korn.png"))


if __name__ == "__main__":
    render()
