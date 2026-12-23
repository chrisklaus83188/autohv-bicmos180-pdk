"""
mirror_lib.py -- deck builders + ngspice runner for the PMOS current-mirror
characterization study (AutoHV BiCMOS180, 5 V domain / PMOS5V0).

Topologies (all PMOS5V0, source=Vdd, bulk=Vdd so V_SB=0):
  MIR_S  : simple mirror  (diode input device + output device on shared gate)
  MIR_CS : standard cascode (cascode gate from a diode-connected stack)
  MIR_CW : wide-swing cascode (cascode gate from an ideal Vdd-referenced source;
           one self-biased variant built separately for cross-check)

Controlled-comparison rule (brief 2): input diode device and output device are
IDENTICAL across MIR_S / MIR_CS / MIR_CW; the cascode adds a series device sized
the same as the output device. Only the cascode device differs.

I_in is an ideal forced current source (instrument). No resistors anywhere.
"""
import os, shutil, subprocess, tempfile, re
from pathlib import Path
import numpy as np

# Repo-relative paths (portability fix, v2.1-circuits Phase D). mirror_lib.py lives at
# <root>/circuits/current_mirror_char/. The .include stamped into every generated deck is
# a RELATIVE path: decks live in netlists/ or raw/ (both three levels below the repo root),
# and ngspice resolves .include relative to the deck file's own directory, so the 65 netlists
# are now portable across machines without edit. Was a hardcoded third-party home directory.
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))       # -> repo root (for local file reads only)
LIB  = "../../../autohv_bicmos180_case.lib"          # relative .include (from netlists/ or raw/)
NETLISTS = os.path.join(HERE, "netlists")

MODEL_TAG = "v3.0-stats"        # model tag of the regenerated results (was v2-grounded until Phase 7)


def _find_ngspice():
    cand = os.environ.get("NGSPICE_BIN")
    if cand and Path(cand).exists():
        return cand
    for name in ("ngspice_con", "ngspice_con.exe", "ngspice"):
        p = shutil.which(name)
        if p:
            return p
    for p in (r"C:\Program Files\Qucs-S-25.2.0-win64\bin\ngspice_con.exe",
              r"C:\Spice64\bin\ngspice_con.exe"):
        if Path(p).exists():
            return p
    return "ngspice"


NGSPICE = _find_ngspice()
_NGVER = None


def ngspice_version():
    global _NGVER
    if _NGVER:
        return _NGVER
    _NGVER = "unknown"
    try:
        out = subprocess.run([NGSPICE, "--version"], capture_output=True, text=True,
                             timeout=30).stdout
        m = re.search(r"ngspice-?\s*[\d.]+", out, re.IGNORECASE)
        if m:
            _NGVER = m.group(0).replace(" ", "")
    except Exception:
        pass
    return _NGVER
RAW  = os.path.join(HERE, "raw")
for d in (NETLISTS, RAW):
    os.makedirs(d, exist_ok=True)


# ---------------------------------------------------------------------------
# device-instance emitter.  geometry goes in the deck, never in a script param.
# ---------------------------------------------------------------------------
def _dev(name, d, g, s, b, W, L, M, z=None):
    """One mirror device, with the deterministic mismatch knob passed EXPLICITLY.

    It has to be on the instance. A subckt parameter default shadows a same-named
    top-level .param in ngspice, so the `.param Z_VT=<n>` this file used to write in
    the header never reached the device: measured on the pre-Phase-3 wrapper, an instance
    without the parameter read delvto = 0.0000000000 while the same instance carrying
    Z_VT=3 read 1.2643069248e-02. Every mirror run labelled with a non-zero mm_sigma
    was therefore measuring the TYPICAL device.

    The knob is now DIFFERENTIAL (ruled 2026-10-16, done in Phase 7): build_core(diff=True)
    gives the reference device Z_VT={MMS} and the output device Z_VT={-MMS}; every other
    device, and every device when diff=False, carries no Z_VT (its default 0). A common-mode
    shift moves both halves of a ratio together and measured 0.04 % on the gain, so it was
    not a mismatch corner. Monte Carlo decks must carry no Z_VT at all: tools/mc_driver.py
    binds each instance's own draw.
    """
    knob = "" if z is None else f" Z_VT={{{z}}}"
    return f"X{name} {d} {g} {s} {b} PMOS5V0 W={W:.6g} L={L:.6g} M={int(M)}{knob}"


