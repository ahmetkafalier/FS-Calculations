from ..calc.engine import Engine
from .static import RollGeometry, StaticLoads
from .tire_balance import SteadyStateBalance, TireStatic, load_tire

__all__ = ["RollGeometry", "StaticLoads", "SteadyStateBalance", "TireStatic", "default_engine", "load_tire"]


def default_engine() -> Engine:
    """1. aşama pilot modülleri."""
    return Engine([StaticLoads(), RollGeometry(), TireStatic(), SteadyStateBalance()])
