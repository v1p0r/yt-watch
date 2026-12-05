# yt-watch to-do

## Maybe: run the downloader as a Docker container on TrueNAS

Decide first: only worth doing if new tracks should land in Navidrome automatically. If running the script by hand about once a month is fine, skip this.

Why it would help:

- [ ] Downloads go straight into `/mnt/MainPool/Share/media/music/FoldingSky`, so no manual copy from the D drive.
- [ ] Runs as ID 568 (`apps`), so Navidrome can read the files without permission fixes.
- [ ] No longer depends on the Windows PC and WSL being on.
- [ ] Start, stop and logs in Dockge, next to the Navidrome stack.

What it costs:

- It is a scheduled job (the script's `--watch` mode), the same idea as cron in a different wrapper. It can be stopped from Dockge at any time.
- `yt-dlp` needs regular updates because YouTube changes often, so the image must be rebuilt now and then or downloads start failing.
- Small payoff at the current volume: the channel adds about 13 tracks a month.

If going ahead:

- [ ] Decide how often it should check for new videos.
- [ ] Write a Dockerfile with Python, `yt-dlp` and `ffmpeg`, plus `ytwatch.py`.
- [ ] Write a compose file: `user: 568:568`, the music folder mounted read-write, and a folder for the script's `state.json`.
- [ ] Move the script's state out of the script folder so it survives image rebuilds.
- [ ] Copy the existing 280 tracks and `archive.txt` to TrueNAS first, then `add @FoldingSky` inside the container so only new uploads are fetched.
- [ ] Plan how the image gets rebuilt to pick up `yt-dlp` updates.
