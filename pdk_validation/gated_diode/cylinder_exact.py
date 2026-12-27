"""Exact cylindrical-junction BV (depletion approximation, radius xj) from the
Okuto-Crowell ionisation integral: the reference the 2D solver must reproduce with its
gate removed. See README.md."""
import math, numpy as np
q=1.602e-19; eps=11.7*8.854e-14
OC={'n':(0.426,4.81e5),'p':(0.243,6.53e5)}
al=lambda c,E: OC[c][0]*E*np.exp(-(OC[c][1]/np.maximum(E,1))**2)
def integ(N,rj,rd,n=4000):
    r=np.linspace(rj,rd,n); E=q*N/(2*eps)*(rd*rd-r*r)/r
    V=np.trapezoid(E,r); dr=r[1]-r[0]
    ap,an=al('p',E),al('n',E)
    acc=np.concatenate([[0],np.cumsum((ap-an)[:-1]*dr)])
    return np.sum(ap*np.exp(-acc))*dr, V
def bv(N,rj):
    lo,hi=rj*1.0001,rj+1e-3
    for _ in range(80):
        m=0.5*(lo+hi); I,V=integ(N,rj,m)
        lo,hi=(m,hi) if I<1 else (lo,m)
    return integ(N,rj,lo)[1]
for N,xj in [(2.8e16,0.26e-4),(5.5e16,0.14e-4),(2e16,0.5e-4)]:
    print(N,xj, 'cyl OC exact %.2f'%bv(N,xj), 'plane-ish %.2f'%bv(N,1e-2))
