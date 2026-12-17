"""In-game lines: slots in data/dialogue.json, the writer's document and syncing it back."""
import shutil

import pytest

from hsb import dialogue


@pytest.fixture
def data(tmp_path, monkeypatch):
    """Work on copies so a sync test never touches the real data files."""
    for name in ("dialogue.json", "events.json"):
        shutil.copy(dialogue.DATA / name, tmp_path / name)
    monkeypatch.setattr(dialogue, "DIALOGUE", tmp_path / "dialogue.json")
    monkeypatch.setattr(dialogue, "EVENTS", tmp_path / "events.json")
    dialogue.reload()
    yield tmp_path
    dialogue.reload()


def test_say_fills_names_and_particles():
    assert dialogue.say("news.draft", player="김민준", round=1, pick=3) == "김민준 신인 드래프트 1라운드 지명 (전체 3순위)"
    assert "투수가" in dialogue.say("scout.rumor.region", region="영남권", desc="우완 투수")


def test_document_roundtrip_changes_nothing(data):
    assert dialogue.sync(dialogue.export_markdown(), dry=True) == []


def test_sync_edits_dialogue_and_events(data):
    doc = dialogue.export_markdown()
    doc = doc.replace("| 졸업식, 프로 지명이 없고", "| 졸업식, 프로 지명이 없고")  # row text untouched
    doc = doc.replace("아쉽지만 후회는 없습니다.", "후회는 없습니다. 정말로.")
    doc = doc.replace("| 선수단 |", "| 우리 선수들 |")
    old_event = dialogue._event_rows()[1]["text"][0]
    assert old_event in doc
    doc = doc.replace(old_event, "새 제목")
    log = dialogue.sync(doc)
    assert len(log) == 3, log
    assert "후회는 없습니다. 정말로." in dialogue.variants("ceremony.draft.undrafted")
    assert dialogue.variants("tip.roster.title") == ["우리 선수들"]
    assert "새 제목" in (data / "events.json").read_text(encoding="utf8")


def test_sync_appends_variant_and_ignores_unknown(data):
    doc = dialogue.export_markdown()
    row = "| `ceremony.draft.first_round#3` | 〃 | 〃 | 새 반응! |\n"
    doc += row + "| `no.such.id` | x | x | y |\n"
    log = dialogue.sync(doc)
    assert dialogue.variants("ceremony.draft.first_round")[-1] == "새 반응!"
    assert any(l.startswith("! no.such.id") for l in log)


def test_multiline_text_survives(data):
    doc = dialogue.export_markdown()
    assert "<br>" in doc            # tips have two-line bodies
    assert dialogue.sync(doc, dry=True) == []


def test_markdown_escapes_from_an_exported_doc_are_undone(data):
    doc = dialogue.export_markdown().replace("[제보]", "\\[제보\\]").replace("<br>", "\\<br>")
    assert dialogue.sync(doc, dry=True) == []
