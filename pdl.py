import os, sys, threading, time, urllib.request, shutil

URL = sys.argv[1]
OUT = sys.argv[2]
PARTS = int(sys.argv[3]) if len(sys.argv) > 3 else 16

req = urllib.request.Request(URL, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
with urllib.request.urlopen(req, timeout=60) as r:
    total = int(r.headers["Content-Length"])
print("total", total, flush=True)

chunk = total // PARTS + 1
ranges = []
start = 0
for i in range(PARTS):
    end = min(start + chunk, total) - 1
    if start > end:
        break
    ranges.append((i, start, end))
    start = end + 1

done = [0] * len(ranges)
tmpdir = OUT + ".parts"
os.makedirs(tmpdir, exist_ok=True)
errs = []

def worker(idx, s, e):
    path = os.path.join(tmpdir, f"{idx:03d}")
    have = os.path.getsize(path) if os.path.exists(path) else 0
    want = e - s + 1
    if have >= want:
        done[idx] = have
        return
    for attempt in range(40):
        try:
            req = urllib.request.Request(URL, headers={
                "User-Agent": "Mozilla/5.0",
                "Range": f"bytes={s+have}-{e}"})
            with urllib.request.urlopen(req, timeout=180) as r, open(path, "ab") as f:
                while True:
                    b = r.read(262144)
                    if not b:
                        break
                    f.write(b)
                    done[idx] += len(b)
            if done[idx] >= want:
                return
            have = done[idx]
        except Exception as ex:
            errs.append(str(ex))
            time.sleep(3)

ts = [threading.Thread(target=worker, args=r) for r in ranges]
t0 = time.time()
for t in ts: t.start()
while any(t.is_alive() for t in ts):
    time.sleep(5)
    print(f"{sum(done)/1048576:.1f} / {total/1048576:.1f} MB  {time.time()-t0:.0f}s", flush=True)
for t in ts: t.join()

if sum(done) < total:
    print("INCOMPLETE", sum(done), total, errs[:2])
    sys.exit(1)

with open(OUT, "wb") as out:
    for idx, _, _ in ranges:
        with open(os.path.join(tmpdir, f"{idx:03d}"), "rb") as f:
            shutil.copyfileobj(f, out)
shutil.rmtree(tmpdir, ignore_errors=True)
print("OK", os.path.getsize(OUT))
