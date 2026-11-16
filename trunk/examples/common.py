"""Baseline aircraft configurations shared by the examples.

These build a small regional turboprop (ATR-like) design specification using the typed
config objects from ``PhlyGreen.config``. Read the comments, then change numbers and re-run
an example to see how the design responds.

Two baselines are provided:

* :func:`traditional_config` — a conventional (fuel-only) aircraft. Fast to size; good for
  parameter sweeps, optimization and uncertainty studies.
* :func:`hybrid_config` — a parallel hybrid-electric aircraft with a battery.

Both return a fully-validated :class:`PhlyGreen.config.AircraftConfig`.
"""

import PhlyGreen.Utilities.Units as Units
from PhlyGreen.config import (
    AircraftConfig, AerodynamicsConfig, ConstraintsConfig, MissionConfig,
    EnergyConfig, CellConfig, WellToTankConfig, ClimateImpactConfig,
    StagesConfig, Segment, TankConfig, TMSConfig,
)


# --- the constraint diagram (sizing requirements) ---------------------------
# Each entry is one point the aircraft must satisfy: a speed, the altitude, the weight
# fraction (Beta) at which it applies, and any phase-specific extras (takeoff distance,
# climb gradient, ...). DISA is the temperature offset from the standard atmosphere.
# The take-off field length, the AEO-climb speed and the climb schedule below reproduce the
# published ATR 42-600 figures (ATR factsheet: take-off distance 1,107 m at MTOW/ISA/SL,
# optimum climb speed 160 KCAS, rate of climb 1,851 ft/min at ISA/SL/MTOW, 12.7 min to FL170).
# With them the kerosene baseline lands within ~2 % of the real MTOW and OEW (18.2 vs 18.6 t,
# 11.57 vs 11.55 t) and 3 % above the highest published rating (3.68 vs 3.58 MW, 2 x 2,400 SHP
# one-engine take-off / max continuous); see docs/user-guide/reference-aircraft.md.
def _constraints():
    return ConstraintsConfig(disa=0.0, phases={
        'Cruise':       {'Speed': 0.5, 'Speed Type': 'Mach', 'Beta': 0.95, 'Altitude': 8000.},
        'AEO Climb':    {'Speed': 160, 'Speed Type': 'KCAS', 'Beta': 0.97, 'Altitude': 6000., 'ROC': 5},
        'OEI Climb':    {'Speed': 1.2 * 34.5, 'Speed Type': 'TAS', 'Beta': 1., 'Altitude': 0., 'Climb Gradient': 0.021},
        'Take Off':     {'Speed': 90, 'Speed Type': 'TAS', 'Beta': 1., 'Altitude': 100., 'kTO': 1.2, 'sTO': 1107},
        'Landing':      {'Speed': 59., 'Speed Type': 'TAS', 'Altitude': 500.},
        'Turn':         {'Speed': 210, 'Speed Type': 'KCAS', 'Beta': 0.9, 'Altitude': 5000, 'Load Factor': 1.1},
        'Ceiling':      {'Speed': 0.5, 'Beta': 0.8, 'Altitude': 9500, 'HT': 0.5},
        'Acceleration': {'Mach 1': 0.3, 'Mach 2': 0.4, 'DT': 180, 'Altitude': 6000, 'Beta': 0.9},
    })


def _aerodynamics():
    # A simple quadratic drag polar: Cd = Cd0 + Cl^2 / (pi * AR * e).
    return AerodynamicsConfig(
        # landing CLmax > take-off CLmax (landing flaps deploy further). The landing-field
        # constraint uses the *landing* value with the CS-25 approach factor (V_app = 1.23 Vs),
        # so it must be a realistic landing high-lift value, not the take-off one.
        take_off_cl=1.9, landing_cl=2.6, minimum_cl=0.20, cd0=0.017,
        analytic_polar={'type': 'Quadratic', 'input': {'AR': 11, 'e_osw': 0.8}},
    )


def _mission():
    return MissionConfig(
        range_mission=750,     # design range [nautical miles]
        range_diversion=220,   # diversion range [nautical miles]
        payload_weight=4560,   # [kg]
        crew_weight=500,       # [kg]
        # Ground segments (not in the flown profile). The values below are the defaults: the
        # ICAO Annex 16 LTO reference times (26 min of taxi at 7 % of the take-off power, split
        # out/in; 0.7 min at take-off power).
        taxi_out_time=13.0,            # [min]
        taxi_in_time=13.0,             # [min]
        taxi_power_fraction=0.07,      # [-] of the take-off propulsive power
        takeoff_time=0.7,              # [min]
        takeoff_power_fraction=1.0,    # [-] of the take-off propulsive power, over takeoff_time
        # Battery share of the taxi power (battery configurations only; 1 = electric taxi).
        # None = the take-off phi, i.e. the phi of the 'Takeoff' stage.
        taxi_phi=None,
        # ISA temperature deviation of the flown mission [K] (default 0). It sets the flight
        # performance, the fuel-cell ambient state and the TMS ram air; the constraint diagram
        # has its own deviation (ConstraintsConfig.disa).
        disa=0.0,
    )


