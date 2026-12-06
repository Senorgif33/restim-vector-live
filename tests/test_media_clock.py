import os
from pathlib import Path
from vector1a.media_clock import (
    find_matching_events_file,
    find_matching_funscript,
    media_filename_stem,
    normalize_mpv_ipc_path,
    poll_mpv,
    _file_uri_to_path,
    _parse_clock_value,
)


def test_script_resolver_prefers_media_sibling(tmp_path):
    media = tmp_path/'Movie.mp4'; media.write_bytes(b'')
    script = tmp_path/'Movie.funscript'; script.write_text('{}')
    lib = tmp_path/'library'; lib.mkdir(); (lib/'Movie.funscript').write_text('{}')
    assert find_matching_funscript(str(media), [str(lib)]) == str(script.resolve())


def test_script_resolver_searches_library_recursively(tmp_path):
    media_dir = tmp_path/'media'; media_dir.mkdir(); media = media_dir/'Movie.mp4'; media.write_bytes(b'')
    lib = tmp_path/'library'; nested = lib/'nested'; nested.mkdir(parents=True)
    script = nested/'Movie.funscript'; script.write_text('{}')
    assert find_matching_funscript(str(media), [str(lib)]) == str(script.resolve())


def test_clock_string_parser():
    assert _parse_clock_value('01:02:03') == 3723.0
    assert _parse_clock_value('02:30') == 150.0
    assert _parse_clock_value('12.5') == 12.5


def test_mpc_numeric_variables_are_milliseconds(monkeypatch):
    from vector1a import media_clock as mc
    html = '''<html><body>
    <p id="filepath">C:\\Media\\Example.mp4</p>
    <p id="state">2</p><p id="statestring">Playing</p>
    <p id="position">8922383</p><p id="positionstring">02:28:42</p>
    <p id="duration">10000000</p><p id="durationstring">02:46:40</p>
    <p id="playbackrate">1</p></body></html>'''
    monkeypatch.setattr(mc, '_http_text', lambda *a, **k: html)
    snap = mc.poll_mpc()
    assert snap.connected is True
    assert snap.state == 'playing'
    assert abs(snap.position_seconds - 8922.383) < 1e-9
    assert abs(snap.duration_seconds - 10000.0) < 1e-9
    assert snap.raw_position == '8922383'
    assert snap.position_source == 'position_ms'


def test_mpc_state_uses_numeric_code_when_statestring_is_localized(monkeypatch):
    from vector1a import media_clock as mc
    html = '''<html><body>
    <p id="state">2</p><p id="statestring">Wiedergabe</p>
    <p id="position">1000</p><p id="duration">2000</p>
    </body></html>'''
    monkeypatch.setattr(mc, '_http_text', lambda *a, **k: html)
    snap = mc.poll_mpc()
    assert snap.state == 'playing'


def test_media_filename_stem_accepts_windows_separators():
    assert media_filename_stem(r'E:\E-Stim\clip.mp4') == 'clip'
    assert media_filename_stem('/mnt/E/E-Stim/clip.mp4') == 'clip'
    assert media_filename_stem(r'E:\E-Stim\CH EroClip (LG Script).mp4') == 'CH EroClip (LG Script)'


def test_events_resolver_uses_stem_libraries_for_nonexistent_win_path(tmp_path):
    lib = tmp_path / 'library'
    lib.mkdir()
    events = lib / 'clip.events.yml'
    events.write_text('steps: []\n')
    matched = find_matching_events_file(r'E:\Media\clip.mp4', [str(lib)])
    assert matched == str(events.resolve())


def test_events_resolver_prefers_real_sibling(tmp_path):
    media = tmp_path / 'clip.mp4'
    media.write_bytes(b'')
    events = tmp_path / 'clip.events.yml'
    events.write_text('steps: []\n')
    lib = tmp_path / 'library'
    lib.mkdir()
    (lib / 'clip.events.yml').write_text('steps: []\n')
    assert find_matching_events_file(str(media), [str(lib)]) == str(events.resolve())


def test_normalize_mpv_ipc_path_defaults():
    path = normalize_mpv_ipc_path(None)
    if os.name == 'nt':
        assert path.lower().startswith('\\\\.\\pipe\\')
    else:
        assert path == '/tmp/mpvsocket'


def test_poll_mpv_reads_json_ipc(monkeypatch, tmp_path):
    from vector1a import media_clock as mc

    replies = {
        'pause': False,
        'time-pos': 12.5,
        'duration': 100.0,
        'speed': 1.0,
        'path': str(tmp_path / 'movie.mp4'),
        'media-title': 'movie',
    }

    def fake_get(endpoint, name, *, request_id, timeout=0.35):
        return replies.get(name)

    monkeypatch.setattr(mc, '_mpv_get_property', fake_get)
    snap = poll_mpv('/tmp/mpvsocket')
    assert snap.connected is True
    assert snap.player == 'MPV'
    assert snap.state == 'playing'
    assert snap.position_seconds == 12.5
    assert snap.media_path.endswith('movie.mp4')


def test_clock_mode_choices_hide_windows_only_players_on_posix():
    from vector1a.timeline import FunscriptTimeline
    choices = FunscriptTimeline.clock_mode_choices()
    assert FunscriptTimeline.CLOCK_MPV in choices
    assert FunscriptTimeline.CLOCK_VLC in choices
    if os.name != 'nt':
        assert FunscriptTimeline.CLOCK_MPC not in choices
        assert FunscriptTimeline.CLOCK_POT not in choices
    else:
        assert FunscriptTimeline.CLOCK_MPC in choices
        assert FunscriptTimeline.CLOCK_POT in choices
