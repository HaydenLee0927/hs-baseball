"""Turn engine objects into plain dicts/lists for JSON (UI, save files, logs).

The UI never needs engine classes: it gets data from to_data() and sends
commands through Engine methods. Hidden constitution traits are left out
unless reveal_hidden=True (debug views, batch analysis).
"""
from __future__ import annotations

import dataclasses
import json
from typing import Any

from .player import Player
from .team import Team


def to_data(obj: Any, reveal_hidden: bool = False) -> Any:
    if isinstance(obj, Team):
        return {"id": obj.id, "name": obj.name, "region": obj.region,
                "reputation": round(obj.reputation, 3), "is_user": obj.is_user}
    if isinstance(obj, Player):
        d = {f.name: to_data(getattr(obj, f.name), reveal_hidden)
             for f in dataclasses.fields(obj) if f.name != "con" or reveal_hidden}
        d["is_pitcher"] = obj.is_pitcher
        if reveal_hidden:
            d["caps"] = {"velocity": obj.velocity_cap(), "control": obj.control_cap(),
                         "power": obj.power_cap()}
        return d
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        d = {f.name: to_data(getattr(obj, f.name), reveal_hidden) for f in dataclasses.fields(obj)}
        for prop in ("winner_id",):
            if hasattr(obj, prop):
                d[prop] = getattr(obj, prop)
        return d
    if isinstance(obj, dict):
        return {str(k): to_data(v, reveal_hidden) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_data(v, reveal_hidden) for v in obj]
    if isinstance(obj, float):
        return round(obj, 3)
    return obj


def to_json(obj: Any, reveal_hidden: bool = False, **kwargs) -> str:
    return json.dumps(to_data(obj, reveal_hidden), ensure_ascii=False, **kwargs)
