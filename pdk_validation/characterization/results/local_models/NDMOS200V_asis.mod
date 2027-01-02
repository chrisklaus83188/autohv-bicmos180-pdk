* ISOLATION COPY -- discrimination experiment only.
* Source card : NDMOS200V_INT (autohv_bicmos180_case_models.inc)
* Delta       : ; renamed NDMOS200V_INT -> NDMOS200V_ASIS because ngspice-45 keeps the FIRST .model definition and would otherwise silently ignore this copy. Every other parameter byte-identical to the PDK card.
* NOT part of the PDK. Never .include this outside its experiment.
* The model name is DISTINCT from the source card: ngspice keeps the
* first definition of a name, so shadowing is impossible. This card
* must be instantiated directly, not via the PDK subckt wrapper.
.model NDMOS200V_ASIS VDMOS (nchan
+ vto={VTO_NDMOS200V_STAT+TC_VTO_NDMOS200V*(temper-27)}
+ kp={KP_NDMOS200V_STAT*(1+TC_KP_NDMOS200V*(temper-27))}
+ lambda=0.005
+ theta=0.141818
+ rd={RD_NDMOS200V_STAT*(1+TC_RD_NDMOS200V*(temper-27))}
+ rs={RS_NDMOS200V_STAT*(1+TC_RS_NDMOS200V*(temper-27))}
+ rg=6
+ rds={6.667e+12/(exp(1.5*ln((temper+273.15)/300.15))*exp(6499*(1/300.15-1/(temper+273.15)))))}
+ cgdmax=3.13922e-14
+ cgdmin=7.84803e-15
+ a=0.22
+ cgs=2.82529e-14
* cjo per W_REF=10 um cell (D-2027-01-01-1): A = W_REF*pitch (22 um), one-sided abrupt
* C = A*sqrt(q*eps*N_d/(2*V_bi)), N_d = 1e17*(20/BV) cm^-3 RESURF (BV 225 V), V_bi 0.7 V: 0.3252 fF/um^2. Was 2.2e-14 (hand ladder).
+ cjo=7.155e-14
+ is=1e-13
+ rb=0.65
+ bv={225*exp(0.0167*Z_BV_NDMOS200V)}
+ ibv=4e-06
+ nbv=2.2
+ tt=1.3e-07
+ rq=2766.73
+ vq=260
+ mtriode=0.45
+ ksubthres=0.0811966
+ )
