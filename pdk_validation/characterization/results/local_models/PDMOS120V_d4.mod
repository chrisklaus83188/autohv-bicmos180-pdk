* ISOLATION COPY -- discrimination experiment only.
* Source card : PDMOS120V_INT (autohv_bicmos180_case_models.inc)
* Delta       : rd=1e-09, rs=1e-09; renamed PDMOS120V_INT -> PDMOS120V_D4 because ngspice-45 keeps the FIRST .model definition and would otherwise silently ignore this copy. Every other parameter byte-identical to the PDK card.
* NOT part of the PDK. Never .include this outside its experiment.
* The model name is DISTINCT from the source card: ngspice keeps the
* first definition of a name, so shadowing is impossible. This card
* must be instantiated directly, not via the PDK subckt wrapper.
.model PDMOS120V_D4 VDMOS (pchan
+ vto={VTO_PDMOS120V_STAT+TC_VTO_PDMOS120V*(temper-27)}
+ kp={KP_PDMOS120V_STAT*(1+TC_KP_PDMOS120V*(temper-27))}
+ lambda=0.003
+ theta=0.153636
+ rd=1e-09
+ rs=1e-09
+ rg=6
+ rds={4e+12/(exp(1.5*ln((temper+273.15)/300.15))*exp(6499*(1/300.15-1/(temper+273.15)))))}
+ cgdmax=3.13922e-14
+ cgdmin=7.84803e-15
+ a=0.225
+ cgs=2.82529e-14
* cjo per W_REF=10 um cell (D-2027-01-01-1): A = W_REF*pitch (15 um), one-sided abrupt
* C = A*sqrt(q*eps*N_d/(2*V_bi)), N_d = 1e17*(20/BV) cm^-3 RESURF (BV 128 V), V_bi 0.7 V: 0.4312 fF/um^2. Was 2.9e-14 (hand ladder).
+ cjo=6.468e-14
+ is=7e-14
+ rb=0.45
+ bv={128*exp(0.0167*Z_BV_PDMOS120V)}
+ ibv=8e-06
+ nbv=2.15
+ tt=9.5e-08
+ rq=4145.31
+ vq=153
+ mtriode=0.47
+ ksubthres=0.0794872
+ )
