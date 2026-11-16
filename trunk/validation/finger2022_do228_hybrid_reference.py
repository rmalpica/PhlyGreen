"""Hybrid-electric Do 228 benchmark of Finger et al. (2022), reproduced with PhlyGreen.

Reference
---------
D. F. Finger, R. de Vries, R. Vos, C. Braun, C. Bil, "Cross-Validation of Hybrid-Electric
Aircraft Sizing Methods", Journal of Aircraft 59(3) (2022) 742-760, doi:10.2514/1.C035907
(open access: https://pure.tudelft.nl/ws/portalfiles/portal/121748868/1.C035907.pdf).

Two independent sizing tools (method A, FH Aachen / RMIT; method B, TU Delft) size a
Do 228NG-class 19-seat commuter with a conventional, a parallel-hybrid and a serial-hybrid
powertrain, on one common set of inputs. The comparison targets are their Table A4
("HEP comparison study": constant gas-turbine efficiency, no contingency fuel). The two
methods agree with each other within ~2 % in MTOM; that spread is the yardstick here.

Every input, its source and the acceptance band are in ``finger2022_do228_hybrid_reference.md``.

Three blocks are printed:

0. **PhlyGreen default lapse.** The paper's inputs with every PhlyGreen rule, including its
   Class-I power lapse (rho/rho0)^0.75 (396 and 1,280 km only).
1. **PhlyGreen rules, flat rated.** As block 0, but with the paper's flat-rated engine (full
   power at every altitude, p. 747): the gas turbine is rated on max(mission peak, take-off,
   OEI) and the ground legs follow the ICAO LTO defaults.
2. **Paper rules.** Flat rated, and Two rules of the paper replace PhlyGreen's: the installed shaft power is
   the constraint power divided by the paper's per-constraint propulsive efficiency and
   throttle (Table A2: take-off 0.7 x 1, AEO climb 0.7 x 0.9, OEI climb 0.65 x 1), and the
   ground-leg energies are the fractions of Table A5. Nothing is fitted to the paper's masses.

Run from ``trunk/``:

    python validation/finger2022_do228_hybrid_reference.py
"""

import warnings

import numpy as np

import PhlyGreen as pg
import PhlyGreen.Utilities.Atmosphere as ISA
import PhlyGreen.Utilities.Speed as Speed
from PhlyGreen.config import (AircraftConfig, AerodynamicsConfig, ConstraintsConfig,
                              MissionConfig, EnergyConfig, CellConfig, StagesConfig, Segment)

G = 9.81
KM_PER_NM = 1.852

# --- reference results: Table A4 of the paper -------------------------------------------
# (configuration, range [km]) -> {method: (MTOM, OEM, m_fuel, m_bat, m_GT, m_GEN, m_EM, S)}
# masses in kg, S in m^2. OEM includes the powertrain (GT, generator, motor), not the battery.
TABLE_A4 = {
    ('Conventional', 396):  {'A': (6216, 3731, 525, 0, 343, 0, 0.0, 31.1),
                             'B': (6259, 3770, 529, 0, 345, 0, 0.0, 31.4)},
    ('Conventional', 1280): {'A': (6364, 3820, 1219, 0, 352, 0, 0.0, 31.9),
                             'B': (6446, 3883, 1238, 0, 356, 0, 0.0, 32.3)},
    ('Conventional', 2361): {'A': (7083, 4252, 2285, 0, 391, 0, 0.0, 35.5),
                             'B': (7182, 4325, 2310, 0, 396, 0, 0.0, 36.0)},
    ('Parallel', 396):      {'A': (6361, 3803, 486, 113, 316, 0, 19.7, 31.9),
                             'B': (6385, 3830, 481, 115, 317, 0, 18.9, 32.0)},
    ('Parallel', 1280):     {'A': (7058, 4219, 1222, 292, 351, 0, 21.8, 35.4),
                             'B': (7102, 4259, 1222, 296, 352, 0, 21.0, 35.6)},
    ('Parallel', 2361):     {'A': (13472, 8054, 3924, 947, 670, 0, 41.6, 67.5),
                             'B': (13363, 8014, 3863, 939, 663, 0, 39.5, 66.9)},
    ('Serial', 396):        {'A': (8295, 5490, 697, 148, 457, 256, 256, 41.6),
                             'B': (8246, 5452, 686, 148, 453, 243, 244, 41.3)},
    ('Serial', 1280):       {'A': (12518, 8284, 2389, 519, 690, 386, 387, 62.7),
                             'B': (12354, 8168, 2348, 513, 679, 364, 365, 61.9)},
}
# Payload of each mission (paper Fig. 3 / Table A4) [kg].
PAYLOAD = {396: 1960.0, 1280: 1325.0, 2361: 547.0}
# Design point of both methods (Table 5): W/S [N/m^2] and shaft P/W [W/N].
PAPER_WS = {'A': 1957.0, 'B': 1958.0}
PAPER_PW = {'A': 18.65, 'B': 18.63}

