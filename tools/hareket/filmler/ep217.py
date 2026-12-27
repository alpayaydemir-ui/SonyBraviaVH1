"""ep217 "The Pig War" (kaynak: nps.gov/sajh, episodes/ep217). Domuz siyah Berkshire: kayıtlarda "large black pig". Vurulma gösterilmez."""
import math
import random

from parca import *  # noqa: F403

SATIR = [
    ("hook", "A pig wandered into a garden in 1859. Soon, warships were on their way."),
    ("intro", "Wait, That Really Happened, part one. The Pig War."),
    ("l1", "On June 15, 1859, an American on San Juan Island shot a company pig rooting in his garden."),
    ("l2", "Captain George Pickett landed a sixty-four-man unit. Three British warships arrived."),
    ("l3", "Both sides dug in, but nobody fired."),
    ("l4", "General Winfield Scott proposed joint occupation, and it lasted twelve years."),
    ("l5", "In 1872 a commission ruled for the United States."),
    ("l6", "The National Park Service says the only casualty was a pig."),
    ("outro", "Follow for part two: the day meat fell from a Kentucky sky."),
]
MOD, KAPAK, KUYRUK, BASLIK_SATIRI = "neutral", .9, 1.4, 0
DENIZ, CIMEN, TOPRAK, PEMBE, TEN, LACIVERT = "#2B6C86", "#7FA653", "#6B4A2C", "#E9A49C", "#EDBE98", "#27406B"
SIYAH, SIYAH2, AHSAP = "#37302F", "#4C4341", "#A8743F"


def isaretler(an, z):
    return dict(bahce=an(0, "garden"), yil=an(0, "1859"), s2=an(0, "soon"), gemi=an(0, "warships"), s3=z[1]["bas"], gercek=an(1, "really"), kisim=an(1, "part"), ad=an(1, "pig"),
                s4=z[2]["bas"], gun=an(2, "15"), y59=an(2, "1859"), s5=an(2, "an"), ada=an(2, "san"), s6=an(2, "shot"), sirket=an(2, "company"), kaz=an(2, "rooting"), s7=z[3]["bas"],
                altmis=an(3, "sixty"), s8=an(3, "three"), geldi=an(3, "arrived"), s9=z[4]["bas"], kazdi=an(4, "dug"), ates=an(4, "fired"), s10=z[5]["bas"], ortak=an(5, "joint"),
                s11=an(5, "and"), oniki=an(5, "twelve"), s12=z[6]["bas"], y72=an(6, "1872"), karar=an(6, "ruled"), abd=an(6, "united"), s13=z[7]["bas"], tek=an(7, "only"), kayip=an(7, "pig"),
                s14=z[8]["bas"], iki=an(8, "two"), et=an(8, "meat"), sky=an(8, "sky"))


# ── nesneler ──
def domuz(k, olcek=1.0):
    """Siyah, beyaz ayaklı domuz; sağa bakar, ayakları y=170'te. #k+b baş, #k+l0…3 bacaklar."""
    bacak = lambda i, x, r: g(f"{k}l{i}", dik(-24, 0, 48, 92, r, 14) + dik(-24, 66, 48, 30, KREM, 10), x, 76)  # noqa: E731
    bas = (f'<path d="M-46 -78 L-78 -164 L6 -112 Z" fill="{SIYAH2}"/>' + daire(0, 0, 104, SIYAH) + f'<path d="M20 -100 L-22 -176 L74 -86 Z" fill="{SIYAH2}"/>'
           + f'<path d="M56 -72 Q96 -20 84 60 L40 74 Q34 0 56 -72 Z" fill="{KREM}"/>' + f'<ellipse cx="102" cy="22" rx="42" ry="52" fill="{PEMBE}"/>'
           + "".join(f'<ellipse cx="{x}" cy="18" rx="8" ry="15" fill="#8A4B48"/>' for x in (90, 116)) + daire(26, -24, 17, "#FFFFFF") + daire(31, -22, 9, MUREKKEP)
           + '<path d="M30 74 Q62 96 92 78" fill="none" stroke="#8A4B48" stroke-width="8" stroke-linecap="round"/>')
    return (f'<g transform="scale({olcek})">' + bacak(0, -120, SIYAH2) + bacak(1, 96, SIYAH2) + f'<path d="M-214 -40 q-52 -14 -40 -52 q14 -34 44 -10 q20 26 -16 34" fill="none" stroke="{PEMBE}" stroke-width="15" stroke-linecap="round"/>'
            + f'<ellipse cx="-20" cy="-10" rx="212" ry="136" fill="{SIYAH}"/><path d="M-190 -60 Q-40 -170 140 -80 Q-30 -118 -190 -60 Z" fill="{SIYAH2}"/>' + bacak(2, -70, SIYAH) + bacak(3, 130, SIYAH) + g(f"{k}b", bas, 186, -36) + "</g>")


