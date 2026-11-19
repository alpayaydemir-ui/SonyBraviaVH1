# Sources: what is allowed and how to verify

The checker (`ALLOWED_DOMAINS` / `ALLOWED_SUFFIXES` in `src/omnifacts/check.py`)
accepts only these. Wikipedia never counts as a source.

| Theme | Good, usually fetchable | Often blocked for bots (find an alternative) |
|---|---|---|
| Space | science.nasa.gov, www.nasa.gov, europa.nasa.gov, earthobservatory.nasa.gov, esa.int | — |
| Ocean | oceanexplorer.noaa.gov/facts, oceanservice.noaa.gov/facts, fisheries.noaa.gov/species, mbari.org, whoi.edu, boem.gov, nature.com (open-access articles) | ocean.si.edu |
| Body | pmc.ncbi.nlm.nih.gov (sometimes CAPTCHA, retry), medlineplus.gov, niddk.nih.gov, genome.gov, health.clevelandclinic.org, scientificamerican.com | ncbi.nlm.nih.gov/books |
| Animals | fisheries.noaa.gov, nps.gov, nationalgeographic.com, smithsonianmag.com, university news (*.edu), esa.int | amnh.org, allaboutbirds.org, cell.com |
| History | smithsonianmag.com, nationalgeographic.com, nps.gov, news.mit.edu, *.edu | britannica.com, loc.gov, ox.ac.uk |
| Earth | nps.gov, usgs.gov, oceanservice.noaa.gov, nasa.gov, earthobservatory.nasa.gov, whc.unesco.org | — |

Also allowed: any `.gov`, `.edu`, `.gov.uk`, `.ac.uk`, `.mil` host, plus
nature.com, science.org, pnas.org, who.int, eso.org, nhm.ac.uk, iucnredlist.org …
(see the list in `check.py`). Add a domain there only if it is a primary,
authoritative publisher (agency, museum, university, peer-reviewed journal).

## Verification procedure (per item)

1. `WebSearch` (mode "standard") with `allowed_domains` for the theme, e.g.
   `["nasa.gov"]` or `["smithsonianmag.com","nationalgeographic.com","nps.gov"]`.
2. Open the exact URL (WebFetch, or `curl -sL` and strip tags). A search
   snippet is a lead, not verification.
3. Find the sentence(s) with each number/claim you will narrate. If a number
   on the page differs from what you remember, use the page.
4. Prefer the page's wording for hedges ("evidence suggests", "up to", "about").
5. Note the date of time-sensitive numbers (moon counts, mapped seafloor %),
   and narrate them with the date ("As of August 2026 …").
6. Two items may not reuse the same URL unless they are clearly different facts
   (the checker warns on reuse across episodes).

Never: cite a page you couldn't open; cite a paywalled abstract for details
that are only in the full text; take numbers from blogs, aggregators, AI
answers or Wikipedia; invent quotes.
