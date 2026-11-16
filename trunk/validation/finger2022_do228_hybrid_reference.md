# Finger et al. (2022) hybrid-electric Do 228 benchmark: dossier

Script: `finger2022_do228_hybrid_reference.py` (run from `trunk/`, about 45 s).

## Source

D. F. Finger, R. de Vries, R. Vos, C. Braun, C. Bil, "Cross-Validation of Hybrid-Electric
Aircraft Sizing Methods", *Journal of Aircraft* 59(3) (2022) 742–760,
[doi:10.2514/1.C035907](https://doi.org/10.2514/1.C035907). Open access:
<https://pure.tudelft.nl/ws/portalfiles/portal/121748868/1.C035907.pdf>. Page numbers below are
journal pages (the paper starts on p. 742); Tables A1–A5 are on p. 757–758.

Two independently developed sizing methods (A: FH Aachen / RMIT; B: TU Delft) size a
Do 228NG-class 19-seat CS-23 commuter with conventional, parallel-hybrid, serial-hybrid and
fully electric powertrains on one common input set. The paper was written as a benchmark:
"provide a reference data set that can be used to benchmark design tools" (abstract). The
targets here are its **Table A4** (HEP comparison study: constant gas-turbine efficiency, no
contingency fuel). The two methods agree within about 2 % in MTOM; that spread is the yardstick.

This is a **code-to-code** comparison against two published conceptual-design tools, not a
comparison with a built aircraft. Its value is that every input is published and both
reference tools are documented, so a difference can be localised.

## Acceptance band (fixed before the paper-rules run)

The two methods agree within about 2 % in MTOM. PhlyGreen's mission profile is a translation
of the paper's (prescribed climb rate, glide descent), so a further 1 % is allowed.

| Cases | Quantity | Band |
|---|---|---|
| Conventional and parallel, 396 and 1,280 km | MTOM vs method A and vs method B | within ±3 % |
| Parallel, 396 and 1,280 km | hybrid MTOM penalty (MTOM / conventional MTOM − 1) | within ±2 percentage points of A and B |
| Serial (396, 1,280 km), all 2,361 km cases | MTOM | reported; ±8 % (the mass snowball amplifies every difference) |

## Inputs

| Group | Value | Source |
|---|---|---|
| Missions | 396 km / 1,960 kg; 1,280 km / 1,325 kg; 2,361 km / 547 kg | Fig. 3, Table A4 |
| Cruise | 3,000 m at 115 m/s TAS | Table 2, Table A2 |
| Diversion | 270 km at 1,000 m, 82 m/s | Table 2 (range, altitude), Table A2 (speed) |
| Loiter | 30 min at 450 m, 53 m/s (method A) | Table 2, Table A2 |
| Contingency fuel | none in the HEP study ("this 5% contribution to total energy is not included") | p. 751 |
| Crew | inside OEM (no crew term in MTOM) | Table A4 closes as OEM + payload + fuel + battery |
| Polar | Cd = 0.029 + k (Cl − 0.17)², k = 1/(π · 9 · 0.63); +20 % zero-lift drag already included ("The resulting aerodynamic parameters are shown in Table 4") | Eq. 5–6, p. 747; Table 4, p. 748 |
| CL,max | clean 1.70; + 0.73 take-off flaps; + 0.97 landing flaps | Table A1 |
| Landing / stall speed | 34.6 m/s (sets W/S) | Table A2 |
| AEO / OEI ROC at SL | 8 / 2 m/s at 1.2 V_s (method B) | Table 2, Table A2 |
| Take-off distance | 793 m (not active: stall and AEO ROC set the design point) | Table 2, p. 748 |
| Propulsive efficiency | mission 0.8; constraints: take-off 0.7, AEO 0.7, OEI 0.65 | Table A2 |
| Throttle | constraints: take-off 1, AEO 0.9, OEI 1 | Table A2 |
| Gas turbine | η = 0.2112 constant (p. 750); 3.31 kW/kg (Table 7, p. 750); flat rated: "able to produce maximum power at all combinations of flight speed and altitude considered in this study" (p. 747) | |
| Electric machines | η = 0.95 (all electrical losses); 5.92 kW/kg incl. converters and +30 % system mass | p. 750, Table 7 |
| Gearbox, PMAD | η = 1.0, no separate mass | Table A1, p. 750 |
| Battery | 1,500 Wh/kg, 6 kW/kg (4C), η = 1, minimum SOC 20 % | Table 7, p. 751 |
| Fuel | 42.8 MJ/kg | Table A1 |
| Empty mass | OEM′ = 0.545 MTOM (method A), plus GT, generator and motor | Table 1, Table A1 |
| Hybridization | H_P = 0.1: "the propeller is always supplied by 1 part electric motor power and 9 parts gas turbine power" | p. 753 |
| Ground legs | energy fractions of Table A5 (paper-rules block) | Table A5, p. 758 |

### How the inputs map onto PhlyGreen

| Item | PhlyGreen input | Note |
|---|---|---|
| Polar | `cd0` = 0.03062, AR 9, `e_osw` = 0.7666, `minimum_cl` = 0.954 | Exactly the paper's parabola. PhlyGreen's polar is Cd0 + (kv + ki) Cl² − 2 kv ClMin Cl with kv = `AerodynamicsConfig.kv` = 0.01 (the default, set explicitly), so ki = k − kv and ClMin = k · 0.17 / kv. (L/D)max = 15.66 at Cl 0.74 (paper: 16 at 0.75) |
| Φ | parallel 0.0241, serial 0.0218 | from H_P = 0.1 by the paper's Eq. 4 |
| Empty mass | `aircraft_type='DO228'` (0.545 · MTOM), `avoid_powertrain_double_count=False` | the regression is method A's OEM′; the powertrain is added on top, as in the paper |
| PMAD | `specific_power_pmad = 1e12` | its mass is inside the 5.92 kW/kg |
| Flat rating | `gt_flat_rating_altitude` = 3,000 m: lapse 1 up to the cruise altitude, the highest point flown or constrained | p. 747 |
| Crew, contingency | 0 kg | the paper's MTOM has no crew term and no contingency fuel |
| Take-off-mass bracket | `wto_lower_limit` = 2,000 kg | the Hybrid loop's default bracket starts at 10 t |
| Wing loading | fixed at 1,958 N/m² | PhlyGreen's own landing wall lands at 1,958 N/m² too |
| Cruise-type constraints | non-binding (level flight at the cruise point) | turn, ceiling, acceleration are not requirements of the paper |

### Assumptions (not in the paper)

- **Climb:** constant EAS = 1.2 V_s clean (52.0 m/s) at 8 m/s, flown in three 1,000 m segments.
  The paper's climb is at throttle 0.9, which PhlyGreen cannot prescribe.
- **Descent:** best-L/D glide (gradient −1/15.66), as in method A. Method A also burns fuel at
  10 % throttle in descent, without thrust; PhlyGreen burns none in the glide.
- **Mission descent:** a single segment, flown at the mid-altitude TAS.

### Ambiguities in the paper

- Take-off distance 793 m (Table 2) vs a ground roll "determined as 650 m" (text). Not active.
- Diversion speed 85 m/s (Table 2) vs 82 m/s (Table A2, used here).
- Stall speed 34.5 m/s (Table 2) vs 34.6 m/s (Table A2, used here; reproduces W/S = 1,958).
- Electric MTOM, method B: 8,294 (A4), 8,269 (A6) or 8,289 kg (A8). Not used here.

## Three blocks

0. **PhlyGreen default lapse.** Every PhlyGreen rule, including the Class-I power lapse
   (ρ/ρ0)^0.75. The gas turbine is rated on max(mission peak / lapse, take-off, OEI); the
   ground legs follow the ICAO LTO defaults. 396 and 1,280 km only.
1. **PhlyGreen rules, flat rated.** As block 0, with the paper's flat-rated engine
   (lapse 1 up to 3,000 m, `gt_flat_rating_altitude`).
2. **Paper rules.** Flat rated, and two rules of the paper replace PhlyGreen's, using only
   Table A2 / A5 inputs:
   - installed shaft power = max(take-off / 0.7, AEO climb / (0.7 · 0.9), OEI / 0.65), with the
     constraint powers from PhlyGreen's own `Performance` (script-level override of
     `Mission._worst_case_propulsive_power`);
   - taxi times set so that the ground-leg energies are the Table A5 fractions. The taxi
     power is 7 % of the take-off-field power, so these times (20–78 min) are an energy
     equivalent of Table A5, not physical taxi times.

   The script asserts that the overrides took effect: in blocks 1–2 the rating equals
   max(mission peak, take-off/OEI) with no lapse; in block 2 the installed P/W equals the
   paper rule within 2 %.

