"""Virtual open water calorimeter with sensible heating, boiling and vapor loss."""

from __future__ import annotations

import math
from dataclasses import dataclass

# Reference water properties at normal atmospheric pressure, approximated as constants.
# https://openstax.org/books/physics/pages/11-3-phase-change-and-latent-heat
AMBIENT_K = 298.15
BOILING_K = 373.15
WATER_CP_J_KG_K = 4180.0
VAPORIZATION_J_KG = 2_256_000.0

# Assumed teaching apparatus, not measured fuel/test equipment parameters.
INITIAL_WATER_KG = 0.2
VESSEL_HEAT_CAPACITY_J_K = 80.0
HEAT_LOSS_W_K = 1.5
TRANSFER_FRACTION = 0.65
SIMULATION_SPEED = 20.0
POWER_W_PER_LHV = 20.0
MAX_SOURCE_W = 900.0
MODEL_REFERENCE = "https://openstax.org/books/physics/pages/11-3-phase-change-and-latent-heat"


@dataclass
class VirtualCalorimeter:
    available_j: float
    input_power_w: float
    elapsed_s: float = 0.0
    temperature_k: float = AMBIENT_K
    liquid_kg: float = INITIAL_WATER_KG
    released_j: float = 0.0
    heating: bool = True

    @classmethod
    def from_blend(cls, energy_mj: float, lhv_mj_kg: float) -> VirtualCalorimeter:
        energy_j = energy_mj * 1e6
        if not math.isfinite(energy_j) or energy_j <= 0 or not math.isfinite(lhv_mj_kg) or lhv_mj_kg <= 0:
            raise ValueError("Virtual heating requires finite, positive fuel energy and LHV.")
        return cls(energy_j, min(MAX_SOURCE_W, POWER_W_PER_LHV * lhv_mj_kg))

    @property
    def heat_capacity_j_k(self) -> float:
        return VESSEL_HEAT_CAPACITY_J_K + self.liquid_kg * WATER_CP_J_KG_K

    @property
    def vaporized_kg(self) -> float:
        return INITIAL_WATER_KG - self.liquid_kg

    @property
    def stored_j(self) -> float:
        return self.heat_capacity_j_k * (self.temperature_k - AMBIENT_K)

    @property
    def vapor_energy_j(self) -> float:
        # Escaping steam carries its latent heat and the sensible energy already absorbed.
        enthalpy = VAPORIZATION_J_KG + WATER_CP_J_KG_K * (BOILING_K - AMBIENT_K)
        return self.vaporized_kg * enthalpy

    @property
    def heat_received_j(self) -> float:
        return TRANSFER_FRACTION * self.released_j

    @property
    def heat_lost_j(self) -> float:
        return max(0.0, self.heat_received_j - self.stored_j - self.vapor_energy_j)

    @property
    def current_power_w(self) -> float:
        return self.input_power_w if self.heating else 0.0

    @property
    def net_boiling_power_w(self) -> float:
        return TRANSFER_FRACTION * self.current_power_w - HEAT_LOSS_W_K * (BOILING_K - AMBIENT_K)

    @property
    def boiling(self) -> bool:
        return self.liquid_kg > 0 and self.temperature_k >= BOILING_K and self.net_boiling_power_w > 0

    @property
    def evaporation_kg_s(self) -> float:
        return self.net_boiling_power_w / VAPORIZATION_J_KG if self.boiling else 0.0

    @property
    def dry(self) -> bool:
        return self.liquid_kg <= 0

    @property
    def exhausted(self) -> bool:
        return self.released_j >= self.available_j

    def advance(self, seconds: float) -> None:
        if not math.isfinite(seconds) or seconds <= 0:
            return
        powered = 0.0
        if self.heating and not self.dry and not self.exhausted:
            available_seconds = (self.available_j - self.released_j) / self.input_power_w
            powered = self._heat(min(seconds, available_seconds))
            self.released_j = min(self.available_j, self.released_j + self.input_power_w * powered)
            if powered >= available_seconds:
                self.released_j = self.available_j
        if self.dry or self.exhausted:
            self.heating = False
        # Remaining time is unpowered, e.g. after depletion, dry-out or switching off.
        self._sensible(seconds - powered, 0.0)
        self.elapsed_s += seconds

    def _heat(self, seconds: float) -> float:
        power = TRANSFER_FRACTION * self.input_power_w
        equilibrium = AMBIENT_K + power / HEAT_LOSS_W_K
        if equilibrium <= BOILING_K:
            self._sensible(seconds, power)
            return seconds

        # Analytic time to the boiling threshold at the current liquid mass.
        to_boil = 0.0
        if self.temperature_k < BOILING_K:
            ratio = (equilibrium - self.temperature_k) / (equilibrium - BOILING_K)
            to_boil = self.heat_capacity_j_k / HEAT_LOSS_W_K * math.log(ratio)
        if to_boil >= seconds:
            self._sensible(seconds, power)
            return seconds

        self.temperature_k = BOILING_K
        net_power = power - HEAT_LOSS_W_K * (BOILING_K - AMBIENT_K)
        rate = net_power / VAPORIZATION_J_KG
        to_dry = self.liquid_kg / rate
        boiling_time = min(seconds - to_boil, to_dry)
        self.liquid_kg = 0.0 if boiling_time >= to_dry else max(0.0, self.liquid_kg - rate * boiling_time)
        return to_boil + boiling_time

    def _sensible(self, seconds: float, power_w: float) -> None:
        decay = -math.expm1(-HEAT_LOSS_W_K * seconds / self.heat_capacity_j_k)
        equilibrium = AMBIENT_K + power_w / HEAT_LOSS_W_K
        self.temperature_k += (equilibrium - self.temperature_k) * decay
        self.temperature_k = min(BOILING_K, self.temperature_k)