def build_core(topo, geom, node_out="nout", diff=False):
    """Return (lines, out_node) for the mirror core.  geom is a dict with
    Win,Lin,Min (input diode device), Wout,Lout,Mout (output device),
    Wc,Lc,Mc (cascode device, MIR_CS/CW only), and for MIR_CW: vbias (V below Vdd
    for the cascode gate).  diff=True puts the differential Z_VT knob (+MMS on the
    reference device "in", -MMS on the output device "out"); cascodes carry none."""
    L = []

    def dev(name, *a):
        z = {"in": "MMS", "out": "-MMS"}.get(name) if diff else None
        return _dev(name, *a, z=z)
    if topo == "MIR_S":
        L.append(dev("in",  "nin", "nin", "vdd", "vdd",
                      geom["Win"], geom["Lin"], geom["Min"]))
        L.append(dev("out", node_out, "nin", "vdd", "vdd",
                      geom["Wout"], geom["Lout"], geom["Mout"]))
    elif topo == "MIR_CS":
        # input diode stack: vdd -> n1 (top diode) -> n2 (cascode diode) -> Iin
        L.append(dev("in",   "n1", "n1", "vdd", "vdd",
                      geom["Win"], geom["Lin"], geom["Min"]))
        L.append(dev("incs", "n2", "n2", "n1",  "vdd",
                      geom["Wc"], geom["Lc"], geom["Mc"]))
        # output stack: vdd -> n3 (top, gate=n1) -> nout (cascode, gate=n2)
        L.append(dev("out",  "n3", "n1", "vdd", "vdd",
                      geom["Wout"], geom["Lout"], geom["Mout"]))
        L.append(dev("outcs", node_out, "n2", "n3", "vdd",
                      geom["Wc"], geom["Lc"], geom["Mc"]))
    elif topo == "MIR_CW":
        # high-swing (Sooch) cascode.  Mirror gate 'ng' is taken at the TOP of the
        # input stack (= Iin node = drain of input cascode); each top device's own
        # drain (nA / nB) is a separate internal node held at ~Vov below Vdd by the
        # cascode, so BOTH top devices sit at V_SD = V_ov (input matches output).
        #   input top  Xin  : S=vdd  G=ng  D=nA
        #   input casc Xincw : S=nA   G=ncw D=ng   (Iin sinks from ng)
        L.append(dev("in",   "nA", "ng", "vdd", "vdd",
                      geom["Win"], geom["Lin"], geom["Min"]))
        L.append(dev("incw", "ng", "ncw", "nA", "vdd",
                      geom["Wc"], geom["Lc"], geom["Mc"]))
        # ideal wide-swing bias: ncw = vdd - vbias
        L.append(f"Vbcw vdd ncw {geom['vbias']:.6g}")
        #   output top  Xout  : S=vdd G=ng  D=nB
        #   output casc Xoutcw: S=nB  G=ncw D=nout
        L.append(dev("out",  "nB", "ng", "vdd", "vdd",
                      geom["Wout"], geom["Lout"], geom["Mout"]))
        L.append(dev("outcw", node_out, "ncw", "nB", "vdd",
                      geom["Wc"], geom["Lc"], geom["Mc"]))
    elif topo == "MIR_CW_SB":
        # self-biased high-swing: ncw generated by a W/4 diode branch carrying a
        # copy of Iin.  A quarter-width device has ~2x the overdrive, so its VSG =
        # Vth + 2*Vov, placing ncw = vdd-(Vth+2Vov) = vdd-(VSG+Vov): the exact
        # wide-swing bias, with no ideal source.
        L.append(dev("in",   "nA", "ng", "vdd", "vdd",
                      geom["Win"], geom["Lin"], geom["Min"]))
        L.append(dev("incw", "ng", "ncw", "nA", "vdd",
                      geom["Wc"], geom["Lc"], geom["Mc"]))
        L.append(f"Ibias ncw 0 {geom['Iin']:.9g}")
        L.append(dev("bias", "ncw", "ncw", "vdd", "vdd",
                      geom["Wc"]/4.0, geom["Lc"], geom["Mc"]))
        L.append(dev("out",  "nB", "ng", "vdd", "vdd",
                      geom["Wout"], geom["Lout"], geom["Mout"]))
        L.append(dev("outcw", node_out, "ncw", "nB", "vdd",
                      geom["Wc"], geom["Lc"], geom["Mc"]))
    else:
        raise ValueError(topo)
    return L, node_out