def savasgemisi(k, olcek=1.0):
    """1850'lerin yelkenli buharlı savaş gemisi (Kraliyet Donanması); pruva sağda, su kesimi y=0."""
    direk = lambda x, b, w: dik(x - 7, -b, 14, b - 60, "#5A3B20", 5) + "".join(  # noqa: E731
        f'<path d="M{x - w * q:.0f} {-b + a} H{x + w * q:.0f} L{x + w * q * 1.1:.0f} {-b + a + h} Q{x} {-b + a + h + 26} {x - w * q * 1.1:.0f} {-b + a + h} Z" fill="{KREM}" stroke="#0002" stroke-width="4"/>'
        for a, h, q in ((26, 84, .62), (128, 104, .82), (252, 116, 1)))
    lomboz = "".join(dik(-250 + i * 62, -66, 28, 26, MUREKKEP, 4) + dik(-240 + i * 62, -58, 30, 12, "#6F6A62", 6) for i in range(9))
    bayrak = f'<g transform="translate(300,-330) scale(.42)">{ingiliz()}</g>' + dik(450, -336, 9, 160, "#5A3B20", 4)  # pruva gönderi
    return (f'<g transform="scale({olcek})">' + g(f"{k}d", "".join(daire(34 - i * 46, -330 - i * 42, 30 + i * 13, "#5B5F66", f'opacity="{.55 - i * .1:.2f}"') for i in range(5))) + dik(6, -300, 58, 230, "#3A3A3E", 8) + dik(6, -300, 58, 34, KIRMIZI, 8)
            + direk(-190, 500, 104) + direk(170, 540, 118) + bayrak + f'<path d="M330 -96 L470 -190" stroke="#5A3B20" stroke-width="13" stroke-linecap="round"/>'
            + f'<path d="M-352 -112 L380 -112 Q352 -30 300 30 L-300 30 Q-346 -20 -352 -112 Z" fill="{MUREKKEP}"/><path d="M-349 -84 L372 -84 Q366 -58 354 -34 L-342 -34 Z" fill="{KREM}"/>' + lomboz + "</g>")


def amerikan(sira=(7, 7, 5, 7, 7), en=360, boy=220):
    """Yıldız sayısı döneme göre: Temmuz 1859'da 33 (7-7-5-7-7), 1872'de 37 (8-7-7-7-8); her yıldız bir nokta."""
    h = boy / 13
    return ("".join(dik(0, i * h, en, h + .6, KIRMIZI if i % 2 == 0 else "#FFFFFF") for i in range(13)) + dik(0, 0, en * .42, h * 7, LACIVERT)
            + "".join(daire(en * .42 * (c + .5) / m, h * 7 * (r + .5) / 5, 5, "#FFFFFF") for r, m in enumerate(sira) for c in range(m)))


def ingiliz(en=360, boy=220):
    c = lambda r, w: f'<path d="M0 0 L{en} {boy} M{en} 0 L0 {boy}" stroke="{r}" stroke-width="{w}"/>'  # noqa: E731
    k = f"i{random.getrandbits(40):x}"
    return (f'<clipPath id="{k}"><rect width="{en}" height="{boy}"/></clipPath><g clip-path="url(#{k})">' + dik(0, 0, en, boy, LACIVERT) + c("#FFFFFF", 46) + c(KIRMIZI, 16)
            + dik(en / 2 - 38, 0, 76, boy, "#FFFFFF") + dik(0, boy / 2 - 38, en, 76, "#FFFFFF") + dik(en / 2 - 23, 0, 46, boy, KIRMIZI) + dik(0, boy / 2 - 23, en, 46, KIRMIZI) + "</g>")


