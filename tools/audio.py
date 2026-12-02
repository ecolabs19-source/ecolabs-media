import numpy as np
from scipy.signal import butter, sosfilt
from scipy.io import wavfile

SR = 44100; DUR = 48.2; N = int(SR*DUR)
rng = np.random.default_rng(7)
def t_(d): return np.arange(int(SR*d))/SR
def bp(x, lo, hi): return sosfilt(butter(2, [lo, hi], 'band', fs=SR, output='sos'), x)
def lp(x, f): return sosfilt(butter(2, f, 'low', fs=SR, output='sos'), x)
def hp(x, f): return sosfilt(butter(2, f, 'high', fs=SR, output='sos'), x)
def add(buf, x, at, g=1.0):
    i = int(at*SR)
    if i >= len(buf): return
    j = min(len(buf), i+len(x)); buf[i:j] += g*x[:j-i]
def nf(n): return 440*2**((n-69)/12)

# ---------------- music ----------------
BPM = 96; beat = 60/BPM; bar = 4*beat
CH = [(57, [57, 60, 64]), (53, [53, 57, 60]), (48, [55, 60, 64]), (55, [55, 59, 62])]  # Am F C G
mus = np.zeros(N); drums = np.zeros(N)
nbars = int(DUR/bar) + 1
for b in range(nbars):
    t0 = b*bar; root, notes = CH[b % 4]
    # pad
    d = bar + .6; tt = t_(d)
    env = np.minimum(1, tt/.5) * np.minimum(1, np.maximum(0, (d - tt)/.6))
    pad = sum(np.sin(2*np.pi*nf(n+12)*tt*(1+det)) for n in notes for det in (-.003, .003))
    add(mus, lp(pad, 1800)*env, t0, .045)
    # bass (root, beats 1 & 3)
    for k in (0, 2):
        tt = t_(beat*1.8); e = np.exp(-tt*2.2)*np.minimum(1, tt/.01)
        add(mus, (np.sin(2*np.pi*nf(root-12)*tt) + .3*np.sin(2*np.pi*nf(root)*tt))*e, t0 + k*beat, .16)
    # arp eighths
    seq = [notes[0]+12, notes[1]+12, notes[2]+12, notes[1]+24, notes[2]+12, notes[1]+12, notes[0]+24, notes[2]+12]
    for k, n in enumerate(seq):
        tt = t_(.45); e = np.exp(-tt*9)*np.minimum(1, tt/.004)
        add(mus, (np.sin(2*np.pi*nf(n)*tt) + .25*np.sin(4*np.pi*nf(n)*tt))*e, t0 + k*beat/2, .06)
    # drums (stop for outro)
    if t0 < 44.0:
        for k in (0, 2):
            tt = t_(.35); f = 45 + 70*np.exp(-tt*28)
            add(drums, np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-tt*9), t0 + k*beat, .5)
        for k in range(4):
            tt = t_(.06); add(drums, hp(rng.standard_normal(len(tt)), 7000)*np.exp(-tt*70), t0 + k*beat + beat/2, .12)
        for k in (1, 3):
            tt = t_(.18); add(drums, bp(rng.standard_normal(len(tt)), 900, 4000)*np.exp(-tt*25), t0 + k*beat, .16)
mus += drums
fade = np.ones(N); fs = int(46.3*SR); fade[fs:] = np.linspace(1, 0, N - fs)
mus *= fade; mus *= np.minimum(1, np.arange(N)/(SR*.3))

# ---------------- sfx ----------------
sfx = np.zeros(N)
def whoosh(d=.45, lo=(300, 1200), hi=(2500, 7000)):
    tt = t_(d); n = rng.standard_normal(len(tt))
    a = bp(n, *lo); b = bp(n, *hi); m = tt/d
    env = np.sin(np.pi*m)**2
    return (a*(1-m) + b*m)*env
def pop(f0=700, f1=280, d=.09):
    tt = t_(d); f = f1 + (f0-f1)*np.exp(-tt*45)
    return np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-tt*35)
def impact(d=.9):
    tt = t_(d); f = 38 + 70*np.exp(-tt*14)
    s = np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-tt*4.5)
    return s + .5*lp(rng.standard_normal(len(tt)), 1200)*np.exp(-tt*16)
def riser(d):
    tt = t_(d); m = tt/d; f = 220 + 700*m**2
    s = .5*np.sin(2*np.pi*np.cumsum(f)/SR) + bp(rng.standard_normal(len(tt)), 1500, 6000)*.8
    return s*m**2*np.minimum(1, (d-tt)/.03)
def ding(fr=1318.5, d=1.0):
    tt = t_(d); return (np.sin(2*np.pi*fr*tt) + .35*np.sin(2*np.pi*fr*2.01*tt) + .15*np.sin(2*np.pi*fr*3*tt))*np.exp(-tt*5)*np.minimum(1, tt/.003)
def tick():
    tt = t_(.025); return np.sin(2*np.pi*2400*tt)*np.exp(-tt*200)
def stamp():
    tt = t_(.4); return impact(.4)*.7 + bp(rng.standard_normal(len(tt)), 200, 1500)*np.exp(-tt*22)

for at, d in ((6.05, .6), (12.95, .8), (23.65, .7), (31.45, .7), (40.95, .6)): add(sfx, whoosh(d + .15), at - .05, .6)
add(sfx, whoosh(.35), 0.05, .4)
add(sfx, impact(), 1.3, .9)
add(sfx, whoosh(.4), 3.1, .35)
add(sfx, pop(), 5.55, .5)
add(sfx, pop(560, 240), 7.4, .55)
add(sfx, riser(3.0), 9.3, .28)
add(sfx, pop(), 14.7, .45); add(sfx, pop(820, 330), 15.5, .45)
add(sfx, riser(1.4), 17.1, .25)
add(sfx, whoosh(.35, (200, 800), (900, 3000)), 20.8, .45)
add(sfx, riser(1.3), 21.85, .3); add(sfx, impact(.7), 23.1, .6)
add(sfx, pop(), 25.0, .4); add(sfx, pop(640, 250), 26.4, .4)
for k in range(14): add(sfx, tick(), 26.6 + 1.6*(k/14)**.7, .35)
add(sfx, whoosh(.5), 29.4, .45); add(sfx, stamp(), 30.45, .8)
add(sfx, impact(), 31.9, .85)
add(sfx, whoosh(.35), 33.3, .4); add(sfx, ding(1318.5), 35.05, .3)
add(sfx, whoosh(.35), 36.7, .4); add(sfx, riser(2.6)*.6, 37.6, .3)
add(sfx, ding(1046.5), 41.6, .3); add(sfx, ding(1318.5), 42.85, .3)
add(sfx, ding(1318.5, 1.6), 44.25, .25); add(sfx, ding(1760, 1.8), 44.45, .22)

for name, x in (('music', mus), ('sfx', sfx)):
    x = x/ max(1e-9, np.abs(x).max())*.9
    wavfile.write(f'{name}.wav', SR, (x*32767).astype(np.int16))
print('ok')
