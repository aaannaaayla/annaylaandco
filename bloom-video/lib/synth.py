"""Small numpy synth: plucked nylon guitar, glockenspiel, soft piano, bass, shaker, reverb.
Everything is made from scratch for each piece; there are no stock tracks or samples."""
import numpy as np

SR = 48000


def t_axis(dur):
    return np.arange(int(dur * SR)) / SR


def fft_filter(x, fn):
    """Filter by multiplying the spectrum with fn(freqs) (zero-phase)."""
    n = len(x)
    X = np.fft.rfft(x, n)
    f = np.fft.rfftfreq(n, 1 / SR)
    return np.fft.irfft(X * fn(f), n)


def lowpass(x, fc, order=2):
    return fft_filter(x, lambda f: 1 / np.sqrt(1 + (f / fc) ** (2 * order)))


def highpass(x, fc, order=2):
    return fft_filter(x, lambda f: 1 / np.sqrt(1 + (fc / np.maximum(f, 1e-3)) ** (2 * order)))


def bandpass(x, lo, hi):
    return highpass(lowpass(x, hi), lo)


def env_ad(n, attack, decay_rate):
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-decay_rate * t)


def midi(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def nylon(freq, dur=2.6, vel=.8, bright=.55, rng=None):
    """Plucked nylon string: harmonics that die faster the higher they are, slight stiffness, a soft thumb attack."""
    rng = rng or np.random.default_rng(0)
    t = t_axis(dur)
    out = np.zeros_like(t)
    nh = int(min(28, 9000 / freq))
    pos = .17 + rng.uniform(-.02, .02)  # where the string is plucked
    for h in range(1, nh + 1):
        f = freq * h * np.sqrt(1 + .00012 * h * h)
        amp = (bright ** (h - 1)) / h ** .6 * abs(np.sin(np.pi * h * pos)) + 1e-4
        dec = (.9 + .55 * h) * (freq / 200) ** .35
        out += amp * np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) * np.exp(-dec * t)
    n_att = int(.004 * SR)
    out[:n_att] *= np.linspace(0, 1, n_att)
    thump = lowpass(rng.standard_normal(int(.03 * SR)), 900) * np.exp(-np.arange(int(.03 * SR)) / SR * 140)
    out[:len(thump)] += thump * .15
    return vel * out / (np.max(np.abs(out)) + 1e-9)


def glock(freq, dur=2.0, vel=.6, rng=None):
    rng = rng or np.random.default_rng(1)
    t = t_axis(dur)
    out = np.zeros_like(t)
    for ratio, amp, dec in ((1, 1, 2.4), (2.76, .32, 7), (5.40, .12, 14), (8.93, .05, 24)):
        out += amp * np.sin(2 * np.pi * freq * ratio * t + rng.uniform(0, 6.28)) * np.exp(-dec * t)
    n_att = int(.002 * SR)
    out[:n_att] *= np.linspace(0, 1, n_att)
    return vel * out / (np.max(np.abs(out)) + 1e-9)


def piano(freq, dur=3.0, vel=.6, rng=None):
    rng = rng or np.random.default_rng(2)
    t = t_axis(dur)
    out = np.zeros_like(t)
    for h in range(1, int(min(16, 7000 / freq)) + 1):
        f = freq * h * np.sqrt(1 + .0004 * h * h)
        amp = 1 / h ** 1.3
        dec = .55 + .45 * h
        for det in (-.0009, .0009):  # two strings, slightly apart
            out += amp * np.sin(2 * np.pi * f * (1 + det) * t + rng.uniform(0, 6.28)) * np.exp(-dec * t)
    n_att = int(.006 * SR)
    out[:n_att] *= np.linspace(0, 1, n_att)
    return vel * out / (np.max(np.abs(out)) + 1e-9)


def bass(freq, dur=1.6, vel=.7, rng=None):
    t = t_axis(dur)
    out = np.sin(2 * np.pi * freq * t) + .35 * np.sin(4 * np.pi * freq * t) + .12 * np.sin(6 * np.pi * freq * t)
    out *= env_ad(len(t), .008, 2.2)
    return vel * out / (np.max(np.abs(out)) + 1e-9)


def shaker(vel=.3, rng=None):
    rng = rng or np.random.default_rng(3)
    n = int(.09 * SR)
    x = highpass(rng.standard_normal(n), 5000, 3)
    tt = np.arange(n) / SR
    x *= np.clip(tt / .012, 0, 1) * np.exp(-tt * 45)
    return vel * x / (np.max(np.abs(x)) + 1e-9)


def reverb(x, size=1.6, wet=.18, seed=7):
    """Convolution with a soft exponentially decaying noise tail (a small warm room)."""
    rng = np.random.default_rng(seed)
    n = int(size * SR)
    tt = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-tt / (size / 6.5))
    ir = lowpass(ir, 4200)
    ir[: int(.012 * SR)] = 0  # pre-delay
    ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
    L = len(x) + n
    size_fft = 1 << (L - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, size_fft) * np.fft.rfft(ir, size_fft), size_fft)[: len(x)]
    return (1 - wet) * x + wet * y * 1.4


def place(buf, sig, t, gain=1.0):
    i = int(t * SR)
    if i >= len(buf) or i + len(sig) <= 0:
        return
    s0 = max(0, -i)
    j = min(len(buf), i + len(sig))
    buf[max(i, 0):j] += gain * sig[s0: s0 + (j - max(i, 0))]
