"""Reading and checking sentences you write yourself (the Production page).

OdyCy (Greek) or LatinCy (Latin) says what each word is and what it goes with, and the
tables of word forms (Morpheus, Whitaker's Words) say every form a word can be. The models
never object to anything: they read a wrong sentence as best they can. So what's wrong is
found here, by rules of the kind a grammar book has: an article and its noun don't agree, a
preposition has a case it never takes, ἐάν has no subjunctive.

A rule only says "mistake" when no form the words can be would make it right, and "check"
when good Greek or Latin does it too, but a slip is likelier. Each was tried on thousands of
real sentences (Smyth's and Allen & Greenough's own examples, Xenophon, Lucian, Caesar,
Sallust and others), and one that objected to too many of them was made milder or left out.
They know Attic and classical prose: Homer, Herodotus and poetry will set them off. Finding
nothing doesn't make a sentence right.

  sentence_reader.py  keeps the model running, and does all this in a thread of its own
  reading.py          the model's answer and the tables' forms, put together as a Sentence (model.py)
  accents.py          fills in the accents a Greek sentence was typed without
  checker.py          runs the rules (rules/; the words they know by heart are in words.py)
  gloss.py            what each word is and does, in words

Standard library only, and no window: ui/production_page.py draws what this finds.
"""
