"""אורז את הגרסה להורדה: הקוד מ-git, וההקלטות המוכנות של דניאל, כדי שמחשב חלש לא יצטרך להקליט אותן בעצמו.

    python scripts/pack_hp.py <תיקיית ההקלטות>
"""

import subprocess
import sys
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
out = root / "dist" / "Sochen-HP.zip"
out.parent.mkdir(exist_ok=True)
subprocess.run(["git", "archive", "--format=zip", "--prefix=Sochen-HP/", "-o", str(out), "HEAD"], cwd=root, check=True)
with zipfile.ZipFile(out, "a") as z:
    for f in sorted(Path(sys.argv[1]).glob("*.opus")):
        z.write(f, f"Sochen-HP/businesses/daniel/voice/{f.name}")
    if (points := root / "businesses" / "daniel" / "replies.npz").exists():      # המאגר כבר מחושב. במחשב חלש זה לוקח דקה
        z.write(points, "Sochen-HP/businesses/daniel/replies.npz")
print(out, f"{out.stat().st_size / 1e6:.1f} MB")
