"""Startup Toons: one command in, one 9:16 animated cartoon short out.

    python make.py runway            # uses stories/runway.json
    python make.py "burn rate"       # writes a story with `claude -p` if available

Pipeline: story (script) -> edge-tts voices + word timings -> cartoon frames
(Pillow) with word-by-word captions -> synth music bed -> ffmpeg -> output/<slug>.mp4
"""
import asyncio, json, math, os, re, shutil, subprocess, sys, tempfile, wave

import edge_tts
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
ROOT = os.path.dirname(os.path.abspath(__file__))
VOICES = {
    "narrator": ("en-US-AndrewNeural", "+8%", "+0Hz"),
    "riya": ("en-IN-NeerjaNeural", "+10%", "+2Hz"),
    "mentor": ("en-IN-PrabhatNeural", "+4%", "-4Hz"),
}
FONT = next(f for f in ["C:/Windows/Fonts/seguibl.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"] if os.path.exists(f) or "/" not in f)


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


# ---------- 1. script ----------
def load_story(topic):
    path = os.path.join(ROOT, "stories", slugify(topic) + ".json")
    if os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    if shutil.which("claude"):
        prompt = (
            f"Write a 30 second cartoon skit teaching the startup term '{topic}'. Characters: narrator, riya "
            "(young Indian founder, funny, confused), mentor (calm investor). Line 1 is a narrator hook that "
            "creates a shocking problem in under 12 words. 7-8 lines, max 18 words each, Indian rupee examples. "
            "Last line: narrator says 'Startup word of the day. <Term>. Follow for one new word every day.' "
            'Reply ONLY JSON: {"word": "TERM", "hook": "SHORT\\nHOOK TEXT", "lines": [{"who": "...", "text": "..."}]}'
        )
        out = subprocess.run(["claude", "-p", prompt], capture_output=True, text=True, encoding="utf-8").stdout
        story = json.loads(out[out.index("{"): out.rindex("}") + 1])
        json.dump(story, open(path, "w", encoding="utf-8"), indent=2)
        return story
    sys.exit(f"No stories/{slugify(topic)}.json and no `claude` CLI to write one.")


# ---------- 2. voice ----------
async def tts(text, who, mp3):
    voice, rate, pitch = VOICES[who]
    c = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    words = []
    with open(mp3, "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
    return words


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout
    return float(out.strip())


def build_audio(story, tmp):
    segs, t, parts = [], 0.35, []
    for i, ln in enumerate(story["lines"]):
        mp3 = os.path.join(tmp, f"l{i}.mp3")
        words = asyncio.run(tts(ln["text"], ln["who"], mp3))
        d = duration(mp3)
        segs.append({"who": ln["who"], "start": t, "end": t + d, "words": [(t + a, t + b, w) for a, b, w in words]})
        parts.append((mp3, t))
        t += d + 0.25
    total = t + 0.6
    # mix voice lines at their offsets
    inputs, filt = [], []
    for k, (mp3, off) in enumerate(parts):
        inputs += ["-i", mp3]
        filt.append(f"[{k}:a]adelay={int(off*1000)}|{int(off*1000)}[a{k}]")
    filt.append("".join(f"[a{k}]" for k in range(len(parts))) + f"amix=inputs={len(parts)}:normalize=0,apad[v]")
    voice = os.path.join(tmp, "voice.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filt),
                    "-map", "[v]", "-t", f"{total}", "-ar", "44100", voice], check=True)
    return segs, total, voice


