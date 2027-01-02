* ISOLATION COPY -- discrimination experiment only.
* Source card : NDMOS20V_INT (autohv_bicmos180_case_models.inc)
* Delta       : ; renamed NDMOS20V_INT -> NDMOS20V_ASIS because ngspice-45 keeps the FIRST .model definition and would otherwise silently ignore this copy. Every other parameter byte-identical to the PDK card.
* NOT part of the PDK. Never .include this outside its experiment.
* The model name is DISTINCT from the source card: ngspice keeps the
* first definition of a name, so shadowing is impossible. This card
* must be instantiated directly, not via the PDK subckt wrapper.
.model NDMOS20V_ASIS VDMOS (nchan
+ vto={VTO_NDMOS20V_STAT+TC_VTO_NDMOS20V*(temper-27)}
+ kp={KP_NDMOS20V_STAT*(1+TC_KP_NDMOS20V*(temper-27))}
+ lambda=0.008
+ theta=0.236364
+ rd={RD_NDMOS20V_STAT*(1+TC_RD_NDMOS20V*(temper-27))}
+ rs={RS_NDMOS20V_STAT*(1+TC_RS_NDMOS20V*(temper-27))}
+ rg=2
+ rds={6.667e+11/(exp(1.5*ln((temper+273.15)/300.15))*exp(6499*(1/300.15-1/(temper+273.15)))))}
+ cgdmax=3.13922e-14
+ cgdmin=7.84803e-15
+ a=0.32
+ cgs=2.82529e-14
* cjo per W_REF=10 um cell (D-2027-01-01-1): A = W_REF*pitch (5 um), one-sided abrupt
* C = A*sqrt(q*eps*N_d/(2*V_bi)), N_d = 1e17*(20/BV) cm^-3 RESURF (BV 24 V), V_bi 0.7 V: 0.9958 fF/um^2. Was 1.4e-13 (hand ladder).
+ cjo=4.979e-14
+ is=5e-13
+ rb=0.06
+ bv={24*exp(0.0167*Z_BV_NDMOS20V)}
+ ibv=5e-05
+ nbv=1.6
+ tt=1.8e-08
+ rq=805.512
+ vq=25
+ mtriode=0.65
+ ksubthres=0.0726496
+ )
