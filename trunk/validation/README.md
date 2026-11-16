# Validation

Quantitative validation of PhlyGreen designs against published reference aircraft.


| ID | aircraft | configuration | script | dossier | status |
|----|----------|---------------|--------|---------|--------|
| A320 | Airbus A320-200 (A320-214, CFM56-5B4) | `Turbofan`, Class-I | `a320_reference.py` | `a320_reference.md` | see script output |
| H2-ATR42 | hydrogen fuel-cell ATR 42 variant vs published fuel-cell regional designs (Svensson et al. 2024 mission) | `Hydrogen`, Class-I | `hydrogen_atr42_reference.py` | `docs/user-guide/reference-aircraft.md` §2 | see script output |
| HE-DO228 | literature benchmark: Do 228NG-class commuter, conventional / parallel / serial hybrid, Finger et al., J. Aircraft 59(3) 2022 (code-to-code, two published sizing methods) | `Traditional`, `Hybrid` (Parallel, Serial), Class-I | `finger2022_do228_hybrid_reference.py` | `finger2022_do228_hybrid_reference.md` | paper rules: 6 of 8 cases within band; 2,361 km cases fail (amplification, see dossier) |

### Literature cases screened and not used

| Paper | Why not |
|---|---|
| Marciello et al., *Aerospace* 10 (2023) 165, hybrid-electric regional (ICE / fuel cell + battery) | sized with distributed propulsion and aero-propulsive lift (Patterson), which PhlyGreen does not model; no CD0, e, CL,max, SFC |
| Eissele et al., *Aerospace* 10 (2023) 277, 50-seat fuel cell + battery (HAIQU) | two fuel-cell masses with no stated scope: "PEMFC System Mass" 1,020 kg (Table 11) and "Fuel Cell System" 2,780 kg (Table 12); no polar, cell design point or heating-value basis; battery sized by a 10-min emergency rule |
| Svensson et al., *Int. J. Hydrogen Energy* 61 (2024) 650, fuel-cell ATR 42 | no polar or efficiency chain; TMS mass not reported; the power-to-weight basis does not close (0.192 kW/kg × 21,049 kg = 4.04 MW vs 3.68 MW net fuel-cell power). Kept only as the context comparison of H2-ATR42 |

## Rules

1. **Do not report agreement against unverified numbers.** Every reference value carries its
   source in the dossier, labelled *primary* (certification / manufacturer) or *secondary*
   (industry reference). Anything unsourced is marked `TO VERIFY` and is excluded from the
   comparison rather than quietly compared against.
2. **Reference values are inputs, never fitting targets.** Where PhlyGreen disagrees, the
   disagreement is reported and diagnosed — it is not calibrated away.
3. Known model limitations that bias a comparison are stated *with their sign* next to the
   affected row.

Run:

```bash
cd trunk && python validation/a320_reference.py
cd trunk && python validation/hydrogen_atr42_reference.py
cd trunk && python validation/finger2022_do228_hybrid_reference.py
```

Figures are written to `validation/figures/` (headless, `matplotlib.use("Agg")`).
