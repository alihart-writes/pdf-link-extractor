# The Autonomous Archive — PDF Link Extractor

An offline-first, client-side tool for extracting PDF-related URLs from saved webpages, catalogs and pasted text. Exports an Are.na-compatible HTML bookmark file, CSV index, URL list and extraction report.

## Publish with GitHub Pages

1. Create a GitHub repository, for example `pdf-link-extractor`.
2. Upload the extracted `index.html`, `README.md` and optional `.nojekyll` files to the root of the default branch. Do not upload the ZIP itself.
3. Open the repository's Settings, then Pages.
4. Under Build and deployment, select Deploy from a branch, choose the default branch and /(root), then save.
5. Open the URL shown by GitHub Pages after deployment.

On the alihart-writes account, a repository called pdf-link-extractor would normally publish at:
https://alihart-writes.github.io/pdf-link-extractor/

## Usage

- Select locally saved HTML, XML, CSV, JSON or text files, or paste URLs/catalog text.
- Supply the original page URL if relative links need resolving.
- Extract and review results. Direct .pdf-pattern URLs and PDF-labelled candidate links are separated.
- Export HTML bookmarks and import at https://www.are.na/import (if import is enabled for your account).

The site does not crawl external servers, transmit uploaded/pasted data, retrieve files, or verify copyright/accessibility. It processes sources in the browser. GitHub Pages serves the application itself; the input files remain local in the page. Only export links you are entitled to redistribute. The tool does not bypass site access restrictions.

No build tools, dependencies, tokens, accounts, or backend are required for the extractor itself.
