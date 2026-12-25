# The website

[languagescriptorium.org](https://languagescriptorium.org) is made from the folder `website` and from the documents here, by
`maintenance/build_site.py`. It's plain HTML with a little JavaScript: no framework, no cookies, and nothing loaded from
other sites.

    python -m maintenance.build_site
    python -m http.server -d website/_site 8000

Then look at it at http://localhost:8000. It needs nothing but Python.

| | |
|---|---|
| `website/pages` | the pages written for the site; the first line of each has its title and description |
| `website/assets` | the style, in the app's own colours (a test compares them), and the scripts |
| `website/assets/lines.json` | the lines to click on the first page, made by `maintenance/make_site_lines.py`; what the language models got wrong in them is put right there by hand |
| `website/img`, `website/clips` | pictures and short films of the app |
| `docs/manual.md`, `docs/start.md`, `CREDITS.md` | made into pages as they are, so there's one text to keep up |
| `tests/test_website.py` | builds it, and follows every link in it |

**Publishing.** `.github/workflows/website.yml` builds and publishes it when something of it changes on the main branch.

## Setting it up, once

1. On the repository's page on GitHub: **Settings → Pages → Build and deployment → Source: GitHub Actions**. Then **Actions →
   website → Run workflow**. The site is at `https://kleiothegrammarian.github.io/language-scriptorium/`.
2. In your own GitHub settings (not the repository's): **Pages → Add a domain**, `languagescriptorium.org`. GitHub shows a TXT
   record. Add it at Porkbun (**Domain Management → DNS**), wait a little, and click **Verify**. This keeps anybody else from using
   the domain at GitHub.
3. At Porkbun, delete the two records that show its parking page (for the domain itself and for `*`), and add these:

   | Type | Host | Answer |
   |---|---|---|
   | A | (empty) | 185.199.108.153 |
   | A | (empty) | 185.199.109.153 |
   | A | (empty) | 185.199.110.153 |
   | A | (empty) | 185.199.111.153 |
   | CNAME | www | kleiothegrammarian.github.io |

   Don't add a record for `*`.
4. Back in the repository, **Settings → Pages → Custom domain**: `languagescriptorium.org`, **Save**. When its check has passed,
   tick **Enforce HTTPS**. That can take up to a day.

An address for mail, such as hello@languagescriptorium.org, can be forwarded to yours by Porkbun (**Email → Email forwarding**). Once it
works, put it on `website/pages/about.html`.
