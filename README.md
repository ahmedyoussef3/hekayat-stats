# hekayat-stats — تقرير يومي لقناة حكايات ٣ الفجر

Automation that runs free on GitHub Actions for the YouTube channel `@hekayat3elfagr`.

Every run it:

1. reads the public YouTube page of the channel (no API key, no login),
2. compares subscribers, video count and per-video views with the previous run,
3. writes `data/latest.json`, appends `data/history.csv`, and rebuilds the dashboard,
4. commits the result back to this repo, so the history is never lost.

- Dashboard: https://ahmedyoussef3.github.io/hekayat-stats/ (from `docs/index.html`)
- Machine readable: `data/latest.json`
- Plain text: `docs/digest.md`

## How it is triggered

The workflow carries a once-a-day guard: if today's digest already exists, a
scheduled run exits without doing anything. That makes extra triggers free and safe.

- GitHub's own cron is listed as three attempts a day (04:17, 05:17, 06:17 UTC),
  but in testing on 30–31 Dec 2026 GitHub's scheduler never fired for this repo,
  not even on a temporary every-10-minutes schedule. Treat it as unreliable.
- The dependable trigger is a daily dispatch from Instinct's own scheduler at
  about 06:20 Cairo:

```
TOKEN=$(cat /workspace/.secrets/github_pat)
curl -s -o /dev/null -w '%{http_code}' -X POST \
  -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.github+json" \
  https://api.github.com/repos/ahmedyoussef3/hekayat-stats/actions/workflows/daily.yml/dispatches \
  -d '{"ref":"main"}'
```

`204` means queued. A run with `event=workflow_dispatch` appears within a couple
of minutes; anything else means the token is gone and needs minting again.

Manual runs: the Actions tab → "Run workflow", or locally `python3 stats.py`.

Cost: $0. No payment method is attached to this account or repo.
