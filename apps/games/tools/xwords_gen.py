#!/usr/bin/env python3
"""Make data/xwords.txt, the word list crosswords are built from: common English words (wordfreq's frequency
lists) that are also in the ENABLE word list, 3 to 10 letters, most common first. Workbench only:
pip install wordfreq. Clues come later, on the Pi, from the library's Wiktionary (rules/crossword.py), which
also drops any word Wiktionary marks offensive or vulgar."""
import os, re
from wordfreq import top_n_list, zipf_frequency
HERE = os.path.dirname(os.path.abspath(__file__))
enable = set(w.strip() for w in open(os.path.join(HERE, "..", "data", "words.txt")))
BLOCK = set("fuck fucked fucker fucking shit shitty cunt bitch bitches bastard dick dicks cock cocks pussy whore slut piss pissed twat wank tits boob boobs porn porno sex sexy nazi rape raped rapist".split())
out, seen = [], set()
for w in top_n_list("en", 40000):
    if not re.fullmatch(r"[a-z]{3,10}", w) or w in seen or w not in enable or w in BLOCK:
        continue
    seen.add(w)
    out.append("%s\t%.2f" % (w, zipf_frequency(w, "en")))
open(os.path.join(HERE, "..", "data", "xwords.txt"), "w").write("\n".join(out) + "\n")
print(len(out), "words")
