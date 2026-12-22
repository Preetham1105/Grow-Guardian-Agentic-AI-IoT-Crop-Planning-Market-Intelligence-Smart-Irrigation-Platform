"""
Agronomic, water, cost, yield, and duration catalog for the 12 core Karnataka vegetables.
All economic values are clearly tagged as regional agronomic baseline estimates (per hectare).
"""
from typing import Dict, Any

TARGET_VEGETABLES = [
    "Tomato",
    "Onion",
    "Potato",
    "Cabbage",
    "Cauliflower",
    "Carrot",
    "Beans",
    "Brinjal",
    "Chilli",
    "Cucumber",
    "Capsicum",
    "Ladies Finger",
]

VEGETABLE_CATALOG: Dict[str, Dict[str, Any]] = {
    "Tomato": {
        "N": (85, 118), "P": (52, 78), "K": (52, 78),
        "temp": (20.0, 29.0), "humidity": (55.0, 76.0), "ph": (6.0, 7.0), "rainfall": (60.0, 115.0),
        "moisture_min": 42.0, "moisture_target": 65.0,
        "water_need_level": "Medium", "water_liters_per_ha_cycle": 4200000.0,
        "harvest_days": 75, "cultivation_cost_per_ha_inr": 95000.0, "expected_yield_quintals_per_ha": 240.0,
        "peak_seasons": ["Rabi", "Summer", "Kharif"],
    },
    "Onion": {
        "N": (58, 86), "P": (35, 58), "K": (72, 102),
        "temp": (18.0, 30.0), "humidity": (38.0, 58.0), "ph": (6.2, 7.4), "rainfall": (30.0, 72.0),
        "moisture_min": 35.0, "moisture_target": 56.0,
        "water_need_level": "Low", "water_liters_per_ha_cycle": 3100000.0,
        "harvest_days": 105, "cultivation_cost_per_ha_inr": 78000.0, "expected_yield_quintals_per_ha": 185.0,
        "peak_seasons": ["Rabi", "Late Kharif"],
    },
    "Potato": {
        "N": (105, 142), "P": (65, 92), "K": (118, 155),
        "temp": (14.0, 22.5), "humidity": (62.0, 82.0), "ph": (5.0, 6.0), "rainfall": (55.0, 110.0),
        "moisture_min": 45.0, "moisture_target": 68.0,
        "water_need_level": "Medium", "water_liters_per_ha_cycle": 4500000.0,
        "harvest_days": 95, "cultivation_cost_per_ha_inr": 105000.0, "expected_yield_quintals_per_ha": 210.0,
        "peak_seasons": ["Rabi", "Winter"],
    },
    "Cabbage": {
        "N": (118, 155), "P": (42, 64), "K": (58, 84),
        "temp": (13.0, 22.0), "humidity": (65.0, 85.0), "ph": (6.1, 7.2), "rainfall": (65.0, 120.0),
        "moisture_min": 46.0, "moisture_target": 70.0,
        "water_need_level": "Medium", "water_liters_per_ha_cycle": 3900000.0,
        "harvest_days": 80, "cultivation_cost_per_ha_inr": 76000.0, "expected_yield_quintals_per_ha": 260.0,
        "peak_seasons": ["Rabi", "Winter"],
    },
    "Cauliflower": {
        "N": (85, 112), "P": (78, 108), "K": (62, 90),
        "temp": (14.0, 22.0), "humidity": (62.0, 84.0), "ph": (5.8, 6.9), "rainfall": (50.0, 105.0),
        "moisture_min": 45.0, "moisture_target": 68.0,
        "water_need_level": "Medium", "water_liters_per_ha_cycle": 4000000.0,
        "harvest_days": 85, "cultivation_cost_per_ha_inr": 82000.0, "expected_yield_quintals_per_ha": 190.0,
        "peak_seasons": ["Rabi", "Winter"],
    },
    "Carrot": {
        "N": (38, 64), "P": (40, 65), "K": (92, 128),
        "temp": (15.0, 24.5), "humidity": (52.0, 74.0), "ph": (5.9, 6.9), "rainfall": (40.0, 90.0),
        "moisture_min": 40.0, "moisture_target": 62.0,
        "water_need_level": "Low", "water_liters_per_ha_cycle": 3300000.0,
        "harvest_days": 80, "cultivation_cost_per_ha_inr": 72000.0, "expected_yield_quintals_per_ha": 200.0,
        "peak_seasons": ["Rabi", "Moderate Highland"],
    },
    "Beans": {
        "N": (18, 42), "P": (52, 82), "K": (32, 56),
        "temp": (18.5, 27.5), "humidity": (58.0, 78.0), "ph": (5.8, 7.0), "rainfall": (65.0, 130.0),
        "moisture_min": 38.0, "moisture_target": 60.0,
        "water_need_level": "Low", "water_liters_per_ha_cycle": 2900000.0,
        "harvest_days": 60, "cultivation_cost_per_ha_inr": 64000.0, "expected_yield_quintals_per_ha": 105.0,
        "peak_seasons": ["Kharif", "Rabi", "All-season"],
    },
    "Brinjal": {
        "N": (75, 105), "P": (42, 65), "K": (38, 62),
        "temp": (22.0, 32.5), "humidity": (66.0, 84.0), "ph": (5.6, 6.8), "rainfall": (75.0, 145.0),
        "moisture_min": 40.0, "moisture_target": 62.0,
        "water_need_level": "Medium", "water_liters_per_ha_cycle": 4100000.0,
        "harvest_days": 70, "cultivation_cost_per_ha_inr": 80000.0, "expected_yield_quintals_per_ha": 230.0,
        "peak_seasons": ["Kharif", "Summer", "Rabi"],
    },
    "Chilli": {
        "N": (90, 125), "P": (45, 70), "K": (50, 78),
        "temp": (24.0, 34.0), "humidity": (40.0, 62.0), "ph": (6.4, 7.6), "rainfall": (45.0, 105.0),
        "moisture_min": 36.0, "moisture_target": 58.0,
        "water_need_level": "Medium", "water_liters_per_ha_cycle": 3800000.0,
        "harvest_days": 85, "cultivation_cost_per_ha_inr": 92000.0, "expected_yield_quintals_per_ha": 115.0,
        "peak_seasons": ["Kharif", "Rabi", "Summer"],
    },
    "Cucumber": {
        "N": (65, 92), "P": (36, 58), "K": (58, 86),
        "temp": (22.5, 32.0), "humidity": (72.0, 90.0), "ph": (5.8, 7.0), "rainfall": (110.0, 170.0),
        "moisture_min": 48.0, "moisture_target": 72.0,
        "water_need_level": "High", "water_liters_per_ha_cycle": 4800000.0,
        "harvest_days": 52, "cultivation_cost_per_ha_inr": 68000.0, "expected_yield_quintals_per_ha": 180.0,
        "peak_seasons": ["Summer", "Kharif"],
    },
    "Capsicum": {
        "N": (108, 145), "P": (60, 88), "K": (98, 132),
        "temp": (18.0, 26.5), "humidity": (60.0, 82.0), "ph": (5.8, 6.9), "rainfall": (55.0, 110.0),
        "moisture_min": 46.0, "moisture_target": 68.0,
        "water_need_level": "High", "water_liters_per_ha_cycle": 4700000.0,
        "harvest_days": 75, "cultivation_cost_per_ha_inr": 118000.0, "expected_yield_quintals_per_ha": 175.0,
        "peak_seasons": ["Rabi", "Protected / Mild"],
    },
    "Ladies Finger": {
        "N": (55, 84), "P": (32, 54), "K": (32, 56),
        "temp": (26.0, 36.5), "humidity": (50.0, 74.0), "ph": (6.2, 7.6), "rainfall": (75.0, 155.0),
        "moisture_min": 38.0, "moisture_target": 60.0,
        "water_need_level": "Low", "water_liters_per_ha_cycle": 3200000.0,
        "harvest_days": 55, "cultivation_cost_per_ha_inr": 62000.0, "expected_yield_quintals_per_ha": 125.0,
        "peak_seasons": ["Summer", "Kharif"],
    },
}