# --- the flight profile: an ordered list of segments ------------------------
# Each segment is one phase of flight. Climbs/descents specify a gradient (CB) and a true
# airspeed; cruise specifies a Mach and altitude and automatically fills the remaining
# range. 'phi' (or phi_start/phi_end) is the hybrid supplied-power ratio — ignored for a
# Traditional aircraft, used for a Hybrid one.
# The climb is split into five short segments whose climb gradient (CB) *decreases* with
# altitude. This approximates a **constant-throttle climb**: a turbine's available power lapses
# with altitude, so a single fixed-rate climb would run the engine from light part-load near the
# ground up to a power-limited 100% near cruise (see the throttle plot in example 16). Tapering
# the climb rate keeps the gas-turbine throttle roughly constant (~0.65-0.87 on the Class-II GT,
# never power-limited). The rates run from 1,851 ft/min near the ground (the published ATR 42-600
# sea-level rate of climb) down to ~550 ft/min approaching cruise, reaching FL170 in ~12.5 min
# (published: 12.7 min).
def _mission_stages():
    return StagesConfig(segments=[
        Segment('Takeoff', phi=0.0),
        Segment('Climb1', 'ConstantRateClimb', {'CB': 0.1175, 'Speed': 80,  'StartAltitude': 100,  'EndAltitude': 1200}, phi_start=0, phi_end=0),
        Segment('Climb2', 'ConstantRateClimb', {'CB': 0.087, 'Speed': 100, 'StartAltitude': 1200, 'EndAltitude': 2600}, phi_start=0, phi_end=0),
        Segment('Climb3', 'ConstantRateClimb', {'CB': 0.056, 'Speed': 115, 'StartAltitude': 2600, 'EndAltitude': 4200}, phi_start=0, phi_end=0),
        Segment('Climb4', 'ConstantRateClimb', {'CB': 0.035, 'Speed': 125, 'StartAltitude': 4200, 'EndAltitude': 6000}, phi_start=0, phi_end=0),
        Segment('Climb5', 'ConstantRateClimb', {'CB': 0.022, 'Speed': 130, 'StartAltitude': 6000, 'EndAltitude': 8000}, phi_start=0, phi_end=0),
        Segment('Cruise', 'ConstantMachCruise', {'Mach': 0.4, 'Altitude': 8000}, phi_start=0, phi_end=0.5),
        Segment('Descent1', 'ConstantRateDescent', {'CB': -0.04, 'Speed': 90, 'StartAltitude': 8000, 'EndAltitude': 200}, phi_start=0, phi_end=0),
    ])


def _diversion_stages():
    # Same constant-throttle idea for the diversion climb (200 -> 3100 m): the climb gradient
    # tapers with altitude so the turbine throttle stays roughly constant instead of ramping up.
    return StagesConfig(segments=[
        Segment('Climb1', 'ConstantRateClimb', {'CB': 0.1175, 'Speed': 80,  'StartAltitude': 200,  'EndAltitude': 1200}, phi_start=0, phi_end=0),
        Segment('Climb2', 'ConstantRateClimb', {'CB': 0.087, 'Speed': 100, 'StartAltitude': 1200, 'EndAltitude': 2600}, phi_start=0, phi_end=0),
        Segment('Climb3', 'ConstantRateClimb', {'CB': 0.056, 'Speed': 115, 'StartAltitude': 2600, 'EndAltitude': 3100}, phi_start=0, phi_end=0),
        Segment('Cruise', 'ConstantMachCruise', {'Mach': 0.35, 'Altitude': 3100}, phi_start=0, phi_end=0),
        Segment('Descent1', 'ConstantRateDescent', {'CB': -0.04, 'Speed': 90, 'StartAltitude': 3100, 'EndAltitude': 200}, phi_start=0, phi_end=0),
    ])


def _energy():
    # Component efficiencies and specific powers of the propulsion chain.
    return EnergyConfig(
        Ef=43.5e6,                 # fuel specific energy [J/kg] (Jet-A)
        contingency_fuel=130,      # final reserve fuel [kg]
        eta_gas_turbine_model='constant', eta_gas_turbine=0.22,
        eta_gearbox=0.96,
        eta_propulsive_model='constant', eta_propulsive=0.9,
        eta_electric_motor=0.98, eta_pmad=0.99,
        eta_electric_motor_1=0.96, eta_electric_motor_2=0.96,
        specific_power_powertrain=[3900, 5000],  # [thermal, electric motor] W/kg (motor ~current SOA)
        specific_power_pmad=10000,               # power-management / inverter [W/kg] (~current SOA)
        specific_power_generator=5000,           # serial-hybrid generator [W/kg] (default: the motor value)
        # --- battery configurations only (default values) ---
        hex_specific_power_battery=1500.0,       # Class-II battery cooling: heat per HEX mass [W/kg]
        battery_capacity_fraction=1.0,           # state of health C/C_BOL (1 = beginning of life)
        battery_resistance_factor=1.0,           # state of health R/R_BOL (1 = beginning of life)
    )


def traditional_config():
    """A conventional fuel-only ATR-like aircraft (fast to size)."""
    return AircraftConfig(
        configuration='Traditional', aircraft_type='ATR', weight_class='I',
        aerodynamics=_aerodynamics(), constraints=_constraints(),
        mission=_mission(), energy=_energy(),
        mission_stages=_mission_stages(), diversion_stages=_diversion_stages(),
    )


