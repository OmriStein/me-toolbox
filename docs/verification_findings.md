# PR #2 Stop 6B - verification of snapshot tests (Shigley 9th, AGMA 2001-D04, course booklet)
Checked 2026-12-08. Every item marked [V] re-checked by me against code + book page.

## Springs (Ch.10)
OK: extension spring end-to-end (Ex 10-6/10-7 within 1.5%), A/m table (all but 1 cell), Zimmerli, Ssu, hooks A/B.
Bugs:
1 [V] spring.py:166-171 torsion Se returns Sr (percent_to_decimal never raises) - Eq 10-58 p579. Ex 10-8 nf 1.72 vs 1.13.
2 [V] helical_torsion_spring.py:82 loaded diameter uses radians; Eq 10-53/54 turns (10.8). clearance -2.16 vs +0.56.
3 [V] helical_compression_spring.py:361 natural freq: G MPa with m -> 1000x low (Ex 10-4 0.287 vs 281 Hz).
4 [V] helical_torsion_spring.py:220 weight leg term mm*m^2 -> 1000x.
5 [V] helical_torsion_spring.py:158-159 Ko copy of Ki; Eq 10-43 (4C^2+C-1)/(4C(C+1)). unused.
6 [V] springs CSV phosphor-bronze row2 min_d_in 0.044 -> 0.022 (Table 10-4 p550).
Decisions: 7 Goodman Sse uses Gerber intercept (booklet way) vs Shigley Ex10-4c (nf 1.00 vs 1.23); 8 Kw vs KB (booklet convention, keep).
Minor: ext index check dead; C range 3-12 vs 4-12; ext fatigue min==max ZeroDivision; torsion free/loaded length unverifiable.

## Gears (Ch.14 / AGMA)
OK: Kv (Qv6-11), Vmax, KH Cmc/Ce/Cpm/Cpf<=432, St/Sc, YN/ZN constants, ZI spur+helical, helical geometry, Zw, bending/contact stress eqs, J75/J' CSV (+-0.005).
Bugs:
G1 [V] transmission.py:205 contact stress uses gear's own d; Eq14-16 d=dw1 pinion (p771). SH_G +78..105%.
G2 [V] gear.py:152 Cpf 432<F<=1020: 0.00815 -> 0.000815.
G3 WITHDRAWN (see AGMA re-check below): code matches AGMA 2001-D04 Table 2; Shigley Table 14-9 differs.
G4 [V] transmission.py:100 Ko medium/uniform 15 -> 1.5.
G5 [V] helical_gear.py:177 Wr radians() twice.
G6 [V] helical_gear.py:115-122 gear gets pinion's J.
G7 [V] gear.py:142 KH uses own d; Cpf uses pinion d (p784).
G8 [V] transmission.py:314 minimal_hardness contact branch uses bending_stress.
G9 [V] gear_ratio 0 when gear2 passed explicitly -> Zw, centers distance, undercut wrong.
G10 [V] transmission.py:414-419 auto gear2 copies pinion number_of_cycles.
G11 [V] Kv Qv=5 old hobbed formula (+9%); Qv=12 -> 1 unconservative.
G12 [V] ZN switch 3e6 vs 1e7; YN switch 2e6 vs ~3e6.
G13 [V] N multiplied by contact ratio (not in sources).
G14 (agent) Yz range/branches; helical contact ratio mixes normal/transverse.
G15 (agent, chart reading) 20deg spur J CSV 3-11% above Fig 14-6 (unconservative); source unknown.
Older-source decisions: Ks (old kb-based, jump at p=8mm) vs 1 or 1.192(F sqrtY/P)^0.0535; Ytheta (273+T)/344 above 71C vs 1.0 to 120C.
Untested: spur_gear.py:136 initial_width uses gear_ratio not modulus; helical_gear.py:271 2*pi*px; helical_gear.py:266 normal module.

## Gears re-checked against ANSI/AGMA 2001-D04 itself (not Shigley Ch.14)
- G1 confirmed: eq 1, d = operating pitch diameter of PINION (eq 2).
- G2 confirmed: eq 41 Cpf = F/10d - 0.1109 + 0.0207F - 0.000228F^2 (in) -> 0.000815 F (mm).
- G3 WITHDRAWN: Table 2 extra precision A=0.0380, commercial C=-1.093e-4 in^-2 (=-1.694e-7 mm^-2). Code matches all 12 Cma constants. Shigley's Table 14-9 differs from AGMA.
- G7 confirmed (eq 39-41 use pinion d).
- G9 confirmed + worse: gear2 passed w/o gear_ratio -> gear_ratio=0 -> CH (Zw) = 1 - A (eq 32 needs mG), check_undercut ZeroDivisionError, center distance 0.
- G11: D04 Kv eq 21-23 uses Av 6..12 (Av = 17 - Qv). Qv=5 <-> Av=12 is in range -> code's (50+sqrt(200v))/50 is the old C95 form: bug vs D04. Qv=12 <-> Av=5 outside D04 range; Kv=1 only per 8.5 (dynamic loads added) -> code's choice.
- G12 confirmed: Fig 17 ZN knee is where 2.466N^-0.056 = 1.4488N^-0.023 -> 1e7 (code 3e6); Fig 18 YN knee -> 3e6 (code 2e6).
- G13 confirmed: eq 48 N = 60 L n q, q = contacts per revolution, not contact ratio.
- CH (Zw) eq 32-33 matches code.
- KR: code uses Shigley's log fit to AGMA Table 11 (within 0.02) - fine.
- Ks: clause 20.2 -> Ks = 1 for most gears, no formula. Code's 1/1.189 p^0.097 is not AGMA.
- KT (Ytheta): clause 19 -> 1.0 up to 250F (121C), >1 above with no formula. Code's (273+T)/344 above 71C is not AGMA.
- Ko: AGMA clause 9 gives no table (user-specified). Code's table is from elsewhere; 15 is still a typo.
- I, J: clause 6.3 defers to AGMA 908-B89 (not in docs). J tables, ZI and G6/G15 can only be checked against Shigley's reproductions of AGMA 908 charts.
