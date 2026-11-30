"""Icônes en pixel art (une lettre = une couleur du thème), rendues en SVG net et en PNG pour la PWA."""
from markupsafe import Markup

# lettre → utilitaire Tailwind (couleurs de @theme) ; « . » = transparent
FILL = {"K": "fill-ink", "W": "fill-white", "B": "fill-title", "L": "fill-sky", "G": "fill-face",
        "D": "fill-shadow", "R": "fill-alert", "Y": "fill-gold", "O": "fill-wood"}

ART = {
    "logo": [  # goutte d'encre aux yeux fuyants
        ".......KK.......",
        "......KBBK......",
        "......KBBK......",
        ".....KBLBBK.....",
        ".....KBLBBK.....",
        "....KBLBBBBK....",
        "...KBLBBBBBBK...",
        "..KBLBBBBBBBBK..",
        "..KBWWKBBWWKBK..",
        ".KBLWWKBBWWKBBK.",
        ".KBLBBBBBBBBBBK.",
        ".KBBBBBBBBBBBBK.",
        "..KBBBBBKKKBBK..",
        "..KBBBBBBBBBBK..",
        "...KKBBBBBBKK...",
        ".....KKKKKK.....",
    ],
    "error": [
        ".....KKKKKK.....",
        "...KKRRRRRRKK...",
        "..KRRRRRRRRRRK..",
        ".KRRRRRRRRRRRRK.",
        ".KRRWWRRRRWWRRK.",
        "KRRRRWWRRWWRRRRK",
        "KRRRRRWWWWRRRRRK",
        "KRRRRRRWWRRRRRRK",
        "KRRRRRWWWWRRRRRK",
        "KRRRRWWRRWWRRRRK",
        ".KRRWWRRRRWWRRK.",
        ".KRRRRRRRRRRRRK.",
        "..KRRRRRRRRRRK..",
        "...KKRRRRRRKK...",
        ".....KKKKKK.....",
        "................",
    ],
    "info": [
        ".....KKKKKK.....",
        "...KKLLLLLLKK...",
        "..KLLLLWWLLLLK..",
        ".KLLLLLWWLLLLLK.",
        ".KLLLLLLLLLLLLK.",
        "KLLLLLWWWLLLLLLK",
        "KLLLLLLWWLLLLLLK",
        "KLLLLLLWWLLLLLLK",
        "KLLLLLLWWLLLLLLK",
        "KLLLLLLWWLLLLLLK",
        ".KLLLLWWWWLLLLK.",
        ".KLLLLLLLLLLLLK.",
        "..KLLLLLLLLLLK..",
        "...KKLLLLLLKK...",
        ".....KKKKKK.....",
        "................",
    ],
    "question": [
        ".....KKKKKK.....",
        "...KKLLLLLLKK...",
        "..KLLLWWWWLLLK..",
        ".KLLLWWLLWWLLLK.",
        ".KLLLLLLLWWLLLK.",
        "KLLLLLLLWWLLLLLK",
        "KLLLLLLWWLLLLLLK",
        "KLLLLLLWWLLLLLLK",
        "KLLLLLLLLLLLLLLK",
        "KLLLLLLWWLLLLLLK",
        ".KLLLLLWWLLLLLK.",
        ".KLLLLLLLLLLLLK.",
        "..KLLLLLLLLLLK..",
        "...KKLLLLLLKK...",
        ".....KKKKKK.....",
        "................",
    ],
    "pencil": [
        "............KKK.",
        "...........KRRRK",
        "..........KYKRRK",
        ".........KYYYKK.",
        "........KYYYYK..",
        ".......KYYYYK...",
        "......KYYYYK....",
        ".....KYYYYK.....",
        "....KYYYYK......",
        "...KOYYYK.......",
        "..KOOOYK........",
        "..KOOOK.........",
        ".KKOOK..........",
        ".KKKK...........",
        "KKK.............",
        "................",
    ],
    "hourglass": [
        "..KKKKKKKKKKKK..",
        "..KGGGGGGGGGGK..",
        "...KWWWWWWWWK...",
        "...KYYYYYYYYK...",
        "....KYYYYYYK....",
        ".....KYYYYK.....",
        "......KYYK......",
        ".......KK.......",
        "......KWYK......",
        ".....KWWYWK.....",
        "....KWWWYWWK....",
        "...KWWWYYYWWK...",
        "...KWYYYYYYWK...",
        "..KGGGGGGGGGGK..",
        "..KKKKKKKKKKKK..",
        "................",
    ],
    "bin": [
        "....KKKKKKKK....",
        "..KKGGGGGGGGKK..",
        "..KWWWWWWWWWWK..",
        "..KKKKKKKKKKKK..",
        "...KGWGDGWGDK...",
        "...KGWGDGWGDK...",
        "...KGWGDGWGDK...",
        "...KGWGDGWGDK...",
        "...KGWGDGWGDK...",
        "...KGWGDGWGDK...",
        "...KGWGDGWGDK...",
        "....KGGGGGGK....",
        "....KKKKKKKK....",
    ],
    "check": [
        "........",
        ".......K",
        "......KK",
        "K....KK.",
        "KK..KK..",
        ".KKKK...",
        "..KK....",
        "........",
    ],
    "crown": [
        "K..KK..K",
        "KK.KK.KK",
        "KYKYYKYK",
        "KYYYYYYK",
        "KYYYYYYK",
        "KKKKKKKK",
    ],
    "close": ["KK....KK", ".KK..KK.", "..KKKK..", "...KK...", "..KKKK..", ".KK..KK.", "KK....KK"],
    "min": ["........", "........", "........", "........", "........", "KKKKKK..", "KKKKKK.."],
    "max": ["KKKKKKKK", "KKKKKKKK", "K......K", "K......K", "K......K", "K......K", "KKKKKKKK"],
}


def icon(name: str, scale: int = 2, cls: str = "") -> Markup:
    rows = ART[name]
    w, h = len(rows[0]), len(rows)
    rects = []
    for y, row in enumerate(rows):
        x = 0
        while x < w:
            c, n = row[x], 1
            while x + n < w and row[x + n] == c:
                n += 1
            if c != ".":
                rects.append(f'<rect class="{FILL[c]}" x="{x}" y="{y}" width="{n}" height="1"/>')
            x += n
    return Markup(f'<svg class="shrink-0 {cls}" width="{w * scale}" height="{h * scale}" viewBox="0 0 {w} {h}" '
                  f'shape-rendering="crispEdges" aria-hidden="true">{"".join(rects)}</svg>')