def _energy_hydrogen(v_cell_design=0.5):
    """Energy/efficiency inputs for a hydrogen fuel-cell aircraft.

    `Ef` is the hydrogen higher heating value (141.87 MJ/kg): the stack consumes
    mdot_h2 * HHV, so the hydrogen mass is E / Ef only on the HHV basis. The fuel-cell stack is
    described by a model in the FC database plus a few design knobs.
    """
    return EnergyConfig(
        Ef=141.87e6,                       # hydrogen HHV [J/kg] (liquid-water product, LT-PEM)
        eta_gearbox=0.96, eta_pmad=0.99, eta_electric_motor=0.96,
        eta_gas_turbine_model='constant', eta_gas_turbine=0.22,
        eta_propulsive_model='constant', eta_propulsive=0.85,
        specific_power_powertrain=[3900, 10000],  # [thermal, electric motor] W/kg (~2030 motor)
        specific_power_pmad=10000,               # power-management / inverter [W/kg]
        # --- fuel-cell stack ---
        fc_model='PEMFC_GoodPerformance',  # see PhlyGreen.Systems.FuelCell.FC_Database
        i_rated=2.5,                       # [A/cm^2] fallback only: v_cell_design sets the design current density
        v_cell_design=v_cell_design,       # design cell voltage [V] (try sweeping this)
        stack_power_density=2000,          # [W/kg] (~2030 realistic stack+BoP ~2 kW/kg)
        bop_mass_ratio=0.40,               # balance-of-plant mass / stack mass
        stack_design_voltage=1000.0,       # [V] bus voltage: sets the cell count (default)
        h2_gravimetric_index=0.35,         # usable H2 / (H2 + tank) mass
        h2_fuel_margin=0.05,               # H2 loaded on top of the flown H2 (default)
        hex_specific_power_h2=5000.0,      # Class-I TMS: heat per exchanger mass [W/kg] (default)
        # --- product water and humidity (default values) ---
        fc_product_water_vapour_fraction='auto',  # from the cathode-exhaust saturation
        fc_cathode_inlet_rh=0.0,           # humidifier setting: RH at the stack temperature [-]
        fc_ambient_relative_humidity=0.0,  # weather: RH of the ambient air [-] (0 = dry ISA)
        # --- state of health (default values: beginning of life) ---
        fc_voltage_loss=0.0,               # uniform cell-voltage loss [V]
        fc_ohmic_resistance_factor=1.0,    # R_ohm / R_ohm,BOL
        fc_exchange_current_factor=1.0,    # i_star / i_star,BOL
        battery_capacity_fraction=1.0,     # C / C_BOL (fuel cell + battery only)
        battery_resistance_factor=1.0,     # R / R_BOL (fuel cell + battery only)
    )


def tms_config(tms_class='II'):
    """Thermal-management system with every input written out at its default value.

    Class I only uses ``hex_specific_power_h2`` of the EnergyConfig; every field below
    applies to Class II (geometric exchangers, pump and ram-air duct; needs CoolProp).
    """
    return TMSConfig(
        tms_class=tms_class,
        coolant='INCOMP::MEG-30%',         # CoolProp name of the coolant
        coolant_delta_t=10.0,              # coolant temperature drop over the loop [K]
        max_volume_per_unit=0.05,          # [m^3] per exchanger unit
        max_weight_per_unit=50.0,          # [kg] per exchanger unit
        max_hex_units=100,                 # max parallel units per role
        ram_air_delta_t=50.0,              # design ram-air temperature rise [K]
        ram_air_max_effectiveness=0.8,     # cap on the ram-air temperature rise
        h2_approach_delta_t=30.0,          # H2 leaves its exchanger at T_op - this [K]
        h2_supply_pressure=1.6e5,          # LH2 supply pressure [Pa]
        loop_pressure_drop=2.0e5,          # coolant-loop pressure rise of the pump [Pa]
        stack_pressure_drop=0.0,           # [Pa] of it taken by stack channels + piping (no
        #                                    sourced value; the cores share the rest)
        pump_efficiency=0.75,
        pump_motor_efficiency=0.95,
        pump_specific_power=800.0,         # [W/kg]
        pump_motor_specific_power=5000.0,  # [W/kg]
        ram_recovery=1.0,                  # fraction of the dynamic pressure the intake recovers
        takeoff_coolant_overtemperature=0.0,  # [K] coolant above T_op at take-off only
    )


def hydrogen_config(v_cell_design=0.5, tank=False, tms_class=None):
    """A hydrogen fuel-cell (electric) ATR-like aircraft — no battery, no gas turbine.

    With ``tank=True`` a cryogenic LH2 tank (TankConfig) is attached, enabling the
    physics-based tank sizing and the transient tank thermodynamics (requires CoolProp).
    Without it, hydrogen storage uses a simple gravimetric-index mass model.
    ``tms_class`` ('I' or 'II') attaches :func:`tms_config`; None keeps the Class-I default.
    """
    tank_cfg = None
    if tank:
        tank_cfg = TankConfig(max_diameter=2.4, number_of_tanks=1,
                              tank_model='Svensson_Default', fuselage_diameter=2.8)
    return AircraftConfig(
        configuration='Hydrogen', aircraft_type='ATR', weight_class='I',
        aerodynamics=_aerodynamics(), constraints=_constraints(),
        mission=_mission(), energy=_energy_hydrogen(v_cell_design),
        mission_stages=_mission_stages(), diversion_stages=_diversion_stages(),
        tank=tank_cfg, tms=tms_config(tms_class) if tms_class else None,
    )


def _mission_stages_with_cruise_phi(cruise_phi):
    """Mission stages where the cruise battery fraction (phi) is set to ``cruise_phi``."""
    stages = _mission_stages()
    for seg in stages.segments:
        if seg.name == 'Cruise':
            seg.phi_start = cruise_phi
            seg.phi_end = cruise_phi
    return stages


def fuelcell_battery_config(cruise_phi=0.15, tank=False, tms_class=None):
    """A fuel-cell + battery hybrid: the battery supplies ``cruise_phi`` of cruise power.

    Demonstrates hybridizing a hydrogen fuel cell with a battery. ``phi`` is the fraction of
    propulsive power taken from the battery (the fuel cell supplies the rest). With ``tank=True``
    a cryogenic LH2 tank (TankConfig) is attached, so the hydrogen storage is sized with the
    physics tank model and its thermodynamic state can be tracked (requires CoolProp).
    """
    energy = _energy_hydrogen()
    energy.battery_specific_energy = 250.0   # Wh/kg
    energy.battery_specific_power = 1500.0    # W/kg
    energy.battery_usable_soc = 0.8
    tank_cfg = TankConfig(max_diameter=2.4, number_of_tanks=1, tank_model='Svensson_Default',
                          fuselage_diameter=2.8) if tank else None
    return AircraftConfig(
        configuration='FuelCellBattery', aircraft_type='ATR', weight_class='I',
        aerodynamics=_aerodynamics(), constraints=_constraints(),
        mission=_mission(), energy=energy,
        mission_stages=_mission_stages_with_cruise_phi(cruise_phi),
        diversion_stages=_diversion_stages(), tank=tank_cfg,
        tms=tms_config(tms_class) if tms_class else None,
    )


