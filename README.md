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
| `hsb/world.py` | Save-file state (`World`) and world creation (102 schools in 4 regions, 14 weekend-league groups of 6-8, the real 2026 count) |
| `hsb/engine.py` | **Start here if you build a UI.** The weekly loop and the manager's commands |
| `hsb/hooks.py` | Extension points for systems still being designed (see below) |
| `hsb/events.py` | Special events (특수 이벤트): triggers from team state, omens, the manager's choices and their delayed effects. All wording and numbers are in `hsb/data/events.json` |
| `hsb/career.py` | The manager's career: contract, yearly review (재계약 평가), firing, job offers and moving schools |
| `hsb/transfers.py` | The fall transfer market (스토브리그): players' wish to move, powerhouses calling, the manager's talks and promises, the 6-month ban |
| `hsb/draft.py` | The national fall draft: 110 picks (high school, college, early, returnees) and the college route for undrafted graduates |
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
notices fatigue two weeks late, and re-plans a hitter's focus only every 4 weeks. `set_auto(player_id, on)` turns it on or off
per player, and `set_assignment` makes a player manual again.

`set_observation(player_id, hours)` spends weekly coach hours watching one of
your own players (선수 관찰). Every 6 hours reveal one random hidden trait, a
placeholder until the scouting design lands. Observation and scouting share the
10-hour budget, and both cut training.

`batch formula` measures auto training against each player's best manual plan
(the best fixed plan or the fitted coach), as the median share of that growth.
"Matched" is the philosophy that suits the player best, "mismatched" the worst.
The philosophy is blended with a balanced plan (`policies.PHILOSOPHY_SHARE`:
15% philosophy for pitchers, 28% for hitters) so a mismatched coach doesn't ruin a player.

| 300 players | nothing scouted, matched / mismatched | fully scouted, matched / mismatched |
| --- | --- | --- |
| pitchers | 63% / 48% | 80% / 65% |
| hitters | 75% / 49% | 94% / 85% |
| design target | 60-75% (hitters 75-80%) / ~50% | ~85% / 65-70% |

Fully scouted hitters still come in high (94% / 85%), even with the 4-week plan. Once a hitter's caps are
known, auto training's "work on what has the most room" rule is already close
to the best plan. Hitter traits now move caps more: `eye_talent`, `speed_talent`,
and `pull_tendency` (spray hitters can raise contact further, pull hitters power).

## The weekly loop

`Engine.advance_week()` does, in order:

1. Training and growth for every player at every school. Your players use your
   assignments; AI schools use `AdaptiveCoach`. Scouting hours come out of the
   same 10-hour coach budget, so they lower your training that week.
2. The calendar event: weekend league round, national tournament, draft,
   transfer window, recruit commitments, or graduation.
3. Special events hook (open decisions from last week take their default first),
   then the manager's career (`hsb/career.py`): the contract review, a firing, job offers.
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
| `transfers` | `TransferMarket` (see below); `NoTransfers` turns it off | the fall stove league |
| `events` | `SeasonEvents` (see below) | more events: add them to `data/events.json` |
| `pro_career` | one rough stat line per pro year | graduate tracking |

## Rosters and the draft, at the real scale

Rosters follow the real spread (2026: 4,137 players on 104 teams, powerhouses
50-70, regional strong schools 30-40, a fifth under 28): `team.class_size`
gives a school about 7 players a grade when weak, 12 on average and 21 at the
top, about 40% of them pitchers.

The draft (`hsb/draft.py`) is the 2027 KBO draft's shape: 110 picks (10 clubs x
11 rounds); 87 high-schoolers, 22 college players (4 early) and 1 other from
1,280 applicants. The world has all 102 weekend-league schools, so the board is
made of this world's own seniors and college players (a few returnees are
added as names only). 70% of seniors apply. Undrafted applicants play in
college at 45% and come back to the draft after two (early, 12%) or four
years. Pitchers get a pro-value premium so that about 62 of 110 picks are
arms. Seeds 1-3, years 5-6: 84 high school, 23 college, 2.5 early, 0.3 other,
63 pitchers.

## Transfer market (스토브리그)

