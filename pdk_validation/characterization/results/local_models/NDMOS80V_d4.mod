* ISOLATION COPY -- discrimination experiment only.
* Source card : NDMOS80V_INT (autohv_bicmos180_case_models.inc)
* Delta       : rd=1e-09, rs=1e-09; renamed NDMOS80V_INT -> NDMOS80V_D4 because ngspice-45 keeps the FIRST .model definition and would otherwise silently ignore this copy. Every other parameter byte-identical to the PDK card.
* NOT part of the PDK. Never .include this outside its experiment.
* The model name is DISTINCT from the source card: ngspice keeps the
* first definition of a name, so shadowing is impossible. This card
* must be instantiated directly, not via the PDK subckt wrapper.
.model NDMOS80V_D4 VDMOS (nchan
+ vto={VTO_NDMOS80V_STAT+TC_VTO_NDMOS80V*(temper-27)}
+ kp={KP_NDMOS80V_STAT*(1+TC_KP_NDMOS80V*(temper-27))}
+ lambda=0.003
+ theta=0.177273
+ rd=1e-09
+ rs=1e-09
+ rg=4
+ rds={2.667e+12/(exp(1.5*ln((temper+273.15)/300.15))*exp(6499*(1/300.15-1/(temper+273.15)))))}
+ cgdmax=3.13922e-14
+ cgdmin=7.84803e-15
+ a=0.26
+ cgs=2.82529e-14
* cjo per W_REF=10 um cell (D-2027-01-01-1): A = W_REF*pitch (11 um), one-sided abrupt
* C = A*sqrt(q*eps*N_d/(2*V_bi)), N_d = 1e17*(20/BV) cm^-3 RESURF (BV 95 V), V_bi 0.7 V: 0.5005 fF/um^2. Was 5.5e-14 (hand ladder).
+ cjo=5.506e-14
+ is=9e-14
+ rb=0.22
+ bv={95*exp(0.0167*Z_BV_NDMOS80V)}
+ ibv=1.5e-05
+ nbv=1.95
+ tt=5.5e-08
+ rq=1955.89
+ vq=110
+ mtriode=0.55
+ ksubthres=0.0777778
+ )