def hybrid_config(battery_class='II', hybrid_type='Parallel'):
    """A hybrid-electric ATR-like aircraft with a battery pack.

    ``battery_class='II'`` uses the detailed cell-level thermal model; ``'I'`` uses the
    simple specific-energy/specific-power model.

    ``hybrid_type`` selects the powertrain topology:

    - ``'Parallel'`` (default): the gas turbine and the electric motor both drive the
      propeller; ``eta_electric_motor`` is the motor efficiency.
    - ``'Serial'``: the gas turbine drives a generator that feeds the electric bus, and an
      electric motor drives the propeller; all shaft power flows through the electric chain.
      The two conversions use ``eta_electric_motor_1`` (generator) and
      ``eta_electric_motor_2`` (motor), already set in ``_energy()``.
    """
    if battery_class == 'I':
        cell = CellConfig(cell_class='I', specific_energy=1500, specific_power=8000,
                          minimum_soc=0.2)
    else:
        cell = CellConfig(
            cell_class='II', model='Finger-Cell-Thermal',
            specific_power=8000, specific_energy=1500, minimum_soc=0.2,
            pack_voltage=800, initial_temperature=25, max_operative_temperature=50,
            # post-design ground-charge and cycle-life analysis only
            # (battery.thermal_degradation_analysis); default values, never used in the sizing
            charge_c_rate=None,                # [1/h] required by the analysis (no default)
            discharge_c_rate=None,             # [1/h] default: the charge C-rate
            maximum_soc=1.0,                   # SOC at full charge
            eol_capacity=0.8,                  # end-of-life capacity fraction
            coolant_temperature=20.0,          # ground coolant inlet temperature [C]
            ground_cooling_coefficient=150.0,  # ground cold-plate h [W/(m^2 K)]
        )
    well_to_tank = WellToTankConfig(
        eta_charge=0.95, eta_grid=1., eta_extraction=1., eta_production=1., eta_transportation=0.25)
    climate = ClimateImpactConfig(H=100, N=1.6e7, Y=30, einox_model='Filippone',
                                  wtw_co2=8.30e-3, grid_co2=9.36e-2)
    return AircraftConfig(
        configuration='Hybrid', hybrid_type=hybrid_type, aircraft_type='ATR', weight_class='I',
        aerodynamics=_aerodynamics(), constraints=_constraints(),
        mission=_mission(), energy=_energy(),
        mission_stages=_mission_stages(), diversion_stages=_diversion_stages(),
        cell=cell, well_to_tank=well_to_tank, climate_impact=climate,
    )


INCH = 0.0254          # [m]
KG_PER_LITRE_TO_LB_PER_USGAL = 8.345404     # density conversion, kg/l -> lb/US gal


