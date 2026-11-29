"""
Rule-based fallback planner — deterministic guidance when Gemini is unavailable.
Covers all AQI bands × profile combinations.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.schemas import (
    AirPlan,
    AirSnapshot,
    BudgetLevel,
    CommuteMode,
    ConfidenceLevel,
    CookingFuel,
    CostLevel,
    DailyRoutines,
    EffortLevel,
    HeatingMethod,
    IndoorHacks,
    LifestyleProfile,
    PlanMode,
    PotentialImpact,
    Suggestion,
    SustainableAlternatives,
)
from app.services.aqi import aqi_category_key


def _s(
    action: str,
    impact: str,
    impact_estimate: str,
    effort: EffortLevel = EffortLevel.low,
    cost: CostLevel = CostLevel.free,
    confidence: ConfidenceLevel = ConfidenceLevel.medium,
) -> Suggestion:
    return Suggestion(
        action=action,
        impact=impact,
        impact_estimate=impact_estimate,
        effort=effort,
        cost=cost,
        confidence=confidence,
    )


def _aqi_band(aqi: float | None) -> str:
    """AQI category key; missing data is treated as 'moderate' (cautious default)."""
    return "moderate" if aqi is None else aqi_category_key(aqi)


def _morning_suggestions(band: str, profile: LifestyleProfile) -> list[Suggestion]:
    base: list[Suggestion] = []
    if band in ("good", "moderate"):
        base.append(
            _s(
                "Open windows for 15–20 minutes during early morning (6–8 AM) to flush stale indoor air.",
                "Night air is typically cleaner; flushing replaces CO₂ and VOCs built up overnight.",
                "Can reduce indoor CO₂ by 30–50% compared to sealed rooms.",
                EffortLevel.low,
                CostLevel.free,
                ConfidenceLevel.high,
            )
        )
    else:
        base.append(
            _s(
                "Keep windows closed in the morning — peak traffic emissions occur 7–9 AM.",
                "Morning rush hour spikes PM2.5 and NO₂; closed windows keep indoor air 50–80% cleaner.",
                "Keeping windows closed during peak hours can keep indoor PM2.5 up to 60% lower than outdoors.",
                EffortLevel.low,
                CostLevel.free,
                ConfidenceLevel.high,
            )
        )
    if profile.children > 0:
        base.append(
            _s(
                "Pack a snack for school that avoids outdoor eating near roads.",
                "Children eating near busy roads inhale ultrafine particles; moving indoors reduces exposure.",
                "Roadside PM2.5 concentrations can be 2–4× higher than 50 m away.",
                EffortLevel.low,
                CostLevel.free,
                ConfidenceLevel.medium,
            )
        )
    if profile.commute_mode == CommuteMode.car:
        base.append(
            _s(
                "Set your car's air intake to 'recirculate' during heavy traffic.",
                "Recirculation mode reduces in-cabin pollution from external traffic exhaust.",
                "Reduces in-car PM2.5 by roughly 70–90% compared to fresh-air mode in heavy traffic.",
                EffortLevel.low,
                CostLevel.free,
                ConfidenceLevel.high,
            )
        )
    return base


@dataclass(frozen=True)
class _LiveTimes:
    """Best/worst windows from the live forecast, with generic fallbacks."""

    best: str | None = None
    worst: str | None = None

    @classmethod
    def from_snapshot(cls, snapshot: AirSnapshot) -> _LiveTimes:
        return cls(
            best=snapshot.best_window.label if snapshot.best_window else None,
            worst=snapshot.worst_window.label if snapshot.worst_window else None,
        )


def _afternoon_suggestions(
    band: str, profile: LifestyleProfile, times: _LiveTimes = _LiveTimes()
) -> list[Suggestion]:
    base: list[Suggestion] = []
    if band in ("good", "moderate"):
        exercise = (
            f"Plan outdoor exercise for {times.best} — the cleanest window in today's live forecast."
            if times.best
            else "Early afternoon (1–3 PM) is usually the best window for outdoor exercise — UV and wind help disperse pollutants."
        )
        base.append(
            _s(
                exercise,
                "Solar heating creates convection that lifts ground-level pollutants away.",
                "Afternoon PM2.5 is typically 20–40% lower than morning peaks in urban areas.",
                EffortLevel.low,
                CostLevel.free,
                ConfidenceLevel.medium,
            )
        )
    else:
        base.append(
            _s(
                "Postpone outdoor exercise until AQI improves. Use this time for indoor workouts.",
                "Exercising in poor air quality increases breathing rate and pulls more pollutants deep into lungs.",
                "Exercising outdoors at AQI > 150 can triple inhaled PM2.5 versus resting indoors.",
                EffortLevel.low,
                CostLevel.free,
                ConfidenceLevel.high,
            )
        )
    if profile.cooking_fuel == CookingFuel.wood_biomass:
        base.append(
            _s(
                "Avoid cooking with wood/biomass during peak smog hours (12–3 PM); use LPG if possible.",
                "Biomass combustion adds PM2.5 to already-polluted outdoor and indoor air.",
                "Switching from biomass to LPG for one meal can cut kitchen PM2.5 by 60–80%.",
                EffortLevel.medium,
                CostLevel.low,
                ConfidenceLevel.high,
            )
        )
    return base


def _evening_suggestions(band: str, profile: LifestyleProfile) -> list[Suggestion]:
    base: list[Suggestion] = []
    if band in ("hazardous", "very_unhealthy", "unhealthy"):
        base.append(
            _s(
                "Close all windows and doors by 6 PM — evening traffic and temperature inversion trap pollutants.",
                "Temperature inversions prevent vertical mixing, causing ground-level pollution to spike at dusk.",
                "Evening indoor PM2.5 can be 40–70% lower with windows closed versus open.",
                EffortLevel.low,
                CostLevel.free,
                ConfidenceLevel.high,
            )
        )
    if profile.heating_method == HeatingMethod.wood_coal:
        base.append(
            _s(
                "Avoid burning wood or coal for heating tonight; use blankets or electric heating if possible.",
                "Residential burning is a leading cause of winter smog; each avoided fire reduces neighbourhood PM2.5.",
                "Switching one household's wood burning to electric heating can avoid ~2–5 kg of PM2.5 per winter season.",
                EffortLevel.medium,
                CostLevel.low,
                ConfidenceLevel.medium,
            )
        )
    if profile.elderly > 0 or (
        profile.health_sensitivities
        and "none" not in [s.value for s in profile.health_sensitivities]
    ):
        base.append(
            _s(
                "Ensure elderly family members stay in the cleanest room, ideally with an air purifier running.",
                "Elderly individuals are more susceptible to cardiovascular effects of PM2.5.",
                "Air purifiers in a single room can reduce PM2.5 by 50–80% (HEPA grade).",
                EffortLevel.low,
                CostLevel.free,
                ConfidenceLevel.high,
            )
        )
    base.append(
        _s(
            "Avoid burning waste, leaves, or garden debris in the evening.",
            "Open burning releases PM2.5, PAHs, and dioxins — especially harmful in still evening air.",
            "Burning 1 kg of dry leaves can emit as much PM2.5 as driving 100 km in a diesel car.",
            EffortLevel.low,
            CostLevel.free,
            ConfidenceLevel.high,
        )
    )
    return base


def _best_outdoor_time(
    band: str, profile: LifestyleProfile, snapshot: AirSnapshot | None = None
) -> str:
    # Prefer the real forecast window computed from live hourly data
    if snapshot is not None and snapshot.best_window is not None:
        best = snapshot.best_window
        text = f"Best outdoor time (from live 24 h forecast): {best.label}, when AQI is expected to be about {best.avg_aqi:.0f}."
        if snapshot.worst_window is not None and snapshot.worst_window.avg_aqi - best.avg_aqi >= 10:
            text += f" Avoid {snapshot.worst_window.label} (AQI about {snapshot.worst_window.avg_aqi:.0f})."
        if band in ("unhealthy", "very_unhealthy", "hazardous"):
            text += " Even then, keep it short and wear an N95/FFP2 mask."
        return text[:300]
    if band in ("good", "moderate"):
        return "Best outdoor time: 10 AM–3 PM when solar-driven mixing improves air quality."
    if band == "sensitive":
        return "Best outdoor time for sensitive groups: avoid 7–9 AM and 6–9 PM. Midday (11 AM–2 PM) is relatively better."
    return "Avoid prolonged outdoor activity today. If you must go out, 11 AM–1 PM is marginally better; wear an N95/FFP2 mask."


def _school_commute(band: str, profile: LifestyleProfile) -> str:
    if profile.commute_mode == CommuteMode.work_from_home:
        return "You work from home — stay indoors as much as possible and keep indoor air clean."
    if band in ("unhealthy", "very_unhealthy", "hazardous"):
        if profile.children > 0:
            return "Consider requesting remote learning for children today. If school is unavoidable, keep pickup brief and use a mask. Walk the shortest path possible."
        return "Commute during off-peak hours (before 7 AM or after 10 AM). Use a mask and minimise time outdoors."
    return "Normal commute is acceptable. Walk or cycle if the distance is under 3 km — active travel avoids vehicle exhaust inside cars/buses."


def _ventilation_tip(band: str, times: _LiveTimes = _LiveTimes()) -> Suggestion:
    if band in ("good", "moderate"):
        action = (
            f"Ventilate 2–3 times daily, ideally around {times.best} when outdoor air is cleanest"
            + (f"; keep windows shut during {times.worst}." if times.worst else ".")
            if times.best
            else "Ventilate 2–3 times daily: early morning (6–8 AM), midday, and early evening before 5 PM."
        )
        return _s(
            action,
            "Strategic ventilation brings in fresh air while avoiding peak pollution windows.",
            "Proper cross-ventilation can reduce indoor VOCs by 50–70%.",
            EffortLevel.low,
            CostLevel.free,
            ConfidenceLevel.high,
        )
    when = f"during {times.best}" if times.best else "at midday"
    return _s(
        f"Minimise ventilation: open windows only briefly (5 min) {when} when outdoor AQI is lowest. Seal door gaps with draught excluders.",
        "Tight building envelope reduces infiltration of outdoor PM2.5 by up to 80%.",
        "Sealed windows and door gaps can reduce indoor PM2.5 by 50–80% depending on building type.",
        EffortLevel.low,
        CostLevel.free,
        ConfidenceLevel.high,
    )


def _indoor_fixes(band: str, profile: LifestyleProfile) -> list[Suggestion]:
    fixes: list[Suggestion] = []
    fixes.append(
        _s(
            "Place a damp cloth or wet towel near door gaps to reduce dust infiltration.",
            "Moist fibres trap larger PM10 particles before they enter the room.",
            "Can reduce PM10 infiltration by roughly 20–40% — a free, immediate fix.",
            EffortLevel.low,
            CostLevel.free,
            ConfidenceLevel.medium,
        )
    )
    if not profile.has_air_purifier:
        if profile.budget_level == BudgetLevel.low:
            fixes.append(
                _s(
                    "Make a DIY box-fan air purifier: attach a 20×20 MERV-13 furnace filter to a box fan with tape.",
                    "MERV-13 filters capture PM2.5 at around 50–75% efficiency at low cost.",
                    "A DIY fan-filter unit can reduce room PM2.5 by 50–80% (similar to commercial purifiers), costing under ₹500.",
                    EffortLevel.medium,
                    CostLevel.low,
                    ConfidenceLevel.medium,
                )
            )
        else:
            fixes.append(
                _s(
                    "Consider purchasing a HEPA air purifier sized for your room (look for CADR ≥ 2× room area in sq ft).",
                    "True-HEPA filters capture ≥99.97% of particles ≥0.3 µm, covering PM2.5 effectively.",
                    "A HEPA purifier running in a closed room can cut indoor PM2.5 by 60–80%.",
                    EffortLevel.low,
                    CostLevel.medium,
                    ConfidenceLevel.high,
                )
            )
    fixes.append(
        _s(
            "Snake plants (Sansevieria) and spider plants are low-maintenance and produce oxygen, though note: plant air-cleaning effects are modest without a large number of plants.",
            "Plants improve humidity and aesthetics; evidence for significant PM2.5 removal in real rooms is limited.",
            "A few plants offer modest benefits; for meaningful air cleaning, pair with mechanical filtration.",
            EffortLevel.low,
            CostLevel.low,
            ConfidenceLevel.low,
        )
    )
    return fixes


def _cooking_tips(profile: LifestyleProfile) -> list[Suggestion]:
    tips: list[Suggestion] = []
    if profile.cooking_fuel == CookingFuel.wood_biomass:
        tips.append(
            _s(
                "Switch to LPG or induction for at least one meal per day to reduce indoor smoke.",
                "Biomass combustion is the top source of indoor PM2.5; every switch matters.",
                "Switching from biomass to LPG for cooking can cut indoor PM2.5 by 70–90%.",
                EffortLevel.medium,
                CostLevel.low,
                ConfidenceLevel.high,
            )
        )
    tips.append(
        _s(
            "Use a kitchen exhaust fan or chimney when cooking; keep kitchen door closed to prevent smoke spreading.",
            "Cooking generates PM2.5, CO, and VOCs — ventilation at source is the most effective control.",
            "Exhaust fans remove 60–80% of cooking-generated PM2.5 before it spreads to living areas.",
            EffortLevel.low,
            CostLevel.free,
            ConfidenceLevel.high,
        )
    )
    tips.append(
        _s(
            "Prefer pressure cooking, steaming, or boiling over open-flame grilling or frying when AQI is high.",
            "Lower-heat cooking methods produce less smoke and fewer combustion byproducts.",
            "Boiling/steaming generates roughly 70% less cooking-related PM2.5 versus open-flame grilling.",
            EffortLevel.low,
            CostLevel.free,
            ConfidenceLevel.medium,
        )
    )
    return tips


def _purifier_guidance(profile: LifestyleProfile) -> Suggestion | None:
    if profile.has_air_purifier:
        return _s(
            "Run your air purifier on medium–high setting in the bedroom and main living area, especially during 6–10 AM and 6–10 PM peak pollution windows.",
            "Continuous HEPA filtration in occupied rooms is the most effective single intervention for indoor PM2.5.",
            "HEPA purifiers can reduce indoor PM2.5 by 60–90% in a closed room — the highest-impact indoor action available.",
            EffortLevel.low,
            CostLevel.free,
            ConfidenceLevel.high,
        )
    return None


def _transport_alternatives(profile: LifestyleProfile) -> list[Suggestion]:
    alts: list[Suggestion] = []
    if profile.commute_mode in (CommuteMode.car, CommuteMode.two_wheeler):
        alts.append(
            _s(
                "Consider carpooling with neighbours or colleagues to halve per-person emissions.",
                "Carpooling reduces the number of vehicles on road, cutting per-trip emissions proportionally.",
                "Carpooling 2 people in one car instead of two cars saves roughly 1.5–2 kg CO₂ per 10 km.",
                EffortLevel.medium,
                CostLevel.free,
                ConfidenceLevel.high,
            )
        )
    if profile.commute_mode not in {CommuteMode.walk_cycle, CommuteMode.work_from_home}:
        alts.append(
            _s(
                "For trips under 3 km, choose walking or cycling when AQI is below 100.",
                "Active travel eliminates direct vehicle emissions and improves cardiovascular health.",
                "Walking replaces one car trip, avoiding ~200–400 g CO₂ per km and reducing personal PM2.5 exposure.",
                EffortLevel.medium,
                CostLevel.free,
                ConfidenceLevel.medium,
            )
        )
    alts.append(
        _s(
            "Use public transport for medium-distance trips; bus/metro per-passenger emissions are 5–10× lower than private cars.",
            "Mass transit spreads emissions across many passengers, dramatically cutting per-trip footprint.",
            "Switching one weekly car commute to metro/bus saves roughly 2–5 kg CO₂ per trip.",
            EffortLevel.medium,
            CostLevel.low,
            ConfidenceLevel.high,
        )
    )
    return alts


def _cooking_alternatives(profile: LifestyleProfile) -> list[Suggestion]:
    alts: list[Suggestion] = []
    if profile.cooking_fuel != CookingFuel.induction:
        alts.append(
            _s(
                "Transition to induction cooking — it eliminates combustion emissions entirely in the kitchen.",
                "Induction is 90%+ energy-efficient and produces zero combustion PM2.5 or NO₂.",
                "Switching from LPG to induction can eliminate ~100% of cooking-related indoor combustion PM2.5.",
                EffortLevel.high,
                CostLevel.medium,
                ConfidenceLevel.high,
            )
        )
    alts.append(
        _s(
            "Batch cook on cleaner-air days to reduce daily cooking frequency during smog season.",
            "Fewer cooking sessions mean fewer combustion events and less indoor PM2.5 generation.",
            "Halving daily cooking sessions can reduce cooking-related indoor PM2.5 by approximately 30–50%.",
            EffortLevel.medium,
            CostLevel.free,
            ConfidenceLevel.medium,
        )
    )
    return alts


def _heating_alternatives(profile: LifestyleProfile) -> list[Suggestion]:
    alts: list[Suggestion] = []
    if profile.heating_method == HeatingMethod.wood_coal:
        alts.append(
            _s(
                "Replace wood/coal heating with an electric space heater or additional blankets this smog season.",
                "Wood and coal burning is a major source of winter PM2.5; electric heating emits zero direct pollution.",
                "Switching one coal/wood heater to electric can avoid 5–20 kg of PM2.5 per winter season.",
                EffortLevel.medium,
                CostLevel.medium,
                ConfidenceLevel.high,
            )
        )
    alts.append(
        _s(
            "Add window insulation film or draught-proofing to reduce heat loss and need for intensive heating.",
            "Better insulation reduces energy need and therefore combustion or electric consumption.",
            "Draught-proofing a home can reduce heating energy by 10–25%, lowering emissions proportionally.",
            EffortLevel.medium,
            CostLevel.low,
            ConfidenceLevel.medium,
        )
    )
    return alts


def _community_actions(mode: PlanMode) -> list[Suggestion]:
    if mode == PlanMode.community:
        return [
            _s(
                "Organise a neighbourhood 'No-Burn Pledge' this winter — recruit households to avoid wood/biomass/waste burning.",
                "Residential burning is a top source of winter PM2.5; collective pledge creates measurable neighbourhood impact.",
                "If 20% of households in an area stop wood burning, neighbourhood PM2.5 can drop by 10–25% on still nights.",
                EffortLevel.medium,
                CostLevel.free,
                ConfidenceLevel.medium,
            ),
            _s(
                "Coordinate a school carpooling group to reduce drop-off traffic near school gates.",
                "Traffic near school gates creates pollution hotspots exactly where children breathe; carpooling reduces vehicle count.",
                "Halving school-gate traffic can cut local PM2.5 by 20–40% during drop-off periods.",
                EffortLevel.medium,
                CostLevel.free,
                ConfidenceLevel.medium,
            ),
            _s(
                "Request your school or RWA to adopt a 'No Outdoor PE/Assembly during AQI > 100' policy.",
                "Children exercising outdoors in poor air quality inhale far more pollutants; a policy protects the most vulnerable.",
                "Keeping children indoors during high AQI events can halve their daily PM2.5 exposure on bad days.",
                EffortLevel.low,
                CostLevel.free,
                ConfidenceLevel.high,
            ),
            _s(
                "Crowdfund a low-cost community air quality monitor (e.g. PurpleAir PA-II, ~$300) for your locality.",
                "Hyperlocal real-time data empowers residents to make timely decisions and hold polluters accountable.",
                "Community monitors increase awareness compliance with no-burn pledges by 30–50% (community studies estimate).",
                EffortLevel.high,
                CostLevel.medium,
                ConfidenceLevel.low,
            ),
        ]
    return [
        _s(
            "Talk to your housing society about banning waste burning and leaf burning on premises.",
            "Informal burning in residential areas significantly elevates local PM2.5 for all residents.",
            "Eliminating on-premises burning can reduce local PM10 by 10–30% on affected days.",
            EffortLevel.medium,
            CostLevel.free,
            ConfidenceLevel.medium,
        ),
        _s(
            "Share the AirWise plan with family members so everyone follows the same protective routines.",
            "Household coordination ensures all members benefit from indoor air quality improvements.",
            "Full household compliance with indoor air measures increases effectiveness by 50–100% vs individual effort.",
            EffortLevel.low,
            CostLevel.free,
            ConfidenceLevel.medium,
        ),
    ]


def build_fallback_plan(
    snapshot: AirSnapshot,
    profile: LifestyleProfile,
    mode: PlanMode,
) -> AirPlan:
    """
    Build a deterministic plan from the live AQI band, forecast windows and profile.
    Returned when no AI provider is configured or every provider fails.
    """
    band = _aqi_band(snapshot.aqi)
    times = _LiveTimes.from_snapshot(snapshot)

    daily = DailyRoutines(
        morning=_morning_suggestions(band, profile),
        afternoon=_afternoon_suggestions(band, profile, times),
        evening=_evening_suggestions(band, profile),
        best_outdoor_time=_best_outdoor_time(band, profile, snapshot),
        school_commute_advice=_school_commute(band, profile),
    )

    indoor = IndoorHacks(
        ventilation_timing=_ventilation_tip(band, times),
        fixes=_indoor_fixes(band, profile),
        cooking_tips=_cooking_tips(profile),
        purifier_guidance=_purifier_guidance(profile),
    )

    sustainable = SustainableAlternatives(
        transport=_transport_alternatives(profile),
        cooking=_cooking_alternatives(profile),
        heating=_heating_alternatives(profile),
        community_actions=_community_actions(mode),
    )

    # Determine top 3 actions
    top_3 = []
    if profile.has_air_purifier:
        top_3.append("Run your HEPA air purifier continuously in occupied rooms")
    elif profile.budget_level != BudgetLevel.low:
        top_3.append("Purchase a HEPA air purifier for your bedroom")
    else:
        top_3.append("Build a DIY box-fan purifier with MERV-13 filter")
    if profile.heating_method == HeatingMethod.wood_coal:
        top_3.append("Switch from wood/coal to electric heating")
    else:
        peak = times.worst or "7–9 AM and 6–9 PM"
        top_3.append(f"Keep windows closed during the most polluted hours ({peak})")
    if profile.commute_mode in (CommuteMode.car, CommuteMode.two_wheeler):
        top_3.append("Carpool or switch to public transport for your commute")
    else:
        top_3.append("Avoid all unnecessary outdoor trips on high-AQI days")

    impact = PotentialImpact(
        exposure_reduction_estimate=(
            "Adopting these top 3 actions is estimated to reduce your daily PM2.5 exposure by roughly 30–60%, "
            "depending on how much time you spend indoors and your building's air tightness."
        ),
        co2_pm_avoided_estimate=(
            "If all 3 actions are sustained through winter, estimated savings: ~5–20 kg PM2.5 and ~200–500 kg CO₂ "
            "per household — roughly equivalent to avoiding 1,000–2,500 km of petrol car travel. "
            "These are approximate estimates, not precision measurements."
        ),
        top_actions=top_3,
    )

    return AirPlan(
        daily_routines=daily,
        indoor_hacks=indoor,
        sustainable_alternatives=sustainable,
        potential_impact=impact,
        is_community_mode=(mode == PlanMode.community),
        is_fallback=True,
        fallback_reason="No AI provider is configured. Showing rule-based guidance built from live air data.",
    )


# ---------------------------------------------------------------------------
# Rule-based chat answers (used when no AI provider is available)
# ---------------------------------------------------------------------------

_KEYWORDS: dict[str, tuple[str, ...]] = {
    "mask": ("mask", "n95", "ffp2", "kn95", "respirator"),
    "exercise": (
        "exercise",
        "run",
        "jog",
        "walk",
        "workout",
        "gym",
        "cycle",
        "outdoor",
        "outside",
        "play",
    ),
    "window": ("window", "ventilat", "open", "fresh air"),
    "purifier": ("purifier", "hepa", "filter", "cadr"),
    "children": ("child", "kid", "school", "baby", "infant"),
    "plants": ("plant",),
}


def _time_hint(snapshot: AirSnapshot) -> str:
    if snapshot.best_window is not None:
        return f" The cleanest window in the next 24 hours is {snapshot.best_window.label} (AQI about {snapshot.best_window.avg_aqi:.0f})."
    return ""


def build_fallback_answer(question: str, snapshot: AirSnapshot, profile: LifestyleProfile) -> str:
    """Answer common questions deterministically from live data (no AI needed)."""
    q = question.lower()
    band = _aqi_band(snapshot.aqi)
    aqi_txt = (
        f"AQI {snapshot.aqi:.0f} ({snapshot.aqi_label})"
        if snapshot.aqi is not None
        else "the current AQI (unavailable)"
    )
    bad = band in ("unhealthy", "very_unhealthy", "hazardous")
    sensitive = any(s.value != "none" for s in profile.health_sensitivities)

    def has(topic: str) -> bool:
        return any(k in q for k in _KEYWORDS[topic])

    if has("mask"):
        ans = (
            "Choose a well-fitted N95, KN95 or FFP2 respirator — cloth and surgical masks filter little PM2.5. "
            "Check the seal: no air should leak around the nose when you breathe out. "
        )
        ans += f"With {aqi_txt} right now, " + (
            "wear one for any outdoor trip." if band != "good" else "a mask is optional today."
        )
    elif has("purifier"):
        ans = (
            "Pick a HEPA purifier whose CADR (in m³/h) is at least about 5 times your room volume, run it on high with doors and "
            "windows closed, and place it where you sleep. A box fan with a MERV-13 filter taped to it is a low-cost alternative."
        )
    elif has("children"):
        ans = (
            f"With {aqi_txt}, "
            + (
                "keep children indoors, skip outdoor play and sports, and shorten the school run; mask children old enough to wear one properly."
                if bad
                else "children are a sensitive group, so limit outdoor play to short, light activity and keep it away from traffic."
                if band == "sensitive"
                else "short outdoor play is fine, but avoid busy roads and peak traffic hours."
            )
            + _time_hint(snapshot)
        )
    elif has("window"):
        ans = (
            "Keep windows closed while AQI is high and air out the home briefly during the cleanest hours instead."
            if band not in ("good", "moderate")
            else "Air quality allows ventilation — open windows for 15–20 minutes, ideally away from traffic-facing sides."
        ) + _time_hint(snapshot)
    elif has("exercise"):
        if bad or (sensitive and band == "sensitive"):
            ans = f"With {aqi_txt}, move workouts indoors today — heavy breathing pulls far more PM2.5 deep into the lungs."
        else:
            ans = f"With {aqi_txt}, outdoor exercise is reasonable; choose parks over roadsides."
        ans += _time_hint(snapshot)
    elif has("plants"):
        ans = (
            "Houseplants look nice but have negligible effect on PM2.5 at realistic numbers. "
            "Sealing gaps, closing windows at peak hours and a HEPA purifier do far more."
        )
    else:
        ans = (
            f"Right now it's {aqi_txt}. {snapshot.trend_message} "
            "Your plan above lists the highest-impact steps. AI chat is unavailable at the moment, so I can answer common "
            "topics such as masks, exercise, windows, purifiers and children."
        ).replace("  ", " ")
        ans += _time_hint(snapshot)
    return ans.strip()[:2000]