## Results

### Design point (Table 5)

| | PhlyGreen | Method A | Method B |
|---|---|---|---|
| W/S (landing wall) | 1,958 N/m² | 1,957 | 1,958 |
| Shaft P/W (AEO climb constraint, / (0.7 · 0.9)) | 18.73 W/N | 18.65 | 18.63 |

The constraint analysis matches within 0.5 %.

### Paper rules (block 2)

| Case | MTOM PG | MTOM A / B | Δ vs A / B | Hybrid penalty PG | A / B | Band |
|---|---|---|---|---|---|---|
| Conventional 396 km | 6,182 | 6,216 / 6,259 | −0.5 / −1.2 % | | | pass |
| Parallel 396 km | 6,313 | 6,361 / 6,385 | −0.8 / −1.1 % | +2.1 % | +2.3 / +2.0 % | pass |
| Serial 396 km | 8,216 | 8,295 / 8,246 | −1.0 / −0.4 % | +32.9 % | +33.4 / +31.7 % | pass (±8 %) |
| Conventional 1,280 km | 6,282 | 6,364 / 6,446 | −1.3 / −2.5 % | | | pass |
| Parallel 1,280 km | 6,910 | 7,058 / 7,102 | −2.1 / −2.7 % | +10.0 % | +10.9 / +10.2 % | pass |
| Serial 1,280 km | 12,037 | 12,518 / 12,354 | −3.8 / −2.6 % | +91.6 % | +96.7 / +91.7 % | pass (±8 %) |
| Conventional 2,361 km | 6,599 | 7,083 / 7,182 | −6.8 / −8.1 % | | | **fail** vs B |
| Parallel 2,361 km | 11,469 | 13,472 / 13,363 | −14.9 / −14.2 % | +73.8 % | +90.2 / +86.1 % | **fail** |

