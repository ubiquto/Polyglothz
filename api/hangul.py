"""Hangul -> Revised Romanization, enough for the MMS Korean voice.

Meta's mms-tts-kor was trained on uroman output (latin letters), so feeding it
raw Hangul tokenises to nothing. uroman is a Perl tool we cannot install here,
but the syllable-to-letter mapping it applies to Korean is mechanical, so a small
table reproduces it closely enough for the VITS model to pronounce.

No assimilation rules (final consonant + initial consonant merging): the model
was trained per-syllable romanisation too, and adding rules made it worse.
"""

INITIAL = ["g", "kk", "n", "d", "tt", "r", "m", "b", "pp", "s", "ss", "",
           "j", "jj", "ch", "k", "t", "p", "h"]

MEDIAL = ["a", "ae", "ya", "yae", "eo", "e", "yeo", "ye", "o", "wa", "wae",
          "oe", "yo", "u", "wo", "we", "wi", "yu", "eu", "ui", "i"]

FINAL = ["", "k", "k", "k", "n", "n", "n", "t", "l", "k", "m", "p", "l",
         "l", "p", "l", "m", "p", "p", "t", "t", "ng", "t", "t", "k", "t",
         "p", "t"]

S_BASE = 0xAC00
S_LAST = 0xD7A3


def romanize(text):
    """Return a latin approximation of Korean text; other scripts pass through."""
    out = []
    for char in text:
        code = ord(char)
        if S_BASE <= code <= S_LAST:
            index = code - S_BASE
            initial = index // 588
            medial = (index % 588) // 28
            final = index % 28
            out.append(INITIAL[initial] + MEDIAL[medial] + FINAL[final])
        else:
            out.append(char)
    return "".join(out)
