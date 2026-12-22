"""Runs the rules on a sentence, and keeps what matters of what they say."""
from __future__ import annotations

from scriptorium.production.model import CHECK, MISTAKE, Finding, Sentence
from scriptorium.production.rules.greek import (adjectives, articles, graves, moods, negatives, positions, prohibitions,
                                                respelled, sounds)
from scriptorium.production.rules.latin import (giving, latin_adjectives, latin_moods, latin_sounds, noli, purposes,
                                                questions, towns)
from scriptorium.production.rules.shared import (absolutes, infinitive_subjects, infinitives, no_verb, objects, persons,
                                                 places, plain_objects, predicates, prepositions, relatives, subjects,
                                                 two_subjects, unknown)


def check(s: Sentence) -> list[Finding]:
    """Everything the rules notice in a sentence, mistakes first."""
    found: list[Finding] = []
    for rule in RULES[s.lang]:
        for f in rule(s):
            same = [x for x in found if set(x.words) == set(f.words) or x.rule == f.rule and x.words and f.words and (
                set(x.words) <= set(f.words) or set(f.words) <= set(x.words))]
            if any(x.level == MISTAKE or f.level == CHECK for x in same):
                continue                # these words have been spoken of already
            found = [x for x in found if x not in same] + [f]
    found.sort(key=lambda f: (f.level != MISTAKE, min(f.words, default=0)))
    s.findings = found
    return found


RULES = {
    "grc": [articles, adjectives, prepositions, subjects, persons, predicates, moods, infinitives, infinitive_subjects,
            objects, plain_objects, two_subjects, absolutes, relatives, positions, negatives, prohibitions, sounds, places,
            no_verb, unknown, respelled, graves],
    "la": [latin_adjectives, prepositions, subjects, persons, predicates, noli, infinitives, infinitive_subjects, giving,
           objects, plain_objects, two_subjects, absolutes, relatives, latin_sounds, latin_moods, purposes, questions, towns,
           places, no_verb, unknown],
}
