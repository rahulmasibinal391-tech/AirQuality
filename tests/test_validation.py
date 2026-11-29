"""
Unit tests: input validation (bad coordinates, oversized strings, invalid enums).
"""

import pytest
from app.schemas import (
    AirSnapshot,
    BudgetLevel,
    ChatRequest,
    CommuteMode,
    CookingFuel,
    GeocodeRequest,
    HealthSensitivity,
    HeatingMethod,
    HomeType,
    LifestyleProfile,
    LocationInfo,
    PlanMode,
    PlanRequest,
)
from pydantic import ValidationError


class TestLocationInfo:
    def test_valid(self):
        loc = LocationInfo(name="Delhi", country="India", lat=28.6, lon=77.2)
        assert loc.lat == 28.6

    def test_lat_too_high(self):
        with pytest.raises(ValidationError):
            LocationInfo(name="X", country="Y", lat=91, lon=0)

    def test_lat_too_low(self):
        with pytest.raises(ValidationError):
            LocationInfo(name="X", country="Y", lat=-91, lon=0)

    def test_lon_too_high(self):
        with pytest.raises(ValidationError):
            LocationInfo(name="X", country="Y", lat=0, lon=181)

    def test_lon_too_low(self):
        with pytest.raises(ValidationError):
            LocationInfo(name="X", country="Y", lat=0, lon=-181)

    def test_boundary_lat_90(self):
        loc = LocationInfo(name="X", country="Y", lat=90, lon=0)
        assert loc.lat == 90

    def test_boundary_lat_neg90(self):
        loc = LocationInfo(name="X", country="Y", lat=-90, lon=0)
        assert loc.lat == -90

    def test_boundary_lon_180(self):
        loc = LocationInfo(name="X", country="Y", lat=0, lon=180)
        assert loc.lon == 180

    def test_name_too_long(self):
        with pytest.raises(ValidationError):
            LocationInfo(name="A" * 201, country="Y", lat=0, lon=0)

    def test_empty_name(self):
        with pytest.raises(ValidationError):
            LocationInfo(name="", country="Y", lat=0, lon=0)


class TestLifestyleProfile:
    def _valid(self):
        return {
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

    def test_valid(self):
        p = LifestyleProfile(**self._valid())
        assert p.adults == 2

    def test_adults_too_many(self):
        d = self._valid()
        d["adults"] = 21
        with pytest.raises(ValidationError):
            LifestyleProfile(**d)

    def test_adults_negative(self):
        d = self._valid()
        d["adults"] = -1
        with pytest.raises(ValidationError):
            LifestyleProfile(**d)

    def test_children_too_many(self):
        d = self._valid()
        d["children"] = 21
        with pytest.raises(ValidationError):
            LifestyleProfile(**d)

    def test_elderly_too_many(self):
        d = self._valid()
        d["elderly"] = 21
        with pytest.raises(ValidationError):
            LifestyleProfile(**d)

    def test_invalid_commute_mode(self):
        d = self._valid()
        d["commute_mode"] = "spaceship"
        with pytest.raises(ValidationError):
            LifestyleProfile(**d)

    def test_invalid_cooking_fuel(self):
        d = self._valid()
        d["cooking_fuel"] = "nuclear"
        with pytest.raises(ValidationError):
            LifestyleProfile(**d)

    def test_invalid_heating_method(self):
        d = self._valid()
        d["heating_method"] = "magic"
        with pytest.raises(ValidationError):
            LifestyleProfile(**d)

    def test_invalid_budget_level(self):
        d = self._valid()
        d["budget_level"] = "luxury"
        with pytest.raises(ValidationError):
            LifestyleProfile(**d)

    def test_duplicate_sensitivities_deduplicated(self):
        d = self._valid()
        d["health_sensitivities"] = [HealthSensitivity.asthma, HealthSensitivity.asthma]
        p = LifestyleProfile(**d)
        assert p.health_sensitivities.count(HealthSensitivity.asthma) == 1

    def test_multiple_sensitivities(self):
        d = self._valid()
        d["health_sensitivities"] = [HealthSensitivity.asthma, HealthSensitivity.pregnancy]
        p = LifestyleProfile(**d)
        assert len(p.health_sensitivities) == 2

    def test_zero_adults_valid(self):
        d = self._valid()
        d["adults"] = 0
        p = LifestyleProfile(**d)
        assert p.adults == 0


class TestGeocodeRequest:
    def test_valid(self):
        r = GeocodeRequest(q="Delhi")
        assert r.q == "Delhi"

    def test_empty_query(self):
        with pytest.raises(ValidationError):
            GeocodeRequest(q="")

    def test_too_long_query(self):
        with pytest.raises(ValidationError):
            GeocodeRequest(q="A" * 201)


class TestPlanRequest:
    def test_valid_plan_mode(self):
        loc = LocationInfo(name="Delhi", country="India", lat=28.6, lon=77.2)
        profile = LifestyleProfile(
            adults=2,
            children=0,
            elderly=0,
            health_sensitivities=[HealthSensitivity.none],
            commute_mode=CommuteMode.car,
            home_type=HomeType.apartment,
            has_air_purifier=False,
            cooking_fuel=CookingFuel.lpg,
            heating_method=HeatingMethod.none,
            budget_level=BudgetLevel.medium,
        )
        req = PlanRequest(location=loc, profile=profile, mode=PlanMode.family)
        assert req.mode == PlanMode.family

    def test_invalid_mode(self):
        with pytest.raises(ValidationError):
            PlanRequest(
                location=LocationInfo(name="X", country="Y", lat=0, lon=0),
                profile=LifestyleProfile(
                    adults=1,
                    children=0,
                    elderly=0,
                    health_sensitivities=[HealthSensitivity.none],
                    commute_mode=CommuteMode.car,
                    home_type=HomeType.apartment,
                    has_air_purifier=False,
                    cooking_fuel=CookingFuel.lpg,
                    heating_method=HeatingMethod.none,
                    budget_level=BudgetLevel.low,
                ),
                mode="invalid",
            )


class TestChatRequest:
    def _make_chat(self, question="Is it safe outside?"):
        loc = LocationInfo(name="Delhi", country="India", lat=28.6, lon=77.2)
        profile = LifestyleProfile(
            adults=2,
            children=0,
            elderly=0,
            health_sensitivities=[HealthSensitivity.none],
            commute_mode=CommuteMode.car,
            home_type=HomeType.apartment,
            has_air_purifier=False,
            cooking_fuel=CookingFuel.lpg,
            heating_method=HeatingMethod.none,
            budget_level=BudgetLevel.medium,
        )
        snap = AirSnapshot(lat=28.6, lon=77.2)
        return ChatRequest(question=question, location=loc, profile=profile, air_snapshot=snap)

    def test_valid(self):
        r = self._make_chat("Is it safe?")
        assert r.question == "Is it safe?"

    def test_question_too_long(self):
        with pytest.raises(ValidationError):
            self._make_chat("A" * 501)

    def test_question_empty(self):
        with pytest.raises(ValidationError):
            self._make_chat("")
