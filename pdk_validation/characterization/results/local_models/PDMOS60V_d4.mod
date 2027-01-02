* ISOLATION COPY -- discrimination experiment only.
* Source card : PDMOS60V_INT (autohv_bicmos180_case_models.inc)
* Delta       : rd=1e-09, rs=1e-09; renamed PDMOS60V_INT -> PDMOS60V_D4 because ngspice-45 keeps the FIRST .model definition and would otherwise silently ignore this copy. Every other parameter byte-identical to the PDK card.
* NOT part of the PDK. Never .include this outside its experiment.
* The model name is DISTINCT from the source card: ngspice keeps the
* first definition of a name, so shadowing is impossible. This card
* must be instantiated directly, not via the PDK subckt wrapper.
.model PDMOS60V_D4 VDMOS (pchan
+ vto={VTO_PDMOS60V_STAT+TC_VTO_PDMOS60V*(temper-27)}
+ kp={KP_PDMOS60V_STAT*(1+TC_KP_PDMOS60V*(temper-27))}
+ lambda=0.0035
+ theta=0.189091
+ rd=1e-09
+ rs=1e-09
+ rg=4
+ rds={2e+12/(exp(1.5*ln((temper+273.15)/300.15))*exp(6499*(1/300.15-1/(temper+273.15)))))}
+ cgdmax=3.13922e-14
+ cgdmin=7.84803e-15
+ a=0.26
+ cgs=2.82529e-14
* cjo per W_REF=10 um cell (D-2027-01-01-1): A = W_REF*pitch (9 um), one-sided abrupt
* C = A*sqrt(q*eps*N_d/(2*V_bi)), N_d = 1e17*(20/BV) cm^-3 RESURF (BV 70 V), V_bi 0.7 V: 0.5831 fF/um^2. Was 6.5e-14 (hand ladder).
+ cjo=5.248e-14
+ is=1.8e-13
+ rb=0.2
+ bv={70*exp(0.0167*Z_BV_PDMOS60V)}
+ ibv=2e-05
+ nbv=1.9
+ tt=5e-08
+ rq=2087.3
+ vq=85
+ mtriode=0.55
+ ksubthres=0.0760684
+ )
