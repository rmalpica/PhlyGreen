"""End-to-end checks of the sizing fixes and options (full designs, marked slow).

- a hybrid mission with two descent segments sizes (it raised a ValueError), and splitting
  the descent at an intermediate altitude, same rate and speed, gives the same aircraft;
- ``Segment(phi=x)`` and ``phi_start=phi_end=x`` give the same hybrid design;
- ``contingency_fuel=0`` gives no final reserve;
- ``rate_engine_on_constraint_diagram`` adds the constraint-diagram power, carried by the
  engine alone, to the engine rating; off (default) the rating is unchanged;
- ``gt_flat_rating_altitude`` never asks for a larger engine than the Ruijgrok lapse.
"""
import copy
import os
import sys

import pytest

import PhlyGreen as pg
from PhlyGreen.config import Segment, StagesConfig

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "examples"))
from common import hybrid_config, traditional_config  # noqa: E402


def _design(cfg):
    a = pg.build_aircraft()
    a.configure(cfg)
    return a


def _with_cruise(cfg, cruise):
    cfg = copy.deepcopy(cfg)
    segs = [cruise if s.name == 'Cruise' else s for s in cfg.mission_stages.segments]
    cfg.mission_stages = StagesConfig(segments=segs)
    return cfg


CRUISE_INPUT = {'Mach': 0.4, 'Altitude': 8000}


@pytest.mark.slow
def test_two_descent_segments_match_one():
    cfg = _with_cruise(hybrid_config('I'), Segment('Cruise', 'ConstantMachCruise', CRUISE_INPUT,
                                                   phi_start=0.0, phi_end=0.0))
    one = _design(cfg)

    split = copy.deepcopy(cfg)
    segs = [s for s in split.mission_stages.segments if s.name != 'Descent1']
    segs += [
        Segment('Descent1', 'ConstantRateDescent', {'CB': -0.04, 'Speed': 90,
                'StartAltitude': 8000, 'EndAltitude': 3000}, phi_start=0, phi_end=0),
        Segment('Descent2', 'ConstantRateDescent', {'CB': -0.04, 'Speed': 90,
                'StartAltitude': 3000, 'EndAltitude': 200}, phi_start=0, phi_end=0),
    ]
    split.mission_stages = StagesConfig(segments=segs)
    two = _design(split)

    assert len(two.mission.profile.BreaksDescent) == 2
    assert two.weight.WTO == pytest.approx(one.weight.WTO, rel=1e-3)
    assert two.mission.Ef_mission == pytest.approx(one.mission.Ef_mission, rel=1e-3)
    assert 0 < two.mission.Ef_mission < two.mission.Ef[-1]


@pytest.mark.slow
def test_constant_phi_equals_phi_start_end():
    base = hybrid_config('I')
    a = _design(_with_cruise(base, Segment('Cruise', 'ConstantMachCruise', CRUISE_INPUT,
                                           phi=0.1)))
    b = _design(_with_cruise(base, Segment('Cruise', 'ConstantMachCruise', CRUISE_INPUT,
                                           phi_start=0.1, phi_end=0.1)))
    assert a.weight.WBat > 0
    assert a.weight.WTO == pytest.approx(b.weight.WTO, rel=1e-9)


@pytest.mark.slow
def test_zero_contingency_gives_no_reserve():
    cfg = traditional_config()
    cfg.energy.contingency_fuel = 0
    a = _design(cfg)
    assert a.weight.final_reserve == 0


@pytest.mark.slow
@pytest.mark.parametrize('make', [traditional_config, lambda: hybrid_config('I', 'Serial')])
def test_constraint_diagram_rating(make):
    default = _design(make())
    assert 'constraint diagram' not in default.powertrain.engine_sizing_cases

    cfg = make()
    cfg.energy.rate_engine_on_constraint_diagram = True
    a = _design(cfg)
    pt = a.powertrain
    cases = pt.engine_sizing_cases
    assert set(cases) == {'mission peak', 'take-off / OEI', 'constraint diagram'}
    assert pt.engineRating == pytest.approx(max(cases.values()))
    # the engine alone carries the constraint power: shaft = DesignPW * WTO * PRatio[1](phi=0)
    to_alt, to_vel = a.mission._ground_condition()
    P = a.DesignPW * a.weight.WTO
    if a.Configuration == 'Hybrid':
        ratio = pt.Hybrid(0.0, to_alt, to_vel, P)[1]
    else:
        ratio = pt.Traditional(to_alt, to_vel, P)[1]
    # (the cases are from the last Brent probe, within the solver tolerance of WTO)
    assert cases["constraint diagram"] == pytest.approx(P * ratio, rel=1e-4)
    assert pt.engineRating >= default.powertrain.engineRating * (1 - 1e-6)


@pytest.mark.slow
def test_flat_rating_never_larger_engine():
    default = _design(traditional_config())
    cfg = traditional_config()
    cfg.energy.gt_flat_rating_altitude = 3000.0
    flat = _design(cfg)
    assert flat.powertrain.engineRating <= default.powertrain.engineRating * (1 + 1e-6)


@pytest.mark.slow
def test_engine_rated_point_by_point():
    # The gas turbine is rated on max_t P_shaft/PowerLapse(h), not at the point of largest
    # shaft power. In the ATR example the climb near 8,000 m binds (about 16 % above the
    # largest-shaft-power point at 1,200 m with the same mass history).
    a = _design(traditional_config())
    m, pt = a.mission, a.powertrain
    single_point = m.Max_PEng / pt.PowerLapse(m.Max_PEng_alt, 0)
    assert pt.engine_sizing_cases['mission peak'] == pytest.approx(m.Max_PEng_lapsed)
    assert pt.engineRating == pytest.approx(max(pt.engine_sizing_cases.values()))
    assert m.Max_PEng_lapsed > 1.10 * single_point
    assert m.Max_PEng_alt < 2000.0