`hsb/transfers.py` runs the seven stove-league weeks after the draft. The manager
is on both sides of one system:

- **Keep**: powerhouses call 1st/2nd-years who would start for them, unhappy
  ones first. The news says who was called; two weeks later he and his family
  decide. Interviewing him (3 h) shows his values and who called; promises
  (내년 주전 보장, 개인 지도 1 h/week, 학업 지원) bind at once, through the same
  obligations as recruiting promises.
- **Recruit**: players elsewhere who want out show up as rumors (more with a
  better tip network). Watching one (2 h) narrows his rating ranges; an
  interview with an offer (3 h, up to two promises) starts his two-week clock.

Each player's wish to move (`desire`) comes from "years left x chance to
start x the school's exposure": blocked at his position next year (graduates
leave holes), a good player at a weak school, the draft year coming, low
morale, broken promises, plus a yearly family factor. The manager only sees
his own players' wish as a range that always holds the true value and
narrows with talks. A decision compares every school, his own included, by
his values (출전 기회 / 명문 / 고향 / 지도자 신뢰 / 학업), so the same offer
does not work on everyone, and other schools bid too.

The ban: 26 weeks unless the new school has fewer than
`rules.SMALL_ROSTER_EXCEPTION` players. Moving in the first window week costs
about 4 weeks of next season, in the last about 10, and players count that.
Talks share the weekly 10 coach hours with training and scouting
(`Engine.set_transfer_actions`). In the 102-school world, no user actions:
about 16 transfers a year nationally and about 0.8 calls a year for one of
the user's players (the starting school is small, so few of its players would
start at a powerhouse). When an unhappy player is called, ignoring it loses
him about 5 times in 6; a promise that fits his values keeps him.

## Special events (특수 이벤트)

`hsb/events.py` runs the nine events of the design report for the user's school:
최저학력 미달, 혹사·부상, 팀 내 괴롭힘, 팀 징계·재심, 회계 밖 찬조금, 거액 후원자,
해외 직행 제의, 진로 갈등. (선수 빼가기 is now the transfer market above.) Plus follow-ups that only other events start
(후원자의 부탁, 폭로, 감사 적발, 특혜 논란, 부상, 해임).

- An event starts from team state, not dice: discipline (기강), support of school /
  alumni / parents (지지도), each player's character (인성) and grades, fatigue and
  arm health, tournament results, the draft board. Discipline drops with hard
  training, a couple of low-character seniors, and losing.
- Every event shows an omen first (news), then fires 1-4 weeks later only if the
  state still holds, so resting a tired arm in time stops the injury event.
- A big event is a decision: an `Event(kind="decision")` whose data lists the options.
  Answer with `engine.choose_event(id, option)` (bridge: `choose`). Unanswered by the
  next week, the event's `default` is taken. At most one big event per 4 weeks.
- Choices come back later: covering up bullying leaves a weekly exposure risk and a
  60% chance it comes out when he is drafted (pick withdrawn, school support
  collapses). Taking off-book money can end in an audit and instant dismissal. A
  support group at 10 or below dismisses the manager mid-season only in a year with
  a serious incident (`incident` >= `serious_incident` in events.json: the cover-up
  coming out, the audit, the favoritism scandal); otherwise the principal only warns
  (school support 25 or below) and it counts at the contract review (see below).
- `engine.set_event_options(bullying=False)` (bridge: `event_config`) turns the
  bullying event off.
- All text, thresholds and effects are data. Each option's `effects` is a list of
  ops (`suspend`, `support`, `risk`, `ban_nationals`, ...; full list in `EFFECTS`).
  Names go in as `{player}`, `{senior}`, `{junior}`, `{rival}`, `{school}`, and the
  particle after a name is fixed for you (`{player}가` gives 김민준이 / 박지호가).

Seeds 1-8, three years each, the manager never answering: about 8 decisions a year
(arm trouble 2.8, grades 2, off-book money 1, team discipline 0.8,
bullying about once every two years; donors, overseas offers and draft dilemmas
only show up for strong schools).

`hsb/legends.py` has three invented example legend seeds only to exercise the hook.

