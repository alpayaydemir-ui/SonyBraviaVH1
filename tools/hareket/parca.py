"""Hareketli grafik parçaları: renkler, SVG yardımcıları, hazır nesneler ve sahne kabı (1080x1920).

Kural: hareket edecek her şey g(id, ...) ile sarılır. g dışta sabit yerleşim, içte hareket eden grup kurar; ortak.js bütün
"a" ve "cam" gruplarının dönme/büyüme merkezini (0,0) yapar, yani parçanın merkezi verdiğin x,y'dir.
"""
from __future__ import annotations

import math
import random

KREM, MUREKKEP, KIRMIZI, HARDAL, YESIL = "#F6ECD6", "#1D1916", "#D6382B", "#EDB03A", "#2F6B4F"
GECE, GOK, MOR, KABUK, KABUK2, EKMEK = "#14283F", "#A9CBD6", "#40284A", "#B8702E", "#8C5220", "#F8E3B8"


# ── temel ──
def g(kimlik: str, ic: str, x: float = 0, y: float = 0, sinif: str = "a") -> str:
    return f'<g transform="translate({x},{y})"><g id="{kimlik}" class="{sinif}">{ic}</g></g>'


def dik(x, y, en, boy, renk, r=0, ek="") -> str:
    return f'<rect x="{x}" y="{y}" width="{en}" height="{boy}" rx="{r}" fill="{renk}" {ek}/>'


def daire(x, y, r, renk, ek="") -> str:
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{renk}" {ek}/>'


def yazi(s, x, y, boy, renk=MUREKKEP, hiza="middle", ek="") -> str:
    return f'<text x="{x}" y="{y}" font-family="Anton" font-size="{boy}" fill="{renk}" text-anchor="{hiza}" {ek}>{s}</text>'


def kirp(kimlik, x, y, en, boy, ic, r=0) -> str:
    return f'<clipPath id="{kimlik}"><rect x="{x}" y="{y}" width="{en}" height="{boy}" rx="{r}"/></clipPath><g clip-path="url(#{kimlik})">{ic}</g>'


def isinlar(renk, x=540, y=900, n=20, aci=.16, uzun=1700) -> str:
    """Merkezden yayılan ışın deseni (öfke, müjde, sürpriz)."""
    return "".join(f'<path d="M{x} {y} L{x + uzun * math.cos(q):.0f} {y + uzun * math.sin(q):.0f} '
                   f'L{x + uzun * math.cos(q + aci):.0f} {y + uzun * math.sin(q + aci):.0f} Z" fill="{renk}"/>'
                   for q in (k * 2 * math.pi / n for k in range(n)))


# ── nesneler ──
def damga(s, renk=KIRMIZI, zemin=None, en=740, boy=240, punto=190) -> str:
    """Çerçeveli lastik damga; ortak.js vur() ile iner."""
    ic = dik(-en / 2, -boy / 2, en, boy, "none", 24, f'stroke="{renk}" stroke-width="{max(12, boy // 12)}"') + yazi(s, 0, punto * .36, punto, renk)
    return (dik(-en / 2 - 15, -boy / 2 - 15, en + 30, boy + 30, zemin, 30) if zemin else "") + ic


def takvim(ay, gun, bant=MUREKKEP, golge="#0003") -> str:
    halka = "".join(dik(x - 16, -440, 32, 100, "#6F6A62", 16) for x in (-180, 180))
    return (dik(-330, -390, 660, 700, golge, 40, 'transform="translate(18,22)"') + dik(-330, -390, 660, 700, KREM, 40)
            + f'<path d="M-330 -350 Q-330 -390 -290 -390 L290 -390 Q330 -390 330 -350 L330 -230 L-330 -230 Z" fill="{bant}"/>'
            + yazi(ay, 0, -268, 104, KREM) + yazi(gun, 0, 220, 420) + halka)


def cark(kimlik, degerler, x, satir, punto, renk=MUREKKEP) -> str:
    """Alt alta dizili değerler; JS'te y: -satir*k ile k. değere döner. Üst kenarı y=0 olan bir kirp() içine konur."""
    return (f'<g transform="translate({x},0)"><g id="{kimlik}" class="a">'
            + "".join(yazi(v, 0, j * satir + satir * .83, punto, renk) for j, v in enumerate(degerler)) + "</g></g>")


def ucak(kimlik, x, y, olcek, renk) -> str:
    ic = (f'<path d="M-190 0 Q-170 -34 -60 -34 L120 -30 Q190 -22 200 0 Q190 24 120 28 L-60 28 Q-170 22 -190 0 Z" fill="{renk}"/>'
          f'<path d="M-30 6 L60 6 L-60 170 L-110 170 Z M-20 -10 L50 -10 L-10 -96 L-44 -96 Z M-188 -4 L-150 -4 L-186 -86 L-218 -86 Z" fill="{renk}"/>'
          f'<path d="M20 -34 Q50 -66 84 -34 Z" fill="{GOK}"/>' + dik(200, -84, 12, 168, "#C9D4DA", 6, f'id="{kimlik}p"'))
    return g(kimlik, f'<g transform="scale({olcek})">{ic}</g>', x, y)