def _header(title, case, mm, temp, mm_sigma=0):
    return [
        f".title {title}",
        f'.include "{LIB}"',
        f".param case={case} MM_ON={mm} MMS={mm_sigma}",
        f".options temp={temp}",
    ]


def deck_dc(title, topo, geom, Iin, Vdd, vstart, vstop, vstep,
            case=0, mm=0, temp=27, mm_sigma=0, outfile=None):
    """A .dc sweep of V_out.  Writes wrdata <outfile> with columns (Vout, Iout)."""
    lines = _header(title, case, mm, temp, mm_sigma)
    lines += [f"Vdd vdd 0 {Vdd:.6g}", f"Iin nin_or 0 {Iin:.9g}"]
    core, outn = build_core(topo, geom, node_out="nout")
    # wire the ideal input current sink to the mirror input node.  MIR_S uses
    # node 'nin'; cascodes sink from 'n2'.  Rename via a 0-ohm-free alias:
    sink = {"MIR_S":"nin","MIR_CS":"n2","MIR_CW":"ng","MIR_CW_SB":"ng"}[topo]
    lines = [l.replace("nin_or", sink) for l in lines]
    lines += core
    lines.append(f"Vout {outn} 0 0")
    if outfile is None:
        outfile = os.path.join(RAW, "dc.dat")
    # ngspice `wrdata` splits its filename on whitespace, and the repo path contains
    # spaces ("BiCMOS Process - Automotive"), so an absolute path silently breaks. run()
    # uses cwd=RAW, so emit only the BASENAME (no spaces) here; readers use the absolute
    # `outfile`. All callers place outfile inside RAW, so the basename lands there.
    wr_name = os.path.basename(outfile)
    lines += [
        ".control",
        f"dc Vout {vstart:.6g} {vstop:.6g} {vstep:.6g}",
        f"wrdata {wr_name} i(Vout)",   # i(Vout)>0 = current delivered into the load
        ".endc",
        ".end",
    ]
    return "\n".join(lines) + "\n", outfile


