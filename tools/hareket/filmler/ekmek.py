"""Örnek film: "Why did America ban sliced bread?" (ep007 madde 10; kaynak: Smithsonian Magazine, episodes/ep007). Yayınlanmadı."""
import random

from parca import *  # noqa: F403

SATIR = [  # (klip kimliği, metin) — narration.json ile aynı sıra ve metin
    ("hook", "Why did America ban sliced bread?"),
    ("l1", "On January 18th, 1943, in the middle of World War Two, the United States banned bakeries from selling sliced bread."),
    ("l2", "Officials hoped it would keep flour prices down, and save wax paper, since sliced bread needed more wrapping to stay fresh."),
    ("l3", "Americans were furious."),
    ("l4", "And it didn't even save much."),
    ("l5", "Less than two months later, on March 8th, sliced bread went back on sale."),
]
MOD, KAPAK, KUYRUK = "neutral", 1.6, 1.5
HAFTALAR = ["JAN 18", "JAN 25", "FEB 1", "FEB 8", "FEB 15", "FEB 22", "MAR 1", "MAR 8"]  # 18 Oca + 7×7 gün = 8 Mar (49 gün)


def isaretler(an, z):
    """Hareketlerin bağlandığı anlar: kelimenin söylendiği saniye."""
    return dict(ban=max(an(0, "ban"), 1.07), s2=z[1]["bas"], yil=an(1, "1943"), s3=an(1, "in"), ww=an(1, "World"), s4=an(1, "the", 1), yasak=an(1, "banned"),
                sat=an(1, "selling"), dil=an(1, "sliced"), s5=z[2]["bas"], un=an(2, "flour"), dus=an(2, "down"), s6=an(2, "and"), s6b=an(2, "since"), dil2=an(2, "sliced"),
                cok=an(2, "more"), taze=an(2, "fresh"), s7=z[3]["bas"], ofke=an(3, "furious"), s8=z[4]["bas"], az=an(4, "much"), s9=z[5]["bas"], mart=an(5, "March"),
                s10=an(5, "sliced"), geri=an(5, "back"))


