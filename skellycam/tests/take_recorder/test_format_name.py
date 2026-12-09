"""T-REC-52 and T-REC-53: the in-file name `skellyspecs` (specs/recorder.md, 6.5 to 6.7, 6.10 and 10 item 14;
ADR-CY2V, ADR-XCX0, skellyspecs ADR-6PNN)."""

import json
from pathlib import Path

from skellycam.tests.take_recorder.rec_api import MEDIA, OLD_FIELD, old_name_take, simple_take


def _bytes(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_t_rec_52_each_file_carries_skellyspecs(tmp_path, runs):
    """T-REC-52 [SFF-702, SFF-742]: the first member of the manifest and of the capture info is `skellyspecs`;
    the first line of each sidecar is `# skellyspecs=video_timing`; no file of the take holds the old name."""
    run = simple_take(tmp_path / "take", runs, frames=5)
    for path, kind in ((run.folder / "recording_manifest.json", "recording_manifest"),
                       (run.folder / "take_info.json", "capture_info")):
        value = json.loads(path.read_bytes())
        assert next(iter(value.items())) == ("skellyspecs", kind), path.name
    sidecars = sorted((run.folder / MEDIA).glob("*.csv"))
    assert len(sidecars) == 2
    for path in sidecars:
        assert path.read_bytes().startswith(b"# skellyspecs=video_timing\n"), path.name
    files = [p for p in run.folder.rglob("*") if p.is_file()]
    assert [p.name for p in files if OLD_FIELD.encode() in p.read_bytes()] == []


def test_t_rec_53_playback_lists_a_take_with_the_old_name_as_a_new_take(tmp_path, runs, monkeypatch):
    """T-REC-53 (10 item 14, 6.10, ADR-XCX0, Q1395): a take whose manifest has `skellyfileformat` gets the list entry
    of a take of the new name, with no other member and no text; the video list and a stream of each give HTTP 409
    with the text "needs the new player"; no request changes a byte of the old take."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from skellycam.api.http.playback.playback_router import NEEDS_NEW_PLAYER, playback_router

    run = old_name_take(tmp_path / "old_name", runs, monkeypatch)
    simple_take(tmp_path / "new_name", runs, frames=3)
    assert json.loads((run.folder / "recording_manifest.json").read_bytes())[OLD_FIELD] == "recording_manifest"
    before = _bytes(run.folder)
    app = FastAPI()
    app.include_router(playback_router, prefix="/skellycam")
    client = TestClient(app)
    params = {"recording_parent_directory": str(tmp_path)}
    listed = client.get("/skellycam/playback/recordings", params=params)
    assert listed.status_code == 200, listed.text
    entries = {entry["name"]: entry for entry in listed.json()}
    assert set(entries) == {"old_name", "new_name"}
    old, new = entries["old_name"], entries["new_name"]
    assert old["needs_new_player"] is True and old["video_count"] == 2
    same = lambda entry: {k: v for k, v in entry.items() if k not in ("name", "path", "total_size_bytes", "created_timestamp", "video_count")}
    assert same(old) == same(new) and set(old) == set(new), (old, new)
    assert "open_error" not in old and "convert" not in listed.text, listed.text
    for name, folder in (("old_name", run.folder), ("new_name", tmp_path / "new_name")):
        videos = client.get(f"/skellycam/playback/{name}/videos", params=params)
        assert videos.status_code == 409 and videos.json()["detail"] == NEEDS_NEW_PLAYER, videos.text
        mkv = sorted((folder / MEDIA).glob("*.mkv"))[0].name
        stream = client.get(f"/skellycam/playback/{name}/videos/{mkv}", params=params)
        assert stream.status_code == 409 and stream.json()["detail"] == NEEDS_NEW_PLAYER, stream.text
    assert _bytes(run.folder) == before, "the open path changes no file of the old take"
