"""2D gated-diode breakdown study (D-2026-12-26-6 investigation; result: NOT adopted).

Cross-section through the drain edge of an n+/p-well MOS drain. Abrupt n+ (1e20) whose
edge is a quarter circle of radius xj about the gate edge (x=0, y=0) -- the same
cylindrical edge the Sze-Gibbons BV assumes. Gate over x<0 at V_G (n+ poly), oxide tox,
no electrode over x>0 (spacer, Neumann). Nonlinear Poisson, Boltzmann carriers,
reverse-bias quasi-Fermi levels phi_n = V_D, phi_p = 0. Breakdown: the Okuto-Crowell
ionisation integral along field lines reaches 1.

GRADED=1 in the environment replaces the abrupt n+ with a Gaussian diffusion from the
implant window, metallurgical junction at the same distance xj.

usage: python gated_diode_2d.py NSUB XJ_um TOX_nm  [VG ...]   ('none' = no gate)
See README.md for the runs and why the result was not adopted.
"""
import math
import os
import sys
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
from scipy.interpolate import RegularGridInterpolator

Q, EPS0 = 1.602e-19, 8.854e-14
ESI, EOX = 11.7 * EPS0, 3.9 * EPS0
VT, NI = 0.025852, 1.0e10
ND = 1e20
GRADED = os.environ.get("GRADED") == "1"
OC = {"n": (0.426, 4.81e5), "p": (0.243, 6.53e5)}


def alpha(c, e):
    a, b = OC[c]
    e = np.maximum(e, 1.0)
    return a * e * np.exp(-(b / e) ** 2)


def graded(h0, L, r=1.08):
    pts, h, x = [0.0], h0, 0.0
    while x < L:
        x += h
        pts.append(x)
        h *= r
    return np.array(pts)