def atr_flops_input():
    """FLOPS (Class-II structural) input for the ATR 42-600 (imperial units).

    Set this on the aircraft (``aircraft.FLOPSInput = atr_flops_input()``) and use
    ``weight_class='II'`` to size the airframe with the FLOPS component-mass model instead of
    the Class-I regression. The span, wing area, design range, design Mach number and
    gross weight come from the sizing, not from this dictionary.

    Provenance of each value (sources in ``trunk/validation/flops_class_ii_reference.md``):
    [FS] ATR 42-600 factsheet (2020); [TC] EASA TCDS EASA.A.084 Issue 14; [TE] EASA TCDS
    IM.E.041 (PW100) Issue 07; [CS] 14 CFR 25.337(b)/25.303; [LED] Lednicer airfoil guide;
    [HAW] HAW Hamburg aircraft database; [DEF] FLOPS/Aviary default; [LSA] Aviary
    large_single_aisle_1 benchmark value (no ATR value found); [A] assumption.
    All mass scalers are 1.0: the model is not calibrated to the reference aircraft.
    """
    return {
        'WING': {'STRUT_BRACING_FACTOR': 0.,                       # [DEF] cantilever
                 'TAPER_RATIO': 0.54,                              # [A] no source found
                 'THICKNESS_TO_CHORD': 0.155,                      # [LED] mean of 18 % root, 13 % tip
                 'AEROELASTIC_TAILORING_FACTOR': 0.,               # [DEF]
                 'SWEEP': 0.,                                      # [A] straight wing
                 'COMPOSITE_FRACTION': 0.,                         # [DEF]
                 'ULTIMATE_LOAD_FACTOR': 3.86,                     # [CS] 1.5 x 2.57 at 41,005 lb
                 'VAR_SWEEP_MASS_PENALTY': 0.,                     # [DEF]
                 'LOAD_FRACTION': 1.0,                             # [DEF]
                 'SCALER': 1.0},
        'VERTICAL_TAIL': {'AREA': Units.m2toft2(12.48),            # [HAW]
                          'TAPER_RATIO': 0.33,                     # [LSA]
                          'N_VERTICAL_TAILS': 1., 'SCALER': 1.0},
        'HORIZONTAL_TAIL': {'AREA': Units.m2toft2(11.73),          # [HAW]
                            'TAPER_RATIO': 0.54,                   # [A] no source found
                            'SCALER': 1.0},
        'FUSELAGE': {'LENGTH': Units.mToft(22.67),                 # [FS] overall length
                     'MAX_HEIGHT': Units.mToft(2.63),              # [HAW]
                     'MAX_WIDTH': Units.mToft(2.87),               # [HAW]
                     'NUM_FUSELAGES': 1., 'TOTAL_NUM_FUSELAGE_ENGINES': 0.,
                     'MILITARY_CARGO_FLOOR': False, 'SCALER': 1.0},
        'LANDING_GEAR': {'MAIN_GEAR_LENGTH': 102.,                 # [LSA] oleo length [in]
                         'NOSE_GEAR_LENGTH': 67.,                  # [LSA] oleo length [in]
                         'MAIN_SCALER': 1.0, 'NOSE_SCALER': 1.0},
        'NACELLE': {'AVG_DIAM': Units.mToft(0.8),                  # [A] PW127M width 0.72 m [TE]
                    'AVG_LENGTH': Units.mToft(2.13),               # [TE] PW127M length
                    'SCALER': 1.0},
        'SYSTEM_EQUIPMENT': {'PLANFORM_AREA': Units.mToft(22.67) * Units.mToft(2.87),
                             'N_PAX': 48,                          # [FS] single class
                             'N_CREW': 2,                          # [TC] flight crew
                             'N_FIRST_CLASS': 0, 'N_BUSINESS_CLASS': 0,
                             'N_TOURIST_CLASS': 48,                # [FS]
                             'PASSENGER_COMPARTMENT_LENGTH': Units.mToft(22.67) * 0.7,  # [A]
                             'SYSTEM_PRESSURE': 3000,              # [LSA] psi
                             'CONTROL_SURFACE_AREA_RATIO': 0.1,    # [LSA]
                             'ANTIICING_SCALER': 1.0, 'APU_SCALER': 1.0,
                             'AVIONICS_SCALER': 1.0, 'AC_SCALER': 1.0,
                             'ELECTRICAL_SCALER': 1.0, 'FURNISHING_SCALER': 1.0,
                             'HYDRAULICS_SCALER': 1.0, 'SURFACE_CONTROLS_SCALER': 1.0},
        'PAINT': {'MASS_PER_AREA': 0.037},                         # [LSA] lb/ft^2
        'ENGINE': {'N_ENGINES': 2., 'N_WING_ENGINES': 2, 'N_FUSELAGE_ENGINES': 0,   # [TC]
                   'MAX_SLS_THRUST': 26000. / 2 / 4.4482216152605,  # [A] lbf per engine
                   'MAX_SLS_POWER': 2400},                         # [FS] shp per engine (max)
        'PROPELLER': {'N_BLADES': 6., 'DIAMETER': 12.9,            # [FS] ft
                      'SCALER': 1.0},
        'FUEL': {'MAX_CAPACITY': Units.kgTolb(4500.),              # [FS] max fuel load
                 'NUM_TANKS': 7,                                   # [DEF]
                 'DENSITY': 6.7},                                  # [DEF] Jet A, lb/US gal
    }


def a320_flops_input():
    """FLOPS (Class-II structural) input for the Airbus A320-214 (CFM56-5B4), imperial units.

    Use with ``turbofan_config()`` and ``weight_class='II'``. The engines are the powertrain
    mass (``Engine Thrust to Weight``); the nacelle, starter, controls and oil follow the
    sized SLS thrust. The span, wing area, design range, design Mach number and gross weight
    come from the sizing.

    Provenance of each value (sources in ``trunk/validation/flops_class_ii_reference.md``):
    [AC] Airbus A320 ACAP Rev. 46 (Jul 2026); [TC] EASA TCDS EASA.A.064 Issue 12; [AB] Airbus
    A320ceo product page; [JSR] Jenkinson, Simpson & Rhodes, Civil Jet Aircraft Design, Data A;
    [LED] Lednicer airfoil guide; [CS] 14 CFR 25.337(b)/25.303; [DEF] FLOPS/Aviary default;
    [LSA] Aviary large_single_aisle_1 benchmark value. All mass scalers are 1.0.
    """
    length, width, height = 37.57, 3.95, 4.14                      # [AC] m
    return {
        'WING': {'STRUT_BRACING_FACTOR': 0.,                       # [DEF]
                 'TAPER_RATIO': 0.240,                             # [JSR]
                 'THICKNESS_TO_CHORD': 0.13,                       # [LED] mean of 15 % root, 11 % tip
                 'AEROELASTIC_TAILORING_FACTOR': 0.,               # [DEF]
                 'SWEEP': 25.0,                                    # [JSR] quarter chord, deg
                 'COMPOSITE_FRACTION': 0.,                         # [DEF]
                 'ULTIMATE_LOAD_FACTOR': 3.75,                     # [CS] 1.5 x 2.5
                 'VAR_SWEEP_MASS_PENALTY': 0.,                     # [DEF]
                 'LOAD_FRACTION': 1.0,                             # [DEF]
                 'SCALER': 1.0},
        'VERTICAL_TAIL': {'AREA': Units.m2toft2(21.50),            # [JSR]
                          'TAPER_RATIO': 0.303,                    # [JSR]
                          'N_VERTICAL_TAILS': 1., 'SCALER': 1.0},
        'HORIZONTAL_TAIL': {'AREA': Units.m2toft2(31.00),          # [JSR]
                            'TAPER_RATIO': 0.256,                  # [JSR]
                            'SCALER': 1.0},
        'FUSELAGE': {'LENGTH': Units.mToft(length),                # [AC] overall length
                     'MAX_HEIGHT': Units.mToft(height),            # [AC], [JSR]
                     'MAX_WIDTH': Units.mToft(width),              # [AC]
                     'NUM_FUSELAGES': 1., 'TOTAL_NUM_FUSELAGE_ENGINES': 0.,
                     'MILITARY_CARGO_FLOOR': False, 'SCALER': 1.0},
        'LANDING_GEAR': {'MAIN_GEAR_LENGTH': 2868.70e-3 / INCH,   # [AC] 2-9-0, extended [in]
                         'NOSE_GEAR_LENGTH': 1957.03e-3 / INCH,   # [AC] 2-9-0, extended [in]
                         'MAIN_SCALER': 1.0, 'NOSE_SCALER': 1.0},
        'NACELLE': {'AVG_DIAM': Units.mToft(2.37),                 # [JSR] max width
                    'AVG_LENGTH': Units.mToft(4.44),               # [JSR]
                    'SCALER': 1.0},
        'SYSTEM_EQUIPMENT': {'PLANFORM_AREA': Units.mToft(length) * Units.mToft(width),
                             'N_PAX': 150,                         # [AC] two-class
                             'N_CREW': 2,                          # [TC] flight crew
                             'N_FIRST_CLASS': 12, 'N_BUSINESS_CLASS': 0,
                             'N_TOURIST_CLASS': 138,               # [AC] 2-4-1
                             'PASSENGER_COMPARTMENT_LENGTH': Units.mToft(27.51),  # [AB] cabin
                             'SYSTEM_PRESSURE': 3000,              # [LSA] psi
                             'CONTROL_SURFACE_AREA_RATIO': 0.1,    # [LSA]
                             'ANTIICING_SCALER': 1.0, 'APU_SCALER': 1.0,
                             'AVIONICS_SCALER': 1.0, 'AC_SCALER': 1.0,
                             'ELECTRICAL_SCALER': 1.0, 'FURNISHING_SCALER': 1.0,
                             'HYDRAULICS_SCALER': 1.0, 'SURFACE_CONTROLS_SCALER': 1.0},
        'PAINT': {'MASS_PER_AREA': 0.037},                         # [LSA] lb/ft^2
        'ENGINE': {'N_ENGINES': 2., 'N_WING_ENGINES': 2, 'N_FUSELAGE_ENGINES': 0,   # [TC]
                   'THRUST_REVERSERS': True},                      # [AC] 2-12-0, fan reverser
        'MAX_MACH': 0.82,                                          # [TC] MMO
        'FUEL': {'MAX_CAPACITY': Units.kgTolb(24209 * 0.785),      # [AC] 2-1-1, usable fuel
                 'NUM_TANKS': 3,                                   # [AC] two wing + centre
                 'DENSITY': 0.785 * KG_PER_LITRE_TO_LB_PER_USGAL},  # [AC] lb/US gal
        'PROPELLER': {'N_BLADES': 0., 'DIAMETER': 0., 'SCALER': 0.},   # no propeller
    }