Component masses (OEM, fuel, battery, GT, generator, motor, wing area) are printed by the script
next to both methods. The serial generator and motor (254 / 255 kg at 396 km) fall between
method A (256 / 256) and method B (243 / 244).

**Diagnosis.** With OEM′ = 0.545 MTOM, MTOM = payload / (1 − 0.545 − f_fuel − f_bat − f_PT), so
the three mass fractions localise every difference:

- Battery fractions agree to the third decimal in every case.
- Powertrain fractions agree within 0.003 (0.056 vs 0.055; serial 0.117 vs 0.117 / 0.114).
- Fuel fractions are consistently low: 0.082 vs 0.084 / 0.085 at 396 km, 0.317 vs 0.323 / 0.322
  at 2,361 km, i.e. about 2–3 % relative.

  At 396 km the missing fuel is about 12 kg per flight. An estimate (not computed by the
  script) of method A's idle-descent fuel, 10 % throttle over the glide, is of that order;
  the glide here burns none. At longer range the deficit grows with range,
  to roughly 1 % of the cruise fuel. That part is **unexplained**.

The 2,361 km cases fail because of the amplification 1 / (1 − 0.545 − Σf), not because of a
larger error:

- The conventional aircraft carries only 547 kg of payload and the denominator is about 0.08,
  so a 0.006 error in the fuel fraction becomes 7–8 % in MTOM (amplification ≈ 13).
