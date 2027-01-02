* ISOLATION COPY -- discrimination experiment only.
* Source card : NDMOS120V_INT (autohv_bicmos180_case_models.inc)
* Delta       : rd=1e-09, rs=1e-09; renamed NDMOS120V_INT -> NDMOS120V_D4 because ngspice-45 keeps the FIRST .model definition and would otherwise silently ignore this copy. Every other parameter byte-identical to the PDK card.
* NOT part of the PDK. Never .include this outside its experiment.
* The model name is DISTINCT from the source card: ngspice keeps the
* first definition of a name, so shadowing is impossible. This card
* must be instantiated directly, not via the PDK subckt wrapper.
.model NDMOS120V_D4 VDMOS (nchan
+ vto={VTO_NDMOS120V_STAT+TC_VTO_NDMOS120V*(temper-27)}
+ kp={KP_NDMOS120V_STAT*(1+TC_KP_NDMOS120V*(temper-27))}
+ lambda=0.0033
+ theta=0.153636
+ rd=1e-09
+ rs=1e-09
+ rg=5
+ rds={4e+12/(exp(1.5*ln((temper+273.15)/300.15))*exp(6499*(1/300.15-1/(temper+273.15)))))}
+ cgdmax=3.13922e-14
+ cgdmin=7.84803e-15
+ a=0.24
+ cgs=2.82529e-14
* cjo per W_REF=10 um cell (D-2027-01-01-1): A = W_REF*pitch (15 um), one-sided abrupt
* C = A*sqrt(q*eps*N_d/(2*V_bi)), N_d = 1e17*(20/BV) cm^-3 RESURF (BV 135 V), V_bi 0.7 V: 0.4199 fF/um^2. Was 3.5e-14 (hand ladder).
+ cjo=6.298e-14
+ is=5e-14
+ rb=0.35
+ bv={135*exp(0.0167*Z_BV_NDMOS120V)}
+ ibv=8e-06
+ nbv=2.1
+ tt=8e-08
+ rq=2491.56
+ vq=160
+ mtriode=0.5
+ ksubthres=0.0794872
+ )
