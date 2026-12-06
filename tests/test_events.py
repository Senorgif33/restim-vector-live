"""Tests for live custom events."""
from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from vector1a.events import (
    VOLUME_HEADROOM_CAP,
    EventEngine,
    EventError,
    _derive_cascade_cum_params,
    _derive_orgasm_countdown_params,
    apply_linear_change,
    apply_modulation,
    expand_named_event,
    expand_user_events,
    normalize_value,
    parse_yaml_subset,
    scale_volume_for_event_headroom,
)
from vector1a.extract_composite import (
    EXTRACT_BASE_MS,
    _build_3p_motion,
    _build_4p_motion,
    build_extract_motion_steps,
    derive_extract_params,
    detect_l0_beats,
    every_nth_beat,
    resolve_extract_segments,
    switch_offsets_to_segments,
)


DEFINITIONS_YAML = """
normalization:
  pulse_frequency:
    max: 120.0
  pulse_width:
    max: 100.0
  frequency:
    max: 1200.0
  volume:
    max: 1.0
  sensor_suppression:
    max: 100.0
definitions:
  volume_boost:
    default_params:
      duration_ms: 1000
      amount: 0.2
      ramp_ms: 0
    steps:
      - operation: apply_linear_change
        axis: volume
        params:
          start_value: $amount
          end_value: $amount
          duration_ms: $duration_ms
          ramp_in_ms: $ramp_ms
          mode: additive
  dual_with_alpha:
    default_params:
      duration_ms: 500
      boost: 0.1
    steps:
      - operation: apply_linear_change
        axis: volume,volume-prostate
        params:
          start_value: $boost
          end_value: $boost
          duration_ms: $duration_ms
          mode: additive
      - operation: apply_modulation
        axis: alpha
        params:
          waveform: sin
          frequency: 1.0
          amplitude: 0.2
          duration_ms: $duration_ms
          mode: additive
  pulse_overwrite:
    default_params:
      duration_ms: 1000
      rate: 60
    steps:
      - operation: apply_linear_change
        axis: pulse_frequency
        params:
          start_value: $rate
          end_value: $rate
          duration_ms: $duration_ms
          mode: overwrite
  alpha_boost:
    default_params:
      duration_ms: 1000
      amount: 0.2
      ramp_ms: 0
    steps:
      - operation: apply_linear_change
        axis: alpha
        params:
          start_value: $amount
          end_value: $amount
          duration_ms: $duration_ms
          ramp_in_ms: $ramp_ms
          mode: additive
  e1_square:
    default_params:
      duration_ms: 1000
      switch_freq: 1.0
      ramp_ms: 0
    steps:
      - operation: apply_modulation
        axis: e1
        params:
          waveform: square
          frequency: $switch_freq
          duty_cycle: 0.5
          amplitude: 0.5
          max_level_offset: 0.5
          phase: 0
          duration_ms: $duration_ms
          ramp_in_ms: $ramp_ms
          mode: overwrite
  suppress_edge:
    default_params:
      duration_ms: 1000
      ramp_ms: 0
    steps:
      - operation: apply_linear_change
        axis: sensor_suppression
        params:
          start_value: 50
          end_value: 50
          duration_ms: $duration_ms
          ramp_in_ms: $ramp_ms
          mode: overwrite
  suppress_cum:
    default_params:
      duration_ms: 1000
      ramp_ms: 0
    steps:
      - operation: apply_linear_change
        axis: sensor_suppression
        params:
          start_value: 100
          end_value: 100
          duration_ms: $duration_ms
          ramp_in_ms: $ramp_ms
          mode: overwrite
  buzz:
    default_params:
      duration_ms: 1000
      buzz_freq: 2.0
      buzz_amp: 0.1
      offset: 0.0
    steps:
      - operation: apply_modulation
        axis: volume
        params:
          waveform: sin
          frequency: $buzz_freq
          amplitude: $buzz_amp
          max_level_offset: $offset
          duration_ms: $duration_ms
          mode: additive
"""


class YamlSubsetTests(unittest.TestCase):
    def test_parse_maps_lists_scalars_comments(self):
        data = parse_yaml_subset("""
# comment
events:
  - time: 1000
    name: volume_boost
    params:
      amount: 0.25
""")
        self.assertEqual(data["events"][0]["time"], 1000)
        self.assertEqual(data["events"][0]["params"]["amount"], 0.25)


