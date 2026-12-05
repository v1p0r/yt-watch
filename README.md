# yt-watch

Reports new uploads from the YouTube channels you follow, using public RSS feeds (no API key or login). Can also save the audio of each new video.

## Usage

```bash
./ytwatch.py add @veritasium      # follow a channel (handle, URL or UC... id)
./ytwatch.py list                 # show followed channels
./ytwatch.py remove @veritasium   # stop following
./ytwatch.py check                # print videos uploaded since the last check
./ytwatch.py check --watch 600    # keep checking every 600 seconds
./ytwatch.py check --download     # also save audio (default folder ./music)
```

Needs Python 3. `--download` also needs `yt-dlp`, plus `ffmpeg` for cover art and tags.

Followed channels are stored in `state.json`. See [NOTES.md](NOTES.md) for downloading a whole channel.