# Table A5: taxi-out & take-off / landing & taxi-in energy, fraction of the total energy.
GROUND_FRACTIONS = {
    ('Conventional', 396): (0.026, 0.016), ('Conventional', 1280): (0.013, 0.008),
    ('Conventional', 2361): (0.008, 0.005),
    ('Parallel', 396): (0.021, 0.007), ('Parallel', 1280): (0.009, 0.003),
    ('Parallel', 2361): (0.006, 0.002),
    ('Serial', 396): (0.022, 0.007), ('Serial', 1280): (0.009, 0.003),
}

# --- inputs (Tables 2, 4, 7, A1, A2 of the paper) ------------------------------------------
H_P = 0.1                      # shaft-power hybridization ratio, every segment (p. 751)
ETA_GT = 0.2112                # constant gas-turbine efficiency (p. 750)
ETA_EM = 0.95                  # equivalent electric-machine efficiency (p. 750)
ETA_PROP_MISSION = 0.80        # propulsive efficiency, every mission segment (Table A2)

# Supplied-power ratio Phi = P_bat / (P_bat + P_fuel) from H_P (paper Eq. 4, gearbox and PMAD
# efficiencies 1). This is PhlyGreen's 'phi'.
PHI = {
    'Conventional': 0.0,
    'Parallel': 1.0 / (1.0 + (ETA_EM / ETA_GT) * (1.0 - H_P) / H_P),
    'Serial': 1.0 / (1.0 + (1.0 - H_P) / (H_P * ETA_GT * ETA_EM)),
}

# Drag polar, paper Eq. 5: Cd = 0.029 + k (Cl - 0.17)^2, k = 1/(pi A e), A = 9, e = 0.63.
# PhlyGreen's quadratic polar is Cd = Cd0 + (kv + ki) Cl^2 - 2 kv ClMin Cl, with
# kv = AerodynamicsConfig.kv (default 0.01, set explicitly here) and ki = 1/(pi AR e). The
# same parabola is obtained with ki = k - kv and kv ClMin = k * 0.17, i.e. the equivalent
# inputs below.
AR = 9.0
K_PAPER = 1.0 / (np.pi * AR * 0.63)
KV_PHLYGREEN = 0.01
E_EQUIVALENT = 1.0 / (np.pi * AR * (K_PAPER - KV_PHLYGREEN))
CLMIN_EQUIVALENT = K_PAPER * 0.17 / KV_PHLYGREEN
CD0_EQUIVALENT = 0.029 + K_PAPER * 0.17 ** 2

CL_MAX_CLEAN = 1.70
CL_MAX_TAKEOFF = CL_MAX_CLEAN + 0.73     # Table A1
CL_MAX_LANDING = CL_MAX_CLEAN + 0.97     # Table A1
V_STALL_LANDING = 34.6                   # [m/s] Table A2 (Table 2: 34.5)
DESIGN_WS = 1958.0                       # [N/m^2] the paper's design point (Table 5, method B)

