# YouTube music download notes

How the FoldingSky music library on `D:\Music\FoldingSky` was built (5 December 2026), and how to repeat it for another channel or keep it up to date.

## What is where

| Thing | Location |
|---|---|
| Watch/download script | `~/yt-watch/ytwatch.py` |
| Channels being followed (script state) | `~/yt-watch/state.json` |
| Downloader | `~/.local/bin/yt-dlp` |
| Music files | `D:\Music\FoldingSky` (in WSL: `/mnt/d/Music/FoldingSky`) |
| List of tracks already downloaded | `archive.txt` in the music folder |

Needs: `yt-dlp` and `ffmpeg`. Without `ffmpeg` there is no cover art and no tags.

## Download a whole channel (audio only, with cover and tags)

Replace `CHANNEL` (four times) with the channel handle, for example `FoldingSky`:

```bash
yt-dlp -f "bestaudio[ext=m4a]/bestaudio" \
  --windows-filenames --no-progress --no-warnings \
  --embed-thumbnail --convert-thumbnails jpg \
  --embed-metadata --no-embed-chapters \
  --parse-metadata "%(upload_date>%B %Y)s:%(meta_album)s" \
  --parse-metadata "title:(?i)^(?:\s*CHANNEL\s*[-–—|:]\s*)?(?P<meta_title>.+)$" \
  --parse-metadata "%(upload_date>%Y-%m-%d)s:%(meta_date)s" \
  --download-archive "/mnt/d/Music/CHANNEL/archive.txt" \
  --sleep-interval 2 \
  -o "/mnt/d/Music/CHANNEL/%(uploader)s - %(title)s [%(id)s].%(ext)s" \
  "https://www.youtube.com/@CHANNEL/videos"
```

- Safe to re-run: `archive.txt` makes it skip anything already downloaded, so an interrupted run resumes.
- The `/videos` tab leaves out Shorts and livestreams. Use `/shorts` or `/streams` at the end of the URL to get those.
- Pace is about 6 to 7 seconds per track; 280 tracks took about half an hour and 2.8 GB.

## What each file contains

- Audio: YouTube's standard stream, about 128 kbps AAC in `.m4a`, not re-encoded.
- Cover: the video thumbnail (1280x720).
- Tags: title (the video title with a leading "Channel - " removed), artist (the channel name), album (month and year of upload, such as "December 2026"), upload date as `YYYY-MM-DD`, genre, and the video description.
- File names keep the full video title; only the tags are cleaned up.

## Keep a channel up to date

```bash
cd ~/yt-watch
./ytwatch.py add @CHANNEL                              # once per channel
./ytwatch.py check --download /mnt/d/Music/CHANNEL     # downloads anything new, with cover and tags
./ytwatch.py list                                      # channels being followed
```

`add` treats everything already uploaded as seen, so do the whole-channel download above first, then `add`.

To run the check automatically, add a line with `crontab -e` (cron only runs while WSL is up and `sudo service cron start` has been run):

```
*/30 * * * * /home/v1p0r/yt-watch/ytwatch.py check --quiet --download /mnt/d/Music/CHANNEL >> /home/v1p0r/yt-watch/new-videos.log 2>&1
```

## Things that went wrong, and why the command looks the way it does

- `--no-embed-chapters`: with chapters embedded, yt-dlp's cover step fails ("Unable to embed using ffprobe & ffmpeg") when neither `mutagen` nor `AtomicParsley` is installed. Chapter lists are still in the description tag.
- `--parse-metadata ... meta_date`: by default the date is written as `20261202` with no dashes, which music players may not read. This writes `2026-12-02`.
- `--parse-metadata ... meta_album`: groups tracks into one album per upload month instead of one huge album.
- `--parse-metadata "title:..."`: most video titles start with the channel name ("FoldingSky - Song"); this keeps only the song name in the title tag.
- `--windows-filenames`: the D drive is a Windows disk, so characters like `?` and `:` in video titles must be replaced.
- If a download in `ytwatch.py check --download` fails, the video is still marked as seen and is not retried. The script prints a command to fetch it by hand.

## Navidrome

Music folder on TrueNAS: `/mnt/MainPool/Share/media/music` (mounted read-only into Navidrome). Copy the channel folder there and Navidrome picks it up on its next scan. Web interface: `http://<truenas-ip>:4533`.
