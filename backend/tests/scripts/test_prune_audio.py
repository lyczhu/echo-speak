from scripts.prune_audio import clear_cache, unreferenced


def test_only_clips_no_turn_owns_are_listed(tmp_path):
    audio = tmp_path / "audio"
    audio.mkdir()
    (audio / "kept.wav").write_bytes(b"kept")
    (audio / "left.mp3").write_bytes(b"left")
    (audio / "sub").mkdir()
    assert [path.name for path in unreferenced(audio, {"kept.wav"})] == ["left.mp3"]


def test_a_missing_folder_is_not_an_error(tmp_path):
    assert unreferenced(tmp_path / "audio", set()) == []


def test_clearing_the_cache_can_be_dry_run(tmp_path):
    cache = tmp_path / "tts"
    cache.mkdir()
    (cache / "a.mp3").write_bytes(b"a")
    assert clear_cache(cache, apply=False) == 1
    assert (cache / "a.mp3").exists()
    assert clear_cache(cache, apply=True) == 1
    assert not (cache / "a.mp3").exists()