# Climb: 1.2 V_s clean (method B, Table A2 footnote c) at the paper's AEO ROC of 8 m/s
# (Table 2). 1.2 V_s at constant lift coefficient is a constant EAS.
EAS_CLIMB = 1.2 * np.sqrt(2.0 * DESIGN_WS / (1.225 * CL_MAX_CLEAN))
ROC_CLIMB = 8.0
# Descent: idle glide at best L/D (method A, p. 745), with the paper's polar.
CL_BEST_LD = np.sqrt(0.029 / K_PAPER + 0.17 ** 2)
LD_MAX = CL_BEST_LD / (0.029 + K_PAPER * (CL_BEST_LD - 0.17) ** 2)
EAS_DESCENT = np.sqrt(2.0 * DESIGN_WS / (1.225 * CL_BEST_LD))


def _tas(eas, altitude):
    return Speed.EAS2TAS(eas, altitude)


def _climb(name, h0, h1, phi):
    """Constant-EAS climb at ROC_CLIMB, flown as one segment at the mid-altitude TAS."""
    v = _tas(EAS_CLIMB, 0.5 * (h0 + h1))
    return Segment(name, 'ConstantRateClimb',
                   {'CB': ROC_CLIMB / v, 'Speed': v, 'StartAltitude': h0, 'EndAltitude': h1},
                   phi_start=phi, phi_end=phi)


def _descent(name, h0, h1, phi):
    """Best-L/D glide (gradient -1/(L/D)max) at the mid-altitude TAS."""
    v = _tas(EAS_DESCENT, 0.5 * (h0 + h1))
    return Segment(name, 'ConstantRateDescent',
                   {'CB': -1.0 / LD_MAX, 'Speed': v, 'StartAltitude': h0, 'EndAltitude': h1},
                   phi_start=phi, phi_end=phi)


