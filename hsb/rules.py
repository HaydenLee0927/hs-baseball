"""Competition rules, kept in one place so they are easy to check and change.

Values marked VERIFIED come from a news source. Values marked PLACEHOLDER
are guesses that still need checking against the current KBSA rulebook.
"""
from __future__ import annotations

# ---------------------------------------------------------------- pitching
# VERIFIED: high-school pitchers may throw at most 105 pitches in a day
# (KBSA, announced July 2017, in force from 2018).
# Source: https://nocutnews.co.kr/news/4818007
PITCH_LIMIT_PER_DAY = 105

# VERIFIED: mandatory rest days by pitches thrown in a day, current table
# (OSEN 2026-03-23 https://osen.co.kr/article/G1112765681, SPOTV News 2025-08-23).
# Up to 45: none, 46-60: 1, 61-75: 2, 76-90: 3, 91-105: 4. The 2017 table
# (31+ -> 1 day ... 76+ -> 4 days) is out of date.
# Read as: "threw at least N pitches -> must rest D days".
REST_DAYS_BY_PITCHES: tuple[tuple[int, int], ...] = (
    (91, 4),
    (76, 3),
    (61, 2),
    (46, 1),
)


def required_rest_days(pitches: int) -> int:
    """Days a pitcher must sit out after throwing `pitches` in one day."""
    for threshold, days in REST_DAYS_BY_PITCHES:
        if pitches >= threshold:
            return days
    return 0


# ---------------------------------------------------------------- game length
REGULATION_INNINGS = 9

# Tie-break (승부치기) right after the 9th: extra innings start with runners
# on 1st and 2nd. Reported for 2026 tournaments by unofficial sources;
# PLACEHOLDER until the KBSA rulebook confirms it.
TIEBREAK_FROM_INNING = 10

# Safety cap so a simulated game can never loop forever.
HARD_INNING_CAP = 20

# PLACEHOLDER: called-game (콜드게임) margins: (after inning, run lead).
MERCY_RULES: tuple[tuple[int, int], ...] = (
    (5, 10),
    (7, 7),
)

# ---------------------------------------------------------------- transfers
# From the design report: a transfer without a special reason sits out
# 6 months. Transfers to a school with fewer than 30 registered players
# (or a newly founded team) are not restricted.
# The real line is 30, but this world's rosters are smaller (about 21-30 in
# the fall; real powerhouses carry 40+), so the game draws it at 25 to keep
# the real split: small schools take transfers at once, powerhouses wait.
TRANSFER_BAN_WEEKS = 26
SMALL_ROSTER_EXCEPTION = 25

# ---------------------------------------------------------------- school
GRADES = (1, 2, 3)