# ===========================================================================
# Shared output / plotting helpers (used by all the examples)
# ===========================================================================
import os as _os

# All figures land here, resolved relative to this file so the examples work from any CWD.
OUTPUT_DIR = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "_output")


def savefig(fig, name):
    """Save a matplotlib figure into ``examples/_output/`` and print the path."""
    _os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = _os.path.join(OUTPUT_DIR, name)
    fig.savefig(path, dpi=120, bbox_inches="tight")
    print(f"  saved {path}")
    return path


def print_results(aircraft, title="Design results"):
    """Print a rich, human-readable summary of a *designed* aircraft.

    Covers the common scalar outputs plus the full take-off mass breakdown and (when the
    aircraft carries the relevant inputs) the battery pack, hydrogen/tank and well-to-wake
    quantities — so every example is verbose about what it produced.
    """
    from PhlyGreen import postprocess as pp
    r = aircraft.results()
    w = aircraft.weight
    print(f"\n=== {title} ===")
    print(f"  Take-off weight   : {r.WTO:10.1f} kg")
    if r.empty_weight is not None:
        print(f"  Operating empty   : {r.empty_weight:10.1f} kg")
    if r.zero_fuel_weight is not None:
        print(f"  Zero-fuel weight  : {r.zero_fuel_weight:10.1f} kg")
    print(f"  Structure         : {r.WStructure:10.1f} kg")
    print(f"  Powertrain        : {r.WPT:10.1f} kg")
    if r.Wf is not None:
        label = "Hydrogen fuel" if getattr(w, "WH2_Fuel", None) else "Mission fuel"
        print(f"  {label:17s} : {r.Wf:10.1f} kg")
    if r.WBat:
        print(f"  Battery           : {r.WBat:10.1f} kg")
    if r.tank_mass:
        print(f"  H2 tank (empty)   : {r.tank_mass:10.1f} kg")
    if r.hex_mass:
        print(f"  Heat exchangers   : {r.hex_mass:10.1f} kg")
    if r.WingSurface is not None:
        print(f"  Wing area         : {r.WingSurface:10.1f} m^2")
    if r.engineRating is not None:
        # engineRating is the TOTAL thermal shaft rating (all engines summed).
        n_eng = aircraft.powertrain.n_engines   # PropellerInput['Number of Engines'], default 2
        print(f"  Engine rating     : {r.engineRating/1000:10.1f} kW (total, all engines"
              + (f"; {r.engineRating/1000/n_eng:.1f} kW/engine for {int(n_eng)})" if n_eng and n_eng > 1 else ")"))
    if r.pack_energy is not None:
        # pack_energy is in Wh (cell nominal voltage x capacity); WBat in kg.
        print(f"  Battery pack      : {r.pack_energy/1000:.1f} kWh, {r.pack_power_max/1000:.1f} kW")
        print(f"  Battery config    : S{r.S_number:.0f} / P{r.P_number:.0f} cells, "
              f"{r.pack_energy/r.WBat:.0f} Wh/kg (cell-level specific energy)")
    if r.SourceEnergy is not None:
        print(f"  Well-to-wake      : {r.SourceEnergy/1e6:.1f} MJ source energy, Psi {r.Psi:.4f}")
    print("  --- take-off mass breakdown ---")
    for name, mass in pp.mass_breakdown(aircraft).items():
        print(f"    {name:14s}: {mass:9.1f} kg  ({100*mass/r.WTO:4.1f} %)")
    return r


