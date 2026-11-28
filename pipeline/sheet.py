"""Contact sheet: sheet.py out.jpg cols img1 img2 ... (or a video: sheet.py out.jpg cols --video file.mp4 N)"""
import sys, subprocess, os, tempfile
from PIL import Image, ImageDraw
out, cols = sys.argv[1], int(sys.argv[2])
files = sys.argv[3:]
if files and files[0] == "--video":
    vid, N = files[1], int(files[2])
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", vid]))
    td = tempfile.mkdtemp()
    files = []
    for i in range(N):
        t = dur * (i + 0.5) / N
        p = os.path.join(td, f"{i:02d}.jpg")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", vid, "-frames:v", "1", "-vf", "scale=270:480", p])
        files.append(p)
ims = [Image.open(f).convert("RGB").resize((270, 480)) for f in files]
rows = (len(ims) + cols - 1) // cols
S = Image.new("RGB", (cols * 270, rows * 480), (20, 20, 20))
for i, im in enumerate(ims):
    S.paste(im, ((i % cols) * 270, (i // cols) * 480))
    ImageDraw.Draw(S).text(((i % cols) * 270 + 6, (i // cols) * 480 + 6), str(i), fill=(255, 255, 0))
S.save(out, quality=85)
