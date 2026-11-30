"""M5 render: captions (SRT + burned-in ASS), zoom cuts, fade, end card.

Run: python docs/m5/render.py RAW_DIR OUT_BASENAME [SECONDS]
  RAW_DIR has raw.mp4 + rects.json from record.py. Writes OUT_BASENAME.mp4 and OUT_BASENAME.srt.
  With no RAW_DIR video it only prints the cue table (python docs/m5/render.py - x).
"""
import json, os, re, shutil, subprocess, sys

HERO = "robotics"  # swap rule: "Claude" if robotics loses its 3-doc / 2-source-type chain
END = 165.0
BEATS = [  # (start, end, narration read verbatim)
    (1.0, 20.0, "Every week, a topic appears in one paper, then a forum thread, then a headline. By the time anyone connects them, it is already mainstream. Analysts, journalists and product teams miss it, not because the signal was hidden, but because nobody was watching across sources."),
    (20.0, 42.0, "This is Ghost Signal, built for Kiroween 2026 in the Frankenstein category. It stitches three public sources, GDELT news, arXiv papers and Hacker News, into one early warning dashboard. It does not predict the future. It makes sure a signal that already exists does not die unseen."),
    (42.0, 78.0, "Here is the live feed, ranked by Ghost Score, not by time. The score runs from zero to one hundred: novelty counts for forty percent, velocity for thirty, corroboration for twenty, and weirdness for ten. At the top is robotics, at seventy one point two, labelled Rising from the grave. Its velocity is one hundred, because its mentions jumped between our two collection days. Every number comes from real documents: six hundred and seventy four documents, and three hundred and twenty four entities."),
    (78.0, 110.0, "Click robotics, and you see why it scored. This is the evidence chain, oldest first. Each step shows the source, the date and a verbatim quote, with a link to the original. That is our hard rule: no evidence, no signal. If we cannot show you the quote and the source, the claim is dropped. I can open the original paper to verify it, and add robotics to my watchlist, to keep tracking it."),
    (110.0, 147.0, "Ghost Signal was built spec first with Kiro. The dot kiro folder holds specs for the collector, and for extraction, graph and scoring, each with requirements, design and tasks. Three steering files set the guardrails. The product steering file, with one line, not a trading tool, no prices, no forecasts, stopped the build drifting off scope. To be precise: we used specs and steering, and Kiro as the model backend through the build agent. We did not use hooks, custom agents or MCP, and the README says so."),
    (147.0, 162.0, "Ghost Signal is live now, free to try, and open source. It is honest about its limits: two days of data, and a simple keyword extractor. But the trail is real, and every signal can be checked. Thank you for watching."),
]
LABELS = [(1.0, 6.0, "Ghost Signal", 96), (24.5, 34.0, "GDELT  |  arXiv  |  Hacker News", 64)]
CARD = (162.0, END, "Live demo: https://ghost-signal.streamlit.app\\NCode: https://github.com/najnaj20/ghost-signal")
# zoom cuts (start, end, rect name, padding) on recorded coordinates; rects.json comes from record.py
ZOOMS = [(57.0, 61.5, "rows", 60), (61.5, 66.0, "comps", 60), (66.0, 69.0, "cards", 80), (69.0, 77.4, "readme", 260),
         (126.5, 133.6, "product", 260)]


def cues():
    out = []
    for s, e, text in BEATS:
        text = text.replace("robotics", HERO)
        parts = []
        for sent in re.split(r"(?<=\.) ", text):  # one sentence per caption, long ones cut into equal chunks <= 88
            words, n = sent.split(), -(-len(sent) // 88)
            size, cur = len(sent) / n, ""
            for w in words:
                if cur and len(cur) + len(w) / 2 > size:
                    parts.append(cur); cur = w
                else:
                    cur = f"{cur} {w}".strip()
            parts.append(cur)
        total, t = sum(len(p) + 8 for p in parts), s
        for p in parts:
            d = (e - s) * (len(p) + 8) / total
            out.append((t, t + d, p)); t += d
    return out


def ts(t, srt):
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h:02}:{m:02}:{s:06.3f}".replace(".", ",") if srt else f"{h}:{m:02}:{s:05.2f}"


def wrap(p):  # two balanced lines
    if len(p) <= 44:
        return p
    w, best = p.split(), None
    for i in range(1, len(w)):
        a, b = " ".join(w[:i]), " ".join(w[i:])
        if best is None or abs(len(a) - len(b)) < abs(len(best[0]) - len(best[1])):
            best = (a, b)
    return "\\N".join(best)


