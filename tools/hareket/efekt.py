"""Kodla üretilen ses efektleri (örnek ya da telifli dosya yok). Filmde SES listesi: (ad, an, ses, parametreler)."""
from __future__ import annotations

import numpy as np

SR = 48000
_R = np.random.default_rng(7)


def _zarf(sure, a=.002, k=6.0):
    t = np.arange(int(sure * SR)) / SR
    return t, np.minimum(t / a, 1) * np.exp(-k * t / sure)


def _suz(x, alt, ust):
    f, X = np.fft.rfftfreq(len(x), 1 / SR), np.fft.rfft(x)
    X[(f < alt) | (f > ust)] = 0
    return np.fft.irfft(X, len(x))


def gum(sure=.35, f=90):
    """Vuruş: damga, ağırlık, kapı. f küçüldükçe ağırlaşır."""
    t, e = _zarf(sure)
    return e * np.sin(2 * np.pi * (f * t + 40 * (1 - np.exp(-30 * t)) / 30)) + .35 * e * _suz(_R.normal(size=len(t)), 60, 900)


def tik(sure=.03, f=1800):
    """Sayaç, haneler, küçük düğme."""
    t, e = _zarf(sure, .0005, 7)
    return e * np.sin(2 * np.pi * f * t)


def vis(sure=.35, alt=400, ust=5000):
    """Savrulma; alt=2500, ust=11000 ile kâğıt hışırtısı."""
    n = int(sure * SR)
    return _suz(_R.normal(size=n), alt, ust) * np.sin(np.pi * np.arange(n) / n) ** 2


def zil(sure=1.1, f=1568):
    """Tost makinesi, doğru cevap, müjde."""
    t, e = _zarf(sure, .001, 5)
    return e * (np.sin(2 * np.pi * f * t) + .4 * np.sin(2 * np.pi * 2.76 * f * t) * np.exp(-9 * t))


def ugultu(sure=2.0, f=62):
    """Motor, uçak, kalabalık altı."""
    n = int(sure * SR)
    t = np.arange(n) / SR
    return _suz(np.sign(np.sin(2 * np.pi * f * t + 2 * np.sin(2 * np.pi * 3 * t))), 50, 420) * np.sin(np.pi * np.arange(n) / n)


HEPSI = {"gum": gum, "tik": tik, "vis": vis, "zil": zil, "ugultu": ugultu}


def iz(liste, sure):
    """[(ad, an, ses, {…}), …] → tek kanal efekt izi."""
    n = int(sure * SR)
    x = np.zeros(n)
    for ad, an, ses, *p in liste:
        s = HEPSI[ad](**(p[0] if p else {}))
        i = max(0, int(an * SR))
        s = s[:max(0, n - i)]
        x[i:i + len(s)] += ses * s
    return x
