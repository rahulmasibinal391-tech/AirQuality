"""
Unit tests: rule-based fallback planner.
Tests all AQI bands and profile combos.
"""

import pytest
from app.schemas import (
    AirSnapshot,
    BudgetLevel,
    CommuteMode,
    CookingFuel,
    HealthSensitivity,
    HeatingMethod,
    HomeType,
    LifestyleProfile,
    PlanMode,
)
from app.services.fallback_planner import _aqi_band, build_fallback_plan


def make_snapshot(aqi=None):
    return AirSnapshot(lat=28.6, lon=77.2, aqi=aqi)


def make_profile(**kwargs):
    defaults = {
        "adults": 2,
        "children": 1,
        "elderly": 0,
        "health_sensitivities": [HealthSensitivity.none],
        "commute_mode": CommuteMode.car,
        "home_type": HomeType.apartment,
        "has_air_purifier": False,
        "cooking_fuel": CookingFuel.lpg,
        "heating_method": HeatingMethod.none,
        "budget_level": BudgetLevel.medium,
    }
    defaults.update(kwargs)
    return LifestyleProfile(**defaults)


class TestAqiBand:
    @pytest.mark.parametrize(
        "aqi,expected",
        [
            (0, "good"),
            (50, "good"),
            (51, "moderate"),
            (100, "moderate"),
            (101, "sensitive"),
            (150, "sensitive"),
            (151, "unhealthy"),
            (200, "unhealthy"),
            (201, "very_unhealthy"),
            (300, "very_unhealthy"),
            (301, "hazardous"),
            (999, "hazardous"),
            (None, "moderate"),  # None defaults to moderate
        ],
    )
    def test_band(self, aqi, expected):
        assert _aqi_band(aqi) == expected


