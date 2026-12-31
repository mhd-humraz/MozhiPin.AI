from concurrent.futures import ThreadPoolExecutor


def test_shared_inference_slot_defers_and_releases(service):
    from app.services.inference_slot import inference_slot

    def attempt():
        with inference_slot() as active:
            return active

    with inference_slot() as active:
        assert active
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert not pool.submit(attempt).result(timeout=3)
    assert attempt()


def test_database_slot_coordinates_separate_media_roots(service, tmp_path, monkeypatch):
    from app.services.inference_slot import inference_slot
    from app.config import settings

    original = settings.storage_dir
    with inference_slot() as active:
        assert active
        monkeypatch.setattr(settings, "storage_dir", tmp_path / "other")
        with inference_slot() as second:
            assert not second
    monkeypatch.setattr(settings, "storage_dir", original)
    with inference_slot() as active:
        assert active
