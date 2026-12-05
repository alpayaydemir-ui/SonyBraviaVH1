"""Search Wikimedia Commons (licence-checked by omnifacts.assets) and save thumbnails + metadata."""
import json, sys, pathlib, urllib.request
from omnifacts import assets
OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
queries = json.loads(sys.argv[2])
meta = json.loads((OUT/"meta.json").read_text()) if (OUT/"meta.json").exists() else {}
import time
for key, q in queries.items():
    time.sleep(10)
    run = assets._Run(key); got = 0
    try:
        for c in assets.commons_search(q, run):
            if got >= 6: break
            f = OUT / f"{key}_{got}.jpg"
            try:
                f.write_bytes(assets.http_get(c.download_url))
            except Exception as e:
                print("dl fail", key, e); continue
            meta[f.name] = {"title": c.title, "author": c.author, "license": c.license, "source": c.source_url, "w": c.width, "h": c.height}
            got += 1
    except Exception as e:
        print("search fail", key, e)
    print(key, got, "rejected", len(run.rejected))
(OUT/"meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