## The manager's career (재계약 평가 · 해임 · 이직)

`hsb/career.py` (`engine.career`), from the design confirmed on Dec 12:

- The manager is on a 1-3 year contract. The first one comes with the job offer
  (powerhouse 1 year, steady/fallen 2, new/rural 3); later offers give strong schools
  1 year, middling 2, weak 3.
- Week 50 is the review (재계약 평가). The score out of 100: results against what the
  school expects (40; the expectation is half its name, half its squad's national
  rank, so a fallen powerhouse with a thin roster is not held to its old standard),
  graduates drafted or going to college (15), incidents (15, minus each incident's
  weight from events.json), and support of school, alumni and parents (30). In the
  contract's last year the principal renews if the contract's average is 60 or more
  (3 years at 80+, 2 at 70+, else 1).
- Firing during the season only follows a serious incident (events.py). A refused
  renewal or a firing brings 2-3 job offers (2, and weaker schools, after a scandal)
  around what the manager's record is worth. `engine.take_offer(i)` moves him: the
  new school becomes the user's team, the old one goes back to an AI coach, plans,
  promises and watched players stay behind, scouting knowledge comes along, the club
  (discipline, support) starts fresh. Unanswered for a week, the first offer is taken.
  It is never game over; `engine.retire()` ends the career only when the user asks.
- `python -m hsb.batch careers` runs managers who leave everything on auto: mean
  review 63 (sd 8), a third of years under 60, renewed about 2 times in 3.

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
| control first | 26% | 13.3 |
| pitches first | 22% | 16.1 |
| strength + velocity | 22% | 10.8 |
| balanced | 16% | 10.8 |
| velocity first | 10% | 13.7 |
| stuff first | 3% | 20.8 |

| Hitters | best for | avg cost (runs / 600 PA) |
| --- | --- | --- |
| power first | 43% | 9.5 |
| eye first | 28% | 7.4 |
| contact first | 15% | 12.7 |
| balanced | 9% | 11.5 |
| speed first | 3% | 26.4 |
| defense first | 1% | 17.7 |

The best plan depends on the hidden type: big-framed pitchers lean to
strength + velocity, command-talent pitchers to control first, and frame+
hitters to power first while eye-talent hitters go eye first.

Known gaps: speed-first and defense-first plans count now but almost never win,
because a week of fielding is worth about a third of a week of power even at
shortstop. The likely fix is position-aware lineups (a poor glove can't play
SS), which the test can't capture yet. The AI coach is also weaker than the best
fixed plan, so AI schools train worse than a careful human.

## League numbers right now

8 worlds, spring and summer (after re-measuring `CENTRE` for the 102-school
world and setting the single rate to .166): AVG .273, K% 17.5%, BB% 10.4%,
HR/game 0.44, SB/game 1.0 (71% success), errors/game 1.4 (both teams), runs/game
(both teams) 10.6, called games 31%. These are rough targets that still need checking
against real Korean high-school stats.

## Rules status (`hsb/rules.py`)

* VERIFIED: 105 pitches per day max, and rest days of 1/2/3/4 for 46/61/76/91+
  pitches ([OSEN, 2026](https://osen.co.kr/article/G1112765681); the 2017
  table with a 31-pitch threshold is out of date).
* 6-month transfer ban, no ban for schools under 30 players (still in force in
  fall 2026 per 오마이스타 2026-11-17; namu.wiki says the exception ended in 2023).
* VERIFIED: 2027 KBO draft 110 picks: 87 high school, 22 college (4 early), 1 other
  (마이데일리 2026-09-21); 1,280 applicants (엑스포츠뉴스 2026-09-22).
* PLACEHOLDER: tie-break inning, called-game margins, outcome base rates, steal and error rates.

## Tuning loop

1. Change a number (caps in `player.py`, drill pace in `training.py`, weights in `atbat.py`).
2. `python -m hsb.batch calibrate` and paste the output into `atbat.CENTRE`.
3. `python -m hsb.batch league` to check the stats still look like baseball.
4. `python -m hsb.batch formula` and `--hitters` to check that no strategy dominates.