def deck_mc(title, topo, geom, Iin, Vdd, vstep=0.1, diff=False, mms=0.0):
    """A .dc sweep of V_out whose metrics are .meas cards, for tools/mc_driver.py
    --analysis dc (and, with diff=True, the deterministic differential pair).

    i_mid   = I_out at V_out = Vdd/2 (analysis.band_metrics "I_at_vddhalf").
    lam_eff = analysis.band_metrics "lambda_eff" REPRODUCED EXACTLY: the least-squares
              slope of the sweep points in [0, min(VBAND, Vdd-1)] divided by their mean,
              as FIND points ib00.. plus a param= measure (the driver turns param= into
              a control-mode `let`). Checked: driver 0.0191421 vs polyfit 0.0191429 on
              B_10u MIR_S."""
    from analysis import VBAND
    lines = _header(title, 0, 0, 27, mms)
    lines += [f"Vdd vdd 0 {Vdd:.6g}", f"Iin nin_or 0 {Iin:.9g}"]
    core, outn = build_core(topo, geom, node_out="nout", diff=diff)
    sink = {"MIR_S":"nin","MIR_CS":"n2","MIR_CW":"ng","MIR_CW_SB":"ng"}[topo]
    lines = [l.replace("nin_or", sink) for l in lines]
    lines += core
    lines.append(f"Vout {outn} 0 0")
    hi = min(VBAND, Vdd - 1.0)
    npts = int(round(hi / vstep)) + 1
    vs = [k * vstep for k in range(npts)]
    vbar = sum(vs) / npts
    sxx = sum((v - vbar) ** 2 for v in vs)
    lines.append(f".dc Vout 0 {Vdd:.6g} {vstep:.6g}")
    lines.append(f".meas dc i_mid FIND i(Vout) AT={Vdd/2:.6g}")
    for k, v in enumerate(vs):
        lines.append(f".meas dc ib{k:02d} FIND i(Vout) AT={v:.6g}")
    num = " + ".join(f"({v - vbar:.12g})*ib{k:02d}" for k, v in enumerate(vs)
                     if abs(v - vbar) > 1e-12)
    den = " + ".join(f"ib{k:02d}" for k in range(npts))
    lines.append(f".meas dc lam_eff param='-(({num})/{sxx:.12g})/(({den})/{npts})'")
    lines.append(".end")
    return "\n".join(lines) + "\n"


def deck_op(title, topo, geom, Iin, Vdd, vout, case=0, mm=0, temp=27):
    """A single .op with V_out clamped; prints device operating point of the
    output device (and input diode device)."""
    lines = _header(title, case, mm, temp)
    lines += [f"Vdd vdd 0 {Vdd:.6g}", f"Iin nin_or 0 {Iin:.9g}"]
    core, outn = build_core(topo, geom, node_out="nout")
    sink = {"MIR_S":"nin","MIR_CS":"n2","MIR_CW":"ng","MIR_CW_SB":"ng"}[topo]
    lines = [l.replace("nin_or", sink) for l in lines]
    lines += core
    lines.append(f"Vout {outn} 0 {vout:.6g}")
    # device handles
    outdev = "xout.m0"
    indev  = "xin.m0"
    probes = ["vth", "vdsat", "gm", "gds", "id", "gmbs", "vgs", "vds"]
    lines += [".control", "op"]
    for h in (indev, outdev):
        for p in probes:
            lines.append(f"print @m.{h}[{p}]")
    lines += [".endc", ".end"]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# ngspice invocation
# ---------------------------------------------------------------------------
def run(deck, tag="deck"):
    """Run a deck through ngspice -b; return stdout text. cwd=RAW so the relative
    .include (../../../autohv_bicmos180_case.lib) resolves from the deck's directory."""
    path = os.path.join(RAW, f"_{tag}.cir")
    with open(path, "w") as f:
        f.write(deck)
    p = subprocess.run([NGSPICE, "-b", os.path.basename(path)], cwd=RAW,
                       capture_output=True, text=True, timeout=600)
    return p.stdout + "\n" + p.stderr


def read_wrdata(path):
    """Read a 2-column ngspice wrdata file -> (Vout[], Iout[])."""
    a = np.loadtxt(path)
    if a.ndim == 1:
        a = a.reshape(1, -1)
    return a[:, 0], a[:, 1]


_num = r"[-+0-9.eE]+"
def parse_op(text):
    """Parse '@m.xdev.m0[param] = value' lines -> nested dict {dev:{param:val}}."""
    out = {}
    for m in re.finditer(r"@m\.(x\w+\.m0)\[(\w+)\]\s*=\s*(" + _num + ")", text):
        dev, par, val = m.group(1), m.group(2), float(m.group(3))
        out.setdefault(dev, {})[par] = val
    return out