class Device:
    def __init__(self, na, xj, tox, gate=True):
        self.na, self.xj, self.tox, self.gate = na, xj, tox, gate
        W = math.sqrt(2 * ESI * 40 / (Q * na))          # depletion width at 40 V
        L = max(3 * W, 4 * xj)
        h0 = min(tox / 2, 2e-7)
        xr = graded(h0, L)
        self.x = np.concatenate([-xr[:0:-1], xr])         # gate edge at x = 0
        yo = np.linspace(-tox, 0, 4)                      # oxide, 3 cells
        self.y = np.concatenate([yo[:-1], graded(h0, L)])
        self.nx, self.ny = len(self.x), len(self.y)
        X, Y = np.meshgrid(self.x, self.y, indexing="ij")
        self.X, self.Y = X, Y
        self.si = Y >= 0
        nplus = (Y >= 0) & (((X > 0) & (Y < xj)) | (X * X + Y * Y < xj * xj))
        if GRADED:
            # Gaussian diffusion from the implant window {x >= 0, y = 0}; the
            # metallurgical junction lands at distance xj (same edge as the abrupt case).
            d = np.hypot(np.minimum(X, 0), Y)
            sig = xj / math.sqrt(2 * math.log(ND / na))
            self.dop = (ND * np.exp(-d * d / (2 * sig * sig)) - na) * self.si
        else:
            self.dop = np.where(nplus, ND, -na) * self.si      # net donors
        self.nplus = nplus
        self._assemble()

    def idx(self, i, j):
        return i * self.ny + j

    def _assemble(self):
        nx, ny, x, y = self.nx, self.ny, self.x, self.y
        N = nx * ny
        rows, cols, vals = [], [], []
        vol = np.zeros(N)            # Si control volume (for charge)
        diag = np.zeros(N)
        for i in range(nx - 1):
            hx = x[i + 1] - x[i]
            for j in range(ny - 1):
                hy = y[j + 1] - y[j]
                si = (y[j] >= 0)
                eps = ESI if si else EOX
                a, b = self.idx(i, j), self.idx(i + 1, j)
                c, d = self.idx(i, j + 1), self.idx(i + 1, j + 1)
                gx, gy = eps * (hy / 2) / hx, eps * (hx / 2) / hy
                for p, q, g in ((a, b, gx), (c, d, gx), (a, c, gy), (b, d, gy)):
                    rows += [p, q]
                    cols += [q, p]
                    vals += [g, g]
                    diag[p] -= g
                    diag[q] -= g
                if si:
                    for p in (a, b, c, d):
                        vol[p] += hx * hy / 4
        self.L = sp.csr_matrix((vals, (rows, cols)), shape=(N, N)) + sp.diags(diag)
        self.vol = vol

    def solve(self, vd, vg, psi0=None):
        N = self.nx * self.ny
        X, Y = self.X.ravel(), self.Y.ravel()
        dop = self.dop.ravel()
        fixed = np.zeros(N, bool)
        val = np.zeros(N)
        # bulk contact: bottom row
        bot = np.array([self.idx(i, self.ny - 1) for i in range(self.nx)])
        fixed[bot] = True
        val[bot] = -VT * math.log(self.na / NI)
        # drain contact: right column inside n+
        right = [self.idx(self.nx - 1, j) for j in range(self.ny)
                 if 0 <= self.y[j] < self.xj * 0.5]
        fixed[right] = True
        val[right] = vd + VT * math.log(ND / NI)
        if self.gate:
            top = [self.idx(i, 0) for i in range(self.nx) if self.x[i] <= 0]
            fixed[top] = True
            val[top] = vg + VT * math.log(ND / NI)   # n+ poly
        psi = psi0.copy() if psi0 is not None else np.where(
            dop > 0, vd + VT * np.log(ND / NI), -VT * math.log(self.na / NI))
        psi[fixed] = val[fixed]
        free = ~fixed
        Lf = self.L[free][:, free]
        Lb = self.L[free][:, fixed]
        for it in range(200):
            n = NI * np.exp(np.clip((psi - vd) / VT, -700, 700))
            p = NI * np.exp(np.clip(-psi / VT, -700, 700))
            rho = Q * (p - n + dop) * self.vol
            F = (self.L @ psi + rho)[free]
            drho = -Q * (n + p) / VT * self.vol
            J = Lf + sp.diags(drho[free])
            dpsi = spl.spsolve(J.tocsc(), -F)
            # log damping in units of VT
            dpsi = np.sign(dpsi) * VT * np.log1p(np.abs(dpsi) / VT)
            psi[free] += dpsi
            if np.max(np.abs(dpsi)) < 1e-6:
                return psi
        raise RuntimeError("no convergence at vd=%g" % vd)

    def ionization(self, psi):
        P = psi.reshape(self.nx, self.ny)
        Ex = -np.gradient(P, self.x, axis=0)
        Ey = -np.gradient(P, self.y, axis=1)
        Em = np.hypot(Ex, Ey) * self.si
        fx = RegularGridInterpolator((self.x, self.y), Ex, bounds_error=False, fill_value=0)
        fy = RegularGridInterpolator((self.x, self.y), Ey, bounds_error=False, fill_value=0)
        # start points: the 40 highest-field silicon nodes
        order = np.argsort(Em.ravel())[::-1][:40]
        best = 0.0
        hmin = min(np.diff(self.x).min(), np.diff(self.y[self.y >= 0]).min())
        for k in order:
            i, j = divmod(k, self.ny)
            p0 = np.array([self.x[i], self.y[j]])
            seg = []
            for sgn in (+1, -1):            # along E, then against E
                pts, p = [], p0.copy()
                for _ in range(20000):
                    e = np.array([fx(p)[0], fy(p)[0]])
                    em = np.hypot(*e)
                    if em < 2e3 or p[1] < 0:
                        break
                    step = max(hmin, 0.02 * min(abs(p[0]) + abs(p[1]), 1e-4) + hmin)
                    mid = p + sgn * 0.5 * step * e / em
                    e2 = np.array([fx(mid)[0], fy(mid)[0]])
                    p = p + sgn * step * e2 / max(np.hypot(*e2), 1e-30)
                    pts.append((p.copy(), em))
                seg.append(pts)
            # order from n side (against E, high potential) to p side (along E)
            path = [q for q in reversed(seg[1])] + [(p0, 0)] + seg[0]
            xy = np.array([q[0] for q in path])
            if len(xy) < 3:
                continue
            ds = np.hypot(*np.diff(xy, axis=0).T)
            mid = 0.5 * (xy[1:] + xy[:-1])
            e = np.hypot(fx(mid), fy(mid))
            an, ap = alpha("n", e), alpha("p", e)
            acc = np.concatenate([[0], np.cumsum((ap - an) * ds)[:-1]])
            val = np.sum(ap * np.exp(-acc) * ds)
            best = max(best, val)
        return best, Em.max()


def bv(dev, vg, vmax=60):
    psi, v, last = None, 0.5, (0.0, 0.0)
    vs = list(np.arange(0.5, 6, 0.5)) + list(np.arange(6, vmax, 0.25))
    for v in vs:
        psi = dev.solve(v, vg, psi)
        I, em = dev.ionization(psi)
        if I >= 1:
            v0, i0 = last
            if i0 > 0:   # log-linear interpolation
                return v0 + (v - v0) * (math.log(1) - math.log(i0)) / (math.log(I) - math.log(i0)), em
            return v, em
        last = (v, I)
    return float("nan"), em


if __name__ == "__main__":
    na, xj, tox = float(sys.argv[1]), float(sys.argv[2]) * 1e-4, float(sys.argv[3]) * 1e-7
    for g in sys.argv[4:]:
        dev = Device(na, xj, tox, gate=(g != "none"))
        b, em = bv(dev, 0.0 if g == "none" else float(g))
        print("NA=%.3g xj=%.3gum tox=%.3gnm VG=%s  BV=%.2f V  Emax=%.3g V/cm  grid %dx%d"
              % (na, xj * 1e4, tox * 1e7, g, b, em, dev.nx, dev.ny), flush=True)
