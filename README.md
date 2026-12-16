# Startup Toons 🎬

**Niche:** one startup word a day, taught as a 30–45 second animated cartoon skit.
**Audience:** first-time founders, B-school students and anyone who nods along at "runway" and "burn" without knowing what they mean.

Riya (a confused young founder) and her Mentor (a calm investor) act out one startup term with a real rupee example. Every short opens with a shock hook, teaches one idea, and ends with a call to follow.

## One command

```bash
pip install -r requirements.txt     # needs ffmpeg on PATH
python make.py runway               # -> output/runway.mp4
python make.py "burn rate"          # no story file? writes one with `claude -p`
```

## Pipeline

| Step | Tool (all free) |
|---|---|
| Script | `stories/<word>.json`, or generated with `claude -p` (Claude Code CLI) |
| Voice | edge-tts, three character voices, with word timings |
| Visuals | Cartoon characters drawn with Pillow: talking mouths, blinking, bobbing, 1080×1920 at 30 fps |
| Captions | Word-by-word burned-in captions from the TTS word timings, current word highlighted |
| Music | Lo-fi bed synthesised in code (no copyrighted music), mixed under the voice |
| Video | ffmpeg → H.264 MP4 in `output/` |

## Secrets

None needed. If you add an API later, put it in `.env` (already in `.gitignore`).
