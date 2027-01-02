* ISOLATION COPY -- discrimination experiment only.
* Source card : PDMOS40V_INT (autohv_bicmos180_case_models.inc)
* Delta       : rd=1e-09, rs=1e-09; renamed PDMOS40V_INT -> PDMOS40V_D4 because ngspice-45 keeps the FIRST .model definition and would otherwise silently ignore this copy. Every other parameter byte-identical to the PDK card.
* NOT part of the PDK. Never .include this outside its experiment.
* The model name is DISTINCT from the source card: ngspice keeps the
* first definition of a name, so shadowing is impossible. This card
* must be instantiated directly, not via the PDK subckt wrapper.
.model PDMOS40V_D4 VDMOS (pchan
+ vto={VTO_PDMOS40V_STAT+TC_VTO_PDMOS40V*(temper-27)}
+ kp={KP_PDMOS40V_STAT*(1+TC_KP_PDMOS40V*(temper-27))}
+ lambda=0.0048
+ theta=0.212727
+ rd=1e-09
+ rs=1e-09
+ rg=3
+ rds={1.333e+12/(exp(1.5*ln((temper+273.15)/300.15))*exp(6499*(1/300.15-1/(temper+273.15)))))}
+ cgdmax=3.13922e-14
+ cgdmin=7.84803e-15
+ a=0.285
+ cgs=2.82529e-14
* cjo per W_REF=10 um cell (D-2027-01-01-1): A = W_REF*pitch (7 um), one-sided abrupt
* C = A*sqrt(q*eps*N_d/(2*V_bi)), N_d = 1e17*(20/BV) cm^-3 RESURF (BV 45 V), V_bi 0.7 V: 0.7273 fF/um^2. Was 1.05e-13 (hand ladder).
+ cjo=5.091e-14
+ is=3.3e-13
+ rb=0.13
+ bv={45*exp(0.0167*Z_BV_PDMOS40V)}
+ ibv=3.5e-05
+ nbv=1.8
+ tt=3.5e-08
+ rq=458.44
+ vq=52
+ mtriode=0.59
+ ksubthres=0.074359
+ )
