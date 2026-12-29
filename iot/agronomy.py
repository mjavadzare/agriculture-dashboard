"""Precision agriculture physics and agronomic mathematical models (FAO-56 / VPD / Disease Risk).

Pure deterministic functions operating on sensor telemetry and orchard parcel attributes:
- Saturation Vapor Pressure & Vapor Pressure Deficit (VPD, kPa) using Tetens formula
- FAO-56 Hargreaves Reference Evapotranspiration (ET0, mm/day) and Crop ETc = Kc * ET0
- Parcel Irrigation Volume & Valve Duration calculator accounting for irrigation efficiency
- Root-Zone Moisture Stress & Salinity/pH diagnostics
- Canopy Fungal Disease Pressure Index (Apple Scab / Powdery Mildew risk from leaf wetness + temp + RH)
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import math

from django.utils.translation import gettext as _

# Standard FAO-56 irrigation application efficiency by method
IRRIGATION_EFFICIENCY = {
    "drip": 0.90,
    "sprinkler": 0.75,
    "flood": 0.55,
    "rainfed": 1.00,
}

# Typical mid-season crop coefficient (Kc) for orchard crops
DEFAULT_ORCHARD_KC = 0.95


def compute_vpd_kpa(temp_c: float, rel_humidity_pct: float) -> float:
    """Compute Vapor Pressure Deficit (kPa) via Tetens equation.

    Ideal orchard canopy range: 0.4 to 1.2 kPa.
    < 0.4 kPa -> high fungal risk; > 1.6 kPa -> high transpiration / water stress.
    """
    rh = max(0.0, min(100.0, float(rel_humidity_pct)))
    t = float(temp_c)
    svp = 0.6108 * math.exp((17.27 * t) / (t + 237.3))
    avp = svp * (rh / 100.0)
    return round(max(0.0, svp - avp), 3)


def compute_hargreaves_et0_mm(temp_min_c: float, temp_max_c: float, latitude_deg: float = 35.0, day_of_year: int = 160) -> float:
    """Compute FAO-56 Hargreaves reference evapotranspiration ET0 (mm/day).

    Uses extraterrestrial solar radiation Ra (MJ/m2/day) derived from latitude and day of year,
    converted to equivalent evaporation (mm/day) via 0.408 factor.
    """
    t_min = float(temp_min_c)
    t_max = max(t_min + 0.5, float(temp_max_c))
    t_mean = (t_min + t_max) / 2.0

    lat_rad = math.radians(max(-65.0, min(65.0, float(latitude_deg or 35.0))))
    dr = 1.0 + 0.033 * math.cos((2.0 * math.pi / 365.0) * day_of_year)
    delta = 0.409 * math.sin(((2.0 * math.pi / 365.0) * day_of_year) - 1.39)
    ws_arg = max(-1.0, min(1.0, -math.tan(lat_rad) * math.tan(delta)))
    ws = math.acos(ws_arg)

    # FAO-56 Equation 21: Extraterrestrial radiation Ra (MJ m-2 day-1)
    gsc = 0.0820
    ra = (
        (24.0 * 60.0 / math.pi)
        * gsc
        * dr
        * (
            ws * math.sin(lat_rad) * math.sin(delta)
            + math.cos(lat_rad) * math.cos(delta) * math.sin(ws)
        )
    )
    ra_mm = max(0.0, ra * 0.408)
    et0 = 0.0023 * (t_mean + 17.8) * math.sqrt(max(0.0, t_max - t_min)) * ra_mm
    return round(max(0.0, et0), 2)


def compute_irrigation_plan(
    *,
    area_hectares: Decimal | float,
    soil_moisture_pct: float | None,
    et0_mm: float,
    irrigation_type: str = "drip",
    crop_kc: float = DEFAULT_ORCHARD_KC,
    target_moisture_pct: float = 42.0,
    flow_rate_lpm: float = 180.0,
) -> dict:
    """Compute crop water demand (ETc), moisture deficit, net liters, and recommended valve duration."""
    area_ha = max(0.01, float(area_hectares))
    efficiency = IRRIGATION_EFFICIENCY.get(irrigation_type, 0.85)
    etc_mm = round(max(0.0, float(et0_mm) * crop_kc), 2)

    moisture_deficit_pct = 0.0
    if soil_moisture_pct is not None:
        moisture_deficit_pct = round(max(0.0, target_moisture_pct - float(soil_moisture_pct)), 2)

    # 1 mm over 1 hectare = 10,000 liters. Combine daily ETc replenishment with root-zone deficit.
    deficit_mm = moisture_deficit_pct * 0.35
    gross_depth_mm = (etc_mm + deficit_mm) / efficiency if irrigation_type != "rainfed" else 0.0
    recommended_liters = round(gross_depth_mm * area_ha * 10000.0, 0)

    effective_flow = max(20.0, float(flow_rate_lpm))
    raw_minutes = int(round(recommended_liters / effective_flow)) if recommended_liters > 0 else 0
    # Safety cap single-cycle duration at 120 minutes to prevent waterlogging / runoff
    recommended_minutes = max(0, min(120, raw_minutes))

    if soil_moisture_pct is None:
        urgency = "unknown"
        stress_score = 0
    elif soil_moisture_pct < 22:
        urgency = "critical"
        stress_score = 92
    elif soil_moisture_pct < 30:
        urgency = "high"
        stress_score = 72
    elif soil_moisture_pct < 38:
        urgency = "moderate"
        stress_score = 42
    else:
        urgency = "optimal"
        stress_score = 12

    return {
        "et0_mm": et0_mm,
        "etc_mm": etc_mm,
        "efficiency_pct": int(round(efficiency * 100)),
        "moisture_deficit_pct": moisture_deficit_pct,
        "recommended_liters": int(recommended_liters),
        "recommended_minutes": recommended_minutes,
        "urgency": urgency,
        "stress_score": stress_score,
    }


def compute_disease_pressure(
    *,
    air_temp_c: float | None,
    air_humidity_pct: float | None,
    leaf_wetness_pct: float | None,
) -> dict:
    """Estimate canopy fungal disease pressure (0–100) using Mills-inspired wetness/temp window."""
    if air_temp_c is None and air_humidity_pct is None and leaf_wetness_pct is None:
        return {"score": 0, "level": "low", "label": str(_("Low Fungal Risk"))}

    t = float(air_temp_c) if air_temp_c is not None else 18.0
    rh = float(air_humidity_pct) if air_humidity_pct is not None else 50.0
    lw = float(leaf_wetness_pct) if leaf_wetness_pct is not None else 15.0

    # Peak fungal germination window for apple scab & downy mildew: 12°C–24°C with high moisture
    temp_factor = 1.0 if 12.0 <= t <= 24.0 else (0.6 if 7.0 <= t <= 28.0 else 0.2)
    wetness_score = (lw * 0.55) + (max(0.0, rh - 45.0) * 0.85)
    score = int(round(max(0.0, min(100.0, wetness_score * temp_factor))))

    if score >= 70:
        return {"score": score, "level": "high", "label": str(_("High Fungal Pressure"))}
    if score >= 40:
        return {"score": score, "level": "moderate", "label": str(_("Moderate Fungal Watch"))}
    return {"score": score, "level": "low", "label": str(_("Low Fungal Risk"))}


def classify_soil_chemistry(ec_ds_m: float | None, ph: float | None) -> dict:
    """Assess root-zone salinity (EC) and pH balance for temperate fruit trees."""
    ec_status = "optimal"
    if ec_ds_m is not None:
        if float(ec_ds_m) >= 3.0:
            ec_status = "high_salinity"
        elif float(ec_ds_m) >= 2.0:
            ec_status = "elevated"

    ph_status = "optimal"
    if ph is not None:
        if float(ph) < 5.8:
            ph_status = "acidic"
        elif float(ph) > 7.8:
            ph_status = "alkaline"

    healthy = ec_status == "optimal" and ph_status == "optimal"
    return {
        "ec_status": ec_status,
        "ph_status": ph_status,
        "healthy": healthy,
        "label": str(_("Balanced Root Zone")) if healthy else str(_("Nutrient / Salinity Attention")),
    }


@dataclass(frozen=True)
class ParcelPrecisionSnapshot:
    parcel_id: int
    parcel_name: str
    crop_type: str
    soil_moisture_pct: float | None
    air_temp_c: float | None
    air_humidity_pct: float | None
    leaf_wetness_pct: float | None
    soil_ec_ds_m: float | None
    soil_ph: float | None
    vpd_kpa: float | None
    irrigation: dict
    disease: dict
    chemistry: dict
