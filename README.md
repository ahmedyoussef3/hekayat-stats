# hekayat-stats — تقرير يومي لقناة حكايات ٣ الفجر

Automation that runs free on GitHub Actions, once a day at 06:00 Cairo (04:00 UTC).

Every run it:

1. reads the public YouTube page of `@hekayat3elfagr` (no API key, no login),
2. compares subscribers, video count and per-video views with the previous run,
3. writes `data/latest.json`, appends `data/history.csv`, and rebuilds the dashboard,
4. commits the result back to this repo, so the history is never lost.

- Dashboard: `docs/index.html` (served by GitHub Pages)
- Machine readable: `data/latest.json`
- Plain text: `docs/digest.md`

Run it by hand from the Actions tab ("Run workflow"), or locally with
`python3 stats.py`.

Free limits it lives inside: GitHub Actions gives 2,000 minutes/month for private
repos (unlimited for public repos) and GitHub Pages is free for public repos.
No payment method is attached to this repo or its workflows.
