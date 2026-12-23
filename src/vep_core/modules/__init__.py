from ..calc.engine import Engine
from .aero_brakes import AeroPerformance, BrakeHydraulics, Braking, CornerEntry
from .static import RollGeometry, StaticLoads
from .suspension import ChassisTorsion, RollStiffness
from .tire_balance import SteadyStateBalance, TireStatic, load_tire

__all__ = [
    "AeroPerformance",
    "BrakeHydraulics",
    "Braking",
    "ChassisTorsion",
    "CornerEntry",
    "RollGeometry",
    "RollStiffness",
    "StaticLoads",
    "SteadyStateBalance",
    "TireStatic",
    "default_engine",
    "load_tire",
]


def default_engine() -> Engine:
    """Faz 1 + 1b modülleri."""
    return Engine(
        [
            StaticLoads(),
            RollGeometry(),
            TireStatic(),
            SteadyStateBalance(),
            RollStiffness(),
            ChassisTorsion(),
            AeroPerformance(),
            Braking(),
            BrakeHydraulics(),
            CornerEntry(),
        ]
    )