def gonder(k, bayrak, x, y, boy=560):
    """Direk (dibi x,y) ve üstünde #k ile çekilen bayrak."""
    return dik(x - 9, y - boy, 18, boy, "#5A3B20", 8) + daire(x, y - boy, 17, HARDAL) + g(k, bayrak, x + 9, y - boy + 22)


def asker(renk=LACIVERT):
    return (dik(-15, 14, 12, 34, "#8FA9C4", 4) + dik(3, 14, 12, 34, "#8FA9C4", 4) + dik(-20, -26, 40, 46, renk, 9) + daire(0, -40, 14, TEN) + f'<path d="M-16 -46 V-60 H14 V-50 H24 V-44 Z" fill="{MUREKKEP}"/>'
            + '<path d="M25 24 V-66" stroke="#6B4A2C" stroke-width="6" stroke-linecap="round"/>')


def top_(yon=1, renk="#3A3A3E"):
    return (f'<g transform="scale({yon},1)"><g transform="rotate(-9)"><path d="M-120 -34 L190 -24 L190 24 L-120 34 Q-160 0 -120 -34 Z" fill="{renk}"/>' + dik(176, -32, 24, 64, "#55555B", 6) + "</g>"
            + f'<path d="M-190 96 L30 20" stroke="{AHSAP}" stroke-width="30" stroke-linecap="round"/>' + daire(0, 50, 84, "none", f'stroke="{AHSAP}" stroke-width="22"')
            + "".join(f'<path d="M0 50 L{78 * math.cos(q):.0f} {50 + 78 * math.sin(q):.0f}" stroke="{AHSAP}" stroke-width="12"/>' for q in (i * math.pi / 4 for i in range(8))) + daire(0, 50, 20, HARDAL) + "</g>")


def fide(olcek=1.0):
    y = "".join(f'<path d="M0 0 Q{a * 60} {-b * 50} {a * 92} {-b * 96} Q{a * 24} {-b * 92} 0 0 Z" fill="{r}"/>' for a, b, r in ((-1, .7, "#3F7A3A"), (1, .7, "#3F7A3A"), (-.6, 1.2, "#4F9247"), (.6, 1.2, "#4F9247"), (0.05, 1.5, "#5BA551")))
    return f'<g transform="scale({olcek})">{y}{daire(0, -132, 9, "#F4F0FF")}{daire(16, -122, 7, "#F4F0FF")}</g>'


def patates(r=30):
    return f'<ellipse rx="{r * 1.3:.0f}" ry="{r}" fill="#C99A5B"/>' + daire(-8, -6, 3, "#8C6234") + daire(12, 5, 3, "#8C6234")


def cit(y, renk=AHSAP):
    return dik(-20, y + 46, 1120, 24, renk) + dik(-20, y + 122, 1120, 24, renk) + "".join(f'<path d="M{x} {y + 200} V{y + 20} L{x + 27} {y - 14} L{x + 54} {y + 20} V{y + 200} Z" fill="#C08B52" stroke="#0002" stroke-width="4"/>' for x in range(-10, 1090, 108))


def bahce(on, cityer=700):
    return (cit(cityer) + dik(-60, 880, 1200, 1100, TOPRAK) + "".join(f'<path d="M-60 {y} Q270 {y - 24} 540 {y} T1140 {y} V{y + 34} H-60 Z" fill="#7C5836"/>' for y in range(936, 1900, 104))
            + "".join(g(f"{on}{i}", fide(.92), x, y) for i, (x, y) in enumerate(((70, 960), (250, 950), (880, 955), (1020, 965), (150, 1160), (960, 1165), (330, 1480), (760, 1500), (90, 1700), (560, 1710), (980, 1690)))))


def dalga(k, y, renk, faz=0):
    d = "".join(f"q45 -34 90 0 t90 0 " for _ in range(9))
    return g(k, f'<path d="M-180 0 {d} V900 H-180 Z" fill="{renk}"/>', faz, y)


