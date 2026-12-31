# Autonomous Archive — live PDF link crawler

Install in the **existing pdf-link-extractor repository**. The static website retains offline extraction and displays the latest server-side crawl results after GitHub deploys them.

## Install (GitHub's web interface)

1. Upload `index.html`, `crawler.py`, and `README.md` to the repository root; overwrite old index/README.
2. In GitHub choose Add file > Create new file. Enter **.github/workflows/pdf-crawl.yml** in the filename field (the slash creates directories). Copy the full contents of the included `pdf-crawl.yml` from the ZIP into it, then commit to main. A root-level YAML file is not enough.
3. Settings > Pages > Build and deployment > Source: **GitHub Actions**. Ensure Actions are enabled. If a github-pages environment requires approval, approve the deployment in its run.
4. Open Actions > Crawl website for PDF links > Run workflow. Choose main, enter a public URL which permits automated access and link publication, choose a page cap (25 default), delay (10 seconds default), and confirm permission. Run.
5. Watch the action status. When both jobs succeed, visit https://alihart-writes.github.io/pdf-link-extractor/ and refresh results.
6. Download the bookmark HTML for Are.na. The action also saves a PDF-links artifact (GitHub Actions run > Artifacts).

## Important limits

- Results are published on this public site. Each new successful deployment replaces the previous results; save exports to retain earlier runs.
- Only one request at a time; minimum 10 seconds between requests; robots.txt crawl delay/request rate may increase this. 100 page maximum. Crawl stops at access denial, rate limits, explicit verification, network failure or an unavailable robots policy. No retries, proxies, logins or CAPTCHA solving.
- Same-origin HTML navigation only. Linked PDF-pattern URLs and PDF-labelled candidates are recorded but PDF binaries are not downloaded or verified. Public links may still be copyrighted; the operator must have permission for their intended use.
- GitHub Actions can take minutes. 25 pages at 10 seconds between requests takes at least roughly 4 minutes, plus deployment time.
- If the page uses JavaScript-generated links, the crawler may not discover them. An HTML page URL is not itself a PDF.
- No particular site is pre-authorized, and the crawler does not override blocked access.
