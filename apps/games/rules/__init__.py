"""Game rules modules. Each module exposes: ID, TITLE, BLURB, SEATS (min, max), SEAT_NAMES, LEVELS,
new(nseats, rng), turn(state), result(state), view(state, seat), act(state, seat, action) and
bot(state, seat, level, rng), and optionally waiting(state) -> seats that must act now
(for simultaneous choices). State is plain JSON so rooms survive a restart. To add a game, write a
module and list it here."""
from . import (amjong, conquestwa, trivia, tilerummy, go, kenken, nonogram, crossword, mancala, dominoes, mahjong, riichi, amjong, mjsolitaire, conquest, hiddenarmies, islandbuilders, backgammon, lettergrid, checkers, chess, fourinarow, cribbage, farkle, gin, hearts, liars, wordtiles,
               spades, sudoku, lastcard, fiveletters, fivedice)

# lobby order within each category
GAMES = {m.ID: m for m in (checkers, chess, go, fourinarow, mancala, backgammon, conquest, conquestwa, hiddenarmies, islandbuilders, mahjong, riichi, amjong, mjsolitaire, dominoes, tilerummy, cribbage, hearts, spades, gin, lastcard,
                           fivedice, farkle, liars, wordtiles, lettergrid, fiveletters, trivia, crossword, sudoku, kenken, nonogram)}