class ExpandAndNormalizeTests(unittest.TestCase):
    def setUp(self):
        parsed = parse_yaml_subset(DEFINITIONS_YAML)
        self.definitions = parsed["definitions"]
        self.normalization = parsed["normalization"]

    def test_token_merge_includes_alpha_without_warning(self):
        user = parse_yaml_subset("""
events:
  - time: 0
    name: dual_with_alpha
    params:
      boost: 0.15
""")
        loaded = expand_user_events(user, self.definitions)
        axes = {step.axis for step in loaded.steps}
        self.assertEqual(axes, {"volume", "volume-prostate", "alpha"})
        self.assertFalse(any("alpha" in warning for warning in loaded.warnings))
        volume_step = next(step for step in loaded.steps if step.axis == "volume")
        self.assertEqual(volume_step.params["start_value"], 0.15)

    def test_normalization_pulse_frequency(self):
        self.assertAlmostEqual(
            normalize_value("pulse_frequency", 40.0, self.normalization),
            40.0 / 120.0)

    def test_normalization_passthrough_unit_interval(self):
        self.assertAlmostEqual(
            normalize_value("pulse_frequency", 0.5, self.normalization), 0.5)


class LinearAndModulationTests(unittest.TestCase):
    def test_linear_additive_and_overwrite_with_ramp(self):
        mid = apply_linear_change(
            0.5, 500, 0, 1000, 0.2, 0.2, 0, 0, "additive", "volume")
        self.assertAlmostEqual(mid, 0.7)
        over = apply_linear_change(
            0.5, 500, 0, 1000, 0.8, 0.8, 0, 0, "overwrite", "volume")
        self.assertAlmostEqual(over, 0.8)
        ramp_start = apply_linear_change(
            0.5, 0, 0, 1000, 0.2, 0.2, 500, 0, "additive", "volume")
        self.assertAlmostEqual(ramp_start, 0.5)
        ramp_mid = apply_linear_change(
            0.5, 250, 0, 1000, 0.2, 0.2, 500, 0, "additive", "volume")
        self.assertAlmostEqual(ramp_mid, 0.6)

    def test_modulation_sin_endpoints_and_mid(self):
        start = apply_modulation(
            0.5, 0, 0, 10000, "sin", 1.0, 0.1, 0.0, 0.0, 0, 0, "additive")
        self.assertAlmostEqual(start, 0.5)
        quarter = apply_modulation(
            0.5, 250, 0, 10000, "sin", 1.0, 0.1, 0.0, 0.0, 0, 0, "additive")
        self.assertAlmostEqual(quarter, 0.6)