def build_config(kind, range_km, ground_times=None, flat_rated=True):
    """AircraftConfig of one case of the paper. ``kind``: 'Conventional', 'Parallel', 'Serial'.

    ``ground_times`` = (taxi-out, take-off, taxi-in) [min] replaces the ICAO defaults.
    ``flat_rated``: the paper's turboprop is flat rated, "able to produce maximum power at
    all combinations of flight speed and altitude considered in this study" (p. 747); it is
    flat rated here up to the cruise altitude (3,000 m), the highest point flown or
    constrained, so the lapse is 1 everywhere.
    """
    phi = PHI[kind]
    mission_stages = StagesConfig(segments=[
        Segment('Takeoff', phi=phi),
        _climb('Climb1', 0, 1000, phi), _climb('Climb2', 1000, 2000, phi),
        _climb('Climb3', 2000, 3000, phi),
        Segment('Cruise', 'ConstantMachCruise',
                {'Mach': Speed.TAS2Mach(115.0, 3000.0), 'Altitude': 3000},
                phi_start=phi, phi_end=phi),
        _descent('Descent1', 3000, 0, phi),
    ])
    diversion_stages = StagesConfig(segments=[
        _climb('Climb1', 0, 1000, phi),
        Segment('Cruise', 'ConstantMachCruise',
                {'Mach': Speed.TAS2Mach(82.0, 1000.0), 'Altitude': 1000},
                phi_start=phi, phi_end=phi),
        _descent('Descent1', 1000, 0, phi),
    ])
    loiter_stages = StagesConfig(segments=[
        Segment('Cruise', 'ConstantMachCruise',
                {'Mach': Speed.TAS2Mach(53.0, 450.0), 'Altitude': 450},
                phi_start=phi, phi_end=phi),
    ])

    # Constraint diagram. Take-off, AEO / OEI climb and landing are the paper's requirements
    # (Table 2); cruise, turn, ceiling and acceleration are not requirements of the paper and
    # are set to non-binding level-flight points at the cruise condition.
    constraints = ConstraintsConfig(disa=0.0, phases={
        'Cruise':       {'Speed': 115, 'Speed Type': 'TAS', 'Beta': 0.95, 'Altitude': 3000.},
        'AEO Climb':    {'Speed': EAS_CLIMB, 'Speed Type': 'TAS', 'Beta': 1.0, 'Altitude': 0.,
                         'ROC': ROC_CLIMB},
        'OEI Climb':    {'Speed': EAS_CLIMB, 'Speed Type': 'TAS', 'Beta': 1.0, 'Altitude': 0.,
                         'Climb Gradient': 2.0 / EAS_CLIMB},
        'Take Off':     {'Speed': 1.2 * V_STALL_LANDING, 'Speed Type': 'TAS', 'Beta': 1.,
                         'Altitude': 0., 'kTO': 1.2, 'sTO': 793},
        'Landing':      {'Speed': 1.23 * V_STALL_LANDING, 'Speed Type': 'TAS', 'Altitude': 0.},
        'Turn':         {'Speed': 115, 'Speed Type': 'TAS', 'Beta': 0.95, 'Altitude': 3000,
                         'Load Factor': 1.0},
        'Ceiling':      {'Speed': Speed.TAS2Mach(115.0, 3000.0), 'Beta': 0.95, 'Altitude': 3000,
                         'HT': 0.0},
        'Acceleration': {'Mach 1': 0.30, 'Mach 2': 0.31, 'DT': 600, 'Altitude': 3000,
                         'Beta': 0.95},
    })

    aerodynamics = AerodynamicsConfig(
        take_off_cl=CL_MAX_TAKEOFF, landing_cl=CL_MAX_LANDING,
        minimum_cl=CLMIN_EQUIVALENT, cd0=CD0_EQUIVALENT, kv=KV_PHLYGREEN,
        analytic_polar={'type': 'Quadratic', 'input': {'AR': AR, 'e_osw': E_EQUIVALENT}})

    taxi_out, takeoff, taxi_in = ground_times if ground_times else (13.0, 0.7, 13.0)
    mission = MissionConfig(
        range_mission=range_km / KM_PER_NM, range_diversion=270.0 / KM_PER_NM,
        time_loiter=30, payload_weight=PAYLOAD[range_km],
        # The paper's MTOM has no crew term (crew are in the OEM) and no contingency fuel.
        crew_weight=0.0,
        # Weight.Hybrid brackets the take-off mass in [10 t, 60 t]; this aircraft is lighter.
        wto_lower_limit=2000.0,
        taxi_out_time=taxi_out, takeoff_time=takeoff, taxi_in_time=taxi_in)

    energy = EnergyConfig(
        Ef=42.8e6, contingency_fuel=0.0,
        gt_flat_rating_altitude=3000.0 if flat_rated else None,
        eta_gas_turbine_model='constant', eta_gas_turbine=ETA_GT,
        eta_gearbox=1.0, eta_pmad=1.0,
        eta_propulsive_model='constant', eta_propulsive=ETA_PROP_MISSION,
        eta_electric_motor=ETA_EM, eta_electric_motor_1=ETA_EM, eta_electric_motor_2=ETA_EM,
        # GT 3.31 kW/kg; generator and motor 5.92 kW/kg, which already holds the converters
        # and a 30 % electrical-system penalty, so the PMAD carries no extra mass.
        specific_power_powertrain=[3310.0, 5920.0], specific_power_generator=5920.0,
        specific_power_pmad=1e12)

    extra = {}
    if kind != 'Conventional':
        extra = dict(hybrid_type=kind,
                     cell=CellConfig(cell_class='I', specific_energy=1500, specific_power=6000,
                                     minimum_soc=0.2))
    return AircraftConfig(
        configuration='Traditional' if kind == 'Conventional' else 'Hybrid',
        # 'DO228': empty mass = 0.545 MTOM, which is method A's OEM' (OEM without the
        # powertrain, Table 1). The powertrain is added on top (avoid_powertrain_double_count
        # stays False), as in the paper.
        aircraft_type='DO228', weight_class='I', design_wing_loading=DESIGN_WS,
        aerodynamics=aerodynamics, constraints=constraints, mission=mission, energy=energy,
        mission_stages=mission_stages, diversion_stages=diversion_stages,
        loiter_stages=loiter_stages, **extra)


def paper_rule_propulsive_power(aircraft):
    """Take-off / climb propulsive power with the paper's engine-rating rule.

    The installed shaft power is the largest constraint power divided by the paper's
    propulsive efficiency x throttle of that constraint (Table A2). It is returned as the
    propulsive power the mission expects, i.e. times the mission propulsive efficiency.
    """
    perf = aircraft.performance
    mission = aircraft.mission

    def propulsive_power(WTO):
        ws = aircraft.DesignWTOoS
        p_takeoff = mission._takeoff_power_phlygreen(WTO)
        p_aeo = WTO * perf.PoWTO(ws, 1.0, ROC_CLIMB, 1.0, 0.0, 0.0, EAS_CLIMB, 'TAS')
        p_oei = WTO * perf.OEIClimb(ws, 1.0, 2.0, 1.0, 0.0, 0.0, EAS_CLIMB, 'TAS')
        shaft = max(p_takeoff / (0.7 * 1.0), p_aeo / (0.7 * 0.9), p_oei / (0.65 * 1.0))
        return ETA_PROP_MISSION * shaft

    return propulsive_power


