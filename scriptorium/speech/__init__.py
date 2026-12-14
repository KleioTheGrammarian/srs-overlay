"""How the texts sounded: Greek as it was spoken in Athens about 400 BC.

  sounds.py        spelling into sounds: consonants, vowels, syllables, the pitch accent, words run together
  lengths.py       whether each α, ι and υ is long or short, which the spelling doesn't show
  endings.py       the lengths in a word's ending, from its parse
  known_lengths.py the commonest words' lengths, by heart, and those of headwords' endings
  spelling.py      comparing a form with its headword, letter by letter

Standard library only, and no window. Nothing here makes a sound yet: this is what a voice needs to be told.
docs/pronunciation.md says what was chosen and why. From a terminal: python -m scriptorium.speech "ἄνδρες Ἀθηναῖοι"
"""