- The parallel hybrid adds a 7 % battery fraction and the denominator falls to about 0.04
  (amplification ≈ 25).

These two cases are kept in the output as a sensitivity test. The band is not widened for them.

### PhlyGreen default lapse (block 0)

| Case | MTOM PG | Δ vs A / B | Shaft P/W | Hybrid penalty PG | A / B |
|---|---|---|---|---|---|
| Conventional 396 km | 6,167 | −0.8 / −1.5 % | 19.27 W/N | | |
| Parallel 396 km | 6,304 | −0.9 / −1.3 % | 18.99 | +2.2 % | +2.3 / +2.0 % |
| Serial 396 km | 8,061 | −2.8 / −2.2 % | 19.22 | +30.7 % | +33.4 / +31.7 % |
| Conventional 1,280 km | 6,245 | −1.9 / −3.1 % | 19.27 | | |
| Parallel 1,280 km | 6,895 | −2.3 / −2.9 % | 18.99 | +10.4 % | +10.9 / +10.2 % |
| Serial 1,280 km | 11,571 | −7.6 / −6.3 % | 19.22 | +85.3 % | +96.7 / +91.7 % |

With its own rules PhlyGreen rates the engine on the climb peak at 3,000 m divided by the
lapse (0.80 there): 19.3 W/N, 3 % above the paper's 18.6. MTOM is within the band except
conventional 1,280 km vs method B (−3.1 %). This agreement is partly a compensation: the
paper's engine is flat rated, and the lapse here stands in for the paper's throttle and
constraint-efficiency margins (0.7 × 0.9). The serial motor (206 kg vs 244–256) is sized on
the shaft peak without a lapse, so it is lighter than the generator.

### PhlyGreen rules, flat rated (block 1)

| Case | MTOM PG | Δ vs A / B | Hybrid penalty PG | A / B |
|---|---|---|---|---|
| Conventional 396 km | 5,953 | −4.2 / −4.9 % | | |
| Parallel 396 km | 6,101 | −4.1 / −4.4 % | +2.5 % | +2.3 / +2.0 % |
| Serial 396 km | 7,511 | −9.4 / −8.9 % | +26.2 % | +33.4 / +31.7 % |
| Conventional 1,280 km | 5,925 | −6.9 / −8.1 % | | |
| Parallel 1,280 km | 6,544 | −7.3 / −7.9 % | +10.4 % | +10.9 / +10.2 % |
| Serial 1,280 km | 10,015 | −20.0 / −18.9 % | +69.0 % | +96.7 / +91.7 % |

The installed shaft power is 15.4–15.5 W/N instead of 18.6 W/N. With a flat-rated engine,
PhlyGreen's rule rates it on the 8 m/s climb at η_p 0.8 and full power. The paper rates it on
the same climb at η_p 0.7 and throttle 0.9, i.e. with a 27 % margin. (The constraint-diagram
`DesignPW` does not feed the rating at all.) The serial hybrid, in which GT, generator and
motor all scale with this power, amplifies the difference. Block 0 shows that this is not a
general under-rating: with PhlyGreen's own lapse the rating is 19.3 W/N.

Even with this rating difference, the parallel hybrid penalty (+2.5 %, +10.4 %) is within one
point of both methods.

## Not reproduced

- **Fully electric configuration** (Table A4, 396 km): PhlyGreen has no battery-only
  configuration.
- **Baseline with the TPE331 surrogate** (Table A3): the surrogate is not published.
