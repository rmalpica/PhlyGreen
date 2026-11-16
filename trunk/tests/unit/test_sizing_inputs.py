"""Unit tests for the sizing inputs added to remove script-level workarounds.

- a constant ``Segment(phi=...)`` on a typed segment reaches the profile (it was read as 0);
- the Hybrid WTO bracket (10-60 t) widens to 1-300 t when it holds no root, unless the user
  set the bracket (``MissionConfig.wto_lower_limit`` / ``wto_upper_limit``);
- ``contingency_fuel=0`` and ``crew_weight=0`` are valid inputs;
- the polar factor ``kv`` is an input (``AerodynamicsConfig.kv``, default 0.01);
- the flat-rated gas-turbine lapse (``EnergyConfig.gt_flat_rating_altitude``).
"""

import types

import numpy as np
import pytest

import PhlyGreen.Utilities.Atmosphere as ISA
from PhlyGreen.config import (AerodynamicsConfig, ConfigError, EnergyConfig, MissionConfig,
                              Segment)
from PhlyGreen.Mission.Profile import Profile
from PhlyGreen.Systems.Aerodynamics.Aerodynamics import Aerodynamics
from PhlyGreen.Systems.Powertrain.Powertrain import Powertrain
from PhlyGreen.Weight.Weight import Weight

CRUISE = ('Cruise', 'ConstantMachCruise', {'Mach': 0.4, 'Altitude': 3000})


# --- phi of a typed segment --------------------------------------------------------------

def test_constant_phi_on_typed_segment_sets_both_ends():
    stage = Segment(*CRUISE, phi=0.1).to_stage_dict()
    assert Profile._phi(stage, hybrid=True) == (0.1, 0.1)


def test_phi_start_end_unchanged():
    stage = Segment(*CRUISE, phi_start=0.0, phi_end=0.5).to_stage_dict()
    assert Profile._phi(stage, hybrid=True) == (0.0, 0.5)


def test_phi_defaults_to_zero_and_none_when_not_hybrid():
    stage = Segment(*CRUISE).to_stage_dict()
    assert Profile._phi(stage, hybrid=True) == (0, 0)
    assert Profile._phi(Segment(*CRUISE, phi=0.1).to_stage_dict(), hybrid=False) == (None, None)


# --- WTO bracket --------------------------------------------------------------------------

def _solver(mission_input):
    return Weight(types.SimpleNamespace(MissionInput=mission_input))


def test_hybrid_bracket_widens_when_it_holds_no_root():
    # A 5 t aircraft: no root in the Hybrid loop's 10-60 t bracket.
    root = _solver({})._solve_wto(lambda x: x - 5000.0, 10000, 60000, xtol=1e-3)
    assert root == pytest.approx(5000.0, abs=1.0)


def test_user_bracket_is_not_widened():
    with pytest.raises(Exception):
        _solver({'Brenth Lower Limit': 10000})._solve_wto(
            lambda x: x - 5000.0, 10000, 60000, xtol=1e-3)


def test_user_bracket_is_used():
    root = _solver({'Brenth Lower Limit': 2000, 'Brenth Upper Limit': 8000})._solve_wto(
        lambda x: x - 5000.0, 10000, 60000, xtol=1e-3)
    assert root == pytest.approx(5000.0, abs=1.0)


def test_mission_config_bracket_keys():
    d = MissionConfig(range_mission=200, range_diversion=100, payload_weight=1000,
                      crew_weight=0, wto_lower_limit=2000, wto_upper_limit=8000).to_dict()
    assert d['Brenth Lower Limit'] == 2000 and d['Brenth Upper Limit'] == 8000
    assert d['Crew Weight'] == 0
    with pytest.raises(ConfigError):
        MissionConfig(range_mission=200, range_diversion=100, payload_weight=1000,
                      crew_weight=0, wto_lower_limit=8000, wto_upper_limit=2000)
    with pytest.raises(ConfigError):
        MissionConfig(range_mission=200, range_diversion=100, payload_weight=1000,
                      crew_weight=-1)