# ---------- 3. music (synthesised, copyright free) ----------
def build_music(total, tmp):
    path = os.path.join(tmp, "music.wav")
    sr = 44100
    chords = [(220.0, 277.18, 329.63), (196.0, 246.94, 293.66), (174.61, 220.0, 261.63), (196.0, 246.94, 329.63)]
    n = int(total * sr)
    frames = bytearray()
    for i in range(n):
        t = i / sr
        ch = chords[int(t / 2) % 4]
        beat = t % 0.5
        pluck = math.exp(-beat * 9)
        s = sum(math.sin(2 * math.pi * f * t) for f in ch) * 0.05
        s += math.sin(2 * math.pi * ch[0] * 2 * t) * 0.06 * pluck
        kick = math.sin(2 * math.pi * 55 * t) * math.exp(-(t % 1.0) * 18) * 0.25
        v = int(max(-1, min(1, (s + kick) * 0.6)) * 32767)
        frames += v.to_bytes(2, "little", signed=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(bytes(frames))
    return path


# ---------- 4. visuals ----------
def font(size):
    return ImageFont.truetype(FONT, size)


def background():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):  # warm evening gradient
        k = y / H
        d.line([(0, y), (W, y)], fill=(int(255 - 120 * k), int(170 - 90 * k), int(120 + 40 * k)))
    # city window
    d.rounded_rectangle([90, 220, 990, 820], 30, fill=(40, 50, 95), outline=(255, 240, 220), width=14)
    for x, h in [(150, 300), (260, 420), (380, 260), (480, 470), (610, 330), (720, 400), (840, 280)]:
        d.rectangle([x, 820 - h, x + 90, 806], fill=(25, 30, 60))
        for wy in range(820 - h + 25, 790, 50):
            d.rectangle([x + 20, wy, x + 38, wy + 22], fill=(255, 210, 110))
            d.rectangle([x + 55, wy, x + 73, wy + 22], fill=(255, 210, 110))
    d.line([(540, 220), (540, 820)], fill=(255, 240, 220), width=10)
    d.rectangle([0, 1480, W, H], fill=(120, 72, 55))  # floor/desk
    d.rectangle([0, 1470, W, 1500], fill=(90, 50, 40))
    return img


CHAR = {
    "riya": dict(x=300, skin=(240, 190, 150), hair=(40, 25, 20), shirt=(235, 80, 110), long_hair=True),
    "mentor": dict(x=780, skin=(200, 145, 105), hair=(200, 200, 205), shirt=(50, 110, 200), long_hair=False),
}


def draw_char(d, c, t, talking, mouth_open, focus):
    x = c["x"]
    bob = math.sin(t * 6) * 10 if talking else math.sin(t * 1.5) * 4
    base = 1480 + bob
    s = 1.08 if focus else 0.95
    hr = int(150 * s)
    cy = base - int(430 * s)
    # body
    d.rounded_rectangle([x - 170 * s, base - 230 * s, x + 170 * s, base + 80], 70, fill=c["shirt"])
    d.rectangle([x - 40 * s, base - 260 * s, x + 40 * s, base - 200 * s], fill=c["skin"])
    # hair back
    if c["long_hair"]:
        d.rounded_rectangle([x - hr - 15, cy - hr, x + hr + 15, cy + hr + 90], 90, fill=c["hair"])
    d.ellipse([x - hr, cy - hr, x + hr, cy + hr], fill=c["skin"])
    d.ellipse([x - hr - 25, cy - 20, x - hr + 25, cy + 40], fill=c["skin"])
    d.ellipse([x + hr - 25, cy - 20, x + hr + 25, cy + 40], fill=c["skin"])
    # hair top
    d.chord([x - hr - 5, cy - hr - 25, x + hr + 5, cy + hr * 0.6], 180, 360, fill=c["hair"])
    if not c["long_hair"]:  # glasses for mentor
        for ex in (-55, 55):
            d.ellipse([x + ex * s - 42, cy - 42, x + ex * s + 42, cy + 32], outline=(30, 30, 30), width=8)
    # eyes with blink
    blink = (t % 3.7) < 0.12
    for ex in (-55, 55):
        if blink:
            d.line([x + ex * s - 22, cy - 5, x + ex * s + 22, cy - 5], fill=(30, 20, 20), width=8)
        else:
            d.ellipse([x + ex * s - 24, cy - 32, x + ex * s + 24, cy + 20], fill="white")
            d.ellipse([x + ex * s - 12, cy - 18, x + ex * s + 12, cy + 10], fill=(30, 20, 20))
    # cheeks
    d.ellipse([x - 110 * s, cy + 30, x - 60 * s, cy + 60], fill=(250, 150, 140))
    d.ellipse([x + 60 * s, cy + 30, x + 110 * s, cy + 60], fill=(250, 150, 140))
    # mouth
    if mouth_open:
        d.ellipse([x - 38, cy + 55, x + 38, cy + 120], fill=(120, 30, 40))
        d.ellipse([x - 20, cy + 90, x + 20, cy + 118], fill=(235, 110, 120))
    else:
        d.arc([x - 45, cy + 30, x + 45, cy + 95], 20, 160, fill=(120, 30, 40), width=9)


