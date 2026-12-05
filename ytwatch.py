#!/usr/bin/env python3
"""ytwatch - report newly uploaded videos from the YouTube channels you follow.

Uses YouTube's public per-channel RSS feeds, so no API key or login is needed.

  ytwatch.py add @veritasium            follow a channel (handle, URL or UC... id)
  ytwatch.py list                       show followed channels
  ytwatch.py remove @veritasium         stop following
  ytwatch.py check                      print videos uploaded since the last check
  ytwatch.py check --watch 600          keep checking every 600 seconds
  ytwatch.py check --download           also save the audio of each new video
                                        (needs yt-dlp; default folder ./music)
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

STATE_FILE = Path(__file__).resolve().parent / "state.json"
FEED_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={}"
NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) ytwatch/1.0",
    "Accept-Language": "en",
    # Skips the EU cookie-consent interstitial when resolving channel pages.
    "Cookie": "SOCS=CAI",
}
MAX_SEEN = 300  # video ids remembered per channel


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {"channels": {}}


def save_state(state):
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False))
    tmp.replace(STATE_FILE)


def resolve_channel_id(ref):
    """Turn a handle, channel URL or raw id into a UC... channel id."""
    ref = ref.strip()
    m = re.search(r"(UC[\w-]{22})", ref)
    if m and (ref == m.group(1) or "/channel/" in ref):
        return m.group(1)
    if ref.startswith("http"):
        url = ref
    else:
        url = "https://www.youtube.com/" + urllib.parse.quote(
            ref if ref.startswith("@") else "@" + ref
        )
    html = fetch(url)
    for pattern in (
        r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"',
        r'feeds/videos\.xml\?channel_id=(UC[\w-]{22})',
        r'"externalId":"(UC[\w-]{22})"',
    ):
        m = re.search(pattern, html)
        if m:
            return m.group(1)
    raise ValueError(f"could not find a channel id at {url}")


def fetch_feed(channel_id):
    """Return (channel_name, [video dicts, newest first])."""
    root = ET.fromstring(fetch(FEED_URL.format(channel_id)))
    name = root.findtext("a:title", default=channel_id, namespaces=NS)
    videos = []
    for entry in root.findall("a:entry", NS):
        vid = entry.findtext("yt:videoId", namespaces=NS)
        if not vid:
            continue
        videos.append(
            {
                "id": vid,
                "title": entry.findtext("a:title", default="", namespaces=NS),
                "published": entry.findtext("a:published", default="", namespaces=NS),
                "url": f"https://www.youtube.com/watch?v={vid}",
            }
        )
    videos.sort(key=lambda v: v["published"], reverse=True)
    return name, videos


def find_channel(state, ref):
    """Look up a followed channel by id, name or the handle it was added with."""
    key = ref.strip().lower().lstrip("@")
    for cid, ch in state["channels"].items():
        names = {cid.lower(), ch["name"].lower(), ch.get("ref", "").lower().lstrip("@")}
        if key in names:
            return cid
    return None


def cmd_add(args):
    state = load_state()
    for ref in args.channel:
        try:
            cid = resolve_channel_id(ref)
            name, videos = fetch_feed(cid)
        except (urllib.error.URLError, ValueError, ET.ParseError) as e:
            print(f"! {ref}: {e}", file=sys.stderr)
            continue
        if cid in state["channels"]:
            print(f"= already following {name}")
            continue
        # Everything already uploaded counts as seen; only later uploads are reported.
        state["channels"][cid] = {
            "name": name,
            "ref": ref,
            "since": videos[0]["published"] if videos else "",
            "seen": [v["id"] for v in videos],
        }
        print(f"+ following {name} ({cid})")
        if videos:
            print(f"  latest: {videos[0]['title']}  [{videos[0]['published'][:10]}]")
    save_state(state)


def cmd_remove(args):
    state = load_state()
    for ref in args.channel:
        cid = find_channel(state, ref)
        if cid is None:
            print(f"! not following {ref}", file=sys.stderr)
            continue
        print(f"- removed {state['channels'].pop(cid)['name']}")
    save_state(state)


def cmd_list(args):
    channels = load_state()["channels"]
    if not channels:
        print("No channels yet. Add one with: ytwatch.py add @handle")
        return
    for cid, ch in sorted(channels.items(), key=lambda kv: kv[1]["name"].lower()):
        print(f"{ch['name']:<35} {cid}  last upload {ch.get('since', '')[:10] or '-'}")


def download_audio(videos, folder):
    """Save the audio track of each video into folder using yt-dlp."""
    if not shutil.which("yt-dlp"):
        print("! yt-dlp is not installed, so nothing was downloaded. Install it from https://github.com/yt-dlp/yt-dlp", file=sys.stderr)
        return
    folder = Path(folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    # Cover art and tags need ffmpeg; without it only the plain audio is saved.
    tagging = []
    if shutil.which("ffmpeg"):
        tagging = [
            "--embed-thumbnail", "--convert-thumbnails", "jpg",
            # Chapters are left out: with them, yt-dlp's ffmpeg cover step fails.
            "--embed-metadata", "--no-embed-chapters",
            # Album = month and year of upload, e.g. "December 2026".
            "--parse-metadata", "%(upload_date>%B %Y)s:%(meta_album)s",
            # Upload date as YYYY-MM-DD, the form music players expect.
            "--parse-metadata", "%(upload_date>%Y-%m-%d)s:%(meta_date)s",
        ]
    else:
        print("! ffmpeg is not installed, so files are saved without cover art or tags.", file=sys.stderr)
    for v in videos:
        title_fix = []
        if tagging and v.get("channel"):
            # Title tag without a leading "Channel - " prefix; the filename is unchanged.
            prefix = r"(?:\s*%s\s*[-\u2013\u2014|:]\s*)?" % re.escape(v["channel"])
            title_fix = ["--parse-metadata", "title:(?i)^%s(?P<meta_title>.+)$" % prefix]
        cmd = [
            "yt-dlp", "--quiet", "--no-warnings", "--no-playlist", "--windows-filenames",
            # m4a is YouTube's native audio, so the sound itself is not re-encoded.
            "-f", "bestaudio[ext=m4a]/bestaudio",
            *tagging,
            *title_fix,
            "-o", str(folder / "%(uploader)s - %(title)s [%(id)s].%(ext)s"),
            v["url"],
        ]
        if subprocess.run(cmd).returncode == 0:
            print(f"    saved audio to {folder}", file=sys.stderr)
        else:
            print(f"! download failed, retry with: yt-dlp -f bestaudio {v['url']}", file=sys.stderr)


def check_once(as_json=False, download_dir=None):
    state = load_state()
    found = []
    for cid, ch in state["channels"].items():
        try:
            name, videos = fetch_feed(cid)
        except (urllib.error.URLError, ET.ParseError) as e:
            print(f"! {ch['name']}: {e}", file=sys.stderr)
            continue
        ch["name"] = name
        seen = set(ch["seen"])
        # The 'since' test stops old videos from being reported when they slide
        # back into the feed window (e.g. after the channel deletes a video).
        new = [
            v for v in videos if v["id"] not in seen and v["published"] > ch.get("since", "")
        ]
        for v in new:
            found.append({"channel": name, **v})
        ch["seen"] = ([v["id"] for v in videos] + [i for i in ch["seen"] if i not in {v["id"] for v in videos}])[:MAX_SEEN]
        if new:
            ch["since"] = max(v["published"] for v in new)
    save_state(state)

    found.sort(key=lambda v: v["published"], reverse=True)
    if as_json:
        print(json.dumps(found, indent=2, ensure_ascii=False))
    else:
        for v in found:
            when = v["published"][:16].replace("T", " ")
            print(f"[{when}] {v['channel']}: {v['title']}\n    {v['url']}")
    if download_dir and found:
        download_audio(found, download_dir)
    return found


def cmd_check(args):
    if not load_state()["channels"]:
        print("No channels yet. Add one with: ytwatch.py add @handle")
        return
    if not args.watch:
        if not check_once(args.json, args.download) and not args.json and not args.quiet:
            print("No new videos.")
        return
    try:
        while True:
            check_once(args.json, args.download)
            sys.stdout.flush()
            time.sleep(args.watch)
    except KeyboardInterrupt:
        pass


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd")

    a = sub.add_parser("add", help="follow one or more channels")
    a.add_argument("channel", nargs="+", help="@handle, channel URL or UC... id")
    a.set_defaults(func=cmd_add)

    r = sub.add_parser("remove", help="stop following channels")
    r.add_argument("channel", nargs="+", help="handle, name or id as shown by 'list'")
    r.set_defaults(func=cmd_remove)

    sub.add_parser("list", help="show followed channels").set_defaults(func=cmd_list)

    c = sub.add_parser("check", help="print videos uploaded since the last check")
    c.add_argument("--watch", type=int, metavar="SECONDS", help="keep running, checking at this interval")
    c.add_argument("--json", action="store_true", help="output new videos as JSON")
    c.add_argument("--quiet", action="store_true", help="print nothing when there are no new videos")
    c.add_argument(
        "--download", nargs="?", const=str(Path(__file__).resolve().parent / "music"), metavar="DIR",
        help="save the audio of each new video with yt-dlp (default folder: ./music)",
    )
    c.set_defaults(func=cmd_check)

    args = p.parse_args()
    if not args.cmd:
        p.print_help()
        return
    args.func(args)


if __name__ == "__main__":
    main()