def patlama(r1, r2, n=14, renk=HARDAL):
    p = " ".join(f"{(r1 if i % 2 else r2) * math.cos(i * math.pi / n):.0f},{(r1 if i % 2 else r2) * .8 * math.sin(i * math.pi / n):.0f}" for i in range(2 * n))
    return f'<polygon points="{p}" fill="{renk}"/>'


def sahneler(C, son):
    random.seed(217)
    r = random.Random(217)
    A = .45
    yaprak = "M0 0 Q-60 -50 -92 -96 Q-24 -92 0 0 M0 0 Q60 -50 92 -96 Q24 -92 0 0"
    dlg = "M-120 0 q30 -40 60 0 t60 0 t60 0 v26 q-30 -40 -60 0 t-60 0 t-60 0 Z"
    ada = "M-60 -230 Q40 -250 90 -170 Q170 -120 150 -30 Q210 60 150 150 Q90 250 -10 215 Q-60 260 -120 190 Q-190 120 -150 20 Q-190 -90 -120 -140 Z"
    boya = lambda s, x, y, b, c=KREM, k=MUREKKEP: yazi(s, x, y, b, c, ek=f'stroke="{k}" stroke-width="{b // 9}" stroke-linejoin="round" paint-order="stroke"')  # noqa: E731
    skor = lambda i, ad, y, rk: (dik(110, y, 860, 190, "#1D3A2C", 24) + yazi(ad, 160, y + 132, 112, KREM, "start") + dik(760, y + 20, 180, 150, "#0F2219", 16)  # noqa: E731
                                 + kirp(f"sk{i}", 760, y + 20, 180, 150, f'<g transform="translate(850,{y + 20})">' + cark(f"sn{i}", ("0", "1"), 0, 150, 140, rk) + "</g>", 16))
    lokma = lambda q: (f'<path d="M-46 -30 Q-10 -58 40 -36 Q66 0 36 34 Q-8 52 -48 28 Q-66 0 -46 -30 Z" fill="#B5423C"/><path d="M-30 -14 Q0 -30 30 -12" stroke="#E7A79C" stroke-width="9" fill="none" stroke-linecap="round"/>'  # noqa: E731
                       f'<path d="M-26 12 Q4 0 26 14" stroke="#E7A79C" stroke-width="7" fill="none" stroke-linecap="round"/>')
    return [
        # 1 domuz bahçeye girer
        sahne("s1", 0, C["s2"] + A, bahce("f") + g("s1b", dik(-60, -60, 1200, 1000, HARDAL) + isinlar("#E09F2B", 690, 880, 30, .1) + dik(-60, 880, 1200, 1100, TOPRAK) + dik(-60, 940, 1200, 16, "#7C5836") + dik(-60, 1080, 1200, 16, "#7C5836")) + g("d1g", domuz("d1", 1.18), 430, 900) + "".join(g(f"p{i}", patates(26 + i % 3 * 5), 760, 1040, "a pt") for i in range(5))
              + g("bslk", boya("THE WAR", 0, 350, 190) + boya("OVER A PIG", 0, 560, 206, HARDAL), 540) + g("e59", dik(-88, -40, 176, 80, KIRMIZI, 14) + yazi("1859", 0, 27, 70, KREM), 800, 700), 1, GOK, desen("s1", yaprak, "#3F7A3A")),
        # 2 savaş gemileri ufukta
        sahne("s2", C["s2"] - .3, C["s3"] + A, daire(860, 520, 104, "#F7D98B") + dalga("w0", 900, "#3D86A0") + g("g1", savasgemisi("q1", .62), 250, 900) + g("g2", savasgemisi("q2", .62), 830, 930) + dalga("w1", 960, "#34788F", -60)
              + g("g3", savasgemisi("q3", 1.06), 440, 1120) + dalga("w2", 1130, DENIZ, -20) + dalga("w3", 1420, "#255F77") + dalga("w4", 1680, "#1F5268", -40) + boya("WARSHIPS", 540, 330, 214, KIRMIZI, KREM), 2, "#BFE0E4", desen("s2", dlg, KREM)),
        # 3 seri kapağı
        sahne("s3", C["s3"] - .1, C["s4"] + A, isinlar("#C52F23", 540, 720, 22, .14) + g("s3b", dik(-60, -60, 1200, 2040, HARDAL) + isinlar("#E09F2B", 540, 720, 22, .14)) + g("kap", dik(-380, -420, 760, 840, "#0003", 30, 'transform="translate(18,22)"') + dik(-380, -420, 760, 840, KREM, 30) + dik(-344, -384, 688, 768, "none", 18, f'stroke="{MUREKKEP}" stroke-width="8"')
              + yazi("THE PIG WAR", 0, -246, 130) + dik(-230, -200, 460, 8, MUREKKEP, 4) + g("madal", daire(0, 0, 214, HARDAL) + daire(0, 0, 214, "none", f'stroke="{MUREKKEP}" stroke-width="10"') + f'<g transform="translate(-14,8)">{domuz("d3", .72)}</g>', 0, 60), 540, 720)
              + g("ger", damga("REALLY HAPPENED", zemin=KREM, en=780, boy=170, punto=104), 540, 1070) + g("prt", daire(0, 0, 100, MUREKKEP) + yazi("PART", 0, -18, 60, KREM) + yazi("1", 0, 72, 98, HARDAL), 935, 275), 3, KIRMIZI, desen("s3", yaprak, MUREKKEP)),
        # 4 tarih
        sahne("s4", C["s4"] - .2, C["s5"] + A, g("tkv", takvim("JUNE", "15", KIRMIZI), 540, 640) + g("y4", dik(-250, -100, 500, 200, HARDAL, 28) + yazi("1859", 0, 66, 176), 540, 1070), 4, YESIL, desen("s4", yaprak, KREM)),
        # 5 ada: şematik harita (Vancouver Adası batıda, ABD anakarası doğuda)
        sahne("s5", C["s5"] - .2, C["s6"] + .12, "".join(f'<path d="M{x} {y} q22 -20 44 0 t44 0" stroke="#5D9DB3" stroke-width="7" fill="none"/>' for x, y in ((250, 500), (720, 470), (240, 980), (760, 1010), (300, 760), (790, 720)))
              + '<path d="M-60 -60 H150 Q220 160 130 330 Q210 460 150 600 Q230 760 150 930 Q200 1080 110 1300 Q210 1500 130 1700 Q190 1820 140 2000 H-60 Z" fill="#D9A79A"/><path d="M1140 -60 H940 Q870 160 960 320 Q880 460 950 620 Q870 800 950 960 Q900 1120 980 1300 Q880 1500 960 1700 Q900 1820 950 2000 H1140 Z" fill="#B9CDA0"/>'
              + yazi("BRITISH", 0, 0, 78, MUREKKEP, ek='transform="translate(106,770) rotate(-90)"') + yazi("AMERICAN", 0, 0, 78, MUREKKEP, ek='transform="translate(1036,790) rotate(-90)"')
              + g("ada", f'<path d="{ada}" fill="#0003" transform="translate(14,18) scale(1.15)"/><path d="{ada}" fill="{CIMEN}" stroke="{KREM}" stroke-width="12" transform="scale(1.15)"/>' + "".join(f'<path d="M{x} {y} l24 -56 l24 56 Z" fill="#3F7A3A"/>' for x, y in ((-90, -90), (20, -130), (-120, 60), (60, 120), (-20, 180))), 540, 790)
              + g("igne", f'<path d="M0 0 Q-86 -110 -86 -176 A86 86 0 1 1 86 -176 Q86 -110 0 0 Z" fill="{KIRMIZI}"/>' + daire(0, -176, 36, KREM), 560, 800) + g("adl", dik(-420, -86, 840, 172, MUREKKEP, 24) + yazi("SAN JUAN ISLAND", 0, 48, 130, KREM), 540, 360), 5, "#4A93AB", desen("s5", dlg, KREM)),
        # 6 bang + şirket domuzu
        sahne("s6", C["s6"] - .02, C["s7"] + A, bahce("h", 640) + "".join(g(f"r{i}", patates(28 + i % 3 * 6), 690, 1050, "a rt") for i in range(6)) + g("d6g", domuz("d6", 1.35), 470, 880)
              + g("etk", '<path d="M0 0 L0 120" stroke="#1D1916" stroke-width="10"/>' + dik(-330, -170, 660, 176, HARDAL, 22) + yazi("COMPANY PIG", 0, -38, 128), 430, 480)
              + g("bng", patlama(760, 1250, 13, KIRMIZI) + patlama(560, 860, 13, HARDAL) + boya("BANG!", 0, 90, 300, KREM), 540, 760), 6, GOK, desen("s6", yaprak, "#3F7A3A")),
        # 7 altmış dört asker
        sahne("s7", C["s7"] - .2, C["s8"] + A, dik(-60, 385, 1200, 1600, "#C9B37A") + g("pic", yazi("CAPT. GEORGE PICKETT", 540, 300, 118, KREM)) + "".join(g(f"a{i}", f'<g transform="scale(1.02)">{asker()}</g>', 150 + (i % 8) * 111, 430 + (i // 8) * 104) for i in range(64))
              + g("n64", dik(-245, -108, 490, 216, KIRMIZI, 28) + yazi("64 MEN", 0, 62, 172, KREM), 540, 780), 7, "#5F86A6", ""),
        # 8 üç gemi
        sahne("s8", C["s8"] - .22, C["s9"] + A, boya("BRITISH", 540, 330, 170) + "".join(g(f"b{i}", savasgemisi(f"bb{i}", .65), x, y) + dalga(f"bw{i}", y + 6, c, -i * 40) for i, (x, y, c) in enumerate(((380, 720, "#4C93A9"), (690, 930, "#3D86A0"), (420, 1140, DENIZ))))
              + "".join(g(f"no{i}", daire(0, 0, 74, KIRMIZI) + yazi(str(i + 1), 0, 44, 122, KREM), x, y) for i, (x, y) in enumerate(((860, 560), (180, 800), (900, 1010)))), 8, "#BFE0E4", desen("s8", dlg, KREM)),
        # 9 karşı karşıya
        sahne("s9", C["s9"] - .2, C["s10"] + A, dik(-60, -60, 600, 1980, "#4E77A0") + dik(540, -60, 600, 1980, "#B4493E") + dik(-60, 1010, 1200, 1000, TOPRAK) + "".join(f'<ellipse cx="{x}" cy="1010" rx="86" ry="44" fill="#8A6238"/>' for x in (60, 190, 320, 760, 890, 1020))
              + g("t1", top_(1), 220, 890) + g("t2", top_(-1), 860, 890) + f'<g transform="translate(110,400) scale(.9)">{amerikan()}</g><g transform="translate(646,400) scale(.9)">{ingiliz()}</g>'
              + g("cz", dik(-9, -560, 18, 1120, KREM, 9), 540, 700) + g("nf", damga("NOBODY FIRED", zemin=KREM, en=900, boy=230, punto=168), 540, 780), 9, GECE, desen("s9", yaprak, "#8A6238")),
        # 10 aynı adada iki bayrak
        sahne("s10", C["s10"] - .2, C["s11"] + A, f'<path d="M50 1200 Q160 900 420 880 Q600 850 760 900 Q960 940 1040 1200 Z" fill="{CIMEN}"/>' + g("sct", yazi("GEN. WINFIELD SCOTT", 540, 300, 118, MUREKKEP))
              + gonder("bu", amerikan(), 170, 950, 540) + gonder("bi", ingiliz(), 610, 950, 540) + dalga("w10", 1130, DENIZ) + dalga("w11", 1420, "#255F77") + dalga("w12", 1680, "#1F5268", -40) + g("ort", dik(-440, -100, 880, 200, HARDAL, 28) + yazi("JOINT OCCUPATION", 0, 56, 142), 540, 1060), 10, "#F2D9A6", desen("s10", dlg, KREM)),
        # 11 on iki yıl
        sahne("s11", C["s11"] - .12, C["s12"] + A, isinlar("#4B3157", 540, 700, 24, .13) + kirp("onk", 190, 420, 700, 498, '<g transform="translate(540,420)">' + cark("on", [str(i) for i in range(1, 13)], 0, 520, 520, HARDAL) + "</g>")
              + g("yrs", yazi("YEARS", 0, 0, 230, KREM), 540, 1150), 11, MOR, desen("s11", yaprak, KREM)),
        # 12 karar
        sahne("s12", C["s12"] - .12, C["s13"] + A, g("s12b", dik(-60, -60, 1200, 2040, MOR) + isinlar("#4B3157", 640, 760, 24, .13)) + g("y72", dik(-250, -110, 500, 220, KIRMIZI, 28) + yazi("1872", 0, 72, 196, KREM), 540, 330) + g("belge", dik(-330, -260, 660, 560, "#0002", 14, 'transform="translate(14,18)"') + dik(-330, -260, 660, 560, "#FFFDF3", 14) + yazi("DECISION", 0, -140, 120)
              + "".join(dik(-260, -90 + i * 44, 520 - (i % 3) * 70, 14, "#C9C2B2", 7) for i in range(4)), 540, 790) + g("bab", f'<g transform="translate(-150,100) scale(.84)">{amerikan((8, 7, 7, 7, 8))}</g>', 540, 780)
              + g("tok", dik(-24, -10, 48, 430, AHSAP, 20) + dik(-170, -120, 340, 150, "#7A4A28", 26) + dik(-186, -128, 34, 166, HARDAL, 10) + dik(152, -128, 34, 166, HARDAL, 10), 800, 760), 12, GOK, desen("s12", yaprak, YESIL)),
        # 13 skor
        sahne("s13", C["s13"] - .2, C["s14"] + A, yazi("CASUALTIES", 540, 340, 190, KREM) + skor(0, "AMERICANS", 420, KREM) + skor(1, "BRITISH", 640, KREM) + g("sp", skor(2, "PIGS", 860, HARDAL)) + g("d13g", domuz("d13", .47), 565, 962)
              + g("s13b", dik(-60, -60, 1200, 2040, KIRMIZI) + isinlar("#C52F23", 540, 660, 22, .14) + yazi("ONLY CASUALTY", 540, 350, 168, KREM) + g("hale", '<ellipse rx="104" ry="30" fill="none" stroke="#EDB03A" stroke-width="20"/>', 716, 470)
                  + g("d15g", domuz("d15", 1.15), 500, 720) + dik(230, 950, 620, 220, "#5E1610", 28) + yazi("PIGS", 290, 1112, 150, KREM, "start") + dik(640, 975, 180, 170, "#3A0D09", 16)
                  + kirp("sk5", 640, 975, 180, 170, '<g transform="translate(730,975)">' + cark("sn5", ("0", "1"), 0, 170, 160, HARDAL) + "</g>", 16)), 13, YESIL, desen("s13", yaprak, KREM)),
        # 14 sıradaki bölüm: Kentucky
        sahne("s14", C["s14"] - .15, son, "".join(f'<g transform="translate({x},{y})">' + daire(0, 0, 74, "#FFFFFF") + daire(76, 16, 58, "#FFFFFF") + daire(-76, 18, 54, "#FFFFFF") + dik(-126, 16, 256, 60, "#FFFFFF", 30) + "</g>" for x, y in ((190, 420), (860, 520)))
              + f'<path d="M0 1080 Q270 1000 540 1060 T1080 1030 V1920 H0 Z" fill="{CIMEN}"/>' + "".join(g(f"m{i}", lokma(i), 90 + (i * 199) % 920, 0) for i in range(14))
              + g("sems", f'<path d="M-250 0 Q-230 -210 0 -230 Q230 -210 250 0 Q208 -44 166 0 Q124 -44 83 0 Q42 -44 0 0 Q-42 -44 -83 0 Q-124 -44 -166 0 Q-208 -44 -250 0 Z" fill="{KIRMIZI}"/>' + dik(-8, -20, 16, 250, MUREKKEP, 8), 540, 900)
              + g("prt2", dik(-300, -120, 600, 240, MUREKKEP, 34) + yazi("PART 2", 0, 72, 206, HARDAL), 540, 330) + g("mt", boya("IT RAINED MEAT", 0, 0, 152, KREM), 540, 630)
              + g("s14b", dik(-60, -60, 1200, 2040, HARDAL) + isinlar("#E09F2B", 540, 700, 22, .14) + g("p2b", yazi("PART", 0, -40, 330) + yazi("2", 0, 400, 480, KIRMIZI), 540, 640)), 14, "#8CC3DA", desen("s14", yaprak, "#3F7A3A")),
    ]


def efektler(C):
    L = [("gum", .3 + i * .17, .16, dict(sure=.08, f=190)) for i in range(4)] + [("vis", C["bahce"] + .1, .3, dict(sure=.2, alt=300, ust=2500)), ("tik", C["yil"], .4, dict(sure=.08, f=500))]
    L += [("vis", C["s2"] - .3, .45, dict(sure=.5, alt=200, ust=2500)), ("ugultu", C["s2"], .16, dict(sure=C["s3"] - C["s2"], f=48)), ("gum", C["gemi"], .7, dict(sure=.35, f=80))]
    L += [("vis", C["s3"] - .15, .35, {}), ("gum", C["gercek"] + .04, .9, dict(sure=.3, f=90)), ("tik", C["kisim"], .4, dict(sure=.08, f=620)), ("gum", C["ad"], .45, dict(sure=.2, f=140))]
    L += [("vis", C["s4"] - .2, .35, {}), ("gum", C["gun"], .5, dict(sure=.15, f=160)), ("gum", C["y59"], .5, dict(sure=.15, f=120)), ("vis", C["s5"] - .16, .35, {}), ("gum", C["ada"] + .05, .7, dict(sure=.25, f=110))]
    L += [("gum", C["s6"], 1.2, dict(sure=.6, f=58)), ("vis", C["s6"], .8, dict(sure=.25, alt=500, ust=8000)), ("tik", C["sirket"], .4, dict(sure=.08, f=520)), ("vis", C["kaz"], .3, dict(sure=.3, alt=300, ust=2200))]
    L += [("vis", C["s7"] - .2, .35, {})] + [("tik", C["s7"] + .1 + i * .06, .15, dict(f=900 + 20 * i)) for i in range(16)] + [("gum", C["altmis"] + .04, .9, dict(sure=.35, f=80)), ("vis", C["s8"] - .22, .4, dict(sure=.45, alt=200, ust=2500))]
    L += [("gum", C["s8"] + .1 + i * .3, .6, dict(sure=.25, f=95 - 10 * i)) for i in range(3)] + [("vis", C["s9"] - .2, .35, {}), ("gum", C["s9"] + .1, .5, dict(sure=.2, f=100)), ("gum", C["kazdi"], .6, dict(sure=.25, f=85)), ("gum", C["ates"] + .04, 1., dict(sure=.4, f=70))]
    L += [("vis", C["s10"] - .2, .35, {}), ("vis", C["s10"] + .3, .22, dict(sure=.6, alt=2500, ust=9000)), ("gum", C["ortak"], .6, dict(sure=.25, f=120))] + [("tik", C["s11"] + i * (C["oniki"] - C["s11"]) / 11, .25, dict(sure=.05, f=1100)) for i in range(12)]
    L += [("zil", C["oniki"] + .05, .16, dict(sure=.6, f=1175)), ("vis", C["s12"] - .15, .35, {}), ("gum", C["karar"], 1., dict(sure=.3, f=130)), ("gum", C["karar"] + .22, .7, dict(sure=.25, f=130)), ("vis", C["abd"] - .05, .25, dict(sure=.4, alt=2500, ust=9000))]
    L += [("vis", C["s13"] - .2, .35, {}), ("tik", C["tek"], .35, dict(sure=.06, f=700)), ("zil", C["kayip"], .3, dict(sure=.8, f=880)), ("gum", C["kayip"], .5, dict(sure=.25, f=110))]
    return L + [("vis", C["s14"] - .15, .35, {}), ("gum", C["iki"], .5, dict(sure=.2, f=140))] + [("gum", C["et"] + i * .17, .3, dict(sure=.1, f=160 - 6 * i)) for i in range(7)]
