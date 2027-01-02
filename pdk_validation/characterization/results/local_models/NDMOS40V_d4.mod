* ISOLATION COPY -- discrimination experiment only.
* Source card : NDMOS40V_INT (autohv_bicmos180_case_models.inc)
* Delta       : rd=1e-09, rs=1e-09; renamed NDMOS40V_INT -> NDMOS40V_D4 because ngspice-45 keeps the FIRST .model definition and would otherwise silently ignore this copy. Every other parameter byte-identical to the PDK card.
* NOT part of the PDK. Never .include this outside its experiment.
* The model name is DISTINCT from the source card: ngspice keeps the
* first definition of a name, so shadowing is impossible. This card
* must be instantiated directly, not via the PDK subckt wrapper.
.model NDMOS40V_D4 VDMOS (nchan
+ vto={VTO_NDMOS40V_STAT+TC_VTO_NDMOS40V*(temper-27)}
+ kp={KP_NDMOS40V_STAT*(1+TC_KP_NDMOS40V*(temper-27))}
+ lambda=0.0055
+ theta=0.212727
+ rd=1e-09
+ rs=1e-09
+ rg=3
+ rds={1.333e+12/(exp(1.5*ln((temper+273.15)/300.15))*exp(6499*(1/300.15-1/(temper+273.15)))))}
+ cgdmax=3.13922e-14
+ cgdmin=7.84803e-15
+ a=0.30
+ cgs=2.82529e-14
* cjo per W_REF=10 um cell (D-2027-01-01-1): A = W_REF*pitch (7 um), one-sided abrupt
* C = A*sqrt(q*eps*N_d/(2*V_bi)), N_d = 1e17*(20/BV) cm^-3 RESURF (BV 48 V), V_bi 0.7 V: 0.7042 fF/um^2. Was 1e-13 (hand ladder).
+ cjo=4.929e-14
+ is=2.5e-13
+ rb=0.10
+ bv={48*exp(0.0167*Z_BV_NDMOS40V)}
+ ibv=3e-05
+ nbv=1.7
+ tt=2.8e-08
+ rq=1195.68
+ vq=55
+ mtriode=0.61
+ ksubthres=0.074359
+ )
