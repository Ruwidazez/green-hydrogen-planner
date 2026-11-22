"""Pure storage operations with production headroom before demand withdrawal."""
from dataclasses import dataclass
import math


@dataclass
class HydrogenStorage:
    """A reserve-protected tank; the simulation owns the sequence of operations."""
    capacity_kg: float
    minimum_kg: float
    level_kg: float

    def __post_init__(self) -> None:
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
               for v in (self.capacity_kg, self.minimum_kg, self.level_kg)) \
                or not 0 <= self.minimum_kg <= self.level_kg <= self.capacity_kg \
                or self.capacity_kg <= 0 or self.minimum_kg >= self.capacity_kg:
            raise ValueError("Invalid storage capacity, reserve or current level.")

    @property
    def headroom_kg(self) -> float:
        return max(0.0, self.capacity_kg - self.level_kg)

    def store(self, production_kg: float) -> float:
        """Accept at most the current headroom; return accepted kg."""
        self._validate_amount(production_kg)
        accepted = min(production_kg, self.headroom_kg)
        self.level_kg = min(self.capacity_kg, self.level_kg + accepted)
        return accepted

    def withdraw(self, demand_kg: float) -> float:
        """Supply demand without ever spending the minimum reserve."""
        self._validate_amount(demand_kg)
        supplied = min(demand_kg, max(0.0, self.level_kg - self.minimum_kg))
        self.level_kg = max(self.minimum_kg, self.level_kg - supplied)
        return supplied

    @staticmethod
    def _validate_amount(value: float) -> None:
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value) or value < 0:
            raise ValueError("Hydrogen amounts must be finite and nonnegative.")
