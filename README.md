# hs-baseball: simulation engine (prototype)

The Python engine for an original high-school baseball manager game. You run one
school in a fictional world built on Korean high-school baseball rules: weekly
training, weekend league, national tournaments, the draft, graduation, repeat.

The engine has no UI. A web/Electron or Godot client can drive it later through
one object, `Engine`, and get plain JSON back.

Python 3.11+ and only the standard library. `pytest` is the only dev dependency.

## Quick start

```bash
python -m hsb.batch seasons --years 3     # simulate 3 school years, print champions and your school
python -m hsb.batch formula               # training-formula test, pitchers
python -m hsb.batch formula --hitters     # same for position players
python -m hsb.batch league --seeds 5      # league stat sanity check
python -m pytest                          # tests (pip install pytest)
```

Driving it from code (this is what a UI would do):

```python
from hsb import Engine, Assignment
from hsb.serialize import to_data

eng = Engine.new(seed=42)                      # same seed, same world (no rerolls)
eng.set_team_plan("contact")                   # default drill for the whole team
ace = max(eng.world.user_team.roster, key=lambda p: p.velocity)
eng.set_assignment(ace.id, Assignment("pitch", "hard", pitch="slider"))
eng.set_scouting_hours(3)                      # out of 10 coach hours a week
report = eng.advance_week()
print(to_data(report))                         # JSON-ready dict for the UI
eng.save("saves/slot.bin")                     # ironman: one slot, saved every week
```

## Code tour

Read the files in this order. Each one starts with a docstring explaining it.

| File | What it does |
| --- | --- |
| `hsb/constitution.py` | Hidden growth traits (성장 체질): growth type, final height, frame, spin tendency (supinator vs pronator), command and eye talent, durability, potential |
| `hsb/player.py` | Player ratings and body. Every rating has a cap computed from body + constitution. Starting pitch repertoire depends on spin tendency |
| `hsb/training.py` | Drills, intensity (light/normal/hard), gains that slow near the cap, body growth, training injuries, which pitch to learn next |
| `hsb/policies.py` | Who picks each player's weekly drill: `FixedRotation` (a formula) and `AdaptiveCoach` (the AI coach) |
| `hsb/atbat.py` | One plate appearance: pitcher profile vs batter, pitching approach, outcome |
| `hsb/game.py` | Full game: pitch counts, the 105-pitch limit, mandatory rest days, called games, tie-break innings, box score, overuse injuries |
| `hsb/team.py` | Lineup and which pitchers may throw today |
| `hsb/competitions.py` | Round-robin schedule, standings, seeded knockout bracket |
| `hsb/calendar.py` | The 52-week school year (March to February) and the invented tournament names |
| `hsb/world.py` | Save-file state (`World`) and world creation (4 regions x 8 schools) |
| `hsb/engine.py` | **Start here if you build a UI.** The weekly loop and the manager's commands |
| `hsb/hooks.py` | Extension points for systems still being designed (see below) |
| `hsb/draft.py` | Fall draft for third-years |
| `hsb/stats.py` | Season totals and league rates |
| `hsb/serialize.py` | Engine objects to dicts/JSON, hiding the constitution unless asked |
| `hsb/batch.py` | Headless balance tools |
| `hsb/rules.py` | Competition rules in one place, each marked VERIFIED or PLACEHOLDER |

## The weekly loop

`Engine.advance_week()` does, in order:

1. Training and growth for every player at every school. Your players use your
   assignments; AI schools use `AdaptiveCoach`. Scouting hours come out of the
   same 10-hour coach budget, so they lower your training that week.
2. The calendar event: weekend league round, national tournament, draft,
   transfer window, recruit commitments, or graduation.
3. Special events hook.
4. Weekly recovery.
5. Date moves forward. After week 51: reputation update, pro seasons for drafted
   graduates, everyone moves up a grade, freshmen arrive.

## Hooks for the systems still in design

All in `hsb/hooks.py`. Each has a working default so the season runs today.
Replace one by passing your own object in `Hooks(...)`.

| Hook | Default now | Meant for |
| --- | --- | --- |
| `recruits` | legend seeds, alumni return (sibling 1-3 years later, son 25+ years later), then random fill | legend recruits, map-based recruiting |
| `scouting` | ratings as ranges that narrow with more looks, plus trait hints; `scout_week` does nothing yet | the scouting notebook on the map |
| `opponent_ai` | reads your lineup: careful vs power lineups, attack weak ones | smarter opponents |
| `transfers` | nobody moves; `move_player()` already applies the 6-month ban and the under-30-player exception | the fall stove league |
| `events` | none | discipline, slumps, school events |
| `pro_career` | one rough stat line per pro year | graduate tracking |

`hsb/legends.py` has three invented example legend seeds only to exercise the hook.

## Training formula test

This is the main balance tool. It takes N random players, raises a copy of each
under every fixed strategy for three years (same luck for each copy), and scores
them by wOBA against fixed opponents. It reports:

* how often each fixed strategy was the best for a player,
* the average cost of always using one strategy (wOBA points x1000),
* the best strategy by hidden type (spin tendency, frame, command talent),
* a verdict: **FORMULA RISK** if one strategy is best for over half the players
  or costs under 5 points on average.

First results (300 players each, seed 11):

| Pitchers | best for | avg cost |
| --- | --- | --- |
| control first | 36% | 11.1 |
| pitches first | 34% | 13.1 |
| balanced | 15% | 13.8 |
| stuff first | 9% | 18.6 |
| velocity first | 6% | 19.5 |
| strength + velocity | 1% | 29.6 |

| Hitters | best for | avg cost |
| --- | --- | --- |
| eye first | 49% | 7.6 |
| power first | 36% | 13.5 |
| contact first | 13% | 19.5 |
| balanced | 2% | 20.7 |
| speed first | 0% | 39.0 |

Known gaps: velocity-heavy plans still win too rarely, eye-first is close to a
formula for hitters, and speed/fielding have no value in this test because it
only counts plate appearances (no base running or defense yet). The AI coach is
also weaker than the best fixed plan, so AI schools train worse than a careful human.

## League numbers right now

3 worlds, spring and summer: AVG .284, K% 17.0%, BB% 9.9%, HR/game 0.41,
runs/game (both teams) 9.8, called games 21%. These are rough targets that still
need checking against real Korean high-school stats.

## Rules status (`hsb/rules.py`)

* VERIFIED: 105 pitches per day max, and rest days of 1/2/3/4 for 31/46/61/76+
  pitches ([Nocut News, 2017](https://nocutnews.co.kr/news/4818007)).
* From the design report: 6-month transfer ban, no ban for schools under 30 players.
* PLACEHOLDER: tie-break inning, called-game margins, outcome base rates.

## Tuning loop

1. Change a number (caps in `player.py`, drill pace in `training.py`, weights in `atbat.py`).
2. `python -m hsb.batch calibrate` and paste the output into `atbat.CENTRE`.
3. `python -m hsb.batch league` to check the stats still look like baseball.
4. `python -m hsb.batch formula` and `--hitters` to check that no strategy dominates.