class TestFallbackPlan:
    def test_returns_air_plan(self):
        plan = build_fallback_plan(make_snapshot(50), make_profile(), PlanMode.family)
        assert plan is not None
        assert plan.is_fallback is True

    def test_has_all_sections(self):
        plan = build_fallback_plan(make_snapshot(100), make_profile(), PlanMode.family)
        assert plan.daily_routines is not None
        assert plan.indoor_hacks is not None
        assert plan.sustainable_alternatives is not None
        assert plan.potential_impact is not None

    def test_daily_routines_non_empty(self):
        plan = build_fallback_plan(make_snapshot(150), make_profile(), PlanMode.family)
        assert len(plan.daily_routines.morning) >= 1
        assert len(plan.daily_routines.afternoon) >= 1
        assert len(plan.daily_routines.evening) >= 1

    def test_good_aqi_opens_windows(self):
        plan = build_fallback_plan(make_snapshot(30), make_profile(), PlanMode.family)
        morning_actions = " ".join(s.action for s in plan.daily_routines.morning)
        assert (
            "window" in morning_actions.lower()
            or "ventilate" in morning_actions.lower()
            or "air" in morning_actions.lower()
        )

    def test_hazardous_aqi_closes_windows(self):
        plan = build_fallback_plan(make_snapshot(400), make_profile(), PlanMode.family)
        # Evening should warn about keeping windows closed
        evening_actions = " ".join(s.action for s in plan.daily_routines.evening)
        assert (
            "close" in evening_actions.lower()
            or "window" in evening_actions.lower()
            or "indoor" in evening_actions.lower()
        )

    def test_wood_heating_advice(self):
        profile = make_profile(heating_method=HeatingMethod.wood_coal)
        plan = build_fallback_plan(make_snapshot(200), profile, PlanMode.family)
        evening_actions = " ".join(s.action for s in plan.daily_routines.evening)
        sustainable = " ".join(s.action for s in plan.sustainable_alternatives.heating)
        combined = evening_actions + " " + sustainable
        assert (
            "wood" in combined.lower()
            or "coal" in combined.lower()
            or "electric" in combined.lower()
        )

    def test_biomass_cooking_advice(self):
        profile = make_profile(cooking_fuel=CookingFuel.wood_biomass)
        plan = build_fallback_plan(make_snapshot(150), profile, PlanMode.family)
        cooking_tips = " ".join(s.action for s in plan.indoor_hacks.cooking_tips)
        assert (
            "biomass" in cooking_tips.lower()
            or "lpg" in cooking_tips.lower()
            or "wood" in cooking_tips.lower()
            or "switch" in cooking_tips.lower()
        )

    def test_purifier_guidance_when_has_purifier(self):
        profile = make_profile(has_air_purifier=True)
        plan = build_fallback_plan(make_snapshot(150), profile, PlanMode.family)
        assert plan.indoor_hacks.purifier_guidance is not None

    def test_no_purifier_guidance_when_no_purifier(self):
        profile = make_profile(has_air_purifier=False, budget_level=BudgetLevel.low)
        plan = build_fallback_plan(make_snapshot(150), profile, PlanMode.family)
        assert plan.indoor_hacks.purifier_guidance is None

    def test_diy_purifier_for_low_budget(self):
        profile = make_profile(has_air_purifier=False, budget_level=BudgetLevel.low)
        plan = build_fallback_plan(make_snapshot(150), profile, PlanMode.family)
        fixes = " ".join(s.action for s in plan.indoor_hacks.fixes)
        assert (
            "diy" in fixes.lower()
            or "box" in fixes.lower()
            or "merv" in fixes.lower()
            or "fan" in fixes.lower()
        )

    def test_hepa_purifier_for_medium_budget(self):
        profile = make_profile(has_air_purifier=False, budget_level=BudgetLevel.medium)
        plan = build_fallback_plan(make_snapshot(150), profile, PlanMode.family)
        fixes = " ".join(s.action for s in plan.indoor_hacks.fixes)
        assert "hepa" in fixes.lower() or "purifier" in fixes.lower()

    def test_children_affects_school_advice(self):
        profile = make_profile(children=2)
        plan = build_fallback_plan(make_snapshot(50), profile, PlanMode.family)
        assert len(plan.daily_routines.school_commute_advice) > 0

    def test_car_commute_has_recirculate_tip(self):
        profile = make_profile(commute_mode=CommuteMode.car)
        plan = build_fallback_plan(make_snapshot(50), profile, PlanMode.family)
        morning_text = " ".join(s.action for s in plan.daily_routines.morning)
        assert (
            "recirculate" in morning_text.lower()
            or "air intake" in morning_text.lower()
            or "cabin" in morning_text.lower()
        )

    def test_potential_impact_has_top_actions(self):
        plan = build_fallback_plan(make_snapshot(100), make_profile(), PlanMode.family)
        assert len(plan.potential_impact.top_actions) >= 1

    def test_potential_impact_mentions_estimate(self):
        plan = build_fallback_plan(make_snapshot(150), make_profile(), PlanMode.family)
        pi = plan.potential_impact
        combined = pi.exposure_reduction_estimate + " " + pi.co2_pm_avoided_estimate
        assert any(
            word in combined.lower() for word in ["estimate", "approximately", "roughly", "~"]
        )

    def test_community_mode(self):
        plan = build_fallback_plan(make_snapshot(100), make_profile(), PlanMode.community)
        assert plan.is_community_mode is True
        community_text = " ".join(s.action for s in plan.sustainable_alternatives.community_actions)
        assert (
            "carpool" in community_text.lower()
            or "pledge" in community_text.lower()
            or "monitor" in community_text.lower()
        )

    def test_family_mode(self):
        plan = build_fallback_plan(make_snapshot(100), make_profile(), PlanMode.family)
        assert plan.is_community_mode is False

    def test_all_suggestions_have_impact_estimate(self):
        plan = build_fallback_plan(make_snapshot(200), make_profile(), PlanMode.family)
        for s in (
            plan.daily_routines.morning
            + plan.daily_routines.afternoon
            + plan.daily_routines.evening
        ):
            assert s.impact_estimate, f"Missing impact_estimate on suggestion: {s.action}"

    def test_all_suggestions_have_confidence(self):
        plan = build_fallback_plan(make_snapshot(100), make_profile(), PlanMode.family)
        for s in plan.indoor_hacks.fixes:
            assert s.confidence is not None

    @pytest.mark.parametrize("aqi", [0, 25, 75, 125, 175, 250, 400])
    def test_all_bands_produce_valid_plan(self, aqi):
        plan = build_fallback_plan(make_snapshot(aqi), make_profile(), PlanMode.family)
        assert plan is not None
        assert plan.daily_routines is not None
        assert plan.indoor_hacks is not None
