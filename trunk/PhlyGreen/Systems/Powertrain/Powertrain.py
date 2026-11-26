import numpy as np
import numbers
import warnings
import PhlyGreen.Utilities.Atmosphere as ISA
import PhlyGreen.Utilities.Speed as Speed
import PhlyGreen.Utilities.Units as Units
import os
from .propeller_hamilton import Propeller
from .graph import (traditional_graph, parallel_hybrid_graph, serial_hybrid_graph,
                    fuelcell_battery_graph)
from .efficiency import OperatingPoint, ConstantEfficiency
from scipy.optimize import brentq, brenth, ridder, newton

class Powertrain:
    """
    The Powertrain class.

    This class provides efficiency chains for several propulsive architectures. It also computes Class I estimates of the powertrain mass.
    Efficiency chains are computed by properly assembling user-provided efficiencies of each powertrain component. Components efficiencies can be constant or can depend on the operating condition. Also, Hamilton model for propeller efficiency is available.
    Several powertrain architectures are available (traditional, hybrid-series, hybrid-parallel), with reference to De Vries, R., Brown, M., and Vos, R., “Preliminary Sizing Method for Hybrid-Electric Distributed-Propulsion Aircraft,” Journal of Aircraft, Vol. 56, No. 6, 2019, pp. 2172–2188.
    In addition to the on-board efficiency chain, the well-to-tank chain can be also taken into account.

    """
    def __init__(self, aircraft):
        self.aircraft = aircraft
        #thermal powerplant efficiencies
        self.EtaGTmodelType = 'constant'
        self.EtaPPmodelType = 'constant'
        self.EtaGT = None
        self.EtaGB = None 
        self.EtaPP = None
        #electric powerplant efficiencies
        self.EtaPM = None
        self.EtaEM = None
        self.EtaEM1 = None
        self.EtaEM2 = None
        self.EtaFC = None  # fuel-cell system efficiency (constant; or use fc_model)
        #specific powers
        self.SPowerPT = None 
        self.SPowerPMAD = None  
        self.SPowerGenerator = None  # serial generator [W/kg]; None = the motor value SPowerPT[1]
        #components mass
        self.WThermal = None
        self.WElectric = None
        #components rating
        self.engineRating = None
        # Class-I gas-turbine rating options (EnergyInput 'GT Flat Rating Altitude' and
        # 'Rate Engine On Constraint Diagram'); defaults keep the historical rating.
        self.gt_flat_rating_altitude = None   # [m]; None = no flat rating
        self.rate_engine_on_constraint_diagram = False
        self.engine_sizing_cases = {}         # candidate gas-turbine ratings [W], by case
        self._warned_flat_rating_map = False
        #optional Class-II efficiency models (EfficiencyModel objects). When set, they
        #make the corresponding graph efficiency depend on the operating point
        #(altitude, velocity, power). Left as None -> the constant Eta* values are used,
        #preserving legacy behavior.
        self.em_model = None   # electric motor (parallel hybrid / fuel-cell-battery)
        self.fc_model = None   # fuel-cell system efficiency (fuel-cell-battery)
        # Class-II nominal (design) powers [W], fixed before the mission (None for Class-I).
        self.gt_design_power = None
        self.em_design_power = None
        # Class-II gas turbine without an explicit 'GT Design Power': the weight loop sets the
        # nominal to the sized engineRating (set_gt_design_power), so the engine that flies
        # is the one that is weighed.
        self.gt_design_power_follows_rating = False
        # Turbofan: nominal SLS thrust [N] (chosen before the mission, like gt_design_power)
        # and the installed engine thrust-to-weight [N/N] used to turn it into a mass.
        self.turbofan_design_thrust = None
        self.engine_thrust_to_weight = None
        self.turbofan_model_path = None
        # number of engines (PropellerInput['Number of Engines'], default 2; set by SetInput)
        self.n_engines = 2


    """ Properties """

    @property
    def EtaGTmodelType(self):
        return self._EtaGTmodelType
      
    @EtaGTmodelType.setter
    def EtaGTmodelType(self,value):
        if value in ('constant', 'ResponseSurface', 'Turbofan'):
            self._EtaGTmodelType = value
        else:
            raise ValueError("Error: %s Eta GT model not implemented. Exiting" %value)

    @property
    def EtaPPmodelType(self):
        return self._EtaPPmodelType

    @EtaPPmodelType.setter
    def EtaPPmodelType(self,value):
        if value in ('constant', 'Hamilton', 'Surrogate', 'RBF'):
            self._EtaPPmodelType = value
        else:
            raise ValueError("Error: %s Eta PP model not implemented. Exiting" %value)


    @property
    def EtaGT(self):
        if self._EtaGT == None:
            raise ValueError("Eta Gas Turbine unset. Exiting")
        return self._EtaGT
      
    @EtaGT.setter
    def EtaGT(self,value):
        self._EtaGT = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Gas Turbine: %e. Exiting" %value)
    
    @property
    def EtaGB(self):
        if self._EtaGB == None:
            raise ValueError("Eta Gearbox unset. Exiting")
        return self._EtaGB
      
    @EtaGB.setter
    def EtaGB(self,value):
        self._EtaGB = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Gearbox: %e. Exiting" %value)

    @property
    def EtaPP(self):
        if self._EtaPP == None:
            raise ValueError("Eta Propulsive unset. Exiting")
        return self._EtaPP
      
    @EtaPP.setter
    def EtaPP(self,value):
        self._EtaPP = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Propulsive: %e. Exiting" %value)
 
    @property
    def EtaCH(self):
        if self._EtaCH == None:
            raise ValueError("Eta Charge unset. Exiting")
        return self._EtaCH
      
    @EtaCH.setter
    def EtaCH(self,value):
        self._EtaCH = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Charge: %e. Exiting" %value)

    @property
    def EtaGR(self):
        if self._EtaGR == None:
            raise ValueError("Eta Grid unset. Exiting")
        return self._EtaGR
      
    @EtaGR.setter
    def EtaGR(self,value):
        self._EtaGR = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Grid: %e. Exiting" %value)

    @property
    def EtaEX(self):
        if self._EtaEX == None:
            raise ValueError("Eta Extraction unset. Exiting")
        return self._EtaEX
      
    @EtaEX.setter
    def EtaEX(self,value):
        self._EtaEX = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Extraction: %e. Exiting" %value)

    @property
    def EtaPR(self):
        if self._EtaPR == None:
            raise ValueError("Eta Production unset. Exiting")
        return self._EtaPR
      
    @EtaPR.setter
    def EtaPR(self,value):
        self._EtaPR = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Production: %e. Exiting" %value)

    @property
    def EtaTR(self):
        if self._EtaTR == None:
            raise ValueError("Eta Transportation unset. Exiting")
        return self._EtaTR
      
    @EtaTR.setter
    def EtaTR(self,value):
        self._EtaTR = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Transportation: %e. Exiting" %value)

    @property
    def EtaSourceToBattery(self):
        if self._EtaSourceToBattery == None:
            raise ValueError("Eta Source-to-Battery unset. Exiting")
        return self._EtaSourceToBattery
      
    @EtaSourceToBattery.setter
    def EtaSourceToBattery(self,value):
        self._EtaSourceToBattery = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Source-to-battery: %e. Exiting" %value)

    @property
    def EtaSourceToFuel(self):
        if self._EtaSourceToFuel== None:
            raise ValueError("Eta Source-to-Fuel unset. Exiting")
        return self._EtaSourceToFuel
      
    @EtaSourceToFuel.setter
    def EtaSourceToFuel(self,value):
        self._EtaSourceToFuel = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Source-to-fuel: %e. Exiting" %value)

    @property
    def EtaPM(self):
        if self._EtaPM == None:
            raise ValueError("Eta PMAD unset. Exiting")
        return self._EtaPM
      
    @EtaPM.setter
    def EtaPM(self,value):
        self._EtaPM = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta PMAD: %e. Exiting" %value)

    @property
    def EtaEM(self):
        if self._EtaEM == None:
            raise ValueError("Eta Electric Motor unset. Exiting")
        return self._EtaEM
      
    @EtaEM.setter
    def EtaEM(self,value):
        self._EtaEM = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Electric Motor: %e. Exiting" %value)

    @property
    def EtaEM1(self):
        if self._EtaEM1 == None:
            raise ValueError("Eta Electric Motor-1 unset. Exiting")
        return self._EtaEM1
      
    @EtaEM1.setter
    def EtaEM1(self,value):
        self._EtaEM1 = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Electric Motor-1: %e. Exiting" %value)

    @property
    def EtaEM2(self):
        if self._EtaEM2 == None:
            raise ValueError("Eta Electric Motor-2 unset. Exiting")
        return self._EtaEM2
      
    @EtaEM2.setter
    def EtaEM2(self,value):
        self._EtaEM2 = value
        if(isinstance(value, numbers.Number) and (value <= 0 or value > 1.0)):
            raise ValueError("Error: Illegal Eta Electric Motor-2: %e. Exiting" %value)

    @property
    def SPowerPT(self):
        if self._SPowerPT == None:
            raise ValueError("Powertrain Specific Power unset. Exiting")
        return self._SPowerPT
      
    @SPowerPT.setter
    def SPowerPT(self,value):
        self._SPowerPT = value
        if(isinstance(value, numbers.Number) and (value <= 0)):
            raise ValueError("Error: Illegal Powertrain Specific Power: %e. Exiting" %value)

    @property
    def SPowerPMAD(self):
        if self._SPowerPMAD == None:
            raise ValueError("PMAD Specific Power unset. Exiting")
        return self._SPowerPMAD
      
    @SPowerPMAD.setter
    def SPowerPMAD(self,value):
        self._SPowerPMAD = value
        if(isinstance(value, numbers.Number) and (value <= 0)):
            raise ValueError("Error: Illegal PMAD Specific Power: %e. Exiting" %value)

    @property
    def WThermal(self):
        if self._WThermal == None:
            raise ValueError("Thermal powertrain Weight unset. Exiting")
        return self._WThermal
      
    @WThermal.setter
    def WThermal(self,value):
        self._WThermal = value
        if(isinstance(value, numbers.Number) and (value < 0)):
            raise ValueError("Error: Illegal Thermal powertrain Weight: %e. Exiting" %value)

    @property
    def WElectric(self):
        if self._WElectric == None:
            raise ValueError("Electric powertrain Weight unset. Exiting")
        return self._WElectric
      
    @WElectric.setter
    def WElectric(self,value):
        self._WElectric = value
        if(isinstance(value, numbers.Number) and (value < 0)):
            raise ValueError("Error: Illegal Electric powertrain Weight: %e. Exiting" %value)




    """ Methods """

    def SetInput(self):

        # A turbofan carries its whole chain in one overall-efficiency node read from the
        # engine map, so the constant gas-turbine and propulsive efficiencies are genuinely
        # not part of its input set -- warning about them would just be noise. The fuel-cell
        # configurations have no gas turbine at all.
        _turbofan = self.aircraft.Configuration == 'Turbofan'
        _no_gas_turbine = self.aircraft.Configuration in ('Turbofan', 'Hydrogen', 'FuelCellBattery')

        try:
            self.aircraft.EnergyInput['Eta Gas Turbine Model']
        except:
            print('Warning: Eta Gas Turbine model unset. Using constant model')
        else:
            self.EtaGTmodelType = self.aircraft.EnergyInput['Eta Gas Turbine Model']

        try:
            self.aircraft.EnergyInput['Eta Propulsive Model'] 
        except:
            if not _turbofan:
                print('Warning: Eta Propulsive model unset. Using constant model')
        else: 
            self.EtaPPmodelType = self.aircraft.EnergyInput['Eta Propulsive Model'] 

        if 'Eta Gas Turbine' in self.aircraft.EnergyInput:
            self.EtaGT = self.aircraft.EnergyInput['Eta Gas Turbine']
        elif self.EtaGTmodelType == 'constant' and not _no_gas_turbine:
            warnings.warn(
                "'Eta Gas Turbine' is not set and the gas-turbine model is constant: the "
                "default efficiency 0.30 is used.", UserWarning)

        if 'Eta Propulsive' in self.aircraft.EnergyInput:
            self.EtaPP = self.aircraft.EnergyInput['Eta Propulsive']
        elif self.EtaPPmodelType == 'constant' and not _turbofan:
            warnings.warn(
                "'Eta Propulsive' is not set and the propeller model is constant: the "
                "default efficiency 0.85 is used.", UserWarning)

        # One engine count for the whole model (Class-II maps, propeller, emissions).
        self.n_engines = self._read_number_of_engines()

        if self.EtaPPmodelType == 'Hamilton':
            self.Propeller = Propeller(self.aircraft)
            self.Propeller.SetInput()

        # A turbofan has no gearbox and no shaft-power specific power; both default so a
        # turbofan configuration need not carry meaningless entries. Every other
        # configuration still gets a KeyError if it omits them.
        if self.aircraft.Configuration == 'Turbofan':
            self.EtaGB = self.aircraft.EnergyInput.get('Eta Gearbox', 1.0)
            self.SPowerPT = self.aircraft.EnergyInput.get('Specific Power Powertrain', [0.0, 0.0])
        else:
            self.EtaGB = self.aircraft.EnergyInput['Eta Gearbox']
            self.SPowerPT = self.aircraft.EnergyInput['Specific Power Powertrain']
        # Power-management / inverter specific power [W/kg] — read for every configuration so the
        # electric drive (motor + PMAD) is sized the same way in the hybrid powertrain and in the
        # fuel-cell system. Defaulted in pmad_specific_power() when absent.
        self.SPowerPMAD = self.aircraft.EnergyInput.get('Specific Power PMAD', None)
        # Serial-hybrid generator specific power [W/kg]; defaults to the motor value.
        self.SPowerGenerator = self.aircraft.EnergyInput.get('Specific Power Generator', None)
        # Gas-turbine rating options (see PowerLapse and WeightPowertrain).
        self.gt_flat_rating_altitude = self.aircraft.EnergyInput.get('GT Flat Rating Altitude', None)
        self.rate_engine_on_constraint_diagram = bool(
            self.aircraft.EnergyInput.get('Rate Engine On Constraint Diagram', False))


        # Optional constant fuel-cell system efficiency (used by PowerRatioFuelCellBattery only;
        # the fuel-cell missions use the physics model of FuelCell).
        if 'Eta Fuel Cell' in self.aircraft.EnergyInput:
            self.EtaFC = self.aircraft.EnergyInput['Eta Fuel Cell']

        if (self.aircraft.Configuration == 'Hybrid'):

            self.EtaPM = self.aircraft.EnergyInput['Eta PMAD']

            
            if (self.aircraft.HybridType == 'Parallel'):
        
                self.EtaEM = self.aircraft.EnergyInput['Eta Electric Motor']
                
            if (self.aircraft.HybridType == 'Serial'):

                self.EtaEM1 = self.aircraft.EnergyInput['Eta Electric Motor 1']
                self.EtaEM2 = self.aircraft.EnergyInput['Eta Electric Motor 2']

        # The fuel-cell configurations drive the propeller through a PMAD and an electric
        # motor too (FuelCell.SetInput requires the same two keys).
        if self.aircraft.Configuration in ('Hydrogen', 'FuelCellBattery'):

            self.EtaPM = self.aircraft.EnergyInput['Eta PMAD']
            self.EtaEM = self.aircraft.EnergyInput['Eta Electric Motor']

        self._build_efficiencies()
        return None

    def _read_number_of_engines(self):
        """Number of engines the installation is split over: ``PropellerInput['Number of
        Engines']``, default 2.

        This is the one engine count of the model (``powertrain.n_engines``): the Class-II
        gas-turbine, motor and propeller maps, the Hamilton propeller and the emission model
        all divide the total power by it. The Hamilton key ``'N_ENGINES'`` is still accepted,
        with a deprecation warning, when ``'Number of Engines'`` is absent. (The FLOPS
        ``FLOPSInput['ENGINE']['N_ENGINES']`` is a separate Class-II structures input.)
        """
        prop = getattr(self.aircraft, 'PropellerInput', None) or {}
        if 'Number of Engines' in prop:
            n_engines = prop['Number of Engines']
        elif 'N_ENGINES' in prop:
            warnings.warn(
                "PropellerInput['N_ENGINES'] is deprecated: use PropellerInput['Number of "
                "Engines'], the engine count shared by the whole powertrain.",
                DeprecationWarning)
            n_engines = prop['N_ENGINES']
        else:
            n_engines = 2
        n_engines = int(n_engines)
        if n_engines < 1:
            raise ValueError("PropellerInput['Number of Engines'] must be >= 1, got %r"
                             % prop.get('Number of Engines'))
        return n_engines

    def _build_efficiencies(self):
        """Assemble one :class:`EfficiencyModel` per powertrain component.

        Each component's efficiency is either Class-I (a constant, the default) or Class-II
        (a model that depends on the operating point). The choice is driven by the
        ``Eta <component> Model`` keys in ``EnergyInput`` (``'constant'`` |
        ``'ResponseSurface'`` for the gas turbine, ``'constant'`` | ``'Hamilton'`` |
        ``'Surrogate'`` for the propeller, ``'constant'`` | ``'Smart'`` for the motor).
        The result is stored in ``self.efficiency`` and read through :meth:`eta`.
        The fuel cell has no entry here: :meth:`eta` reads ``fc_model`` or ``EtaFC``.
        """
        e = self.aircraft.EnergyInput
        n_eng = self.n_engines

        # The constant Eta* are validating properties that raise when unset; read safely.
        def const(name, default):
            try:
                value = getattr(self, name)
            except Exception:
                return default
            return value if value is not None else default

        # Class-II nominal (design) powers [W]; None for Class-I components. These are fixed
        # before the mission and used by the over/under-size check after sizing.
        self.gt_design_power = e.get('GT Design Power')
        self.em_design_power = e.get('EM Design Power')
        self.turbofan_design_thrust = e.get('Turbofan Design Thrust')
        self.engine_thrust_to_weight = e.get('Engine Thrust to Weight', 5.5)
        self.turbofan_model_path = e.get('Turbofan Model Path')

        eff = {}
        eff['gearbox'] = ConstantEfficiency(const('EtaGB', 1.0))
        eff['pmad'] = ConstantEfficiency(const('EtaPM', 1.0))

        # Gas turbine: Class-I constant or Class-II response surface. Without an explicit
        # 'GT Design Power' the Class-II nominal follows the sized engineRating (set by the
        # weight loop, Weight._mission_and_powertrain); with one, it is a fixed nominal.
        self.gt_design_power_follows_rating = False
        if self.EtaGTmodelType == 'ResponseSurface':
            from .efficiency import GasTurbineEfficiencyModel
            self.gt_design_power_follows_rating = not self.gt_design_power
            eff['gas_turbine'] = GasTurbineEfficiencyModel(
                design_power=self.gt_design_power or None, n_engines=n_eng)
        elif self.EtaGTmodelType == 'Turbofan':
            # A turbofan is a single overall-efficiency node: eta_o = F*V/(mdot_f*LHV), so the
            # fuel closure Pf = Pp/eta_o is exactly a TSFC closure (TSFC = V/(eta_o*LHV)).
            # The thermal/propulsive split would multiply back to the same eta_o, so there is
            # nothing to gain by carrying it separately -- gearbox and fan nodes are unity.
            from .efficiency import TurbofanEfficiencyModel
            if not self.turbofan_design_thrust:
                raise ValueError(
                    "Turbofan efficiency model selected but 'Turbofan Design Thrust' [N] is "
                    "not set. Size the engine before the mission and pass the nominal SLS "
                    "thrust (all engines) in EnergyInput as 'Turbofan Design Thrust'.")
            surrogate = None
            if self.turbofan_model_path:
                from .turbofan_surrogate import TurbofanResponseSurface
                surrogate = TurbofanResponseSurface(self.turbofan_model_path)
            eff['gas_turbine'] = TurbofanEfficiencyModel(
                design_thrust=self.turbofan_design_thrust, surrogate=surrogate,
                n_engines=n_eng)
        else:
            eff['gas_turbine'] = ConstantEfficiency(const('EtaGT', 0.30))

        # Propeller: Class-I constant, Class-II Hamilton, or Class-II RBF surrogate.
        if self.EtaPPmodelType == 'Hamilton':
            from .efficiency import HamiltonPropellerEfficiency
            eff['propeller'] = HamiltonPropellerEfficiency(self.Propeller)
        elif self.EtaPPmodelType in ('Surrogate', 'RBF'):
            from .efficiency import PropellerSurrogateEfficiency
            eff['propeller'] = PropellerSurrogateEfficiency(
                rpm=e.get('Propeller RPM', 1200.0), n_engines=n_eng)
        else:
            eff['propeller'] = ConstantEfficiency(const('EtaPP', 0.85))

        if self.EtaGTmodelType == 'Turbofan':
            # eta_o already covers the whole fuel -> thrust-power chain, so the remaining
            # nodes of traditional_graph must not remove anything a second time.
            eff['gearbox'] = ConstantEfficiency(1.0)
            eff['propeller'] = ConstantEfficiency(1.0)

        # Electric motor: Class-I constant or Class-II d-q model (needs a nominal power).
        if e.get('Eta Electric Motor Model') == 'Smart':
            from .efficiency import MotorEfficiencyModel
            if not self.em_design_power:
                raise ValueError(
                    "Class-II electric motor selected but 'EM Design Power' [W] is not set. "
                    "Size the motor before the mission (e.g. DesignPW * WTO) and pass it in "
                    "EnergyInput as 'EM Design Power'.")
            eff['electric_motor'] = MotorEfficiencyModel(
                (self.em_design_power / n_eng) / 1000.0, e.get('EM Design Voltage', 800.0),
                e.get('EM Design RPM', 11000.0), n_engines=n_eng)
        elif self.aircraft.Configuration == 'Hybrid' and self.aircraft.HybridType == 'Serial':
            # the serial propulsion motor is 'Eta Electric Motor 2'
            eff['electric_motor'] = ConstantEfficiency(const('EtaEM2', 1.0))
        else:
            eff['electric_motor'] = ConstantEfficiency(const('EtaEM', 1.0))

        # Serial-hybrid generator ('Eta Electric Motor 1'); 1.0 in the other architectures,
        # which have no generator. Replace powertrain.efficiency['generator'] to make it
        # operating-point dependent (the motor's 'Smart' model and em_model do not act on it).
        eff['generator'] = ConstantEfficiency(const('EtaEM1', 1.0))

        self.efficiency = eff

    def _thermal_power_timeline(self):
        """Return (altitude[m], velocity[m/s], gas-turbine shaft power[W]) along the mission."""
        import numpy as np
        m = self.aircraft.mission
        sols = getattr(m, "integral_solution", None)
        if not sols:
            return None
        prof, perf = m.profile, self.aircraft.performance
        WTO, WS, DISA = self.aircraft.weight.WTO, self.aircraft.DesignWTOoS, m.DISA
        t = np.concatenate([s.t for s in sols])
        # Beta is y[1] of [Ef, Beta] and y[2] of [Ef, EBat, Beta(, it, T)]: with a Class-II
        # battery y[-1] is the battery temperature, not the mass fraction.
        beta_idx = 1 if sols[0].y.shape[0] == 2 else 2
        beta = np.concatenate([s.y[beta_idx] for s in sols])
        alt = np.array([float(prof.Altitude(x)) for x in t])
        vel = np.array([float(prof.Velocity(x)) for x in t])
        pe = np.array([float(prof.PowerExcess(x)) for x in t])
        PP = np.array([WTO * perf.PoWTO(WS, beta[i], pe[i], 1, alt[i], DISA, vel[i], 'TAS')
                       for i in range(len(t))])
        cfg = self.aircraft.Configuration
        if cfg == 'Traditional':
            p_th = np.array([self.Traditional(alt[i], vel[i], PP[i])[1] * PP[i]
                             for i in range(len(t))])
        elif cfg == 'Hybrid' and m._is_range_extender():
            # the range-extender turbine runs at its (lapsed) rated power, whatever the demand
            p_th = np.array([m._range_extender_gt_power(alt[i]) for i in range(len(t))])
        elif cfg == 'Hybrid':
            phi = np.array([float(prof.SuppliedPowerRatio(x)) for x in t])
            p_th = np.array([self.Hybrid(float(phi[i]), alt[i], vel[i], PP[i])[1] * PP[i]
                             for i in range(len(t))])
        else:
            p_th = np.zeros(len(t))
        return alt, vel, p_th

    # Relative mismatch between the Class-II 'GT Design Power' and the sized engineRating
    # above which report_class_ii_sizing warns that the flown engine is not the weighed one.
    GT_NOMINAL_RATING_RTOL = 0.05

    def report_class_ii_sizing(self, raise_on_undersize=False):
        """Check the Class-II GT/EM nominal power against what the mission demands.

        Run after the weight-sizing loop. For the **gas turbine** the check is altitude
        aware: the available shaft power lapses with altitude, so a turbine whose *peak
        demand* is below its nominal can still be **power-limited** at altitude (unable to
        deliver the required power — the aircraft cannot sustain that flight condition). We
        walk the mission and compare the required power to the power *available* from the
        response surface at each point. For the **electric motor** (no altitude lapse) we
        compare the peak electric power to the nominal.

        The motor nominal (``EM Design Power``) is a mechanical output rating (the d-q model
        sets its rated torque from it), so it is compared with the peak motor shaft power
        ``max(Max_PMotor, TO_PMotor)``.

        The engine mass follows the sized ``engineRating``. A Class-II gas turbine is rated
        with the map's own lapse (:meth:`PowerLapse`), and without an explicit
        ``GT Design Power`` the weight loop sets the nominal to that rating
        (``gt_design_power_follows_rating``), so the flown engine is the weighed one and no
        mission point is power-limited. An explicit nominal is kept as given; a warning is
        emitted when it differs from the rating by more than ``GT_NOMINAL_RATING_RTOL`` (a
        nominal above the rating reads the map at a lower load and a larger engine size
        without weighing that engine).

        Returns ``{component: {...}}`` (including ``power_limited`` and ``min_nominal`` — the
        nominal power needed to avoid power-limiting — and ``rating`` for the GT) and warns
        (or raises) when a component is undersized.
        """
        import warnings
        import numpy as np
        import PhlyGreen.Utilities.Units as Units
        import PhlyGreen.Utilities.Speed as Speed
        from .efficiency import GasTurbineEfficiencyModel

        report = {}
        m = self.aircraft.mission

        def warn_or_raise(msg):
            if raise_on_undersize:
                raise ValueError(msg)
            warnings.warn(msg)

        # --- Gas turbine: altitude-aware power-limit check ---
        gt = getattr(self, "efficiency", {}).get("gas_turbine")
        if self.gt_design_power and isinstance(gt, GasTurbineEfficiencyModel):
            timeline = self._thermal_power_timeline()
            worst_ratio, peak_demand, n_limited, n_points = 0.0, 0.0, 0, 0
            if timeline is not None:
                alt, vel, p_th = timeline
                design_hp = Units.wTohp(self.gt_design_power) / self.n_engines
                for i in range(len(alt)):
                    a = Speed.soundspeed(alt[i], 0.0)
                    mach = vel[i] / a if a > 0 else 0.0
                    req_hp = Units.wTohp(p_th[i]) / self.n_engines
                    _, _, pmax_hp, _ = gt.surrogate.predict(design_hp, Units.mToft(alt[i]),
                                                            mach, req_hp)
                    n_points += 1
                    if pmax_hp > 0:
                        worst_ratio = max(worst_ratio, req_hp / pmax_hp)
                        if req_hp / pmax_hp > 1.0 + 1e-6:
                            n_limited += 1
                    peak_demand = max(peak_demand, float(p_th[i]))
            power_limited = worst_ratio > 1.0 + 1e-6
            min_nominal = self.gt_design_power * worst_ratio   # to make available >= demand
            # Status from the altitude-aware load ratio (peak required / peak available).
            status = "UNDERSIZED" if power_limited else ("oversized" if worst_ratio < 0.5 else "ok")
            rating = self.engineRating
            report["gas turbine"] = {
                "nominal": self.gt_design_power, "peak_demand": peak_demand,
                "worst_load_ratio": worst_ratio, "power_limited": power_limited,
                "min_nominal": min_nominal, "status": status, "rating": rating,
                "n_power_limited_points": n_limited, "n_points": n_points}
            if power_limited:
                warn_or_raise(
                    f"gas turbine is undersized (power-limited at altitude): required power "
                    f"exceeds the available power by up to {(worst_ratio-1)*100:.0f}% — the "
                    f"engine cannot sustain flight. Increase 'GT Design Power' to at least "
                    f"{min_nominal/1e3:.0f} kW.")
            if rating and abs(self.gt_design_power / rating - 1.0) > self.GT_NOMINAL_RATING_RTOL:
                warnings.warn(
                    f"gas turbine: the efficiency map is read against 'GT Design Power' = "
                    f"{self.gt_design_power/1e3:.0f} kW, but the engine mass follows the sized "
                    f"rating {rating/1e3:.0f} kW ({(self.gt_design_power/rating - 1)*100:+.0f}%). "
                    f"The flown engine is not the weighed one (a nominal above the rating "
                    f"gains part-load efficiency without carrying its mass). Set 'GT Design "
                    f"Power' to the rating and re-run, or justify the difference.",
                    RuntimeWarning)

        # --- Electric motor: peak motor shaft power vs nominal (no altitude lapse) ---
        if self.em_design_power:
            actual = max(getattr(m, "Max_PMotor", 0.0) or 0.0, getattr(m, "TO_PMotor", 0.0) or 0.0)
            ratio = actual / self.em_design_power
            status = "UNDERSIZED" if ratio > 1.0 else ("oversized" if ratio < 0.5 else "ok")
            report["electric motor"] = {"nominal": self.em_design_power, "peak_demand": actual,
                                        "worst_load_ratio": ratio, "status": status}
            if status == "UNDERSIZED":
                warn_or_raise(
                    f"electric motor is undersized: peak {actual/1e3:.1f} kW exceeds the "
                    f"nominal {self.em_design_power/1e3:.1f} kW. Increase 'EM Design Power'.")
        return report

    def report_turbofan_sizing(self, warn=True):
        """Report which requirement sized the turbofan, and whether the nominal was adequate.

        The turbofan map is read at a thrust *fraction* of a nominal SLS thrust that has to
        be picked before the mission (an engine cannot resize itself instant by instant), so
        that choice needs checking afterwards -- the same check
        :meth:`report_class_ii_sizing` performs for the Class-II gas turbine.
        """
        cases = getattr(self, '_thrust_sizing_cases', None)
        if not cases:
            return None
        driver = max(cases, key=cases.get)
        required = cases[driver]
        report = {'sizing_case': driver, 'required_SLS_thrust': required,
                  'cases': dict(cases), 'nominal': self.turbofan_design_thrust}
        nominal = self.turbofan_design_thrust
        if nominal:
            ratio = required / nominal
            report['nominal_ratio'] = ratio
            if not warn:
                return report
            if ratio > 1.0:
                warnings.warn(
                    f"turbofan nominal thrust is undersized: the design needs "
                    f"{required/1e3:.1f} kN SLS ({driver}) but the map was read against a "
                    f"nominal {nominal/1e3:.1f} kN. Raise 'Turbofan Design Thrust' and "
                    f"re-run so the engine is read at the right thrust fractions.",
                    RuntimeWarning)
            elif ratio < 0.5:
                warnings.warn(
                    f"turbofan nominal thrust is oversized: the design needs only "
                    f"{required/1e3:.1f} kN SLS against a nominal {nominal/1e3:.1f} kN, so "
                    f"the map is being read at unrealistically low thrust fractions.",
                    RuntimeWarning)
        return report

    def eta(self, component, alt=0.0, vel=0.0, pwr=0.0, rpm=None):
        """Efficiency of ``component`` at the operating point (altitude, velocity, power).

        Components: ``'gas_turbine'``, ``'propeller'``, ``'gearbox'``, ``'electric_motor'``,
        ``'generator'``, ``'pmad'``, ``'fuel_cell'``. An externally-set
        ``em_model``/``fc_model`` overrides the electric-motor/fuel-cell entry
        (back-compatible Class-II injection).

        ``pwr`` [W] is the power through the component itself, in the convention of its
        model (all engines together; the models divide by ``n_engines``):

        ================== =====================================================
        gas_turbine        shaft output (``GasTurbineEfficiencyModel`` compares it
                           with ``design_power``, a shaft rating)
        propeller          shaft input (Hamilton ``ComputePropEfficiency`` and the
                           RBF surrogate take the shaft power)
        electric_motor     mechanical output (the d-q model sets the torque from it
                           and returns ``P_out / (P_out + losses)``)
        generator          electrical output (serial hybrid)
        gearbox            input (sum of the inputs where it combines two shafts)
        pmad               input (sum of the sources it combines)
        fuel_cell          net electrical output
        ================== =====================================================

        :meth:`Traditional`, :meth:`Hybrid` and :meth:`PowerRatioFuelCellBattery` evaluate
        every model at these powers (:meth:`_solve_at_component_powers`).
        """
        op = OperatingPoint(altitude=alt, velocity=vel, power=pwr, rpm=rpm)
        return self._efficiency_model(component).eta(op)

    def _efficiency_model(self, component):
        """The :class:`EfficiencyModel` :meth:`eta` evaluates for ``component``.

        ``em_model`` overrides the electric motor and ``fc_model`` the fuel cell. Without
        ``fc_model`` the fuel cell is the constant ``EtaFC`` ('Eta Fuel Cell'); there is no
        default, because the fuel-cell missions use the physics model of ``FuelCell`` and a
        made-up constant would silently disagree with it.
        """
        if component == 'electric_motor' and self.em_model is not None:
            return self.em_model
        if component == 'fuel_cell':
            if self.fc_model is not None:
                return self.fc_model
            if self.EtaFC is None:
                raise ValueError(
                    "No fuel-cell efficiency for the powertrain graph: set 'Eta Fuel Cell' "
                    "in EnergyInput (EnergyConfig.eta_fuel_cell) or assign an EfficiencyModel "
                    "to powertrain.fc_model (it receives the net electrical output power).")
            return ConstantEfficiency(self.EtaFC)
        return self.efficiency[component]

    def gas_turbine_has_map_lapse(self):
        """True when the gas turbine is the Class-II map (:class:`GasTurbineEfficiencyModel`):
        its full-throttle power then lapses with the map's own ISA pressure ratio, which
        :meth:`PowerLapse` returns, so the engine is rated with the lapse it flies with."""
        from .efficiency import GasTurbineEfficiencyModel
        eff = getattr(self, 'efficiency', None) or {}
        return isinstance(eff.get('gas_turbine'), GasTurbineEfficiencyModel)

    def set_gt_design_power(self, design_power):
        """Set the nominal (design) shaft power [W] of the Class-II gas-turbine map."""
        self.gt_design_power = design_power
        self.efficiency['gas_turbine'].design_power = design_power

    def has_constant_efficiency(self, component):
        """True when ``component`` is evaluated by a :class:`ConstantEfficiency`, i.e. its
        efficiency does not depend on the operating point."""
        return isinstance(self._efficiency_model(component), ConstantEfficiency)

    # Fixed-point iteration on the component powers the efficiency models are evaluated at.
    COMPONENT_POWER_RTOL = 1e-6    # relative change of the component powers (of |Pp|): 1 W per MW
    COMPONENT_POWER_MAX_ITER = 50

    def _solve_at_component_powers(self, components, build_graph, component_power_ratios,
                                   alt, vel, pwr):
        """Solve a powertrain graph with every efficiency model evaluated at the power
        through its own component.

        ``components`` lists the components of the graph, ``build_graph(eta)`` builds it from
        a ``{component: efficiency}`` dict, and ``component_power_ratios(x)`` maps its
        solution ``x`` (powers / ``Pp``) to ``{component: power through the component / Pp}``
        (convention: :meth:`eta`).

        The component powers depend on the efficiencies, so this is a fixed point. The first
        pass evaluates every model at the propulsive power ``pwr``; each next pass
        re-evaluates the models at the component powers of the previous solution, until
        the solved powers differ from those the models were read at by less than
        ``COMPONENT_POWER_RTOL * |pwr|``. Constant models ignore the power: when every
        model is constant the first solution is returned as it is, so constant-efficiency
        results are unchanged bit for bit.

        The step towards the solved powers is damped. A propeller at low power has an
        efficiency that rises steeply with its shaft power, so the plain iteration
        ``P <- Pp / eta(P)`` overshoots and oscillates around the solution. Whenever the step
        of a component changes sign (an overshoot), the step is halved (``relax``), which
        makes the iteration contract again.
        """
        variable = [c for c in components if not self.has_constant_efficiency(c)]
        powers = {c: pwr for c in components}
        tolerance = self.COMPONENT_POWER_RTOL * max(abs(pwr), 1.0)
        relax = 1.0                      # fraction of the step taken towards the solved powers
        previous_step = {c: 0.0 for c in components}
        for _ in range(self.COMPONENT_POWER_MAX_ITER):
            eta = {c: self.eta(c, alt, vel, powers[c]) for c in components}
            x = build_graph(eta).solve()
            if not variable:
                return x
            ratios = component_power_ratios(x)
            solved_powers = {c: ratios[c] * pwr for c in components}
            change = max(abs(solved_powers[c] - powers[c]) for c in variable)
            if change <= tolerance:
                return x
            step = {c: solved_powers[c] - powers[c] for c in components}
            if any(step[c] * previous_step[c] < 0.0 for c in variable):
                relax *= 0.5             # overshoot: damp the step
            previous_step = step
            powers = {c: powers[c] + relax * step[c] for c in components}
        warnings.warn(
            f"powertrain: the component powers of the Class-II efficiency models did not "
            f"converge in {self.COMPONENT_POWER_MAX_ITER} iterations (last change "
            f"{change:.3g} W at Pp = {pwr:.3g} W).", RuntimeWarning)
        return x

    def PowerLapse(self,altitude,DISA):
        """Full-throttle power lapse with altitude [m], used to rate the engine (constraint
        diagram through :meth:`SizingDenominator`, mission peak and take-off in
        :meth:`WeightPowertrain`).

        Class-I: ``(rho/rho_0)**0.75`` (Ruijgrok, Elements of airplane performance,
        Eq. 6.7-11). With the Class-II gas-turbine map (:meth:`gas_turbine_has_map_lapse`)
        it is the map's own lapse, the ISA pressure ratio ``delta(h)`` of
        ``gas_turbine_surrogate._isa_pressure_ratio`` (no Mach or ``DISA`` dependence, as in
        the deck), so the engine is rated with the full power it has on the map.

        Flat rating (``EnergyInput['GT Flat Rating Altitude']`` = ``h_f`` [m], Class-I only):
        the engine keeps its sea-level power up to ``h_f`` and lapses above it as
        ``(rho(h)/rho(h_f))**0.75``. Ignored, with a warning, with the Class-II map.
        """
        if self.gas_turbine_has_map_lapse():
            if self.gt_flat_rating_altitude is not None and not self._warned_flat_rating_map:
                warnings.warn("'GT Flat Rating Altitude' is ignored with the Class-II gas-turbine "
                              "map, which uses its own lapse.", stacklevel=2)
                self._warned_flat_rating_map = True
            from .gas_turbine_surrogate import _isa_pressure_ratio
            return _isa_pressure_ratio(Units.mToft(altitude))
        n = 0.75
        if self.gt_flat_rating_altitude is not None:
            h_flat = self.gt_flat_rating_altitude
            return (ISA.atmosphere.RHOstd(np.maximum(altitude, h_flat), DISA)
                    / ISA.atmosphere.RHOstd(h_flat, DISA))**n
        lapse = (ISA.atmosphere.RHOstd(altitude,DISA)/ISA.atmosphere.RHOstd(0.0,DISA))**n
        return lapse

    def ThrustLapse(self, altitude, mach, DISA=0.0):
        """Full-throttle thrust lapse F_avail(h, M) / F_SLS for a turbofan.

        Taken from the fitted turbofan map when one is attached (the same pyCycle sweep that
        produces the efficiency map also produces the available thrust at every condition),
        otherwise from the Mattingly high-bypass form

            alpha = delta * (1 - 0.49 sqrt(M))

        with ``delta`` the ISA pressure ratio. Unlike :meth:`PowerLapse` this depends on Mach
        as well as altitude, which is exactly why a turboshaft power lapse cannot stand in
        for it.
        """
        eff = getattr(self, 'efficiency', None)   # only built by SetInput
        model = eff.get('gas_turbine') if eff else None
        surrogate = getattr(model, 'surrogate', None)
        if surrogate is not None and hasattr(surrogate, 'thrust_lapse'):
            return surrogate.thrust_lapse(Units.mToft(altitude), mach)

        delta = ISA.atmosphere.Pstd(altitude) / ISA.atmosphere.Pstd(0.0)
        return delta * (1.0 - 0.49 * np.sqrt(max(float(mach), 0.0)))

    def SizingDenominator(self, altitude, DISA, altitude_lapse=True):
        """Divisor turning a required P/W [W/kg] into the units the design point is rated in.

        The constraint diagram compares every flight requirement against one installed
        rating. For a power-rated aircraft that rating is shaft power, and the divisor is
        the altitude power lapse -- exactly what the constraint curves have always used.

        A turbofan is rated on **thrust**, so the diagram must be drawn in T/W instead:
        ``Performance.PoWTO`` already returns ``T*V/m`` (there is no propulsive efficiency in
        it), hence

            T/W_SLS = (P/W) / (g * V * ThrustLapse(h, M))

        which is **dimensionless**: P/W is W/kg = m^2/s^3 and g*V is (m/s^2)(m/s) = m^2/s^3.
        So the Turbofan design point is a plain thrust-to-weight ratio, the form T/W is
        always quoted in, not a force per unit mass.

        This matters beyond a change of units. ``FindDesignPoint`` minimises the maximum
        requirement over W/S, and each requirement is evaluated at its own speed, so the
        minimum-installed-power point and the minimum-installed-thrust point are different
        points and can even be set by different constraints.

        V and M are read from ``aircraft.performance``, which the ``performance.*`` call
        immediately preceding this one has just set through ``set_speed``. For every
        configuration other than Turbofan the returned value is identical to the previous
        ``PowerLapse`` prefactor, so existing designs are unchanged.
        """
        if self.aircraft.Configuration != 'Turbofan':
            return self.PowerLapse(altitude, DISA) if altitude_lapse else 1.0

        perf = self.aircraft.performance
        velocity = perf.TAS          # may be an array (Ceiling evaluates V over the W/S grid)
        mach = perf.Mach
        return 9.81 * np.asarray(velocity) * self.ThrustLapse(altitude, mach, DISA)
    
    def Traditional(self, alt, vel, pwr):
        """Power ratios for the traditional gas-turbine chain.

        Delegates to the component-graph engine (:func:`graph.traditional_graph`); see
        :meth:`_traditional_legacy` for the original hand-coded 4x4 system that this
        reproduces. Output order: ``[Pf/Pp, Pgt/Pp, Pgb/Pp, Pp/Pp]``. ``pwr`` is the
        propulsive power [W]; each efficiency model is evaluated at the power through its
        own component (:meth:`_solve_at_component_powers`).
        """
        def build_graph(eta):
            return traditional_graph(eta['gas_turbine'], eta['gearbox'], eta['propeller'])

        def component_power_ratios(x):
            # x = [Pf, Pgt, Pgb, Pp]
            return {'gas_turbine': x[1],    # turbine shaft output
                    'gearbox': x[1],        # gearbox input = turbine shaft
                    'propeller': x[2]}      # propeller shaft input = gearbox output

        return self._solve_at_component_powers(
            ('gas_turbine', 'gearbox', 'propeller'), build_graph, component_power_ratios,
            alt, vel, pwr)

    def Hybrid(self, phi, alt, vel, pwr):
        """Power ratios for the hybrid-electric chain (parallel or serial).

        Delegates to the component-graph engine; see :meth:`_hybrid_legacy` for the
        original hand-coded systems this reproduces. ``phi`` is the battery share of the
        supplied power, ``Pbat / (Pf + Pbat)``. ``abs`` is applied to avoid ``-0``
        for the battery ratio when ``phi == 0``. Output order:
        parallel ``[Pf, Pgt, Pgb, Ps1, Pe1, Pbat, Pp1]`` / serial
        ``[Pf, Pgt, Pgb, Ps1, Pe1, Pbat, Pgen, Pp1]`` (all /Pp). In both, ``Pgb`` is the
        electric-motor shaft output. ``pwr`` is the propulsive power [W]; each efficiency
        model is evaluated at the power through its own component
        (:meth:`_solve_at_component_powers`).
        """
        self.phi = phi
        if self.aircraft.HybridType == 'Parallel':
            def build_graph(eta):
                return parallel_hybrid_graph(eta['gas_turbine'], eta['gearbox'], eta['pmad'],
                                             eta['electric_motor'], eta['propeller'], phi)

            def component_power_ratios(x):
                # x = [Pf, Pgt, Pgb, Ps1, Pe1, Pbat, Pp1]
                return {'gas_turbine': x[1],         # turbine shaft output
                        'gearbox': x[1] + x[2],      # gearbox input = turbine + motor shafts
                        'pmad': x[5],                # PMAD input = battery terminal power
                        'electric_motor': x[2],      # motor shaft output
                        'propeller': x[3]}           # propeller shaft input = gearbox output

            components = ('gas_turbine', 'gearbox', 'pmad', 'electric_motor', 'propeller')
        elif self.aircraft.HybridType == 'Serial':
            def build_graph(eta):
                return serial_hybrid_graph(eta['gas_turbine'], eta['generator'], eta['pmad'],
                                           eta['electric_motor'], eta['gearbox'],
                                           eta['propeller'], phi)

            def component_power_ratios(x):
                # x = [Pf, Pgt, Pgb, Ps1, Pe1, Pbat, Pgen, Pp1]
                return {'gas_turbine': x[1],         # turbine shaft output
                        'generator': x[3],           # generator electrical output
                        'pmad': x[3] + x[5],         # bus input = generator + battery
                        'electric_motor': x[2],      # motor shaft output
                        'gearbox': x[2],             # gearbox input = motor shaft
                        'propeller': x[6]}           # propeller shaft input = gearbox output

            components = ('gas_turbine', 'generator', 'pmad', 'electric_motor', 'gearbox',
                          'propeller')
        else:
            raise Exception("Unknown hybrid type: %s" % self.aircraft.HybridType)
        return np.abs(self._solve_at_component_powers(
            components, build_graph, component_power_ratios, alt, vel, pwr))

    def PowerRatioFuelCellBattery(self, phi, alt, vel, pwr):
        """Power ratios for a fuel-cell + battery (gas-turbine-free) hybrid.

        Demonstrates an arbitrary hybridization assembled on the powertrain graph: a fuel
        cell and a battery share an electrical bus feeding the motor/gearbox/propeller.
        ``phi`` is the battery share of the *propulsive* power, the convention of the
        ``'FuelCellBattery'`` mission. Requires ``EtaFC`` ('Eta Fuel Cell') or an
        ``fc_model``, which receives the net electrical output of the fuel cell; the mission
        itself uses the physics model of ``FuelCell`` and does not call this method.
        ``em_model`` makes the motor efficiency operating-point dependent. Output order:
        ``[PfH2, Pfc, Pbat, Pe1, Pem, Pgb, Pp1]`` (all /Pp), so ``[0]`` is hydrogen power
        and ``[2]`` is battery power.
        """
        def build_graph(eta):
            return fuelcell_battery_graph(eta['fuel_cell'], eta['pmad'], eta['electric_motor'],
                                          eta['gearbox'], eta['propeller'], phi)

        def component_power_ratios(x):
            # x = [PfH2, Pfc, Pbat, Pe1, Pem, Pgb, Pp1]
            return {'fuel_cell': x[1],           # fuel-cell net electrical output
                    'pmad': x[1] + x[2],         # bus input = fuel cell + battery
                    'electric_motor': x[4],      # motor shaft output
                    'gearbox': x[4],             # gearbox input = motor shaft
                    'propeller': x[5]}           # propeller shaft input = gearbox output

        return np.abs(self._solve_at_component_powers(
            ('fuel_cell', 'pmad', 'electric_motor', 'gearbox', 'propeller'),
            build_graph, component_power_ratios, alt, vel, pwr))

    def _traditional_legacy(self,alt,vel,pwr):
        """
        Compute the power ratios across a traditional gas-turbine propulsion
        chain.

        This function solves a 4x4 linear system representing the steady-state power
        balance between fuel power, gas-turbine shaft power, gearbox power, and
        delivered propulsive power. The solution is expressed in nondimensional
        form, normalized by the propulsive power P_p.

        Parameters
        ----------
        alt : float
            Aircraft altitude [m].
        vel : float
            True airspeed [m/s].
        pwr : float
            Requested shaft power.

        These inputs are required for quering the instantaneous values of the components efficiencies 
        if models are provided. Otherwise, the constant user-provided values are employed.

        Returns
        -------
        numpy.ndarray of shape (4,)
            Normalized power ratios, in the following order:

            - Pf/Pp : fuel power to propulsive power ratio 
            - Pgt/Pp : gas-turbine shaft power to propulsive power ratio 
            - Pgb/Pp : gearbox output power to propulsive power ratio 
            - Pp/Pp  : always equal to 1

        Notes
        -----
        The system matrix is upper-triangular and could be solved analytically.
        However, using ``np.linalg.solve`` keeps the expression general and ensures
        numerical robustness with negligible computational overhead.
        """
        

        A = np.array([[- self.eta('gas_turbine',alt,vel,pwr), 1, 0, 0],
                      [0, - self.EtaGB, 1, 0],
                      [0, 0, - self.eta('propeller',alt,vel,pwr), 1],
                      [0, 0, 0, 1]])
       
        b = np.array([0, 0, 0, 1])
        
        PowerRatio = np.linalg.solve(A,b)

        #Ordine output   Pf/Pp  Pgt/Pp   Pgb/Pp  Pp/Pp 
        return PowerRatio

    
    def _hybrid_legacy(self,phi,alt,vel,pwr):
        """
        Compute power ratios for hybrid-electric propulsion architectures.

        This function assembles and solves a linear system representing the steady-state
        power balance across all components of a hybrid propulsion system. Two
        architectures are supported:

        1. **Parallel hybrid**
           Includes:
           - Gas turbine (GT) engine
           - Gearbox (GB)
           - Electric motor/generator (EM)
           - Power electronics and/or management system(PM)
           - Propulsive device, e.g., propeller (PP)
           - Hybrid power-split defined by ``phi``

           The returned power ratios correspond to:
           ``[Pf/Pp, Pgt/Pp, Pgb/Pp, Ps1/Pp, Pe1/Pp, Pbat/Pp, Pp1/Pp]``

        2. **Serial hybrid**
           Includes:
           - Gas turbine (GT) engine
           - generator (EM1)
           - Power electronics and/or management system(PM)
           - Electric motor (EM2)
           - Gearbox (GB)
           - Propulsive device, e.g., propeller (PP)
           - Hybrid power-split constraint defined by ``phi``

           The returned power ratios correspond to:
           ``[Pf/Pp, Pgt/Pp, Pgb/Pp, Ps1/Pp, Pe1/Pp, Pbat/Pp, Pgen/Pp, Pp1/Pp]``

        Parameters
        ----------
        phi : float
            Supplied-power ratio ``Pbat / (Pf + Pbat)``: the battery share of the power
            supplied by the two sources (fuel chemical power plus battery terminal power),
            in both the parallel and the serial mode (row ``[phi, ..., phi - 1, ...]``).
            It is not the share of the propulsive power delivered electrically.
        alt : float
            Aircraft altitude [m].
        vel : float
            True airspeed [m/s].
        pwr : float
            Requested shaft power level.

        Returns
        -------
        numpy.ndarray
            Vector of nondimensional power ratios, normalized by propulsive power P_p.
            The output order depends on the hybrid configuration (parallel or serial).

        Notes
        -----
        - The function constructs a 7x7 (parallel) or 8x8 (serial) linear system and
          solves it using ``np.linalg.solve``.
        - The systems have block-triangular structure, but closed-form analytical
          expressions would be lengthy and less maintainable than the numerical solve.
        - All efficiencies (GT, GB, EM, PM, PP) are evaluated at the given flight
          condition, if models are available.
        """
        
        # phi = self.aircraft.mission.profile.SuppliedPowerRatio(t)
        self.phi = phi

        if (self.aircraft.HybridType == 'Parallel'):
        
            A = np.array([[- self.eta('gas_turbine',alt,vel,pwr), 1, 0, 0, 0, 0, 0],
                      [0, -self.EtaGB, -self.EtaGB, 1, 0, 0, 0],
                      [0, 0, 0, 0, 1, -self.EtaPM, 0],
                      [0, 0, 1, 0, - self.EtaEM, 0, 0],
                      [0, 0, 0, - self.eta('propeller',alt,vel,pwr), 0, 0, 1],
                      [phi, 0, 0, 0, 0, phi - 1, 0],
                      [0, 0, 0, 0, 0, 0, 1]])
       
            b = np.array([0, 0, 0, 0, 0, 0, 1])
            
            #Ordine output   Pf/Pp  Pgt/Pp   Pgb/Pp  Ps1/Pp  Pe1/Pp   Pbat/Pp    Pp1/Pp 

        
        elif (self.aircraft.HybridType == 'Serial'):
                        
            A = np.array([[- self.EtaGT, 1, 0, 0, 0, 0, 0, 0],
                      [0, - self.EtaEM1, 0, 1, 0, 0, 0, 0],
                      [0, 0, 0, -self.EtaPM, 1, -self.EtaPM, 0, 0],
                      [0, 0, 1, 0,  - self.EtaEM2, 0, 0, 0],
                      [0, 0, - self.EtaGB, 0, 0, 0, 1, 0],
                      [0, 0, 0, 0, 0, 0, - self.eta('propeller',alt,vel,pwr), 1],
                      [phi, 0, 0, 0, 0, phi - 1, 0, 0],
                      [0, 0, 0, 0, 0, 0, 0, 1]])
       
            b = np.array([0, 0, 0, 0, 0, 0, 0, 1])

        
        PowerRatio = np.linalg.solve(A,b)
        
        # Output order: parallel  Pf, Pgt, Pgb, Ps1, Pe1, Pbat, Pp1         (all /Pp)
        #               serial    Pf, Pgt, Pgb, Ps1, Pe1, Pbat, Pgen, Pp1   (all /Pp)
        return np.abs(PowerRatio)  #here abs is used to avoid that Pbat/Pp = -0 when phi=0
        
        
    def pmad_specific_power(self):
        """Power-management / inverter specific power [W/kg], used to size the PMAD mass.

        Reads ``Specific Power PMAD`` (``SPowerPMAD``). Older configs passed a list (one entry per
        rail); the first entry is taken. Defaults to 10000 W/kg (≈ current-to-near-term aviation
        power electronics) when unset. Shared by the hybrid powertrain and the fuel-cell system so
        every configuration sizes the inverter the same way.
        """
        sp = getattr(self, "SPowerPMAD", None)
        if isinstance(sp, (list, tuple)):
            sp = sp[0] if sp else None
        return float(sp) if sp else 10000.0

    def _constraint_diagram_shaft_power(self, WTO):
        """Gas-turbine sea-level shaft power [W] asked for by the constraint-diagram design
        point. ``DesignPW * WTO`` is the propulsive power, already referred to sea level by
        :meth:`SizingDenominator`. The engine carries all of it (phi = 0 in a Hybrid, so the
        serial chain's motor, PMAD and generator losses are included). The shaft-to-
        propulsive ratio is taken at the take-off condition, as for ``mission.TO_PP``."""
        P_prop = self.aircraft.DesignPW * WTO
        to_alt, to_vel = self.aircraft.mission._ground_condition()
        if self.aircraft.Configuration == 'Hybrid':
            PRatio = self.Hybrid(0.0, to_alt, to_vel, P_prop)
        else:
            PRatio = self.Traditional(to_alt, to_vel, P_prop)
        return P_prop * PRatio[1]

    def _gas_turbine_rating(self, WTO):
        """Sea-level shaft rating [W] of the gas turbine (Traditional / Hybrid): the largest
        full-power requirement referred to sea level by :meth:`PowerLapse`, over

        - every mission point, ``max P_shaft / PowerLapse(h)`` (``mission.Max_PEng_lapsed``);
        - the take-off / OEI shaft power ``TO_PP`` at the take-off altitude;
        - with ``rate_engine_on_constraint_diagram``, the constraint diagram.

        The available power ``rating * PowerLapse(h)`` then covers every one of them. The
        candidates are stored in ``engine_sizing_cases``."""
        m = self.aircraft.mission
        if m._is_range_extender():
            # the serial range extender's turbine is rated at 'GT Rated Power' (Max_PEng_lapsed);
            # its take-off power is that rating lapsed, an outcome rather than a requirement
            self.engine_sizing_cases = {'GT rated power': m.Max_PEng_lapsed}
            return m.Max_PEng_lapsed
        to_alt = self.aircraft.constraint.TakeOffConstraints['Altitude']
        cases = {'mission peak': m.Max_PEng_lapsed,
                 'take-off / OEI': m.TO_PP / self.PowerLapse(to_alt, 0)}
        rating = max(cases['mission peak'], cases['take-off / OEI'])
        if self.rate_engine_on_constraint_diagram:
            cases['constraint diagram'] = self._constraint_diagram_shaft_power(WTO)
            rating = max(rating, cases['constraint diagram'])
        self.engine_sizing_cases = cases
        return rating

    def WeightPowertrain(self,WTO):
        """
        Estimate the powertrain mass from the rated power (or thrust) of each component.

        Each mass is a rating divided by a specific power. The ratings come from the mission
        peaks and the take-off / OEI point (stored by the mission), so this method runs
        after ``mission.EvaluateMission``. The methodology per configuration:

        - **Traditional**
          The engine rating is the larger of (1) the largest mission shaft power referred
          to sea level point by point, ``max P_shaft / PowerLapse(h)``
          (``Max_PEng_lapsed``), and (2) the take-off / OEI shaft power ``TO_PP`` referred
          to sea level at the take-off altitude. With
          ``EnergyInput['Rate Engine On Constraint Diagram']`` also (3) the constraint-diagram
          power ``DesignPW * WTO``, carried by the engine alone
          (:meth:`_constraint_diagram_shaft_power`). ``WThermal = rating / SPowerPT[0]``; the
          candidates are stored in ``engine_sizing_cases``.

        - **Hybrid**
          Thermal: as Traditional. Electric drive ``WElectric = WMotor + WPMAD``:
            * Parallel: the motor and the PMAD are both sized on the peak battery terminal
              power ``max(Max_PBat, TO_PBat)``, with ``SPowerPT[1]`` and
              :meth:`pmad_specific_power`.
            * Serial: the motor on the peak motor shaft power ``max(Max_PMotor, TO_PMotor)``
              (``SPowerPT[1]``), the generator on the engine rating (``SPowerGenerator``,
              default ``SPowerPT[1]``; ``WGenerator`` is included in ``WMotor``), and the
              PMAD on the peak bus power ``max(Max_PBus, TO_PBus)``.

        - **Turbofan**
          Rated on SLS thrust [N]: the worst of the mission peak thrust and the take-off /
          OEI thrust (each referred to SLS by :meth:`ThrustLapse`) and the constraint-diagram
          thrust ``DesignPW * WTO * g`` (``DesignPW`` is T/W here). The mass is
          ``rating / (g * engine_thrust_to_weight)``.

        The fuel-cell configurations do not use this method: their powertrain mass is
        ``FuelCell.Weight`` (stack, balance of plant, motor and PMAD).

        Parameters
        ----------
        WTO : float
            Take-off weight of the aircraft [kg]. Used by the constraint-diagram rating
            (always for Turbofan; on request for Traditional / Hybrid).

        Returns
        -------
        float
            Total estimated powertrain mass [kg]. Fuel and battery masses are not included.

        Attributes Updated
        ------------------
        engineRating : float
            Rated thermal shaft power [W] (SLS thrust [N] for Turbofan).
        WThermal : float
            Mass of the thermal propulsion subsystem [kg].
        WElectric, WMotor, WPMAD : float
            Electric-drive masses [kg] (Hybrid only); ``WGenerator`` for the serial hybrid.

        Notes
        -----
        - ``SPowerPT`` holds the specific powers [W/kg] of the thermal powertrain and of the
          electric motor.
        - ``PowerLapse(altitude, DISA)`` is the full-throttle power lapse with altitude,
          evaluated here at ISA (``DISA = 0``).
        - Raises an exception for an unsupported aircraft configuration.
        """
        
        if self.aircraft.Configuration == 'Traditional':
        
                # maximum among take-off shaft power and mission shaft-power (adjusted with
                # power-lapse), and the constraint diagram if 'Rate Engine On Constraint Diagram'
                PeakPwr = self._gas_turbine_rating(WTO)

                self.engineRating = PeakPwr #shaft power 
                self.WThermal = PeakPwr /self.SPowerPT[0]
                WPT = self.WThermal
                
        elif self.aircraft.Configuration == 'Hybrid':
   
                
                PeakPwrEng = self._gas_turbine_rating(WTO)
                PeakPwrBat = np.max([self.aircraft.mission.Max_PBat, self.aircraft.mission.TO_PBat])

                self.engineRating = PeakPwrEng #shaft power

                self.WThermal = PeakPwrEng /self.SPowerPT[0]
                # Electric drive = motor (SPowerPT[1]) + power-management/inverter (PMAD), the
                # PMAD sized with the same specific power the fuel-cell system uses.
                m = self.aircraft.mission
                if self.aircraft.HybridType == 'Serial':
                    # Serial chain: the motor carries the whole shaft power to the propeller, the
                    # generator the whole turbine power, and the PMAD the whole bus power, not
                    # only the battery share.
                    PeakPwrMotor = max(m.Max_PMotor, m.TO_PMotor)
                    PeakPwrBus = max(m.Max_PBus, m.TO_PBus)
                    # The generator carries the engine rating, with its own specific power
                    # ('Specific Power Generator'; default: the motor value SPowerPT[1]).
                    if self.SPowerGenerator is None:
                        sp_generator = self.SPowerPT[1]
                    else:
                        sp_generator = self.SPowerGenerator
                    self.WGenerator = PeakPwrEng / sp_generator
                    self.WMotor = PeakPwrMotor / self.SPowerPT[1] + self.WGenerator  # motor + generator
                    self.WPMAD = PeakPwrBus / self.pmad_specific_power()
                else:
                    # Parallel chain: the motor and the PMAD carry the battery power.
                    self.WMotor = PeakPwrBat / self.SPowerPT[1]
                    self.WPMAD = PeakPwrBat / self.pmad_specific_power()
                self.WElectric = self.WMotor + self.WPMAD

                WPT = self.WThermal + self.WElectric

        elif self.aircraft.Configuration == 'Turbofan':

                # A turbofan is rated on thrust, so it is sized on the worst thrust demand
                # referred back to sea level through the *thrust* lapse -- the turboshaft
                # power lapse would be the wrong law and the wrong quantity.
                m = self.aircraft.mission

                # The constraint diagram is the third sizing case, and for a jet it is often
                # the binding one: the manoeuvre and acceleration requirements are evaluated
                # at conditions the mission profile never flies, so a mission-only rating
                # would silently fail them. DesignPW holds the dimensionless T/W here, which
                # is already referred to sea level by SizingDenominator's thrust lapse.
                # (Same principle as FuelCell.SizeFromConstraint on the hydrogen path.)
                constraint_thrust = self.aircraft.DesignPW * WTO * 9.81

                PeakThrust = np.max(
                    [m.Max_Thrust / self.ThrustLapse(m.Max_Thrust_alt, m.Max_Thrust_mach, 0),
                     m.TO_Thrust / self.ThrustLapse(
                         self.aircraft.constraint.TakeOffConstraints['Altitude'],
                         m.TO_Thrust_mach, 0),
                     constraint_thrust]
                     )
                self._thrust_sizing_cases = {
                    'mission peak': m.Max_Thrust / self.ThrustLapse(
                        m.Max_Thrust_alt, m.Max_Thrust_mach, 0),
                    'take-off / OEI': m.TO_Thrust / self.ThrustLapse(
                        self.aircraft.constraint.TakeOffConstraints['Altitude'],
                        m.TO_Thrust_mach, 0),
                    'constraint diagram': constraint_thrust,
                }

                # NOTE: engineRating carries SLS *thrust* [N] here, where the power-rated
                # configurations above put shaft power [W] in it. results.py records which.
                self.engineRating = PeakThrust
                self.WThermal = PeakThrust / (9.81 * self.engine_thrust_to_weight)
                WPT = self.WThermal

        else:
             raise Exception("Unknown aircraft configuration: %s" %self.aircraft.Configuration)
                
        return WPT
    

