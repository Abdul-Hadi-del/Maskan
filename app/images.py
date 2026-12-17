"""Draws a picture for each property (house, flat or plot) as an SVG.

The picture is generated from the property id, so every listing always gets
the same, slightly different picture. No image files are needed.
"""
import random

SKIES = [("#8ec5f0", "#e8f4fd"), ("#7fb8e8", "#f6e9d2"), ("#9fd0f2", "#fdf3df"), ("#6fa8dc", "#dcecf7")]
WALLS = ["#f2e8d5", "#e9d8c0", "#f6f1e6", "#d9c7a8", "#efe3e0", "#e2e8dc", "#f1dfc9"]
ROOFS = ["#8b3a2f", "#5b4a3a", "#3f5a6b", "#6b2f2f", "#4a4f5c", "#7a4b2a"]
FLAT_WALLS = ["#e8e2d6", "#d7dde3", "#eadbc8", "#dfe5da", "#e6d6d2"]


def _tree(r, x, y, s=1.0):
    g = r.choice(["#3f8a4d", "#2f7a46", "#4a9a55", "#5aa35a"])
    return (f'<rect x="{x-4*s}" y="{y-30*s}" width="{8*s}" height="{30*s}" fill="#6b4a2f"/>'
            f'<circle cx="{x}" cy="{y-44*s}" r="{26*s}" fill="{g}"/>'
            f'<circle cx="{x-14*s}" cy="{y-34*s}" r="{17*s}" fill="{g}"/>'
            f'<circle cx="{x+15*s}" cy="{y-36*s}" r="{18*s}" fill="{g}"/>')


def _windows(x, y, w, h, cols, rows, lit):
    out = []
    cw, ch = w / cols, h / rows
    for i in range(cols):
        for j in range(rows):
            on = lit.random() < 0.3
            out.append(f'<rect x="{x+i*cw+cw*0.2:.1f}" y="{y+j*ch+ch*0.18:.1f}" width="{cw*0.6:.1f}" height="{ch*0.62:.1f}" '
                       f'rx="2" fill="{"#ffe9a8" if on else "#9cc3de"}" stroke="#ffffff" stroke-width="2"/>')
    return "".join(out)


