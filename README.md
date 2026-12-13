# Lodges Before 1812

The free public landing page for *Civic Atlas*, the research data set of the lodges of George-Town and the City of Washington, 1789-1811, from the book series by Thomas M. Saharsky.

The site is one static page, `docs/index.html`, holding the overview, sources, contact, privacy, terms, disclaimer and copyright sections. The old separate pages (`sources.html`, `contact.html`, `privacy.html`, `terms.html`, `disclaimer.html`, `copyright.html`) now only forward to their section, so old links keep working.

The data set itself is proprietary and is not in this repository. `.github/scripts/public_guard.py` blocks any deploy that adds a file beyond the landing page, its styles and logos.

## Rights
© 2026 Market Mojo, LLC and Thomas M. Saharsky. All rights reserved. Free to read is not free to copy: the text, emblem and logos may not be copied, republished or used to train software without written permission. Every page carries a `noai, noimageai` robots tag; a project page on github.io cannot serve its own robots.txt.

## Hosting
- GitHub Pages (free): Settings > Pages > Source: GitHub Actions. The workflow in `.github/workflows/pages.yml` publishes `docs/` on every push to `main`.
- Firebase Hosting (free Spark plan): `firebase deploy --only hosting` (uses `firebase.json`).