def design_dashboard(aircraft, name, title=None):
    """Save a 4-panel dashboard for a *designed* aircraft (mission, energy, sizing, mass).

    Uses the generic :mod:`PhlyGreen.postprocess` helpers so it works for every
    configuration (Traditional / Hybrid / Hydrogen / FuelCellBattery). Returns the figure
    path, or ``None`` if matplotlib is unavailable or the mission was not solved.
    """
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from PhlyGreen import postprocess as pp
    except Exception:
        print("  (matplotlib unavailable — skipping dashboard)")
        return None

    try:
        ts = pp.mission_timeseries(aircraft)
    except Exception:
        print("  (no mission solution — skipping dashboard)")
        return None

    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    if title:
        fig.suptitle(title, fontsize=13)

    # (0,0) altitude + true airspeed vs time
    t_min = ts["time"] / 60.0
    ax = axes[0, 0]
    ax.plot(t_min, ts["altitude"], color="tab:blue", label="altitude [m]")
    ax.set_xlabel("time [min]"); ax.set_ylabel("altitude [m]", color="tab:blue")
    axv = ax.twinx()
    axv.plot(t_min, ts["velocity"], color="tab:orange", label="TAS [m/s]")
    axv.set_ylabel("TAS [m/s]", color="tab:orange")
    ax.set_title("Flight profile"); ax.grid(alpha=0.3)

    # (0,1) energy / SOC time series
    try:
        pp.plot_energy_timeseries(aircraft, ax=axes[0, 1])
        axes[0, 1].set_title("Energy / state of charge")
    except Exception:
        axes[0, 1].set_visible(False)

    # (1,0) constraint diagram with the design point
    try:
        pp.plot_constraint_diagram(aircraft, ax=axes[1, 0])
        axes[1, 0].set_title("Constraint diagram")
    except Exception:
        axes[1, 0].set_visible(False)

    # (1,1) take-off mass breakdown
    try:
        pp.plot_mass_breakdown(aircraft, ax=axes[1, 1])
        axes[1, 1].set_title("Take-off mass breakdown")
    except Exception:
        axes[1, 1].set_visible(False)

    fig.tight_layout()
    path = savefig(fig, name)
    plt.close(fig)
    return path


# ===========================================================================
# Turbofan: an A320/737-800-class short-haul jet
# ===========================================================================
# Everything above describes a regional turboprop. A turbofan differs in three ways that
# matter to the sizing loop, and only in those three:
#   1. it is rated on THRUST, so the constraint diagram is built in T/W rather than P/W
#      (Powertrain.SizingDenominator makes that switch);
#   2. it cruises near drag divergence, so it needs the 'compressible' polar -- the plain
#      quadratic polar has no wave drag at all and would understate cruise drag exactly
#      where the design lives;
#   3. its efficiency comes from the pyCycle turbofan map as a single overall efficiency
#      eta_o = F*V/(mdot_f*LHV), which is the same thing as a TSFC map.

def _constraints_turbofan():
    # A320-class requirements. Speeds are the usual certification points: 250 KCAS below
    # 10,000 ft, M 0.78 cruise, V2 ~ 150 kt for the OEI and take-off cases.
    # Cruise is FL330 and the ceiling FL350, both inside the engine map's validated box
    # (it stops at 35,000 ft -- see HBTF_turbofan.ENVELOPE). A real A320 ceiling is FL390;
    # evaluating it there would read a clipped, optimistic thrust lapse.
    return ConstraintsConfig(disa=0.0, phases={
        'Cruise':       {'Speed': 0.78, 'Speed Type': 'Mach', 'Beta': 0.95, 'Altitude': 10058.},
        'AEO Climb':    {'Speed': 250, 'Speed Type': 'KCAS', 'Beta': 0.97, 'Altitude': 3000., 'ROC': 12.7},
        'OEI Climb':    {'Speed': 77., 'Speed Type': 'TAS', 'Beta': 1., 'Altitude': 0., 'Climb Gradient': 0.024},
        'Take Off':     {'Speed': 77., 'Speed Type': 'TAS', 'Beta': 1., 'Altitude': 0., 'kTO': 1.2, 'sTO': 2100},
        'Landing':      {'Speed': 71., 'Speed Type': 'TAS', 'Altitude': 0.},
        'Turn':         {'Speed': 0.78, 'Speed Type': 'Mach', 'Beta': 0.9, 'Altitude': 10058, 'Load Factor': 1.3},
        'Ceiling':      {'Speed': 0.78, 'Beta': 0.85, 'Altitude': 10668, 'HT': 0.5},
        'Acceleration': {'Mach 1': 0.70, 'Mach 2': 0.78, 'DT': 120, 'Altitude': 10058, 'Beta': 0.92},
    })


def _aerodynamics_turbofan():
    # Compressible polar: quadratic + a Korn/Lock wave-drag rise. The geometry is what sets
    # the drag-divergence Mach number, so sweep / t/c / kappa are real design inputs here,
    # not decoration.
    return AerodynamicsConfig(
        take_off_cl=2.0, landing_cl=2.8, minimum_cl=0.20, cd0=0.0180,
        analytic_polar={'type': 'compressible', 'input': {'AR': 9.5, 'e_osw': 0.80}},
        wing_sweep=25.0,            # quarter-chord sweep [deg]
        thickness_to_chord=0.11,    # mean t/c
        korn_kappa=0.95,            # supercritical section
    )