def sahneler(C, son):
    r = random.Random(43)
    A = .45  # eski sahne geçiş bitene kadar altta kalır; yeni sahne geçişten en az 0,15 sn önce açılır
    d = lambda k, renk=KREM: desen(k, DILIM, renk)  # noqa: E731
    bicak = (f'<path d="M-26 -520 L26 -520 L26 170 Q-10 150 -26 90 Z" fill="#DDE3E6"/><path d="M14 -520 L26 -520 L26 170 Q16 166 14 160 Z" fill="#9FAAB0"/>'
             + dik(-34, -760, 68, 250, MUREKKEP, 26) + daire(0, -700, 8, KREM) + daire(0, -600, 8, KREM))
    kagit = lambda k, x, y, en: f'<g transform="translate({x},{y})"><g id="{k}" class="a">' + dik(0, -150, en, 300, "#FFFDF3", 16, 'opacity=".8"') + "".join(  # noqa: E731
        f'<path d="M{40 + j * 90} -150 L{10 + j * 90} 150" stroke="#CFE3D8" stroke-width="5"/>' for j in range(en // 90)) + "</g></g>"
    tente = "".join(f'<path d="M{150 + j * 98} 560 h98 v100 q-49 70 -98 0 Z" fill="{KREM if j % 2 else KIRMIZI}"/>' for j in range(8))
    kepenk = "".join(dik(0, j * 33, 420, 33, "#8D9AA1" if j % 2 else "#A3B0B7") + dik(0, j * 33 + 29, 420, 4, "#6F7B82") for j in range(10)) + dik(0, 322, 420, 14, MUREKKEP)
    return [
        sahne("s1", 0, C["s2"] + .1, dik(0, 1000, 1080, 920, "#D9962A") + g("bicak", bicak, 560, 800) + yazi("WHY DID AMERICA BAN", 540, 330, 104) + yazi("SLICED BREAD?", 540, 500, 168, KIRMIZI)
              + g("tahta", dik(-450, 0, 900, 60, "#8A5A2B", 20) + dik(-450, 40, 900, 26, "#6B431D", 13), 540, 985) + g("som", somun("d"), 540, 840)
              + kirp("bk", 0, 540, 1080, 1000, g("bicak2", bicak, 560, 800))
              + g("kirinti", "".join(daire(r.uniform(-330, 330), r.uniform(150, 176), r.uniform(4, 9), KABUK, 'class="kr a"') for _ in range(16)), 540, 820)
              + g("damga", damga("BANNED", zemin=HARDAL), 540, 820) + g("ilk", daire(0, 0, 60, KIRMIZI), 540, 820), 1, HARDAL),
        sahne("s2", C["s2"], C["s3"] + A, g("tkv", takvim("JANUARY", "18"), 540, 600)
              + g("yil", dik(-330, -125, 660, 250, HARDAL, 30) + kirp("yc", -310, -115, 620, 230, '<g transform="translate(0,-115)">' + "".join(
                  cark(f"y{j}", [(int(h) - 5 + k) % 10 for k in range(6)], (j - 1.5) * 140, 230, 210) for j, h in enumerate("1943")) + "</g>"), 540, 1055), 2, KIRMIZI, d("s2")),
        sahne("s3", C["s3"] - .15, C["s4"] + A, "".join(g(f"isik{j}", '<path d="M-14 0 L-150 -1500 L150 -1500 L14 0 Z" fill="#F7E7A8" opacity=".22"/>', x, 1500) for j, x in enumerate((230, 560, 880)))
              + "".join(daire(r.randint(20, 1060), r.randint(180, 900), r.choice((2, 3, 4)), "#DCE8EE") for _ in range(40))
              + '<path d="M0 1230 L90 1230 V1130 H130 V1230 L250 1180 V1230 L370 1180 V1230 H470 V1080 H520 V1230 L700 1180 V1230 L840 1180 V1260 H1080 V1920 H0 Z" fill="#0A1727"/>'
              + ucak("u1", 200, 820, .62, "#4E6C84") + ucak("u2", 820, 960, .5, "#3E5A72") + g("wwt", yazi("WORLD WAR", 0, 0, 190, KREM) + yazi("TWO", 0, 230, 250, HARDAL), 540, 440)
              + ucak("u3", 0, 1010, 1.25, "#7F9DB2"), 3, GECE),
        sahne("s4", C["s4"] - .26, C["s5"] + A, dik(0, 1130, 1080, 790, "#C9B08A") + dik(0, 1130, 1080, 18, "#A98F68") + dik(170, 360, 740, 790, "#A4553A") + dik(210, 430, 660, 110, MUREKKEP, 14)
              + yazi("BAKERY", 540, 516, 92, HARDAL, ek='letter-spacing="16"') + dik(210, 700, 420, 330, "#FBE7B5") + f'<g transform="translate(420,905) scale(.62)">{somun("v", 9, 44)}</g>'
              + dik(210, 1005, 420, 25, "#7A3E28") + kirp("kc", 210, 700, 420, 330, g("kepenk", kepenk, 210, 700)) + f'<rect x="200" y="690" width="440" height="350" fill="none" stroke="{MUREKKEP}" stroke-width="16"/>'
              + dik(690, 700, 170, 450, MUREKKEP, 10) + g("kapi", dik(0, 0, 150, 430, "#2B4A60", 8) + dik(24, 30, 102, 190, HARDAL, 6) + daire(128, 250, 9, HARDAL), 700, 710) + tente
              + g("tabela", f'<path d="M-150 0 L0 -70 L150 0" fill="none" stroke="{MUREKKEP}" stroke-width="10"/>' + dik(-215, 0, 430, 200, KREM, 18, f'stroke="{KIRMIZI}" stroke-width="14"')
                  + yazi("NO SLICED", 0, 86, 82, KIRMIZI) + yazi("BREAD", 0, 176, 82, KIRMIZI), 420, 790), 4, GOK),
        sahne("s5", C["s5"] - .05, C["s6"] + A, yazi("FLOUR PRICES", 540, 350, 160) + g("cuval", f'<path d="M-150 -210 Q-190 0 -180 230 Q-90 262 0 256 Q110 262 184 230 Q192 0 150 -210 Z" fill="{KREM}"/>'
              '<path d="M-150 -210 Q0 -170 150 -210 L176 -286 Q0 -240 -176 -286 Z" fill="#E4D3AE"/>' + dik(-156, -226, 312, 30, KIRMIZI, 14) + yazi("FLOUR", 0, 60, 120) + dik(-90, 96, 180, 8, MUREKKEP), 300, 880)
              + dik(520, 1130, 480, 14, MUREKKEP, 7) + dik(520, 560, 14, 584, MUREKKEP, 7) + g("ok", ok(), 580, 960) + g("agir", agirlik("BAN"), 880, 0), 5, HARDAL, d("s5", KABUK)),
        sahne("s6", C["s6"] - .2, C["s7"] + .35, g("mumA", yazi("WAX PAPER", 540, 400, 190, KREM) + g("serit", dik(0, 0, 520, 560, "#FFFDF3") + "".join(dik(0, 60 + k * 90, 520, 6, "#CFE3D8") for k in range(6)), 300, 640)
              + g("rulo", dik(-300, -85, 600, 170, "#F3EAD0", 30) + "".join(dik(-300, -60 + k * 40, 600, 5, "#D8CBA6") for k in range(4)) + daire(-330, 0, 46, KABUK2) + daire(330, 0, 46, KABUK2), 560, 640))
              + g("mumB", yazi("WHOLE", 540, 300, 120, KREM) + g("tam", somun("t", 7), 540, 520) + kagit("k0", 330, 520, 420) + yazi("SLICED", 540, 790, 120, HARDAL) + g("dlm", somun("q", 7), 540, 1000)
                  + kagit("k1", 250, 1000, 580) + kagit("k2", 235, 1000, 610) + kagit("k3", 220, 1000, 640) + g("taze", damga("FRESH", zemin="#FFFDF3", en=400, boy=150, punto=130), 540, 1000)), 6, YESIL, d("s6")),
        sahne("s7", C["s7"] - .05, C["s8"] + .1, isinlar("#B92A1F", 540, 760, 24, .13) + g("fur", yazi("FURIOUS", 0, 0, 300, KREM), 540, 520) + "".join(g(f"f{j}", yumruk(*q), x, y) for j, (x, y, q) in enumerate(
              ((130, 1010, ("#E8B48A", GECE)), (330, 930, ("#8A5A3C", HARDAL)), (540, 860, ("#F0C7A0", YESIL)), (750, 930, ("#B07A52", KREM)), (950, 1010, ("#E8B48A", MUREKKEP))))), 7, KIRMIZI),
        sahne("s8", C["s8"] - .02, C["s9"] + .1, yazi("SAVINGS", 540, 360, 190, KREM) + gosterge("dolu", 330, 430, 420, 700)
              + g("az", dik(-250, -86, 500, 150, KIRMIZI, 20) + yazi("NOT MUCH", 0, 32, 120, KREM), 540, 860), 8, MOR, d("s8")),
        sahne("s9", C["s9"] - .02, C["s10"] + A, g("tk9", dik(-340, -150, 680, 300, "#0B1B2D", 36, 'transform="translate(14,18)"') + dik(-340, -150, 680, 300, KREM, 36) + dik(-340, -150, 680, 54, KIRMIZI, 27)
              + kirp("hc", -330, -92, 660, 236, '<g transform="translate(0,-105)">' + cark("haf", HAFTALAR, 0, 240, 190) + "</g>"), 540, 400)
              + g("say", kirp("sc", -330, -230, 660, 440, '<g transform="translate(0,-205)">' + cark("onl", range(5), -115, 440, 440, HARDAL) + cark("bir", [k % 10 for k in range(50)], 115, 440, 440, HARDAL) + "</g>")
                  + yazi("DAYS", 0, 330, 120, KREM), 540, 800), 9, GECE, d("s9")),
        sahne("s10", C["s10"] - .05, son, isinlar("#F2BD55") + g("son1", yazi("BACK", 0, 0, 300, KIRMIZI) + yazi("ON SALE", 0, 205, 200), 540, 400) + '<g transform="translate(76,30) scale(.86)">'
              + "".join(g(f"p{j}", f'<g transform="scale(1.05)">{dilim()}</g>', x, 1100) for j, x in enumerate((420, 660)))
              + g("tost", dik(-330, -150, 660, 330, "#C9D2D6", 70) + dik(-330, -150, 660, 120, "#E4EAEC", 60) + dik(-250, -160, 230, 26, MUREKKEP, 13) + dik(20, -160, 230, 26, MUREKKEP, 13)
                  + dik(330, -40, 54, 34, MUREKKEP, 12, 'id="kol"') + dik(-300, 170, 90, 36, MUREKKEP, 12) + dik(210, 170, 90, 36, MUREKKEP, 12) + daire(230, 70, 30, KIRMIZI), 540, 1190) + "</g>"
              + konfeti("kf", (KABUK, EKMEK, KIRMIZI)), 10, HARDAL, d("s10", KABUK)),
    ]


def efektler(C):
    """(ad, an, ses, parametreler) — bkz. efekt.py"""
    L = [("vis", t - .06, .35, dict(sure=.09, alt=1500, ust=9000)) for t in (.12, .42, .7)] + [("gum", t, .55, dict(sure=.14, f=150)) for t in (.12, .42, .7)]
    L += [("gum", C["ban"] + .03, 1., dict(sure=.45, f=70)), ("vis", C["s2"] - .35, .4, {}), ("vis", C["s2"], .25, {})] + [("tik", C["yil"] - .28 + .02 * k * (1 + k * .18), .18, dict(f=1200)) for k in range(12)]
    L += [("vis", C["s3"] - .12, .4, {}), ("ugultu", C["s3"] - .1, .16, dict(sure=C["s4"] - C["s3"] + .4)), ("vis", C["s4"] - .4, .6, dict(sure=.6, alt=120, ust=1500))]
    L += [("tik", C["yasak"] - .1 + k * .03, .35, dict(sure=.04, f=420)) for k in range(8)] + [("gum", C["yasak"] + .14, .9, dict(sure=.3, f=95)), ("gum", C["sat"] + .2, .5, dict(sure=.2, f=170))]
    L += [("vis", C["s5"] - .42, .45, dict(sure=.45, alt=300, ust=3000)), ("gum", C["dus"] + .12, 1., dict(sure=.5, f=62)), ("vis", C["s6"] - .16, .35, {}), ("vis", C["s6b"] - .14, .3, {})]
    L += [("vis", t, .22, dict(sure=u, alt=2500, ust=11000)) for t, u in ((C["s6"] + .12, .75), (C["s6b"] + .3, .3), *((C["cok"] - .1 + i * .26, .28) for i in range(3)))] + [("gum", C["taze"] + .04, .6, dict(sure=.3, f=110))]
    L += [("gum", C["ofke"] + .04, .9, dict(sure=.4, f=75))] + [("gum", C["s7"] + .4 + i * .18, .25, dict(sure=.09, f=130)) for i in range(6)] + [("tik", C["az"] - .04, .5, dict(sure=.12, f=300))]
    L += [("tik", C["s9"] + .15 + (C["mart"] - C["s9"]) * k / 28, .16, dict(f=1500)) for k in range(28)] + [("zil", C["mart"] + .12, .16, dict(sure=.7, f=1175)), ("vis", C["s10"] - .2, .3, {})]
    return L + [("gum", C["s10"] + .32, .5, dict(sure=.12, f=200)), ("tik", C["s10"] + .42, .35, dict(sure=.05, f=700)), ("gum", C["geri"] - .05, .6, dict(sure=.12, f=220)), ("zil", C["geri"] + .02, .3, {})]
