from ..calc.engine import Engine
from .aero_brakes import AeroPerformance, BrakeHydraulics, Braking, CornerEntry
from .powertrain import Acceleration, Endurance, MassBudget, Powertrain, Restrictor
from .static import RollGeometry, StaticLoads, StaticStability
from .steering import SteeringEffort, SteeringKinematics, SteeringTargets, WheelGeometry
from .suspension import ChassisTorsion, RollStiffness
from .tire_balance import SteadyStateBalance, TireStatic, load_tire

__all__ = [
    "Acceleration",
    "AeroPerformance",
    "BrakeHydraulics",
    "Braking",
    "ChassisTorsion",
    "CornerEntry",
    "Endurance",
    "MassBudget",
    "Powertrain",
    "Restrictor",
    "RollGeometry",
    "RollStiffness",
    "StaticLoads",
    "StaticStability",
    "SteadyStateBalance",
    "SteeringEffort",
    "SteeringKinematics",
    "SteeringTargets",
    "TireStatic",
    "WheelGeometry",
    "default_engine",
    "load_tire",
]


def default_engine() -> Engine:
    """Faz 1, 1b ve 1c modülleri."""
    return Engine(
        [
            StaticLoads(),
            StaticStability(),
            RollGeometry(),
            TireStatic(),
            SteadyStateBalance(),
            RollStiffness(),
            ChassisTorsion(),
            AeroPerformance(),
            Braking(),
            BrakeHydraulics(),
            CornerEntry(),
            SteeringTargets(),
            SteeringKinematics(),
            WheelGeometry(),
            SteeringEffort(),
            MassBudget(),
            Powertrain(),
            Restrictor(),
            Acceleration(),
            Endurance(),
        ]
    )