def design(kind, range_km, rules, ground_times=None, flat_rated=True):
    """Size one case. ``rules``: 'phlygreen' or 'paper'."""
    cfg = build_config(kind, range_km, ground_times, flat_rated)
    aircraft = pg.build_aircraft()
    if rules == 'paper':
        aircraft.mission._takeoff_power_phlygreen = aircraft.mission._takeoff_power
        aircraft.mission._worst_case_propulsive_power = paper_rule_propulsive_power(aircraft)
    aircraft.configure(cfg)
    check_overrides(aircraft, kind, rules, flat_rated)
    return aircraft


def check_overrides(aircraft, kind, rules, flat_rated):
    """Fail loudly if a script-level override did not take effect (e.g. after a rename of
    the private method it replaces), instead of silently reverting to PhlyGreen's rules."""
    m, pt = aircraft.mission, aircraft.powertrain
    if flat_rated:
        # Flat rated, the climb peak (at up to 3,000 m) is not scaled up by a lapse.
        assert np.isclose(pt.engineRating, max(m.Max_PEng, m.TO_PP)), "flat rating not applied"
    if rules != 'paper':
        return
    w, pt = aircraft.weight, aircraft.powertrain
    installed = pt.engineRating
    if kind == 'Parallel':
        installed += pt.WMotor * 5920.0     # GT + electric motor shaft power
    elif kind == 'Serial':
        installed = max(pt.WMotor - pt.WGenerator, 0.0) * 5920.0   # motor shaft power
    ps_w = installed / (w.WTO * G)
    rule = paper_rule_propulsive_power(aircraft)(w.WTO) / ETA_PROP_MISSION / (w.WTO * G)
    assert abs(ps_w / rule - 1.0) < 0.02, (
        f"paper engine-rating rule not applied: installed {ps_w:.2f} W/N, rule {rule:.2f} W/N")


def design_with_table_a5_ground(kind, range_km, iterations=4):
    """Paper rules, with the taxi times set so that the ground-leg energies are the
    Table A5 fractions of the total energy (fixed point on the taxi times; the 0.7-min
    take-off leg is kept)."""
    f_out, f_in = GROUND_FRACTIONS[(kind, range_km)]
    times = (13.0, 0.7, 13.0)
    for _ in range(iterations):
        aircraft = design(kind, range_km, 'paper', times)
        w, m = aircraft.weight, aircraft.mission
        e_total = w.Wf * w.ef + (w.TotalEnergies[1] if kind != 'Conventional' else 0.0)
        (_, _, p_taxi), (_, t_to, p_to) = m._ground_fuel_legs_out
        p_taxi_total = p_taxi / (1.0 - PHI[kind])   # fuel + battery
        p_to_total = p_to / (1.0 - PHI[kind])
        taxi_out = max(f_out * e_total - t_to * p_to_total, 0.0) / p_taxi_total / 60.0
        taxi_in = f_in * e_total / p_taxi_total / 60.0
        times = (taxi_out, 0.7, taxi_in)
    aircraft = design(kind, range_km, 'paper', times)
    aircraft.ground_times = times
    return aircraft


def ground_fractions(aircraft, kind):
    """(taxi-out + take-off, taxi-in) energy as fractions of the total energy."""
    w, m = aircraft.weight, aircraft.mission
    e_total = w.Wf * w.ef + (w.TotalEnergies[1] if kind != 'Conventional' else 0.0)
    scale = 1.0 / (1.0 - PHI[kind])
    e_out = sum(t * p for _, t, p in m._ground_fuel_legs_out) * scale
    e_in = sum(t * p for _, t, p in m._ground_fuel_legs_in) * scale
    return e_out / e_total, e_in / e_total


