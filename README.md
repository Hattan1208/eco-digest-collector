# Hattan's Environmental Science Digest Collector

An automated Python 3 tool that collects environmental science news from trusted official RSS feeds (**NASA Earth Observatory**, **ScienceDaily Environment**, **UN News Climate Change**, and **Mongabay**), scores articles for **desertification, drought, and reforestation**, and generates a clean Markdown weekly reading digest.

> Built with **zero external dependencies** (Python 3 standard library only) so it is easy to read, test, and run automatically via GitHub Actions!

## Project Structure

- `sources.json` — Easy-to-edit list of RSS feeds and topic keywords.
- `collector.py` — Main Python script that downloads feeds, scores relevance, tracks seen articles, and writes Markdown digests.
- `test_collector.py` — Offline unit tests to make sure parsing and scoring never break.
- `digests/` — Generated Markdown digests (`YYYY-MM-DD_eco_digest.md` + `LATEST_DIGEST.md`).
- `data/seen_urls.json` — Remembers already-digested URLs so each week's run stays fresh.
- `.github/workflows/weekly_digest.yml` — Ready-to-use GitHub Actions workflow to run automatically every Sunday in the cloud.

## How to Run Locally

1. **Run the unit tests** (fast, works offline):
   ```powershell
   python -m unittest test_collector.py -v
   ```
2. **Collect this week's digest**:
   ```powershell
   python collector.py
   ```
3. **Useful optional flags**:
   - `python collector.py --dry-run` — Preview the digest in the terminal without saving files.
   - `python collector.py --all` — Include articles even if you already saw them in an earlier run.

## How to Customize

Open `sources.json` and:
- Add or remove RSS feed URLs under `"feeds"`.
- Add new environmental keywords (like `"watershed"`, `"solar"`, or `"permafrost"`) under `"topics"`.

## Next Step: Automate in the Cloud with GitHub

Once you create a GitHub account and push this folder to a repository:
1. Open the **Actions** tab in your GitHub repository.
2. Enable workflows and click **Run workflow** on **Weekly Environmental Science Digest** to test it in the cloud.
3. After that, GitHub will automatically generate a brand-new reading digest every Sunday morning—even when your computer is off!
