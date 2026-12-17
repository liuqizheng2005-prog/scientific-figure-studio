"""Deterministic optical test pattern. No experimental data or biological claims."""
from pathlib import Path
import numpy as np
from PIL import Image

root = Path(__file__).parent
rng = np.random.default_rng(42)
y, x = np.mgrid[0:780, 0:1440]
light = 10 + 7*np.cos(x/300+y/200)**2 + 6*np.sin(x/134-y/332)**2
light += rng.normal(0, 3, light.shape)+rng.normal(0, 1.25, (1,1440))
def band(cx, cy, power, width=54, spread=8):
    dx = (x-cx)/width
    dy = (y-cy+4*dx**2+1.5*np.sin(x/20))/spread
    return power*np.exp(-dx**10*.64)*(np.exp(-dy**2*.6)+.28*np.exp(-dy**2*.04))
for i, cx in enumerate(range(80,1440,160)):
    light += 6*np.exp(-((x-cx)/56)**8)*np.exp(-y/540)
    light -= 9*np.exp(-((x-cx)/52)**10 - ((y-34)/12)**8)
    if not i:
        for j,cy in enumerate([79,122,174,242,328,430,559,704]):
            light += band(cx,cy,[114,132,152,110,190,129,170,126][j],48,6.3)
    else:
        for cy,power in [[(426,164)],[(428,190)],[(430,143),(630,45)],[(279,185)],[(278,156)],[(280,170)],[],[(425,172)]][i-1]:
            light += band(cx,cy,power,54,9)
            light += band(cx,cy-8,12,61,32)
rgb = np.clip(light[:,:,None]*[.86,1.04,1.08] + [0,2,6],0,255)
Image.fromarray(rgb.astype('uint8')).save(root/'simulated.png')