def _mission_turbofan():
    # The A320-200 design mission (see validation/a320_reference.md for provenance):
    # 150 passengers two-class at the Airbus 95 kg/pax including baggage, over 3000 nm --
    # the round number just below the 3078 nm typical-load range -- with a 200 nm alternate
    # and a 30 min hold. This is the mission the published masses correspond to, which is
    # what makes MTOW and OEW meaningful validation targets.
    return MissionConfig(
        range_mission=3000,    # design range [nautical miles]
        range_diversion=200,   # alternate [nautical miles]
        time_loiter=30,        # hold [minutes]
        payload_weight=14250,  # [kg] 150 pax x 95 kg incl. baggage
        crew_weight=600,       # [kg] 2 flight + 4 cabin
    )


def _loiter_stages_turbofan():
    # 30 min hold at 1500 ft, the usual reserve rule. Profile.DefineMission reads the Mach
    # and altitude from the 'Cruise' stage and takes the duration from MissionInput.
    return StagesConfig(segments=[
        Segment('Cruise', 'ConstantMachCruise', {'Mach': 0.38, 'Altitude': 457}, phi=0.0),
    ])


def _mission_stages_turbofan():
    # Climb tapers with altitude for the same reason as the turboprop profile: available
    # thrust lapses, so a single fixed rate would drive the engine into its limit near the
    # top of climb. Speeds are TAS, rising through the climb as a real CAS/Mach schedule does.
    return StagesConfig(segments=[
        Segment('Takeoff', phi=0.0),
        Segment('Climb1', 'ConstantRateClimb', {'CB': 0.115, 'Speed': 133, 'StartAltitude': 0,     'EndAltitude': 3000},  phi_start=0, phi_end=0),
        Segment('Climb2', 'ConstantRateClimb', {'CB': 0.080, 'Speed': 160, 'StartAltitude': 3000,  'EndAltitude': 6000},  phi_start=0, phi_end=0),
        Segment('Climb3', 'ConstantRateClimb', {'CB': 0.050, 'Speed': 190, 'StartAltitude': 6000,  'EndAltitude': 8500},  phi_start=0, phi_end=0),
        Segment('Climb4', 'ConstantRateClimb', {'CB': 0.028, 'Speed': 220, 'StartAltitude': 8500,  'EndAltitude': 10058}, phi_start=0, phi_end=0),
        Segment('Cruise', 'ConstantMachCruise', {'Mach': 0.78, 'Altitude': 10058}, phi_start=0, phi_end=0),
        Segment('Descent1', 'ConstantRateDescent', {'CB': -0.045, 'Speed': 180, 'StartAltitude': 10058, 'EndAltitude': 300}, phi_start=0, phi_end=0),
    ])


def _diversion_stages_turbofan():
    return StagesConfig(segments=[
        Segment('Climb1', 'ConstantRateClimb', {'CB': 0.100, 'Speed': 140, 'StartAltitude': 300,  'EndAltitude': 3000}, phi_start=0, phi_end=0),
        Segment('Climb2', 'ConstantRateClimb', {'CB': 0.060, 'Speed': 170, 'StartAltitude': 3000, 'EndAltitude': 5500}, phi_start=0, phi_end=0),
        Segment('Cruise', 'ConstantMachCruise', {'Mach': 0.62, 'Altitude': 5500}, phi_start=0, phi_end=0),
        Segment('Descent1', 'ConstantRateDescent', {'CB': -0.045, 'Speed': 160, 'StartAltitude': 5500, 'EndAltitude': 300}, phi_start=0, phi_end=0),
    ])


def _energy_turbofan(design_thrust=240.2e3):
    # The turbofan is one overall-efficiency node, so there is no gearbox and no propeller
    # efficiency to set: eta_o covers fuel -> thrust power in one step.
    return EnergyConfig(
        Ef=43.0e6,                 # Jet-A LHV [J/kg], matching the value the map was built with
        contingency_fuel=1500,     # final reserve fuel [kg]
        eta_gas_turbine_model='Turbofan',
        turbofan_design_thrust=design_thrust,  # nominal SLS thrust, all engines [N]
        engine_thrust_to_weight=5.5,           # installed engine T/W [N/N], CFM56 class
        opr=30.0,                              # used by the Filippone NOx correlation
    )


def turbofan_config(design_thrust=240.2e3):
    """An A320/737-800-class turbofan short-haul jet.

    ``design_thrust`` is the nominal SLS thrust of the whole installation [N]. The default
    240.2 kN is two CFM56-5B4 at the certified 12 010 daN take-off rating (EASA TCDS A.064
    §Powerplant); see validation/a320_reference.md. Like the Class-II gas turbine, it must be chosen *before* the
    mission -- an engine cannot resize itself instant by instant -- and the design then
    reports whether that choice was adequate.

    Requires ``weight_class='I'``: the FLOPS component set has no engine or pylon mass and
    always adds a propeller, so it cannot represent a turbofan (AircraftConfig rejects it).
    """
    return AircraftConfig(
        configuration='Turbofan', aircraft_type='NarrowBody', weight_class='I',
        # 'NarrowBody' is an EMPTY-weight regression fitted to six in-service narrow-bodies,
        # so it already includes the installed engines. Adding the turbofan mass on top would
        # count them twice -- a ~4 % bias on a jet, where the engines are heavy. (The textbook
        # 'Jet' fraction under-predicts a modern narrow-body's empty weight by ~10 %.)
        avoid_powertrain_double_count=True,
        aerodynamics=_aerodynamics_turbofan(), constraints=_constraints_turbofan(),
        mission=_mission_turbofan(), energy=_energy_turbofan(design_thrust),
        mission_stages=_mission_stages_turbofan(),
        diversion_stages=_diversion_stages_turbofan(),
        loiter_stages=_loiter_stages_turbofan(),
    )