def masses(aircraft, kind):
    """(MTOM, OEM, m_fuel, m_bat, m_GT, m_GEN, m_EM, S) in the paper's definitions."""
    w, pt = aircraft.weight, aircraft.powertrain
    m_gen = getattr(pt, 'WGenerator', 0.0) if kind == 'Serial' else 0.0
    m_em = (pt.WMotor - m_gen) if kind != 'Conventional' else 0.0
    m_bat = w.WBat if kind != 'Conventional' else 0.0
    oem = w.WStructure + pt.WThermal + m_gen + m_em
    wing_area = w.WTO * G / aircraft.DesignWTOoS
    return (w.WTO, oem, w.Wf, m_bat, pt.WThermal, m_gen, m_em, wing_area)


def print_block(title, results):
    print(f"\n=== {title} ===")
    print(f"{'case':18s} {'':3s} {'MTOM':>7s} {'OEM':>6s} {'fuel':>6s} {'bat':>5s} {'GT':>5s} "
          f"{'GEN':>5s} {'EM':>5s} {'S':>5s} {'Ps/W':>6s}  {'dMTOM vs A / B':>16s}")
    for (kind, rng), (ac, mm) in results.items():
        ref = TABLE_A4[(kind, rng)]
        ps_w = ac.powertrain.engineRating / (mm[0] * G)
        if kind == 'Parallel':   # installed shaft power = GT + EM
            ps_w = (ac.powertrain.engineRating + mm[6] * 5920.0) / (mm[0] * G)
        d_a = 100 * (mm[0] / ref['A'][0] - 1)
        d_b = 100 * (mm[0] / ref['B'][0] - 1)
        label = f"{kind} {rng} km"
        print(f"{label:18s} {'PG':3s} {mm[0]:7.0f} {mm[1]:6.0f} {mm[2]:6.0f} {mm[3]:5.0f} "
              f"{mm[4]:5.0f} {mm[5]:5.0f} {mm[6]:5.1f} {mm[7]:5.1f} {ps_w:6.2f}  "
              f"{d_a:+6.1f} / {d_b:+5.1f} %")
        for meth in ('A', 'B'):
            r = ref[meth]
            print(f"{'':18s} {meth:3s} {r[0]:7.0f} {r[1]:6.0f} {r[2]:6.0f} {r[3]:5.0f} "
                  f"{r[4]:5.0f} {r[5]:5.0f} {r[6]:5.1f} {r[7]:5.1f}")


def print_fractions(title, results):
    """Fuel, battery and powertrain mass per unit MTOM: with OEM' = 0.545 MTOM these three
    fractions fix MTOM = payload / (1 - 0.545 - sum), so they localise any difference."""
    print(f"\n--- {title}: mass fractions of MTOM (PhlyGreen | method A | method B) ---")
    print(f"{'case':18s} {'fuel':>20s} {'battery':>20s} {'powertrain':>20s}")
    for (kind, rng), (ac, mm) in results.items():
        ref = TABLE_A4[(kind, rng)]

        def frac(v):
            return (v[2] / v[0], v[3] / v[0], (v[4] + v[5] + v[6]) / v[0])
        pg_f, a_f, b_f = frac(mm), frac(ref['A']), frac(ref['B'])
        cols = [f"{pg_f[i]:.3f} {a_f[i]:.3f} {b_f[i]:.3f}" for i in range(3)]
        print(f"{kind + ' ' + str(rng) + ' km':18s} {cols[0]:>20s} {cols[1]:>20s} {cols[2]:>20s}")


def print_hybrid_penalty(title, results):
    """MTOM of each hybrid relative to the conventional aircraft on the same mission."""
    print(f"\n--- {title}: MTOM of the hybrid / MTOM of the conventional - 1 ---")
    print(f"{'case':18s} {'PhlyGreen':>10s} {'method A':>10s} {'method B':>10s}")
    for (kind, rng), (ac, mm) in results.items():
        if kind == 'Conventional' or ('Conventional', rng) not in results:
            continue
        conv = results[('Conventional', rng)][1][0]
        ref, ref_c = TABLE_A4[(kind, rng)], TABLE_A4[('Conventional', rng)]
        print(f"{kind + ' ' + str(rng) + ' km':18s} {100 * (mm[0] / conv - 1):+9.1f}% "
              f"{100 * (ref['A'][0] / ref_c['A'][0] - 1):+9.1f}% "
              f"{100 * (ref['B'][0] / ref_c['B'][0] - 1):+9.1f}%")