# ---------------------------------------------------------------------------
# sizing helpers
# ---------------------------------------------------------------------------
VT_THERMAL = 0.02585  # kT/q at 27C

def diode_op(W, L, Iin, Vdd=5.0, case=0, temp=27):
    """OP of a single diode-connected PMOS5V0 forced at Iin. Returns dict."""
    d = _header("diode", case, 0, temp)
    d += [f"Vdd vdd 0 {Vdd:.6g}", f"Iin nd 0 {Iin:.9g}",
          _dev("d", "nd", "nd", "vdd", "vdd", W, L, 1)]
    for p in ("vth","vdsat","gm","gds","id","vgs"):
        d.append(f".control\nop\nprint @m.xd.m0[{p}]\n.endc") if False else None
    d += [".control", "op"]
    for p in ("vth","vdsat","gm","gds","id","vgs","cgg"):
        d.append(f"print @m.xd.m0[{p}]")
    d += [".endc", ".end"]
    op = parse_op(run("\n".join(d), "diode"))["xd.m0"]
    vsg = abs(op["vgs"]); vth = abs(op["vth"]); idd = abs(op["id"])
    vov = vsg - vth
    gm_id = op["gm"]/idd
    # EKV inversion coefficient from gm/Id (n~1.3): gm/Id=1/(n Vt (sqrt(IC+.25)+.5))
    n = 1.3
    x = 1.0/(gm_id*n*VT_THERMAL)          # = sqrt(IC+.25)+.5
    IC = (max(x-0.5, 1e-6))**2 - 0.25
    return dict(W=W, L=L, vov=vov, vdsat=op["vdsat"], vsg=vsg, vth=vth,
                id=idd, gm_id=gm_id, IC=max(IC, 0.0), gds=op["gds"])


def size_W_for_vov(L, Iin, target_vov=0.20, Wmin=0.5e-6, Wmax=4e-3,
                   Vdd=5.0, case=0, temp=27, tol=2e-3):
    """Bisection on W so that Vov = |VSG|-|Vth| == target_vov.  Larger W -> lower
    Vov.  Returns (W, op_dict, clamped_bool)."""
    lo, hi = Wmin, Wmax
    op_lo = diode_op(lo, L, Iin, Vdd, case, temp)
    if op_lo["vov"] <= target_vov:
        # even Wmin overdrives too little -> clamp at Wmin (subthreshold regime)
        return lo, op_lo, True
    for _ in range(40):
        mid = (lo*hi)**0.5           # geometric bisection (W spans decades)
        op = diode_op(mid, L, Iin, Vdd, case, temp)
        if abs(op["vov"] - target_vov) < tol:
            return mid, op, False
        if op["vov"] > target_vov:   # too much overdrive -> widen
            lo = mid
        else:
            hi = mid
    return mid, op, False


def calibrate_vbias(geom, Iin, Vdd=5.0, case=0, temp=27, self_biased=False):
    """Search the wide-swing bias drop (vbias, V below Vdd) that MAXIMIZES the
    1%-compliance V_out,max while holding |gain(Vdd/2)-1| < 0.5%.  Returns vbias."""
    import numpy as _np
    best = (None, -1.0)
    for vb in _np.arange(1.5, 2.8+1e-9, 0.05):
        g = dict(geom, vbias=float(vb), Iin=Iin)
        deck, out = deck_dc("cal", "MIR_CW", g, Iin, Vdd, 0, Vdd, 0.05,
                            case=case, temp=temp)
        run(deck, "cal")
        v, i = read_wrdata(out)
        i0 = i[0]
        gmid = i[_np.argmin(abs(v-Vdd/2.0))]/Iin
        below = _np.where(i < 0.99*i0)[0]
        vmax = v[below[0]] if len(below) else v[-1]
        if abs(gmid-1.0) < 0.005 and vmax > best[1]:
            best = (float(vb), float(vmax))
    return best[0] if best[0] is not None else 2.0
