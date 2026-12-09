from pathlib import Path
from urllib.parse import quote

root = Path(__file__).parent / "Alp e Gönderilecek Dosyalar" / "Videolar"
cards = []
for path in sorted(root.glob("*.mp4")):
    relative = quote(str(path.relative_to(Path(__file__).parent)).replace("\\", "/"))
    cards.append(
        f'<article><h2>{path.name}</h2><video controls muted preload="metadata" src="/{relative}"></video></article>'
    )

html = f"""<!doctype html>
<meta charset="utf-8">
<title>AkademX10 video review</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 20px; background:#eef2f7; }}
main {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:18px; }}
article {{ background:white; padding:12px; border:1px solid #ccd5e0; border-radius:10px; }}
h2 {{ font-size:14px; min-height:34px; margin:0 0 8px; }}
video {{ width:100%; aspect-ratio:16/9; background:#111; }}
</style>
<h1>Video orta kareleri</h1><main>{''.join(cards)}</main>
<script>
for (const video of document.querySelectorAll('video')) {{
  const seek = () => {{ video.currentTime = Math.max(1, video.duration * 0.5); }};
  if (video.readyState >= 1) seek(); else video.addEventListener('loadedmetadata', seek, {{ once:true }});
}}
</script>
"""
(Path(__file__).parent / "video_review.html").write_text(html, encoding="utf-8")
print(len(cards))