def print_design_point(aircraft):
    """Constraint analysis at the paper's wing loading, against Table 5."""
    pw_thrust = aircraft.DesignPW / G     # [W/N], thrust power (no propulsive efficiency)
    landing_ws = float(np.asarray(aircraft.constraint.WTOoSLanding)[0])
    print("\n=== Design point (Table 5) ===")
    print(f"landing (stall) wall W/S       {landing_ws:7.0f} N/m^2   paper 1957 (A) / 1958 (B)")
    print(f"constraint thrust P/W at 1958  {pw_thrust:7.2f} W/N")
    print(f"  / (eta_p 0.7 x throttle 0.9) {pw_thrust / 0.63:7.2f} W/N     "
          f"paper 18.65 (A) / 18.63 (B)  (AEO climb sets the point, p. 748)")


CASES = [('Conventional', 396), ('Parallel', 396), ('Serial', 396),
         ('Conventional', 1280), ('Parallel', 1280), ('Serial', 1280),
         ('Conventional', 2361), ('Parallel', 2361)]


def main():
    warnings.simplefilter("ignore")
    print(f"phi (supplied-power ratio) from H_P = {H_P}: parallel {PHI['Parallel']:.4f}, "
          f"serial {PHI['Serial']:.4f}")
    print(f"polar: (L/D)max {LD_MAX:.2f} at Cl {CL_BEST_LD:.2f} (paper: 16 at 0.75); "
          f"climb {ROC_CLIMB} m/s at {EAS_CLIMB:.1f} m/s EAS; glide descent at "
          f"{EAS_DESCENT:.1f} m/s EAS")

    default_lapse = {}
    for kind, rng in CASES:
        if rng == 2361:
            continue
        ac = design(kind, rng, 'phlygreen', flat_rated=False)
        default_lapse[(kind, rng)] = (ac, masses(ac, kind))
    print_block("0. PhlyGreen default lapse (rho/rho0)^0.75; ICAO ground legs", default_lapse)
    print_hybrid_penalty("0. PhlyGreen default lapse", default_lapse)

    native = {}
    for kind, rng in CASES:
        ac = design(kind, rng, 'phlygreen')
        native[(kind, rng)] = (ac, masses(ac, kind))
    print_design_point(native[('Conventional', 396)][0])
    print_block("1. PhlyGreen rules, flat rated (engine rated on max(mission peak, take-off, "
                "OEI); ICAO ground legs)", native)
    print_fractions("1. PhlyGreen rules", native)
    print_hybrid_penalty("1. PhlyGreen rules", native)

    paper = {}
    for kind, rng in CASES:
        ac = design_with_table_a5_ground(kind, rng)
        paper[(kind, rng)] = (ac, masses(ac, kind))
    print_block("2. Paper rules (engine rated per Table A2; ground legs per Table A5)", paper)
    print("\n--- 2. Paper rules: ground-leg energy fractions, achieved vs Table A5 ---")
    print("    (taxi times at 7 % of the take-off-field power: an energy equivalent of Table A5,"
          " not physical times)")
    for (kind, rng), (ac, mm) in paper.items():
        f_out, f_in = ground_fractions(ac, kind)
        t_out, t_in = GROUND_FRACTIONS[(kind, rng)]
        taxi_out, _, taxi_in = ac.ground_times
        print(f"{kind + ' ' + str(rng) + ' km':18s} out {100 * f_out:4.2f} % (A5 {100 * t_out:.1f} %)"
              f"   in {100 * f_in:4.2f} % (A5 {100 * t_in:.1f} %)"
              f"   taxi-out {taxi_out:5.1f} min, taxi-in {taxi_in:5.1f} min")
    print_fractions("2. Paper rules", paper)
    print_hybrid_penalty("2. Paper rules", paper)


if __name__ == "__main__":
    main()
