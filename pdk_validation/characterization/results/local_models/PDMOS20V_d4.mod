* ISOLATION COPY -- discrimination experiment only.
* Source card : PDMOS20V_INT (autohv_bicmos180_case_models.inc)
* Delta       : rd=1e-09, rs=1e-09; renamed PDMOS20V_INT -> PDMOS20V_D4 because ngspice-45 keeps the FIRST .model definition and would otherwise silently ignore this copy. Every other parameter byte-identical to the PDK card.
* NOT part of the PDK. Never .include this outside its experiment.
* The model name is DISTINCT from the source card: ngspice keeps the
* first definition of a name, so shadowing is impossible. This card
* must be instantiated directly, not via the PDK subckt wrapper.
.model PDMOS20V_D4 VDMOS (pchan
+ vto={VTO_PDMOS20V_STAT+TC_VTO_PDMOS20V*(temper-27)}
+ kp={KP_PDMOS20V_STAT*(1+TC_KP_PDMOS20V*(temper-27))}
+ lambda=0.007
+ theta=0.236364
+ rd=1e-09
+ rs=1e-09
+ rg=3
+ rds={6.667e+11/(exp(1.5*ln((temper+273.15)/300.15))*exp(6499*(1/300.15-1/(temper+273.15)))))}
+ cgdmax=3.13922e-14
+ cgdmin=7.84803e-15
+ a=0.3
+ cgs=2.82529e-14
* cjo per W_REF=10 um cell (D-2027-01-01-1): A = W_REF*pitch (5 um), one-sided abrupt
* C = A*sqrt(q*eps*N_d/(2*V_bi)), N_d = 1e17*(20/BV) cm^-3 RESURF (BV 22 V), V_bi 0.7 V: 1.0401 fF/um^2. Was 1.5e-13 (hand ladder).
+ cjo=5.201e-14
+ is=8e-13
+ rb=0.08
+ bv={22*exp(0.0167*Z_BV_PDMOS20V)}
+ ibv=6e-05
+ nbv=1.7
+ tt=2.2e-08
+ rq=178.727
+ vq=24
+ mtriode=0.62
+ ksubthres=0.0726496
+ )
