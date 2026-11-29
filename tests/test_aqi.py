"""
Unit tests: AQI categorisation and air data helpers.
"""

from app.schemas import AirSnapshot
from app.services.air_data import _build_health_warning, _build_plain_summary
from app.services.aqi import categorise_aqi


class TestCategoriseAqi:
    def test_good(self):
        key, label, icon = categorise_aqi(25)
        assert key == "good"
        assert "Good" in label
        assert icon == "✅"

    def test_good_boundary(self):
        key, _, _ = categorise_aqi(50)
        assert key == "good"

    def test_moderate(self):
        key, _, _ = categorise_aqi(51)
        assert key == "moderate"

    def test_moderate_boundary(self):
        key, _, _ = categorise_aqi(100)
        assert key == "moderate"

    def test_sensitive(self):
        key, _, _ = categorise_aqi(101)
        assert key == "sensitive"

    def test_sensitive_boundary(self):
        key, _, _ = categorise_aqi(150)
        assert key == "sensitive"

    def test_unhealthy(self):
        key, _, _ = categorise_aqi(151)
        assert key == "unhealthy"

    def test_unhealthy_boundary(self):
        key, _, _ = categorise_aqi(200)
        assert key == "unhealthy"

    def test_very_unhealthy(self):
        key, _, _ = categorise_aqi(201)
        assert key == "very_unhealthy"

    def test_very_unhealthy_boundary(self):
        key, _, _ = categorise_aqi(300)
        assert key == "very_unhealthy"

    def test_hazardous(self):
        key, _, _ = categorise_aqi(301)
        assert key == "hazardous"

    def test_hazardous_extreme(self):
        key, _, _ = categorise_aqi(500)
        assert key == "hazardous"

    def test_zero_aqi(self):
        key, _, _ = categorise_aqi(0)
        assert key == "good"

    def test_none_aqi(self):
        key, _label, icon = categorise_aqi(None)
        assert key == "unknown"
        assert icon == "❓"

    def test_returns_tuple(self):
        result = categorise_aqi(100)
        assert len(result) == 3

    def test_all_categories_have_icons(self):
        for aqi_val in [25, 75, 125, 175, 250, 400]:
            _, _, icon = categorise_aqi(aqi_val)
            assert icon  # non-empty


class TestPlainSummary:
    def _make_snapshot(self, aqi=None, temp=None, wind=None):
        cat_key = "good" if aqi and aqi <= 50 else "unknown"
        return AirSnapshot(
            lat=28.6,
            lon=77.2,
            aqi=aqi,
            aqi_category=cat_key,
            aqi_label="Good",
            aqi_icon="✅",
            temperature=temp,
            wind_speed=wind,
        )

    def test_no_aqi(self):
        snap = self._make_snapshot(aqi=None)
        summary = _build_plain_summary(snap)
        assert "unavailable" in summary.lower()

    def test_good_aqi(self):
        snap = self._make_snapshot(aqi=25)
        summary = _build_plain_summary(snap)
        assert "good" in summary.lower() or "great" in summary.lower()

    def test_includes_temperature(self):
        snap = self._make_snapshot(aqi=50, temp=22.0)
        summary = _build_plain_summary(snap)
        assert "22" in summary

    def test_calm_wind(self):
        snap = self._make_snapshot(aqi=100, wind=2.0)
        summary = _build_plain_summary(snap)
        assert "calm" in summary.lower() or "accumulate" in summary.lower()

    def test_strong_wind(self):
        snap = self._make_snapshot(aqi=100, wind=25.0)
        summary = _build_plain_summary(snap)
        assert "disperse" in summary.lower() or "strong" in summary.lower()


class TestHealthWarning:
    def _snap(self, aqi):
        return AirSnapshot(lat=0, lon=0, aqi=aqi)

    def test_no_warning_good_aqi(self):
        warn, _msg = _build_health_warning(self._snap(50), False)
        assert not warn

    def test_warning_at_201(self):
        warn, msg = _build_health_warning(self._snap(201), False)
        assert warn
        assert "N95" in msg or "mask" in msg.lower()

    def test_sensitive_warning_at_101(self):
        warn, msg = _build_health_warning(self._snap(101), True)
        assert warn
        assert "sensitive" in msg.lower() or "asthma" in msg.lower() or "caution" in msg.lower()

    def test_no_sensitive_warning_without_flag(self):
        warn, _ = _build_health_warning(self._snap(101), False)
        assert not warn

    def test_no_aqi(self):
        warn, _ = _build_health_warning(self._snap(None), False)
        assert not warn

    def test_consult_doctor_in_severe_message(self):
        _, msg = _build_health_warning(self._snap(300), False)
        assert "doctor" in msg.lower() or "medical" in msg.lower()