# --- final reserve ------------------------------------------------------------------------

def test_zero_contingency_is_zero_reserve():
    assert EnergyConfig(Ef=43e6, contingency_fuel=0).to_dict()['Contingency Fuel'] == 0
    with pytest.raises(ConfigError):
        EnergyConfig(Ef=43e6, contingency_fuel=-1)
    w = Weight(types.SimpleNamespace(
        MissionInput={'Payload Weight': 1000, 'Crew Weight': 0},
        EnergyInput={'Ef': 43e6, 'Contingency Fuel': 0}))
    w.Class = 'I'
    w.SetInput()
    assert w._contingency == 0 and w.final_reserve == 0
    w = Weight(types.SimpleNamespace(
        MissionInput={'Payload Weight': 1000, 'Crew Weight': 0}, EnergyInput={'Ef': 43e6}))
    w.Class = 'I'
    w.SetInput()
    assert w._contingency is None   # the weight loops then use 5 % of the fuel


# --- polar factor kv ----------------------------------------------------------------------

def _aero(**extra):
    inp = {'AnalyticPolar': {'type': 'Quadratic', 'input': {'AR': 9.0, 'e_osw': 0.8}},
           'Take Off Cl': 2.0, 'Landing Cl': 2.5, 'Minimum Cl': 0.2, 'Cd0': 0.03, **extra}
    a = Aerodynamics(types.SimpleNamespace(AerodynamicsInput=inp))
    a.SetInput()
    return a


def test_kv_default_and_input():
    ki = 1 / (np.pi * 9.0 * 0.8)
    a = _aero()
    assert a.kv == 0.01 and a.k1() == pytest.approx(0.01 + ki)
    a = _aero(Kv=0.02)
    assert a.k1() == pytest.approx(0.02 + ki)
    assert a.k2() == pytest.approx(-2 * 0.02 * 0.2)


def test_kv_config_key():
    cfg = AerodynamicsConfig(take_off_cl=2.0, landing_cl=2.5, minimum_cl=0.2, cd0=0.03, kv=0.02,
                             analytic_polar={'type': 'Quadratic', 'input': {'AR': 9, 'e_osw': .8}})
    assert cfg.to_dict()['Kv'] == 0.02
    with pytest.raises(ConfigError):
        AerodynamicsConfig(take_off_cl=2.0, landing_cl=2.5, minimum_cl=0.2, cd0=0.03, kv=-0.1,
                           analytic_polar={'type': 'Quadratic', 'input': {'AR': 9, 'e_osw': .8}})


# --- flat-rated gas turbine ---------------------------------------------------------------

def test_flat_rated_power_lapse():
    pt = Powertrain(types.SimpleNamespace())
    ruijgrok = [pt.PowerLapse(h, 0) for h in (0.0, 2000.0, 5000.0)]
    pt.gt_flat_rating_altitude = 3000.0
    assert pt.PowerLapse(0.0, 0) == 1.0
    assert pt.PowerLapse(2000.0, 0) == 1.0
    expected = (ISA.atmosphere.RHOstd(5000.0, 0) / ISA.atmosphere.RHOstd(3000.0, 0))**0.75
    assert pt.PowerLapse(5000.0, 0) == pytest.approx(expected)
    assert pt.PowerLapse(5000.0, 0) > ruijgrok[2]
    pt.gt_flat_rating_altitude = None
    assert [pt.PowerLapse(h, 0) for h in (0.0, 2000.0, 5000.0)] == ruijgrok


def test_flat_rating_altitude_validated():
    assert EnergyConfig(Ef=43e6, gt_flat_rating_altitude=3000).to_dict()[
        'GT Flat Rating Altitude'] == 3000
    with pytest.raises(ConfigError):
        EnergyConfig(Ef=43e6, gt_flat_rating_altitude=-1)
