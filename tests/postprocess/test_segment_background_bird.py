from __future__ import annotations

import math

from tethys_system.postprocess.segment_background_bird import BirdEvent, segment_audio


def test_segment_audio_reassigns_dropped_short_bird_events_to_background():
    events = [BirdEvent(start_time=2.0, end_time=2.2, species="test", confidence=0.9)]

    result = segment_audio(
        duration_sec=10.0,
        bird_events=events,
        min_gap_sec=0.5,
        padding_sec=0.0,
        min_segment_sec=0.5,
    )

    assert result.bird_intervals == []
    assert result.background_intervals == [(0.0, 10.0)]
    assert math.isclose(result.background_ratio, 1.0, rel_tol=0.0, abs_tol=1e-12)
    assert math.isclose(result.bird_ratio, 0.0, rel_tol=0.0, abs_tol=1e-12)


def test_segment_audio_duration_conservation_after_min_duration_filtering():
    events = [
        BirdEvent(start_time=2.0, end_time=2.2, species="short", confidence=0.9),
        BirdEvent(start_time=5.0, end_time=6.0, species="long", confidence=0.9),
    ]

    result = segment_audio(
        duration_sec=10.0,
        bird_events=events,
        min_gap_sec=0.5,
        padding_sec=0.0,
        min_segment_sec=0.5,
    )

    bird_total = sum(end - start for start, end in result.bird_intervals)
    background_total = sum(end - start for start, end in result.background_intervals)

    assert result.bird_intervals == [(5.0, 6.0)]
    assert result.background_intervals == [(0.0, 5.0), (6.0, 10.0)]
    assert math.isclose(bird_total + background_total, 10.0, rel_tol=0.0, abs_tol=1e-12)
