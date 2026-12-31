"""The readings that are sent to Home Assistant."""
from dataclasses import dataclass

from decoder import Cluster, MeteringParmeter as Metering, PrepaymentParameter as Prepayment

ELECTRICITY = "electricity"
GAS = "gas"


@dataclass(frozen=True)
class Sensor:
    fuel: str
    cluster: Cluster
    attribute: Metering | Prepayment
    key: str
    name: str
    unit: str
    device_class: str
    divisor: int = 1
    precision: int = 0
    state_class: str | None = None
    # Meter readings only go up. Largest believable step between two of them.
    max_step: float | None = None
    enabled: bool = True


def _energy(fuel, attribute, key, name):
    return Sensor(fuel, Cluster.metering, attribute, f"{fuel}_{key}", f"{fuel.capitalize()} {name}",
                  "kWh", "energy", 1000, 2, "total_increasing")


def _past_energy(fuel, attribute, key, name):
    return Sensor(fuel, Cluster.metering, attribute, f"{fuel}_{key}", f"{fuel.capitalize()} {name}",
                  "kWh", "energy", 1000, 2)


def _cost(fuel, attribute, key, name):
    # Costs arrive in 1/100000 of a pound
    return Sensor(fuel, Cluster.prepayment, attribute, f"{fuel}_{key}", f"{fuel.capitalize()} {name}",
                  "GBP", "monetary", 100000, 2)


def _costs(fuel):
    return [
        _cost(fuel, Prepayment.current_day_cost_consumption_delivered, "cost_today", "cost today"),
        _cost(fuel, Prepayment.previous_day_cost_consumption_delivered, "cost_yesterday", "cost yesterday"),
        _cost(fuel, Prepayment.current_week_cost_consumption_delivered, "cost_this_week", "cost this week"),
        _cost(fuel, Prepayment.previous_week_cost_consumption_delivered, "cost_last_week", "cost last week"),
        _cost(fuel, Prepayment.current_month_cost_consumption_delivered, "cost_this_month", "cost this month"),
        _cost(fuel, Prepayment.previous_month_cost_consumption_delivered, "cost_last_month", "cost last month"),
    ]


SENSORS = [
    Sensor(ELECTRICITY, Cluster.metering, Metering.instantaneous_demand,
           "electricity_power", "Electricity power", "W", "power", state_class="measurement"),
    Sensor(ELECTRICITY, Cluster.metering, Metering.current_summation_delivered,
           "electricity_meter", "Electricity meter", "kWh", "energy", 1000, 3, "total_increasing", 100),
    Sensor(ELECTRICITY, Cluster.metering, Metering.current_summation_received,
           "electricity_export_meter", "Electricity export meter", "kWh", "energy", 1000, 3,
           "total_increasing", 100, enabled=False),
    _energy(ELECTRICITY, Metering.current_day_consumption_delivered, "today", "today"),
    _past_energy(ELECTRICITY, Metering.previous_day_consumption_delivered, "yesterday", "yesterday"),
    _energy(ELECTRICITY, Metering.current_week_consumption_delivered, "this_week", "this week"),
    _past_energy(ELECTRICITY, Metering.previous_week_consumption_delivered, "last_week", "last week"),
    _energy(ELECTRICITY, Metering.current_month_consumption_delivered, "this_month", "this month"),
    _past_energy(ELECTRICITY, Metering.previous_month_consumption_delivered, "last_month", "last month"),
    *_costs(ELECTRICITY),
    Sensor(GAS, Cluster.metering, Metering.current_summation_delivered,
           "gas_meter", "Gas meter", "m³", "gas", 1000, 3, "total_increasing", 100),
    # The "alternative" values are gas in Wh, the plain ones are volumes
    _energy(GAS, Metering.current_day_alternative_consumption_delivered, "today", "today"),
    _past_energy(GAS, Metering.previous_day_alternative_consumption_delivered, "yesterday", "yesterday"),
    _energy(GAS, Metering.current_week_alternative_consumption_delivered, "this_week", "this week"),
    _past_energy(GAS, Metering.previous_week_alternative_consumption_delivered, "last_week", "last week"),
    _energy(GAS, Metering.current_month_alternative_consumption_delivered, "this_month", "this month"),
    _past_energy(GAS, Metering.previous_month_alternative_consumption_delivered, "last_month", "last month"),
    *_costs(GAS),
]

BY_SOURCE = {(s.fuel, s.cluster.value, s.attribute.value): s for s in SENSORS}
