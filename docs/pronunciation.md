# How the Greek is pronounced

`scriptorium/speech/` turns Greek text into sounds: classical Attic, as Athens spoke it about 400 BC. The
app doesn't use this part yet (the Letters tab has its own notes, in `speech/letters.py`). It's the first step towards a voice that reads the texts, which has to be told exactly what to say;
the next is [recording one](voice.md).

To try it, in the project's folder:

    python -m scriptorium.speech "ἄνδρες Ἀθηναῖοι"

    án.dres‿a.tʰɛː.nâi̯.oi̯

The sounds are written in the International Phonetic Alphabet, with a dot between syllables, ‿ where one word runs
into the next, | for a short pause and ‖ for a long one. Under them come the words with a vowel whose length is only
a guess.

## The sounds

They follow W. S. Allen, *Vox Graeca*, the usual reconstruction. `speech/sounds.py` has them all.

| Spelling | Sound | Example |
|---|---|---|
| φ θ χ | p, t, k with a puff of breath: never f, th or ch | θεός `tʰe.ós` |
| ζ | zd, as in *wisdom* | Ζεύς `zděu̯s` |
| γ before γ κ χ ξ, and before μ | ng, as in *sing* | ἄγγελος `áŋ.ɡe.los`, πρᾶγμα `prâːŋ.ma` |
| σ before β γ δ μ | z | κόσμος `kóz.mos` |
| κ before β γ δ | g, also in ἐκ before another word | ἐκ δέ `eɡ dé` |
| ρ | trilled; breathy at the start of a word, and the second of two | ῥήτωρ `r̥ɛ̌ː.tɔːr` |
| the rough breathing | h, also when it leaves its mark on the word before | ἀφ’ οὗ `apʰ‿ûː` |
| η, ω | long and open, as in *bed* and *law* but longer | τύχη `tý.kʰɛː` |
| ει, ου | single long vowels, `eː` and `uː` | εἰμί `eː.mí`, οὐρανός `uː.ra.nós` |
| υ | as in French *tu* | σύν `sýn` |
| αι, οι, αυ, ευ, υι, ηυ | two sounds in one syllable | ναῦς `nâu̯s` |
| ᾳ, ῃ, ῳ | the iota is sounded | χώρᾳ `kʰɔ̌ː.raːi̯` |
| an acute | high on a short vowel, rising through a long one | φίλος `pʰí.los`, νίκη `nǐː.kɛː` |
| a circumflex | up and down again within one long vowel | πρᾶγμα `prâːŋ.ma` |
| a grave | an acute held down | αὐτὸς `au̯.tòs` |
| ν in the article, ἐν and σύν | takes after the next word | τὸν πόλεμον `tòm pó.le.mon` |

### Where scholars differ

These were choices. Each is in one place, so it can be changed, but a recorded voice keeps what it was recorded with.

- **ζ** is `zd`, not `dz`. Both are argued for; `zd` is the more usual for classical Attic.
- **ου** is already `uː`. Early in the fifth century it was still a long closed o.
- **ᾳ ῃ ῳ** keep their iota. It was lost in the centuries after Plato.
- **γμ** is `ŋm`, but **γν** is `ɡn` (γιγνώσκω `ɡiɡ.nɔ̌ːs.kɔː`). There's less to show that the nasal came before ν too.
- **The grave** is a lowered acute. Some think it marks no accent at all.
- **The accent is pitch alone.** No syllable is said louder.
- **Homer and Herodotus** are read as an Athenian would have read them, with their h's, and without the lost w.

## Which vowels are long

Greek spelling doesn't say whether an α, ι or υ is long or short. Spelling and accent together settle about three
words in five. `speech/lengths.py` finds the rest, and says how it knows each one: by heart, from the accent, the
ending, a dictionary, a related word, what words formed like it have, or a guess.

Verse shows how well that works, as the metre says which syllables are long. On four plays it was only tried on when
the lists were finished (Sophocles' *Oedipus at Colonus*, Euripides' *Orestes*, Aristophanes' *Peace*, Aeschylus'
*Persians*), 97 of every 100 lengths agreed with the metre. Some of the others are poetic licence, or a line the scanner
got wrong. In prose, one or two words in a hundred have a vowel that's a guess,
and most guesses are right: an unknown vowel is said short, as most are.

**To put a word right**, write it with its lengths marked (ᾱ long, ᾰ short) in `speech/known_lengths.py`: in
`HEADWORDS` for a word in all its forms, or in `FORMS` for one form. These go before everything else. A test checks
that every word there has all its lengths.