def make_svg(pid, ptype, purpose):
    r = random.Random(pid * 7919 + 13)
    top, bot = r.choice(SKIES)
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" preserveAspectRatio="xMidYMid slice">',
         f'<defs><linearGradient id="s" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bot}"/></linearGradient></defs>',
         '<rect width="640" height="400" fill="url(#s)"/>',
         f'<circle cx="{r.randint(90,560)}" cy="{r.randint(50,90)}" r="30" fill="#fff6d6" opacity=".95"/>',
         f'<ellipse cx="{r.randint(60,300)}" cy="{r.randint(55,100)}" rx="60" ry="14" fill="#fff" opacity=".75"/>',
         f'<ellipse cx="{r.randint(340,580)}" cy="{r.randint(90,130)}" rx="48" ry="11" fill="#fff" opacity=".6"/>']

    if ptype == "Flat":
        p.append('<path d="M0,300 Q160,270 320,290 T640,285 V400 H0Z" fill="#9fb9a0" opacity=".55"/>')
        # neighbour blocks
        for x, w, h in ((20, 90, 170), (520, 100, 200), (130, 60, 120)):
            p.append(f'<rect x="{x}" y="{330-h}" width="{w}" height="{h}" fill="#c3ccd6"/>' + _windows(x + 6, 330 - h + 10, w - 12, h - 20, 4, int(h / 28), r))
        wall = r.choice(FLAT_WALLS)
        bw, bh, bx = 230, r.randint(230, 270), 205
        p.append(f'<rect x="{bx}" y="{330-bh}" width="{bw}" height="{bh}" fill="{wall}"/>')
        p.append(f'<rect x="{bx-8}" y="{330-bh-12}" width="{bw+16}" height="14" fill="#6b7280"/>')
        rows = int(bh / 38)
        p.append(_windows(bx + 14, 330 - bh + 14, bw - 28, bh - 70, 4, rows - 1, r))
        for j in range(rows - 1):
            p.append(f'<rect x="{bx+8}" y="{330-bh+14+j*((bh-70)/(rows-1))+ (bh-70)/(rows-1)*0.8:.1f}" width="{bw-16}" height="4" fill="#ffffff" opacity=".7"/>')
        p.append(f'<rect x="{bx+bw/2-24}" y="{330-48}" width="48" height="48" fill="#4b5563"/><rect x="{bx+bw/2-20}" y="{330-44}" width="40" height="44" fill="#9cc3de"/>')
        p.append('<rect x="0" y="330" width="640" height="70" fill="#5f6670"/><rect x="0" y="330" width="640" height="10" fill="#c9ced4"/>')
        for x in range(20, 640, 90):
            p.append(f'<rect x="{x}" y="368" width="46" height="5" fill="#f5f5f5" opacity=".85"/>')
        p.append(_tree(r, 120, 330, 1.0)); p.append(_tree(r, 530, 330, 1.1))
    elif ptype == "Plot":
        ground = r.choice(["#b9c97a", "#a8bd6e", "#c9bd84"])
        p.append('<path d="M0,250 Q200,215 400,240 T640,230 V400 H0Z" fill="#8fb28a" opacity=".6"/>')
        p.append(f'<rect x="0" y="260" width="640" height="140" fill="{ground}"/>')
        for x, h in ((40, 40), (80, 52), (560, 46), (600, 38)):
            p.append(f'<rect x="{x}" y="{255-h}" width="34" height="{h}" fill="#d8d0c0"/><polygon points="{x-3},{255-h} {x+17},{255-h-16} {x+37},{255-h}" fill="#9a5b44"/>')
        # plot boundary
        p.append('<polygon points="150,290 490,290 560,375 80,375" fill="#d9cf9a" stroke="#fff" stroke-width="5" stroke-dasharray="14 9"/>')
        for x, y in ((150, 290), (490, 290), (560, 375), (80, 375)):
            p.append(f'<rect x="{x-3}" y="{y-26}" width="6" height="30" fill="#7a5a3a"/><polygon points="{x+3},{y-26} {x+26},{y-19} {x+3},{y-12}" fill="#e5483a"/>')
        # sign
        p.append('<rect x="300" y="238" width="6" height="52" fill="#6b4a2f"/><rect x="258" y="212" width="90" height="38" rx="4" fill="#fff" stroke="#6b4a2f" stroke-width="3"/>'
                 f'<rect x="268" y="222" width="70" height="7" fill="{"#C8963E" if purpose=="sale" else "#0F3D3E"}"/><rect x="268" y="234" width="48" height="6" fill="#9aa5a8"/>')
        p.append(_tree(r, 40, 300, .9)); p.append(_tree(r, 610, 310, 1.0))
    else:
        p.append('<path d="M0,290 Q160,250 320,275 T640,265 V400 H0Z" fill="#8fb28a" opacity=".55"/>')
        p.append('<rect x="0" y="320" width="640" height="80" fill="#6aa86a"/><rect x="0" y="320" width="640" height="8" fill="#5d9a5e"/>')
        wall, roof = r.choice(WALLS), r.choice(ROOFS)
        hx, hw, hh = 150, 340, r.randint(120, 150)
        top_y = 330 - hh
        p.append(f'<rect x="{hx}" y="{top_y}" width="{hw}" height="{hh}" fill="{wall}"/>')
        p.append(f'<polygon points="{hx-18},{top_y} {hx+hw/2},{top_y-72} {hx+hw+18},{top_y}" fill="{roof}"/>')
        p.append(f'<rect x="{hx+hw-110}" y="{top_y+30}" width="124" height="{hh-30}" fill="{wall}" opacity=".0"/>')
        p.append(f'<rect x="{hx-60}" y="{top_y+34}" width="96" height="{hh-34}" fill="{wall}"/>'
                 f'<polygon points="{hx-70},{top_y+34} {hx-12},{top_y+4} {hx+46},{top_y+34}" fill="{roof}"/>'
                 f'<rect x="{hx-48}" y="{top_y+60}" width="72" height="{hh-60}" fill="#6b7280"/>'
                 + ''.join(f'<rect x="{hx-48}" y="{top_y+66+k*12}" width="72" height="3" fill="#9aa1ab"/>' for k in range((hh - 66) // 12)))
        p.append(f'<rect x="{hx+hw/2-24}" y="{330-70}" width="48" height="70" rx="3" fill="#6b4a2f"/><circle cx="{hx+hw/2+15}" cy="{330-36}" r="3" fill="#e6c36a"/>')
        for wx in (hx + 36, hx + hw - 108):
            p.append(f'<rect x="{wx}" y="{top_y+34}" width="72" height="56" rx="3" fill="#9cc3de" stroke="#fff" stroke-width="5"/><path d="M{wx+36},{top_y+34} V{top_y+90} M{wx},{top_y+62} H{wx+72}" stroke="#fff" stroke-width="3"/>')
        p.append(f'<rect x="{hx+hw/2-14}" y="{top_y-44}" width="28" height="22" rx="14" fill="#9cc3de" stroke="#fff" stroke-width="4"/>')
        p.append(f'<polygon points="{hx+hw/2-32},330 {hx+hw/2+32},330 {hx+hw/2+80},400 {hx+hw/2-80},400" fill="#d9d2c2"/>')
        p.append(_tree(r, 80, 335, 1.1)); p.append(_tree(r, 560, 338, 1.2))
        for x in range(0, 640, 22):
            p.append(f'<rect x="{x}" y="338" width="5" height="22" fill="#fff" opacity=".9"/>')
        p.append('<rect x="0" y="344" width="640" height="4" fill="#fff" opacity=".9"/>')
    p.append('</svg>')
    return "".join(p)
