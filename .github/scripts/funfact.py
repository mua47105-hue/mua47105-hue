#!/usr/bin/env python3
"""
TSK · DAILY FUN FACT BOT
Picks one verified dev/tech fun fact per day (deterministic by day-of-year)
and rewrites the FUN FACT section of the profile README. Runs on GitHub
Actions daily. Facts are real, famous, and sourceable.
"""

import datetime
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
README = REPO_ROOT / "README.md"

START = "<!--STARTS_HERE_FUN_FACT-->"
END = "<!--ENDS_HERE_FUN_FACT-->"

FACTS = [
    "The first computer bug was an actual moth \u2014 taped into the Harvard Mark II logbook in 1947.",
    "Python is named after Monty Python's Flying Circus, not the snake.",
    "The first message ever sent on ARPANET was 'LO' \u2014 the system crashed while typing 'LOGIN'. (1969)",
    "The first computer mouse, built in 1964, was carved out of wood.",
    "Brendan Eich wrote the first version of JavaScript in just 10 days, in 1995.",
    "Ada Lovelace wrote the first computer program in the 1840s \u2014 a century before computers existed.",
    "The word 'robot' comes from the Czech 'robota', meaning forced labor.",
    "There are more possible chess games than atoms in the observable universe.",
    "Linus Torvalds announced Linux in 1991 as 'just a hobby, won't be big and professional like gnu'.",
    "The first domain ever registered was symbolics.com, on March 15, 1985.",
    "The QWERTY layout was designed in the 1870s to keep mechanical typewriter keys from jamming.",
    "'Spam' as junk mail comes from the 1970 Monty Python sketch where the word is chanted endlessly.",
    "'Booting' a computer comes from the phrase 'pulling yourself up by your bootstraps'.",
    "The Apollo Guidance Computer that landed humans on the Moon had about 4 KB of RAM.",
    "Ray Tomlinson picked the @ symbol for email in 1971 because it was the least-used key on the keyboard.",
    "Android Inc. was a startup Google bought in 2005 \u2014 two years before the first Android phone shipped.",
    "The IBM 3380 hard drive (1980) stored 1 GB, weighed about 550 pounds, and leased for ~$40,000 a year.",
    "The first webcam watched a coffee pot at Cambridge University, starting in 1993.",
    "The GIF was invented at CompuServe in 1987.",
    "Microsoft invested $150 million in Apple in 1997 \u2014 keeping its rival alive.",
    "The first 'hello, world' program was written by Brian Kernighan in the early 1970s.",
    "Bluetooth is named after Harald Bluetooth, a 10th-century Danish king.",
    "In 1999 NASA lost the $125M Mars Climate Orbiter because one team used metric units and another used imperial.",
    "IBM's RAMAC (1956), the first hard drive, stored 5 MB and weighed about a ton.",
    "The Year 2038 problem will break 32-bit Unix clocks on January 19, 2038.",
    "Space Invaders speeds up as you clear aliens because the 1978 hardware had fewer sprites to draw \u2014 the designers kept the effect.",
    "Windows 1.0 shipped in 1985 on two floppy disks.",
    "The first YouTube video, 'Me at the zoo', is 19 seconds long.",
    "Wi-Fi doesn't officially stand for anything \u2014 it was coined by a branding agency in 1999.",
    "The C programming language was created in 1972 to build the UNIX operating system.",
    "The first tweet ever was 'just setting up my twttr' (2006).",
    "The Chrome offline dinosaur game was built in 2014 as a playful error page for no-internet.",
    "The name 'C++' is a programmer joke: it means 'C, incremented'.",
    "The Linux penguin is named Tux \u2014 short for (T)orvalds (U)niX.",
    "GitHub launched in April 2008, built on Ruby on Rails.",
]


def main():
    text = README.read_text(encoding="utf-8")
    if START not in text or END not in text:
        print("fun-fact markers missing from README \u2014 nothing to do")
        return
    day = datetime.datetime.utcnow().timetuple().tm_yday
    fact = FACTS[day % len(FACTS)]
    new_block = "%s\n<i>\u275D%s\u275E</i>\n%s" % (START, fact, END)
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    updated = head + new_block + tail
    if updated == text:
        print("fact unchanged \u2014 skipping commit")
        return
    README.write_text(updated, encoding="utf-8")
    print("fun fact updated:", fact)

    subprocess.run(["git", "config", "user.name", "TSK Fact Bot"], cwd=REPO_ROOT, check=True,
                   capture_output=True)
    subprocess.run(["git", "config", "user.email", "actions@github.com"], cwd=REPO_ROOT, check=True,
                   capture_output=True)
    subprocess.run(["git", "add", "README.md"], cwd=REPO_ROOT, check=True, capture_output=True)
    diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=REPO_ROOT, capture_output=True)
    if diff.returncode != 0:
        subprocess.run(["git", "commit", "-m", "\uD83D\uDCA1 fun fact refresh (daily, auto)"], cwd=REPO_ROOT,
                       check=True, capture_output=True)
        subprocess.run(["git", "push"], cwd=REPO_ROOT, check=True, capture_output=True)
        print("committed + pushed")


if __name__ == "__main__":
    main()
