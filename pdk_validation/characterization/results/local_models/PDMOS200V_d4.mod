* ISOLATION COPY -- discrimination experiment only.
* Source card : PDMOS200V_INT (autohv_bicmos180_case_models.inc)
* Delta       : rd=1e-09, rs=1e-09; renamed PDMOS200V_INT -> PDMOS200V_D4 because ngspice-45 keeps the FIRST .model definition and would otherwise silently ignore this copy. Every other parameter byte-identical to the PDK card.
* NOT part of the PDK. Never .include this outside its experiment.
* The model name is DISTINCT from the source card: ngspice keeps the
* first definition of a name, so shadowing is impossible. This card
* must be instantiated directly, not via the PDK subckt wrapper.
.model PDMOS200V_D4 VDMOS (pchan
+ vto={VTO_PDMOS200V_STAT+TC_VTO_PDMOS200V*(temper-27)}
+ kp={KP_PDMOS200V_STAT*(1+TC_KP_PDMOS200V*(temper-27))}
+ lambda=0.0046
+ theta=0.141818
+ rd=1e-09
+ rs=1e-09
+ rg=7.5
+ rds={6.667e+12/(exp(1.5*ln((temper+273.15)/300.15))*exp(6499*(1/300.15-1/(temper+273.15)))))}
+ cgdmax=3.13922e-14
+ cgdmin=7.84803e-15
+ a=0.21
+ cgs=2.82529e-14
* cjo per W_REF=10 um cell (D-2027-01-01-1): A = W_REF*pitch (22 um), one-sided abrupt
* C = A*sqrt(q*eps*N_d/(2*V_bi)), N_d = 1e17*(20/BV) cm^-3 RESURF (BV 230 V), V_bi 0.7 V: 0.3217 fF/um^2. Was 1.8e-14 (hand ladder).
+ cjo=7.077e-14
+ is=1e-13
+ rb=0.82
+ bv={230*exp(0.0167*Z_BV_PDMOS200V)}
+ ibv=4e-06
+ nbv=2.27
+ tt=1.55e-07
+ rq=4124.38
+ vq=248
+ mtriode=0.43
+ ksubthres=0.0811966
+ )