def write_subs(base):
    cs = cues()
    with open(base + ".srt", "w") as f:
        for i, (a, b, p) in enumerate(cs, 1):
            f.write(f"{i}\n{ts(a, 1)} --> {ts(b, 1)}\n{wrap(p).replace(chr(92) + 'N', chr(10))}\n\n")
    ass = base + ".ass"
    with open(ass, "w") as f:
        f.write("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n[V4+ Styles]\n"
                "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
                "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
                "MarginR, MarginV, Encoding\n"
                "Style: Cap,DejaVu Sans,54,&H00FFFFFF,&H00FFFFFF,&H00000000,&H28000000,0,0,0,0,100,100,0,0,4,14,0,2,120,120,40,1\n"
                "Style: Lab,DejaVu Sans,64,&H001A8CFF,&H00FFFFFF,&H00000000,&H50000000,1,0,0,0,100,100,0,0,4,18,0,8,80,80,70,1\n"
                "Style: Card,DejaVu Sans,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,80,80,0,1\n\n"
                "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
        for a, b, p in cs:
            f.write(f"Dialogue: 0,{ts(a, 0)},{ts(b, 0)},Cap,,0,0,0,,{wrap(p)}\n")
        for a, b, p, size in LABELS:
            f.write(f"Dialogue: 1,{ts(a, 0)},{ts(b, 0)},Lab,,0,0,0,,{{\\fs{size}\\fad(400,400)}}{p}\n")
        a, b, p = CARD
        f.write(f"Dialogue: 2,{ts(a, 0)},{ts(b, 0)},Card,,0,0,0,,{{\\fad(300,0)}}{p}\n")
    return cs, ass


def box(r, pad):  # 16:9 crop around rect, clamped to frame
    x, y, w, h = r[0] - pad, r[1] - pad, r[2] + 2 * pad, r[3] + 2 * pad
    w = max(w, h * 16 / 9, 640); h = w * 9 / 16
    cx, cy = r[0] + r[2] / 2, r[1] + r[3] / 2
    w, h = min(w, 1920), min(h, 1080)
    x = min(max(cx - w / 2, 0), 1920 - w); y = min(max(cy - h / 2, 0), 1080 - h)
    return [int(v) // 2 * 2 for v in (w, h, x, y)]


def flash_offset(raw):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-t", "8", "-i", raw, "-vf", "scale=64:36,signalstats,metadata=print:key=lavfi.signalstats.YAVG",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    t = None
    for line in r.splitlines():
        m = re.search(r"pts_time:([\d.]+)", line)
        if m: t = float(m.group(1))
        m = re.search(r"YAVG=([\d.]+)", line)
        if m and float(m.group(1)) > 200:
            return t
    raise SystemExit("sync flash not found")


def main():
    raw_dir, base = sys.argv[1], sys.argv[2]
    end = float(sys.argv[3]) if len(sys.argv) > 3 else END
    cs, ass = write_subs(base)
    if raw_dir == "-":
        for a, b, p in cs:
            print(f"{a:6.1f} {b:6.1f} {b - a:4.1f}s  {p}")
        return
    raw = os.path.join(raw_dir, "raw.mp4")
    rects = json.load(open(os.path.join(raw_dir, "rects.json")))
    off = flash_offset(raw) + 0.24  # flash lasts ~200 ms, T0 set right after it is drawn
    zs = [(a, min(b, end), box(rects[n], pad)) for a, b, n, pad in ZOOMS if n in rects and rects[n] and a < end]
    # timeline pieces: plain or zoomed, concatenated
    pieces, t = [], 0.0
    for a, b, z in zs:
        if a > t: pieces.append((t, a, None))
        pieces.append((a, b, z)); t = b
    if t < end: pieces.append((t, end, None))
    # one ffmpeg per piece, then concat: a single graph with N trims of [0:v] buffers frames and gets OOM-killed
    tmp = base + "_parts"
    os.makedirs(tmp, exist_ok=True)
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        for i, (a, b, z) in enumerate(pieces):
            vf = (f"crop={z[0]}:{z[1]}:{z[2]}:{z[3]},scale=1920:1080:flags=lanczos," if z else "") + "setsar=1"
            part = os.path.join(tmp, f"p{i:02}.mp4")
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{off + a:.3f}", "-i", raw,
                            "-t", f"{b - a:.3f}", "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                            "-r", "25", "-pix_fmt", "yuv420p", "-threads", "2", part], check=True)
            f.write(f"file '{part}'\n")
    card = CARD[0] if end >= CARD[0] else end + 1
    # arXiv tab (101.3-104.2 s in record.py) shows the submitter's name: white box over "Submission history"
    mask = "drawbox=x=0:y=438:w=1320:h=78:color=white:t=fill:enable='between(t,101.2,104.3)',"
    vf = mask + f"fade=in:st=0.2:d=1.3,fade=out:st={card - 0.4:.2f}:d=0.4,subtitles={ass},trim=0:{end:.3f}"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
                    "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-tune", "stillimage",
                    "-pix_fmt", "yuv420p", "-r", "25", "-movflags", "+faststart", "-threads", "2", base + ".mp4"], check=True)
    shutil.rmtree(tmp)
    os.remove(ass)


if __name__ == "__main__":
    main()
