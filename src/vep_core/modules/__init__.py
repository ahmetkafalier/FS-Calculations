from ..calc.engine import Engine
from .aero_brakes import AeroPerformance, BrakeHydraulics, Braking, CornerEntry
from .kinematics import LinkLoads, RearLinkLoads, RearSuspensionKinematics, SuspensionKinematics
from .powertrain import Acceleration, Endurance, MassBudget, Powertrain, Restrictor
from .rocker import RearRockerKinematics, RockerKinematics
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
    "LinkLoads",
    "MassBudget",
    "Powertrain",
    "RearLinkLoads",
    "RearRockerKinematics",
    "RearSuspensionKinematics",
    "Restrictor",
    "RockerKinematics",
    "RollGeometry",
    "RollStiffness",
    "StaticLoads",
    "StaticStability",
    "SteadyStateBalance",
    "SteeringEffort",
    "SteeringKinematics",
    "SteeringTargets",
    "SuspensionKinematics",
    "TireStatic",
    "WheelGeometry",
    "default_engine",
    "load_tire",
]


def default_engine() -> Engine:
    """Faz 1–3 modülleri (rocker: K-021)."""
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
            SuspensionKinematics(),
            RearSuspensionKinematics(),
            LinkLoads(),
            RearLinkLoads(),
            RockerKinematics(),
            RearRockerKinematics(),
            MassBudget(),
            Powertrain(),
            Restrictor(),
            Acceleration(),
            Endurance(),
        ]
    )
