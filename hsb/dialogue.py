"""In-game lines (대사·소식 문구) kept in data files, keyed by id.

Two files hold text the author edits: data/dialogue.json (this module's slots) and
data/events.json (special events, ids `event.<event>.<field>`). The document for the
writer is generated from both and synced back:

    python -m hsb.dialogue_cli export > dialogue.md      # the writer's document
    python -m hsb.dialogue_cli sync dialogue.md          # write edited lines back to the JSON files
    python -m hsb.dialogue_cli sync dialogue.md --dry    # only show what would change

Document format: markdown tables, one row per line variant. A row is
`| `id` | when | vars | text |`; only the id (first cell) and text (last cell) are read.
Newlines inside a text are written `<br>`. Several variants of one slot are rows
`id#1`, `id#2`, ...; adding a row `id#N` appends a variant (dialogue.json slots only).
"""
from __future__ import annotations

import json
import re
import sys
import zlib
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"
DIALOGUE = DATA / "dialogue.json"
EVENTS = DATA / "events.json"


@lru_cache(maxsize=1)
def _slots() -> dict:
    return json.loads(DIALOGUE.read_text(encoding="utf8"))["slots"]


def reload() -> None:
    _slots.cache_clear()


def variants(slot_id: str) -> list[str]:
    return list(_slots()[slot_id]["text"])


def say(slot_id: str, key: object = None, **names: object) -> str:
    """The line for a slot with {names} filled in (and particles fixed: "{player}가").

    With several variants one is picked from `key` (same key, same variant); without a key
    the filled-in names decide, so the same news always reads the same."""
    texts = _slots()[slot_id]["text"]
    seed = repr(key) if key is not None else repr(sorted(names.items()))
    text = texts[zlib.crc32(seed.encode()) % len(texts)]
    from .events import fill      # events.py imports engine pieces: keep this lazy
    return fill(text, {k: str(v) for k, v in names.items()})


def slot_ids(prefix: str) -> list[str]:
    """Ids starting with `prefix`, in file order (a scene is slots prefix1, prefix2, ...)."""
    return [k for k in _slots() if k.startswith(prefix)]


def speaker(slot_id: str) -> str:
    return _slots()[slot_id].get("speaker", "")


def client_lines() -> dict[str, list[str]]:
    """Slots the Godot client reads itself (bridge cmd "dialogue")."""
    return {k: list(v["text"]) for k, v in _slots().items() if v.get("client")}


# ---------------------------------------------------------------- the writer's document
def _event_rows() -> list[dict]:
    """Event texts as rows of the same shape as dialogue slots."""
    ev = json.loads(EVENTS.read_text(encoding="utf8"))["events"]
    names = {"player": "{player}", "senior": "{senior}", "junior": "{junior}", "rival": "{rival}",
             "school": "{school}"}
    rows = []
    for eid, e in ev.items():
        grp = f"특수 이벤트: {e['title']} ({eid})"
        used = sorted(set(re.findall(r"\{(\w+)\}", json.dumps(e, ensure_ascii=False))) & set(names))
        base = {"group": grp, "vars": used}
        rows.append({**base, "id": f"event.{eid}.title", "when": "결정 카드·소식 제목", "text": [e["title"]]})
        if e.get("omen"):
            rows.append({**base, "id": f"event.{eid}.omen", "when": "전조(소문): 사건 1~4주 전 소식. 여러 개면 그중 하나",
                         "text": e["omen"]})
        rows.append({**base, "id": f"event.{eid}.text", "when": "사건이 터졌을 때 본문. 여러 개면 그중 하나",
                     "text": e["text"]})
        for o in e.get("options", []):
            for f, when in (("label", "선택지 이름"), ("hint", "선택지 아래 작은 설명"), ("result", "선택 뒤 결과 문장")):
                if f in o:
                    rows.append({**base, "id": f"event.{eid}.opt.{o['key']}.{f}",
                                 "when": f"선택지 '{o['key']}': {when}", "text": [o[f]]})
    return rows


