"""Daily run: take the next word from queue.txt, make the video, post it.

    python daily.py
"""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
q = os.path.join(ROOT, "queue.txt")
words = [w.strip() for w in open(q, encoding="utf-8") if w.strip()]
if not words:
    sys.exit("queue.txt is empty: add tomorrow's word.")
word = words[0]
slug = "-".join(word.lower().split())
if "--post-only" not in sys.argv:  # CI renders + commits first so the mp4 has a public URL
    subprocess.run([sys.executable, os.path.join(ROOT, "make.py"), word], check=True)
story = json.load(open(os.path.join(ROOT, "stories", slug + ".json"), encoding="utf-8"))
caption = (f"{story['lines'][0]['text']}\n\nStartup word of the day: {story['word']} \U0001F3AC\n"
           "Follow for one new word every day.\n#startup #founder #entrepreneur #business #startuptoons")
subprocess.run([sys.executable, os.path.join(ROOT, "post.py"), f"output/{slug}.mp4", caption], check=True, cwd=ROOT)
open(q, "w", encoding="utf-8").write("\n".join(words[1:]) + "\n")
print("daily run done:", word)
