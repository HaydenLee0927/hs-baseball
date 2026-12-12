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
eng.set_next_starter(ace.id)                   # or set_pitching_plan(PitchingPlan(...))
report = eng.advance_week()
quiet = eng.auto_advance()                     # skip weeks with no event (자동 진행)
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
| `hsb/game.py` | Full game: pitch counts, the 105-pitch limit, mandatory rest days, steals, errors, double plays, called games, tie-break innings, box score, overuse injuries |
| `hsb/team.py` | Lineup and which pitchers may throw today |
| `hsb/staff.py` | Pitcher roles, the manager's pitching plan (rotation, bullpen order, pitch targets, guidelines) and how the head coach applies it |
| `hsb/competitions.py` | Round-robin schedule, standings, seeded knockout bracket |
| `hsb/calendar.py` | The 52-week school year (March to February) on the 2026 rhythm: two weekend-league halves, five national tournaments (invented names), draft, stove league |
| `hsb/world.py` | Save-file state (`World`) and world creation (4 regions x 7 schools, 12 league games each) |
| `hsb/engine.py` | **Start here if you build a UI.** The weekly loop and the manager's commands |
| `hsb/hooks.py` | Extension points for systems still being designed (see below) |
| `hsb/draft.py` | Fall draft for third-years |
| `hsb/stats.py` | Season totals and league rates |
| `hsb/serialize.py` | Engine objects to dicts/JSON, hiding the constitution unless asked |
| `hsb/batch.py` | Headless balance tools |
| `hsb/rules.py` | Competition rules in one place, each marked VERIFIED or PLACEHOLDER |

## Pitching staff and fatigue

The manager owns pitcher usage (`staff.PitchingPlan`): roles (starter, long,
setup, closer), the starter order, the bullpen order, pitch-count targets, and
two guidelines for the head coach (pull after N runs allowed, ace in weekend
league or not). `set_next_starter()` overrides one game. Schools without a plan
use `staff.auto_plan()`. The engine only enforces the rules: the 105-pitch limit
and rest days. National tournaments play a round every other day, so an ace can
start about every other round.

Fatigue has three layers:

1. Game: the pitch count lowers effectiveness during the game and sets rest days.
2. Cumulative (`fatigue`): training, pitching (more on short rest), and a little
   for up to three bullpen arms who warm up without entering.
3. Arm (`arm_health`): pitching while tired wears it down and raises injury risk.
   A major arm injury lowers the velocity cap for good (`velo_cap_loss`).

Real game time also teaches: outs recorded add a little control and stamina,
plate appearances add a little contact and eye, so giving the No. 2 starter and
the bench weekend-league innings pays off.

Not built yet: stopping the sim at key moments (bases loaded, top of the order)
for the manager's call. The head coach follows the guidelines every time for now.

## Auto training (자동 육성)

Players of the user's school with no assignment of their own are trained by
`policies.AutoCoach`, which follows the head coach's philosophy:
`set_coach_philosophy("velocity" | "control" | "fundamentals" | "strength")`
(구속파, 제구파, 기본기파, 근력파). It sees only the traits in `Player.known_traits`
(scouting fills these; anything unknown counts as average), never trains hard,
and notices fatigue two weeks late. `set_auto(player_id, on)` turns it on or off
per player, and `set_assignment` makes a player manual again.

`set_observation(player_id, hours)` spends weekly coach hours watching one of
your own players (선수 관찰). Every 6 hours reveal one random hidden trait, a
placeholder until the scouting design lands. Observation and scouting share the
10-hour budget, and both cut training.

`batch formula` measures auto training against each player's best manual plan
(the best fixed plan or the fitted coach), as the median share of that growth.
"Matched" is the philosophy that suits the player best, "mismatched" the worst.
For pitchers, the philosophy is blended 50/50 with a balanced plan.

| 300 players | nothing scouted, matched / mismatched | fully scouted, matched / mismatched |
| --- | --- | --- |
| pitchers | 68% / 39% | 84% / 61% |
| hitters | 85% / 35% | 93% / 71% |
| design target | 60-75% | ~85% / 65-70% |

Hitters still come in high with a matched coach. Hitter drills are fairly
interchangeable, so most plans reach similar growth. Hitters now have more
constitution differences (`speed_talent`, `pull_tendency`: spray hitters can
raise contact further, pull hitters power), which split the best hitter plans
more (power first 35%, eye first 34%), but that hasn't been enough yet.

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

Pitchers are scored by wOBA allowed. Hitters are scored in runs per 600 PA:
batting from simulated plate appearances, plus base stealing and defense
(hits and errors saved, weighted by position) using the same formulas as the game sim.

Current results (300 players each, seed 11):

| Pitchers | best for | avg cost (wOBA x1000) |
| --- | --- | --- |
| control first | 25% | 13.8 |
| strength + velocity | 23% | 10.7 |
| pitches first | 21% | 15.8 |
| balanced | 18% | 10.2 |
| velocity first | 9% | 13.9 |
| stuff first | 4% | 19.8 |

| Hitters | best for | avg cost (runs / 600 PA) |
| --- | --- | --- |
| power first | 35% | 10.3 |
| eye first | 34% | 5.9 |
| contact first | 20% | 10.2 |
| balanced | 7% | 11.0 |
| speed first | 2% | 24.3 |
| defense first | 2% | 16.3 |

The best plan depends on the hidden type: big-framed pitchers lean to
strength + velocity, command-talent pitchers to control first, and frame+
hitters to power first while eye-talent hitters go eye first.

Known gaps: speed-first and defense-first plans count now but almost never win,
because a week of fielding is worth about a third of a week of power even at
shortstop. The likely fix is position-aware lineups (a poor glove can't play
SS), which the test can't capture yet. The AI coach is also weaker than the best
fixed plan, so AI schools train worse than a careful human.

## League numbers right now

3 worlds, spring and summer: AVG .271, K% 17.6%, BB% 9.7%, HR/game 0.42,
SB/game 1.0 (72% success), errors/game 1.5 (both teams), runs/game (both teams)
10.4, called games 29%. These are rough targets that still need checking
against real Korean high-school stats.

## Rules status (`hsb/rules.py`)

* VERIFIED: 105 pitches per day max, and rest days of 1/2/3/4 for 46/61/76/91+
  pitches ([OSEN, 2026](https://osen.co.kr/article/G1112765681); the 2017
  table with a 31-pitch threshold is out of date).
* From the design report: 6-month transfer ban, no ban for schools under 30 players.
* PLACEHOLDER: tie-break inning, called-game margins, outcome base rates, steal and error rates.

## Tuning loop

1. Change a number (caps in `player.py`, drill pace in `training.py`, weights in `atbat.py`).
2. `python -m hsb.batch calibrate` and paste the output into `atbat.CENTRE`.
3. `python -m hsb.batch league` to check the stats still look like baseball.
4. `python -m hsb.batch formula` and `--hitters` to check that no strategy dominates.