def yumruk(ten, kol) -> str:
    return (f'<path d="M-44 60 L-58 520 L58 520 L44 60 Z" fill="{kol}"/>' + dik(-70, -74, 140, 150, ten, 40)
            + "".join(dik(-66 + j * 34, -84, 31, 74, ten, 15, 'stroke="#0003" stroke-width="4"') for j in range(4))
            + dik(-78, -6, 92, 38, ten, 19, 'stroke="#0003" stroke-width="4"'))


def agirlik(s, renk=MUREKKEP, yazi_renk=HARDAL) -> str:
    return (f'<path d="M-120 0 L-160 -200 L160 -200 L120 0 Z" fill="{renk}"/><path d="M-60 -200 Q-60 -280 0 -280 Q60 -280 60 -200" '
            f'fill="none" stroke="{renk}" stroke-width="26"/>' + yazi(s, 0, -54, 130, yazi_renk))


def ok(renk=KIRMIZI, boy=420) -> str:
    """Sol ucu (0,0) olan ok; rotation ile yükselir/düşer."""
    return (f'<path d="M0 0 L{boy - 90} 0" stroke="{renk}" stroke-width="46" stroke-linecap="round"/>'
            f'<path d="M{boy - 120} -78 L{boy} 0 L{boy - 120} 78 Z" fill="{renk}"/>' + daire(0, 0, 34, MUREKKEP))


def gosterge(kimlik, x, y, en, boy, renk=KREM, dolu=HARDAL) -> str:
    """Boş ölçek kutusu; #kimlik dibinden y ile yükselir."""
    return (dik(x, y, en, boy, "none", 40, f'stroke="{renk}" stroke-width="16"')
            + "".join(dik(x + en + 10, y + 40 + k * (boy - 80) / 6, 46 if k % 2 else 74, 8, renk, 4) for k in range(7))
            + kirp(kimlik + "k", x + 12, y + 12, en - 24, boy - 24, g(kimlik, dik(0, 0, en, boy, dolu), x, y + boy - 12), 28))


DILIM = ("M-112 128 L-112 -18 C-150 -40 -152 -128 -78 -134 C-40 -150 40 -150 78 -134 C152 -128 150 -40 112 -18 L112 128 "
         "Q112 140 100 140 L-100 140 Q-112 140 -112 128 Z")


def dilim(kalin=30) -> str:
    """Kabuk kalınlığı olan ekmek dilimi."""
    return ("".join(f'<path d="{DILIM}" fill="{KABUK2 if j < kalin else KABUK}" transform="translate({-j},0)"/>' for j in range(kalin, -1, -5))
            + f'<path d="{DILIM}" fill="{EKMEK}" transform="scale(.88)"/>'
            + "".join(f'<ellipse cx="{x}" cy="{y}" rx="{a}" ry="{a * .7}" fill="#E9C98D"/>'
                      for x, y, a in ((-50, -70, 9), (30, -90, 7), (60, -20, 10), (-20, 0, 8), (-64, 60, 7), (26, 60, 11), (70, 95, 6), (-10, 105, 7))))


def somun(on, n=8, ara=34) -> str:
    """n dilimlik somun; dilimlerin kimliği on0…on(n-1), x ile aralanır."""
    return "".join(g(f"{on}{i}", dilim(), (i - (n - 1) / 2) * ara) for i in range(n))


def konfeti(on, renkler, x=540, y=900, n=22, tohum=43) -> str:
    r = random.Random(tohum)
    return "".join(g(f"{on}{j}", dik(-9, -9, 18, 18, r.choice(renkler), 5), x, y, f"a {on}") for j in range(n))


# ── sahne ──
def desen(kimlik, sekil, renk) -> str:
    """Altyazının altında kalan bölge (YouTube arayüzü) için soluk, kayan desen. Buraya okunacak yazı konmaz."""
    return f'<g id="{kimlik}ds" class="a ds" opacity=".16">' + "".join(
        f'<path d="{sekil}" transform="translate({x + (j % 2) * 130},{1500 + j * 230}) scale(.62) rotate({(-12, 10)[j % 2]})" fill="{renk}"/>'
        for j in range(2) for x in range(-260, 1400, 260)) + "</g>"


def sahne(kimlik, bas, son, ic, z, zemin, alt="") -> str:
    """Bir sahne. JS'te: #kimlik+"k" bütün kare (geçişler), #kimlik+"c" kamera (yakınlaşma, sarsıntı)."""
    return (f'<div id="{kimlik}" class="clip sahne" data-start="{bas:.3f}" data-duration="{son - bas:.3f}" data-track-index="{z}" style="z-index:{z}">'
            f'<div id="{kimlik}k" class="ic" style="background:{zemin}"><svg viewBox="0 0 1080 1920" width="1080" height="1920" data-layout-allow-overflow>'
            f'{alt}<g id="{kimlik}c" class="cam">{ic}</g></svg></div></div>')
