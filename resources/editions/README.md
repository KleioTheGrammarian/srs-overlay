# The printed editions

`printed.tsv` says which printed book each text of the collections was made from: its title, volume, editors, place,
publisher, year, series and a link to a scan. Saved quotes are exported with it, so that a paper can name its edition.

It's made by `maintenance/list_editions.py` from the headers of the files of the Perseus Digital Library and the First
Thousand Years of Greek (both CC BY-SA), which also puts some slips in them right. Correct those in the script: the list is
written again each time it's run.