def outlined(d, xy, text, f, fill, anchor="mm", stroke=10):
    d.text(xy, text, font=f, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=(0, 0, 0))


def caption(d, seg, t):
    words = seg["words"]
    if not words:
        return
    idx = max([i for i, w in enumerate(words) if w[0] <= t] or [0])
    start = (idx // 3) * 3
    chunk = words[start:start + 3]
    f = font(92)
    texts = [w[2].upper() for w in chunk]
    widths = [d.textlength(x + " ", font=f) for x in texts]
    x = W / 2 - sum(widths) / 2
    y = 1640
    for i, (txt, wd) in enumerate(zip(texts, widths)):
        cur = start + i == idx
        outlined(d, (x, y), txt, f, (255, 225, 40) if cur else (255, 255, 255), anchor="lm", stroke=12)
        x += wd


def render(story, segs, total, tmp):
    bg = background()
    out = os.path.join(tmp, "video.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                          "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    nframes = int(total * FPS)
    for fi in range(nframes):
        t = fi / FPS
        seg = next((s for s in segs if s["start"] <= t < s["end"] + 0.25), None)
        who = seg["who"] if seg else None
        img = bg.copy()
        d = ImageDraw.Draw(img)
        speaking = seg and any(a <= t < b for a, b, _ in seg["words"])
        for name, c in CHAR.items():
            talking = who == name and speaking
            draw_char(d, c, t, talking, talking and int(t * 9) % 2 == 0, who == name)
        # top banner
        d.rounded_rectangle([140, 70, 940, 190], 40, fill=(20, 20, 30))
        outlined(d, (540, 130), f"STARTUP WORD: {story['word']}", font(54), (255, 225, 40), stroke=0)
        if t < 3.2:  # hook card, first seconds
            pop = min(1, t / 0.25)
            f = font(int(120 * (0.6 + 0.4 * pop)))
            for k, line in enumerate(story["hook"].split("\n")):
                outlined(d, (540, 430 + k * 150), line, f, (255, 255, 255) if k else (255, 70, 70), stroke=14)
        if seg and seg["who"] == "narrator" and t >= 3.2:
            outlined(d, (540, 520), story["word"], font(170), (255, 225, 40), stroke=16)
        if seg:
            caption(d, seg, t)
        # progress bar
        d.rectangle([0, H - 16, int(W * t / total), H], fill=(255, 225, 40))
        p.stdin.write(img.tobytes())
    p.stdin.close()
    p.wait()
    return out


def main():
    topic = " ".join(sys.argv[1:]) or "runway"
    story = load_story(topic)
    tmp = tempfile.mkdtemp()
    print("1/4 voice...")
    segs, total, voice = build_audio(story, tmp)
    print("2/4 music...")
    music = build_music(total, tmp)
    print(f"3/4 frames ({total:.1f}s)...")
    video = render(story, segs, total, tmp)
    print("4/4 mux...")
    os.makedirs(os.path.join(ROOT, "output"), exist_ok=True)
    final = os.path.join(ROOT, "output", slugify(topic) + ".mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", voice, "-i", music, "-filter_complex",
                    "[2:a]volume=0.35[m];[1:a][m]amix=inputs=2:normalize=0:duration=first[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", final],
                   check=True)
    print("done ->", final)


if __name__ == "__main__":
    main()