class EventEngineTests(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        root = Path(self._tmpdir.name)
        self.defs_path = root / "defs.yml"
        self.defs_path.write_text(DEFINITIONS_YAML, encoding="utf-8")
        self.events_path = root / "clip.events.yml"
        self.events_path.write_text(
            "events:\n  - time: 1000\n    name: volume_boost\n",
            encoding="utf-8",
        )
        self.engine = EventEngine(self.defs_path)
        self.engine.load_events_file(self.events_path)

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_inactive_when_position_ms_none(self):
        values = {"volume": 0.4, "volume-prostate": 0.4}
        self.assertEqual(self.engine.apply(None, values), values)

    def test_applies_inside_window(self):
        result = self.engine.apply(1500, {"volume": 0.4, "volume-prostate": 0.4})
        self.assertAlmostEqual(result["volume"], 0.6)

    def test_pulse_overwrite_uses_normalization(self):
        path = Path(self._tmpdir.name) / "pulse.events.yml"
        path.write_text(
            "events:\n  - time: 0\n    name: pulse_overwrite\n",
            encoding="utf-8",
        )
        self.engine.load_events_file(path)
        result = self.engine.apply(100, {"pulse_frequency": 0.2})
        self.assertAlmostEqual(result["pulse_frequency"], 60.0 / 120.0)

    def test_bundled_definitions_load(self):
        engine = EventEngine()
        self.assertGreater(len(engine.definitions), 10)
        self.assertIn("pulse_frequency", engine.normalization)

    def test_alpha_additive_inside_window(self):
        path = Path(self._tmpdir.name) / "alpha.events.yml"
        path.write_text(
            "events:\n  - time: 1000\n    name: alpha_boost\n",
            encoding="utf-8",
        )
        self.engine.load_events_file(path)
        result = self.engine.apply(1500, {"alpha": 0.4})
        self.assertAlmostEqual(result["alpha"], 0.6)

    def test_e1_modulation_overwrites_base(self):
        path = Path(self._tmpdir.name) / "e1.events.yml"
        path.write_text(
            "events:\n  - time: 0\n    name: e1_square\n",
            encoding="utf-8",
        )
        self.engine.load_events_file(path)
        base = 0.5
        inside = self.engine.apply(250, {"e1": base})
        outside = self.engine.apply(2000, {"e1": base})
        self.assertNotAlmostEqual(inside["e1"], base)
        self.assertAlmostEqual(outside["e1"], base)

    def test_sensor_suppression_accepted_and_overwrites(self):
        path = Path(self._tmpdir.name) / "suppress.events.yml"
        path.write_text(
            "events:\n"
            "  - time: 0\n    name: suppress_edge\n"
            "  - time: 2000\n    name: suppress_cum\n",
            encoding="utf-8",
        )
        self.engine.load_events_file(path)
        self.assertFalse(self.engine.warnings)
        baseline = {"sensor_suppression": 0.0}
        self.assertAlmostEqual(
            self.engine.apply(500, baseline)["sensor_suppression"], 0.5)
        self.assertAlmostEqual(
            self.engine.apply(2500, baseline)["sensor_suppression"], 1.0)
        self.assertAlmostEqual(
            self.engine.apply(5000, baseline)["sensor_suppression"], 0.0)

    def test_sensor_suppression_seeds_from_authored_baseline(self):
        path = Path(self._tmpdir.name) / "suppress_authored.events.yml"
        path.write_text(
            "events:\n  - time: 0\n    name: suppress_edge\n",
            encoding="utf-8",
        )
        self.engine.load_events_file(path)
        # Outside the event window the authored seed is preserved.
        outside = self.engine.apply(5000, {"sensor_suppression": 0.8})
        self.assertAlmostEqual(outside["sensor_suppression"], 0.8)
        inside = self.engine.apply(500, {"sensor_suppression": 0.8})
        self.assertAlmostEqual(inside["sensor_suppression"], 0.5)

    def test_bundled_edge_and_cum_include_sensor_suppression(self):
        engine = EventEngine()
        for name in ("edge", "cum", "CH_edge", "CH_cum_tease",
                     "mcb_edge", "mcb_edge_ce", "clutch_edge", "ruin"):
            definition = engine.definitions.get(name)
            self.assertIsNotNone(definition, name)
            axes = set()
            for step in definition.get("steps") or []:
                axis = str(step.get("axis", ""))
                axes.update(part.strip() for part in axis.split(","))
            self.assertIn("sensor_suppression", axes, name)
        # Spot-check policy values after expansion.
        edge = expand_user_events(
            {"events": [{"time": 0, "name": "edge"}]}, engine.definitions)
        cum = expand_user_events(
            {"events": [{"time": 0, "name": "cum"}]}, engine.definitions)
        ruin = expand_user_events(
            {"events": [{"time": 0, "name": "ruin"}]}, engine.definitions)
        stay = expand_user_events(
            {"events": [{"time": 0, "name": "stay"}]}, engine.definitions)
        edge_s = next(s for s in edge.steps if s.axis == "sensor_suppression")
        cum_s = next(s for s in cum.steps if s.axis == "sensor_suppression")
        ruin_s = next(s for s in ruin.steps if s.axis == "sensor_suppression")
        self.assertEqual(edge_s.params["start_value"], 50)
        self.assertEqual(cum_s.params["start_value"], 100)
        self.assertEqual(ruin_s.params["start_value"], 100)
        self.assertFalse(any(s.axis == "sensor_suppression" for s in stay.steps))

    def test_spatial_axes_clip_to_unit_interval(self):
        clipped = apply_linear_change(
            0.9, 500, 0, 1000, 0.5, 0.5, 0, 0, "additive", "e2")
        self.assertLessEqual(clipped, 1.0)
        self.assertGreaterEqual(clipped, 0.0)

    def test_schedule_trigger_before_activate_has_no_effect(self):
        self.engine.reload_definitions(self.defs_path)
        activate_at = 100.0
        self.assertTrue(self.engine.schedule_trigger(
            "volume_boost", {"duration_ms": 1000, "amount": 0.2}, activate_at))
        before = self.engine.apply_triggers(99.0, {"volume": 0.5})
        self.assertAlmostEqual(before["volume"], 0.5)
        during = self.engine.apply_triggers(100.5, {"volume": 0.5})
        self.assertAlmostEqual(during["volume"], 0.7)

    def test_schedule_trigger_without_file_or_media_position(self):
        self.engine.reload_definitions(self.defs_path)
        self.engine.clear()
        activate_at = 10.0
        self.engine.schedule_trigger(
            "volume_boost", {"duration_ms": 500, "amount": 0.25}, activate_at)
        # No file steps; apply with None position is a no-op for files.
        base = {"volume": 0.4}
        self.assertAlmostEqual(self.engine.apply(None, base)["volume"], 0.4)
        active = self.engine.apply_triggers(10.2, base)
        self.assertAlmostEqual(active["volume"], 0.65)

    def test_overlapping_triggers_stack_in_receive_order(self):
        self.engine.reload_definitions(self.defs_path)
        self.engine.schedule_trigger(
            "volume_boost", {"duration_ms": 1000, "amount": 0.1}, 50.0)
        self.engine.schedule_trigger(
            "volume_boost", {"duration_ms": 1000, "amount": 0.2}, 50.0)
        result = self.engine.apply_triggers(50.1, {"volume": 0.5})
        self.assertAlmostEqual(result["volume"], 0.8)

    def test_unknown_trigger_name_does_not_raise(self):
        self.engine.reload_definitions(self.defs_path)
        self.assertFalse(self.engine.schedule_trigger("no_such_event", {}, 1.0))
        self.assertEqual(self.engine.pending_trigger_count, 0)
        self.assertTrue(any("no_such_event" in w for w in self.engine.warnings))

    def test_scheduled_edge_mutes_sensor_suppression(self):
        engine = EventEngine()
        activate_at = 5.0
        self.assertTrue(engine.schedule_trigger(
            "edge", {"duration_ms": 2000, "ramp_up_ms": 0}, activate_at))
        seed = {"sensor_suppression": 0.0, "volume": 0.5}
        before = engine.apply_triggers(4.0, seed)
        self.assertAlmostEqual(before["sensor_suppression"], 0.0)
        during = engine.apply_triggers(5.1, seed)
        self.assertAlmostEqual(during["sensor_suppression"], 0.5)

    def test_status_line_shows_triggers_without_file(self):
        self.engine.reload_definitions(self.defs_path)
        self.engine.clear()
        self.engine.schedule_trigger(
            "volume_boost", {"duration_ms": 1000}, 20.0)
        line = self.engine.status_line(enabled=True, due_at=20.1)
        self.assertIn("triggers=", line)
        self.assertIn("volume_boost", line)


class TestOrgasmCountdownEvents(unittest.TestCase):
    def test_bundled_new_mcb_names_exist(self):
        engine = EventEngine()
        for name in ("mcb_goodboy", "mcb_orgasm_countdown",
                     "mcb_orgasm_countdown_stroke_override"):
            self.assertIn(name, engine.definitions)

    def test_default_countdown_expand_axes_and_durations(self):
        engine = EventEngine()
        steps, warnings = expand_named_event(
            "mcb_orgasm_countdown", None, engine.definitions)
        self.assertEqual(warnings, [])
        axes = {step.axis for step in steps}
        self.assertEqual(
            axes, {"pulse_frequency", "pulse_width", "volume", "volume-prostate",
                   "sensor_suppression"})
        self.assertFalse(any(step.axis in ("alpha", "beta") for step in steps))
        climax = [
            s for s in steps
            if s.axis == "volume" and s.start_time_ms == 21000
            and s.params.get("start_value") == 0.09
        ]
        self.assertEqual(len(climax), 1)
        self.assertEqual(climax[0].duration_ms, 25867)
        goodboy_pulse = [
            s for s in steps
            if s.axis == "pulse_frequency" and s.start_time_ms == 16567
        ]
        self.assertEqual(len(goodboy_pulse), 1)
        self.assertEqual(goodboy_pulse[0].duration_ms, 5000)

    def test_stroke_override_includes_alpha_beta_e(self):
        engine = EventEngine()
        steps, warnings = expand_named_event(
            "mcb_orgasm_countdown_stroke_override", None, engine.definitions)
        self.assertEqual(warnings, [])
        axes = {step.axis for step in steps}
        self.assertIn("alpha", axes)
        self.assertIn("beta", axes)
        self.assertTrue({"e1", "e2", "e3", "e4"}.issubset(axes))
        self.assertFalse(any(
            "prostate" in str(step.axis) and step.axis != "volume-prostate"
            for step in steps))

    def test_stretch_default_duration_unchanged(self):
        params = {
            "duration_ms": 46867,
            "orgasm_offset_ms": 21000,
            "ramp_ms": 1500,
            "seg_orgasm_ms": 999,
            "goodboy_duration_ms": 999,
        }
        _derive_orgasm_countdown_params(params, "mcb_orgasm_countdown")
        self.assertEqual(params["seg_orgasm_ms"], 25867)
        self.assertEqual(params["goodboy_duration_ms"], 5000)

    def test_stretch_double_climax_doubles_goodboy(self):
        params = {
            "duration_ms": 46867 + 25867,
            "orgasm_offset_ms": 21000,
            "ramp_ms": 1500,
        }
        _derive_orgasm_countdown_params(
            params, "mcb_orgasm_countdown_stroke_override")
        self.assertEqual(params["seg_orgasm_ms"], 51734)
        self.assertEqual(params["goodboy_duration_ms"], 10000)

    def test_stretch_short_climax_keeps_goodboy_min(self):
        params = {
            "duration_ms": 36000,
            "orgasm_offset_ms": 21000,
            "ramp_ms": 1500,
        }
        _derive_orgasm_countdown_params(params, "mcb_orgasm_countdown")
        self.assertEqual(params["seg_orgasm_ms"], 15000)
        self.assertEqual(params["goodboy_duration_ms"], 5000)

    def test_stretch_too_short_raises(self):
        params = {
            "duration_ms": 21000,
            "orgasm_offset_ms": 21000,
            "ramp_ms": 1500,
        }
        with self.assertRaises(EventError):
            _derive_orgasm_countdown_params(params, "mcb_orgasm_countdown")

    def test_stretch_other_events_untouched(self):
        params = {
            "duration_ms": 99999,
            "seg_orgasm_ms": 1,
            "goodboy_duration_ms": 2,
        }
        _derive_orgasm_countdown_params(params, "mcb_goodboy")
        self.assertEqual(params["seg_orgasm_ms"], 1)
        self.assertEqual(params["goodboy_duration_ms"], 2)

    def test_stretch_applies_through_expand(self):
        engine = EventEngine()
        steps, _ = expand_named_event(
            "mcb_orgasm_countdown",
            {"duration_ms": 46867 + 25867},
            engine.definitions,
        )
        climax = [
            s for s in steps
            if s.axis == "volume" and s.start_time_ms == 21000
            and s.params.get("start_value") == 0.09
        ]
        self.assertEqual(climax[0].duration_ms, 51734)
        goodboy = [
            s for s in steps
            if s.axis == "pulse_frequency" and s.start_time_ms == 16567
        ]
        self.assertEqual(goodboy[0].duration_ms, 10000)

    def test_orgasm_countdown_s1_starts_at_orgasm_offset(self):
        engine = EventEngine()
        steps, _ = expand_named_event(
            "mcb_orgasm_countdown", None, engine.definitions)
        s1 = [s for s in steps if s.axis == "sensor_suppression"]
        self.assertEqual(len(s1), 1)
        self.assertEqual(s1[0].start_time_ms, 21000)
        self.assertEqual(s1[0].params["start_value"], 100)
        self.assertEqual(s1[0].duration_ms, 25867)
        self.assertFalse(any(
            s.axis == "sensor_suppression" and s.start_time_ms < 21000
            for s in steps))

    def test_stroke_override_s1_edge_then_orgasm(self):
        engine = EventEngine()
        steps, _ = expand_named_event(
            "mcb_orgasm_countdown_stroke_override", None, engine.definitions)
        s1 = sorted(
            [s for s in steps if s.axis == "sensor_suppression"],
            key=lambda s: s.start_time_ms,
        )
        self.assertEqual(len(s1), 2)
        self.assertEqual(s1[0].params["start_value"], 50)
        self.assertEqual(s1[0].start_time_ms, 0)
        self.assertEqual(s1[0].duration_ms, 21000)
        self.assertEqual(s1[1].params["start_value"], 100)
        self.assertEqual(s1[1].start_time_ms, 21000)
        self.assertEqual(s1[1].duration_ms, 25867)

    def test_goodboy_has_no_sensor_suppression(self):
        engine = EventEngine()
        steps, _ = expand_named_event("mcb_goodboy", None, engine.definitions)
        self.assertFalse(any(s.axis == "sensor_suppression" for s in steps))


# Prefer package YAML so XDG user copies do not shadow new recipes in CI/dev.
_MODULE_EVENT_DEFINITIONS = (
    Path(__file__).resolve().parents[1] / "vector1a" / "event_definitions.yml"
)


class TestCascadeCumEvents(unittest.TestCase):
    def _engine(self) -> EventEngine:
        return EventEngine(_MODULE_EVENT_DEFINITIONS)

    def _base_params(self, **overrides):
        params = {
            "duration_ms": 28000,
            "orgasm_offset_ms": 8000,
            "min_wave_ms": 2000,
            "volume_boost": 0.28,
            "volume_prostate_boost": 0.14,
            "runup_frac": 0.92,
            "pulse_rate": 105,
            "goodboy_pulse_rate": 27,
            "goodboy_pulse_width": 50,
            "pulse_width_trough": 35,
            "ramp_ms": 400,
        }
        params.update(overrides)
        return params

    def test_bundled_cascade_cum_exists(self):
        engine = self._engine()
        self.assertIn("cascade_cum", engine.definitions)
        defaults = engine.definitions["cascade_cum"]["default_params"]
        self.assertIn("runup_frac", defaults)
        self.assertIn("volume_boost", defaults)

    def test_derive_defaults(self):
        params = self._base_params()
        _derive_cascade_cum_params(params, "cascade_cum")
        self.assertEqual(params["hold_ms"], 20000)
        self.assertEqual(params["wave_ms"], 2000)
        self.assertEqual(params["wave_ms_2"], 4000)
        self.assertEqual(params["wave_ms_3"], 6000)
        self.assertAlmostEqual(params["volume_runup"], 0.28 * 0.92)
        self.assertAlmostEqual(params["volume_prostate_runup"], 0.14 * 0.92)
        self.assertAlmostEqual(params["vol_peak_2"], params["volume_runup"])
        self.assertAlmostEqual(params["pros_peak_2"], params["volume_prostate_runup"])

    def test_runup_frac_scales_caps(self):
        params = self._base_params(
            volume_boost=0.40, volume_prostate_boost=0.20, runup_frac=0.85)
        _derive_cascade_cum_params(params, "cascade_cum")
        self.assertAlmostEqual(params["volume_runup"], 0.34)
        self.assertAlmostEqual(params["volume_prostate_runup"], 0.17)

    def test_bad_runup_frac_raises(self):
        params = self._base_params(runup_frac=0.0)
        with self.assertRaises(EventError):
            _derive_cascade_cum_params(params, "cascade_cum")

    def test_orgasm_offset_too_short_raises(self):
        params = self._base_params(orgasm_offset_ms=7000)
        with self.assertRaises(EventError):
            _derive_cascade_cum_params(params, "cascade_cum")

    def test_duration_too_short_raises(self):
        params = self._base_params(duration_ms=8000)
        with self.assertRaises(EventError):
            _derive_cascade_cum_params(params, "cascade_cum")

    def test_other_events_untouched(self):
        params = self._base_params()
        _derive_cascade_cum_params(params, "cum")
        self.assertNotIn("hold_ms", params)
        self.assertNotIn("volume_runup", params)

    def test_expand_axes_and_wave_offsets(self):
        engine = self._engine()
        steps, warnings = expand_named_event(
            "cascade_cum", None, engine.definitions)
        self.assertEqual(warnings, [])
        axes = {step.axis for step in steps}
        self.assertEqual(
            axes,
            {"volume", "volume-prostate", "pulse_frequency", "pulse_width",
             "sensor_suppression"},
        )
        wave4_vol = [
            s for s in steps
            if s.axis == "volume" and s.start_time_ms == 6000
            and s.operation == "apply_linear_change"
        ]
        self.assertEqual(len(wave4_vol), 1)
        self.assertAlmostEqual(wave4_vol[0].params["end_value"], 0.28 * 0.92)
        climax_vol = [
            s for s in steps
            if s.axis == "volume" and s.start_time_ms == 8000
            and s.params.get("start_value") == 0.28
        ]
        self.assertEqual(len(climax_vol), 1)
        self.assertEqual(climax_vol[0].duration_ms, 20000)

    def test_s1_starts_at_orgasm_offset_only(self):
        engine = self._engine()
        steps, _ = expand_named_event(
            "cascade_cum", None, engine.definitions)
        s1 = [s for s in steps if s.axis == "sensor_suppression"]
        self.assertEqual(len(s1), 1)
        self.assertEqual(s1[0].start_time_ms, 8000)
        self.assertEqual(s1[0].params["start_value"], 100)
        self.assertEqual(s1[0].duration_ms, 20000)
        self.assertFalse(any(
            s.axis == "sensor_suppression" and s.start_time_ms < 8000
            for s in steps))

    def test_stretch_extends_hold_through_expand(self):
        engine = self._engine()
        steps, _ = expand_named_event(
            "cascade_cum",
            {"duration_ms": 38000},
            engine.definitions,
        )
        climax = [
            s for s in steps
            if s.axis == "volume" and s.start_time_ms == 8000
            and s.params.get("start_value") == 0.28
        ]
        self.assertEqual(climax[0].duration_ms, 30000)
        s1 = [s for s in steps if s.axis == "sensor_suppression"]
        self.assertEqual(s1[0].duration_ms, 30000)


class TestExtractCompositeEvents(unittest.TestCase):
    def test_bundled_extract_names(self):
        engine = EventEngine()
        self.assertIn("mcb_extract_dual", engine.definitions)
        self.assertIn("mcb_extract_beat_dual", engine.definitions)
        for old in ("mcb_extract", "mcb_extract_4p",
                    "mcb_extract_beat", "mcb_extract_4p_beat",
                    "mcb_extract_additive", "mcb_extract_4p_additive"):
            self.assertNotIn(old, engine.definitions)

    def test_default_pulse_amp_offsets(self):
        params = {"duration_ms": EXTRACT_BASE_MS}
        derive_extract_params(params, "mcb_extract_dual")
        self.assertEqual(params["offset_pulse_0_ms"], 0)
        self.assertEqual(params["hz_pulse_0"], 60.0)
        self.assertEqual(params["hz_pulse_4"], 120.0)
        self.assertEqual(params["amp_0"], 0.01)
        self.assertEqual(params["amp_9"], 0.04)
        self.assertEqual(
            params["offset_amp_9_ms"] + params["seg_amp_9_ms"],
            EXTRACT_BASE_MS,
        )

    def test_half_duration_scales(self):
        params = {"duration_ms": EXTRACT_BASE_MS // 2}
        derive_extract_params(params, "mcb_extract_dual")
        self.assertEqual(
            params["offset_pulse_1_ms"],
            int(round((EXTRACT_BASE_MS // 2) * 0.353)),
        )

    def test_too_short_raises(self):
        with self.assertRaises(ValueError):
            derive_extract_params({"duration_ms": 59999}, "mcb_extract_dual")

    def test_motion_dual_both_geometries(self):
        import random
        params = {"duration_ms": 60000, "ramp_ms": 500, "seed": 1}
        steps = build_extract_motion_steps(params, "mcb_extract_dual")
        self.assertGreater(len(steps), 10)
        axes = {step["axis"] for step in steps}
        self.assertTrue({"alpha", "beta", "e1", "e2", "e3", "e4"} <= axes)
        segments = resolve_extract_segments(dict(params), "mcb_extract_dual")
        solo3 = _build_3p_motion(60000, random.Random(1), params, segments)
        solo4 = _build_4p_motion(60000, random.Random(1), params, segments)
        e_axes = {"e1", "e2", "e3", "e4"}
        self.assertEqual(
            [s for s in steps if s["axis"] not in e_axes],
            solo3,
        )
        self.assertEqual(
            [s for s in steps if s["axis"] in e_axes],
            solo4,
        )

    def test_other_events_untouched(self):
        params = {"duration_ms": 1000}
        derive_extract_params(params, "mcb_goodboy")
        self.assertNotIn("hz_pulse_0", params)
        self.assertEqual(build_extract_motion_steps(params, "mcb_goodboy"), [])

    def test_expand_includes_shell_and_motion(self):
        engine = EventEngine()
        steps, warnings = expand_named_event(
            "mcb_extract_dual",
            {"duration_ms": 60000, "seed": 7},
            engine.definitions,
        )
        self.assertEqual(warnings, [])
        axes = {step.axis for step in steps}
        self.assertTrue(
            {"pulse_width", "pulse_frequency", "volume", "volume-prostate",
             "alpha", "beta", "e1", "e2", "e3", "e4"}.issubset(axes))
        pulse = [
            s for s in steps
            if s.axis == "pulse_frequency" and s.start_time_ms == 0
        ]
        self.assertEqual(pulse[0].params["start_value"], 60.0)

    def test_seed_makes_expand_deterministic(self):
        engine = EventEngine()
        params = {"duration_ms": 60000, "seed": 42}
        a, _ = expand_named_event("mcb_extract_dual", params, engine.definitions)
        b, _ = expand_named_event("mcb_extract_dual", params, engine.definitions)
        key = lambda s: (s.axis, s.start_time_ms, s.duration_ms,
                         s.params.get("start_value"), s.params.get("end_value"))
        self.assertEqual([key(s) for s in a], [key(s) for s in b])

    def test_extract_s1_edge_mute_full_duration(self):
        engine = EventEngine()
        for name in ("mcb_extract_dual", "mcb_extract_beat_dual"):
            steps, _ = expand_named_event(
                name, {"duration_ms": 60000, "seed": 1}, engine.definitions)
            s1 = [s for s in steps if s.axis == "sensor_suppression"]
            self.assertEqual(len(s1), 1, name)
            self.assertEqual(s1[0].params["start_value"], 50, name)
            self.assertEqual(s1[0].start_time_ms, 0, name)
            self.assertEqual(s1[0].duration_ms, 60000, name)

    def test_l0_beats_every_second(self):
        # Triangle: valleys at integers, peaks at n+0.5
        t = [i * 0.05 for i in range(201)]
        y = [abs((x % 1.0) - 0.5) for x in t]
        beats = detect_l0_beats(t, y, 0, 10000, min_interval_ms=50)
        self.assertGreater(len(beats), 5)
        switches = every_nth_beat(beats, 2)
        self.assertEqual(switches, beats[::2])
        segs = switch_offsets_to_segments(switches, 10000)
        self.assertEqual(segs[0][0], 0)
        self.assertEqual(segs[-1][0] + segs[-1][1], 10000)

    def test_beat_motion_uses_switch_offsets(self):
        import random
        params = {
            "duration_ms": 60000,
            "ramp_ms": 500,
            "switch_offsets_ms": [0, 2000, 4000, 8000, 16000, 32000],
        }
        steps = build_extract_motion_steps(
            params, "mcb_extract_beat_dual", rng=random.Random(3))
        axes = {s["axis"] for s in steps}
        self.assertTrue({"alpha", "beta", "e1", "e2", "e3", "e4"} <= axes)
        self.assertTrue(any(
            s["start_offset"] == 2000 and s["axis"] == "alpha" for s in steps))
        self.assertTrue(any(
            s["start_offset"] == 2000 and s["axis"] == "e1" for s in steps))

    def test_expand_beat_with_switch_offsets(self):
        engine = EventEngine()
        steps, warnings = expand_named_event(
            "mcb_extract_beat_dual",
            {
                "duration_ms": 60000,
                "seed": 1,
                "switch_offsets_ms": [1000, 3000, 5000, 9000],
            },
            engine.definitions,
        )
        self.assertEqual(warnings, [])
        alpha = [s for s in steps if s.axis == "alpha"]
        self.assertTrue(any(s.start_time_ms == 1000 for s in alpha))

    def test_beat_min_duration_25s(self):
        ok = {"duration_ms": 25000}
        derive_extract_params(ok, "mcb_extract_beat_dual")
        self.assertIn("hz_pulse_0", ok)
        with self.assertRaises(ValueError):
            derive_extract_params({"duration_ms": 24999}, "mcb_extract_beat_dual")
        with self.assertRaises(ValueError):
            derive_extract_params({"duration_ms": 25000}, "mcb_extract_dual")


class EventVolumeHeadroomTests(unittest.TestCase):
    """Auto headroom scan over bundled definitions, plus the volume scale."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tmpdir.name)
        self.engine = EventEngine()

    def tearDown(self):
        self._tmpdir.cleanup()

    def _headroom(self, body: str) -> tuple[float, str | None]:
        path = self.root / "clip.events.yml"
        path.write_text(body, encoding="utf-8")
        self.engine.load_events_file(path)
        return self.engine.file_volume_headroom()

    def test_scale_reserves_headroom(self):
        self.assertAlmostEqual(scale_volume_for_event_headroom(1.0, 0.30), 0.70)
        self.assertAlmostEqual(scale_volume_for_event_headroom(0.5, 0.0), 0.5)

    def test_scale_clamps_to_unit_range(self):
        self.assertAlmostEqual(scale_volume_for_event_headroom(2.0, 0.0), 1.0)
        self.assertAlmostEqual(scale_volume_for_event_headroom(-1.0, 0.2), 0.0)
        # Negative headroom must not amplify.
        self.assertAlmostEqual(scale_volume_for_event_headroom(0.8, -0.5), 0.8)

    def test_edge_defaults_sum_offset_and_amplitude(self):
        value, name = self._headroom("events:\n  - time: 0\n    name: edge\n")
        self.assertAlmostEqual(value, 0.22)
        self.assertEqual(name, "edge")

    def test_cum_wins_and_reports_name(self):
        value, name = self._headroom(
            "events:\n  - time: 0\n    name: edge\n"
            "  - time: 20000\n    name: cum\n")
        self.assertAlmostEqual(value, 0.30)
        self.assertEqual(name, "cum")

    def test_per_event_param_override_counts(self):
        value, name = self._headroom(
            "events:\n  - time: 0\n    name: fast\n"
            "    params:\n      volume_boost: 0.15\n")
        self.assertGreaterEqual(value, 0.15)
        self.assertEqual(name, "fast")

    def test_test_slaps_is_ignored(self):
        value, name = self._headroom("events:\n  - time: 0\n    name: test_slaps\n")
        self.assertEqual(value, 0.0)
        self.assertIsNone(name)

    def test_overwrite_only_event_needs_no_headroom(self):
        # 'ruin' overwrites volume to 0 rather than adding to it.
        value, _ = self._headroom("events:\n  - time: 0\n    name: ruin\n")
        self.assertEqual(value, 0.0)

    def test_no_file_is_zero(self):
        self.assertEqual(self.engine.file_volume_headroom(), (0.0, None))

    def test_headroom_is_capped(self):
        value, _ = self._headroom(
            "events:\n  - time: 0\n    name: cum\n"
            "    params:\n      volume_boost: 2.0\n")
        self.assertAlmostEqual(value, VOLUME_HEADROOM_CAP)

    def test_named_scan_skips_unknown_definitions(self):
        value, name = self.engine.volume_headroom_for_names(
            ("cum", "not_a_real_event"))
        self.assertAlmostEqual(value, 0.30)
        self.assertEqual(name, "cum")

    def test_named_scan_applies_param_overrides(self):
        value, _ = self.engine.volume_headroom_for_names(
            ("cum",), {"cum": {"volume_boost": 0.0, "buzz_intensity": 0.05}})
        self.assertAlmostEqual(value, 0.05)


if __name__ == "__main__":
    unittest.main()
