"""OmniFacts Manim şablonu: dikey 1080x1920 karşılaştırma sahnesi (LaTeX gerekmez).

Kullanım:  manim -qh --disable_caching tools/manim/ornek.py Karsilastirma -o ornek.mp4
Sessiz video üretir; anlatım, altyazı, filigran ve bitiş kartı "build": "external" yolunda eklenir.
Sayı/sayaç LaTeX'siz: DecimalNumber/Integer/MathTex yerine ValueTracker + Text.
"""
from manim import (BLUE, DOWN, RED, UP, Circle, GrowFromCenter, Scene, Text, ValueTracker, Write, always_redraw,
                   config)

config.pixel_width, config.pixel_height, config.frame_rate = 1080, 1920, 30
config.frame_width, config.frame_height = 9, 16   # dikey: 9x16 birim


class Karsilastirma(Scene):
    def construct(self):
        baslik = Text("Earth vs Mars", font_size=60).to_edge(UP)
        dunya = Circle(1.6, color=BLUE, fill_opacity=.8).shift(UP * 2)
        mars = Circle(0.85, color=RED, fill_opacity=.8).shift(DOWN * 2)
        oran = ValueTracker(0)
        etiket = always_redraw(lambda: Text(f"{int(oran.get_value())}% of Earth's width", font_size=40)
                               .next_to(mars, DOWN))
        self.play(Write(baslik), GrowFromCenter(dunya), GrowFromCenter(mars))
        self.add(etiket)
        self.play(oran.animate.set_value(53), run_time=1.5)   # Mars çapı ≈ Dünya'nın %53'ü (NASA)
        self.wait(.5)