def all_rows() -> list[dict]:
    rows = [{"id": k, "group": v["group"], "when": v["when"], "vars": v["vars"], "text": v["text"],
             "note": v.get("note", ""), "wired": v.get("wired", True)} for k, v in _slots().items()]
    return rows + _event_rows()


def _cell(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", "<br>")


def export_markdown() -> str:
    out, group = [], None
    for r in all_rows():
        if r["group"] != group:
            group = r["group"]
            out += ["", f"## {group}", "", "| ID | 언제 나오나 | 쓸 수 있는 변수 | 대사 (여기를 고치세요) |", "|---|---|---|---|"]
        vars_ = " ".join("{" + v + "}" for v in r["vars"]) or "-"
        when = r["when"] + (f" ※{r['note']}" if r.get("note") else "") + ("" if r.get("wired", True) else " (아직 게임 미연결)")
        many = len(r["text"]) > 1
        for i, t in enumerate(r["text"], 1):
            out.append(f"| `{r['id']}{'#' + str(i) if many else ''}` | {_cell(when) if i == 1 else '〃'} | {vars_ if i == 1 else '〃'} | {_cell(t)} |")
    return "\n".join(out).lstrip("\n") + "\n"


# A document exported as markdown escapes punctuation: \[ \< \| ... (cells keep the plain characters)
_UNESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!<>|~])")
_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|(.*)\|\s*$")


def parse_markdown(text: str) -> dict[str, str]:
    """{'id' or 'id#N': text} from every table row of the document."""
    found = {}
    for line in text.splitlines():
        m = _ROW.match(line.strip())
        if not m:
            continue
        cells = re.split(r"(?<!\\)\|", m.group(2))
        t = _UNESCAPE.sub(r"\1", cells[-1].strip()).replace("<br>", "\n")
        found[m.group(1)] = t
    return found


def _format_dialogue(data: dict) -> str:
    def one(k, v):
        return f'  {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False, separators=(", ", ": "))}'
    doc = json.dumps(data["_doc"], ensure_ascii=False, indent=1).replace("\n", "\n ")
    return '{\n "_doc": ' + doc + ',\n "slots": {\n' + ",\n".join(one(k, v) for k, v in data["slots"].items()) + "\n }\n}\n"


def sync(doc_text: str, dry: bool = False) -> list[str]:
    """Write the document's lines into the JSON files. Returns what changed (or was refused)."""
    rows = parse_markdown(doc_text)
    log: list[str] = []
    data = json.loads(DIALOGUE.read_text(encoding="utf8"))
    slots = data["slots"]
    events_src = EVENTS.read_text(encoding="utf8")
    ev_rows = {r["id"]: r for r in _event_rows()}
    new_events = events_src
    for rid, text in rows.items():
        base, _, n = rid.partition("#")
        idx = int(n) - 1 if n.isdigit() else 0
        if base in slots:
            texts = slots[base]["text"]
            if idx < len(texts):
                if texts[idx] != text:
                    log.append(f"~ {rid}: {texts[idx]!r} -> {text!r}")
                    texts[idx] = text
            elif idx == len(texts) and text:
                log.append(f"+ {rid}: {text!r}")
                texts.append(text)
            else:
                log.append(f"! {rid}: variant number skips ahead, ignored")
        elif base in ev_rows:
            old = ev_rows[base]["text"]
            if idx >= len(old):
                log.append(f"! {rid}: new variants of event texts are not supported, edit events.json")
            elif old[idx] != text:
                a, b = json.dumps(old[idx], ensure_ascii=False), json.dumps(text, ensure_ascii=False)
                if new_events.count(a) != 1:
                    log.append(f"! {rid}: the old text is not unique in events.json, edit it there")
                else:
                    new_events = new_events.replace(a, b)
                    log.append(f"~ {rid}: {old[idx]!r} -> {text!r}")
        else:
            log.append(f"! {rid}: unknown id, ignored")
    if not dry:
        DIALOGUE.write_text(_format_dialogue(data), encoding="utf8")
        if new_events != events_src:
            json.loads(new_events)
            EVENTS.write_text(new_events, encoding="utf8")
        reload()
    return log
