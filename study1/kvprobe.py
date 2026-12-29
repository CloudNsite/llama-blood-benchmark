"""Untimed. Starts llama-server for 8B exactly as each timed setup did, plus -lv 5, sends no prompt, saves the log, stops it.
Memory limits are the same as the timed runs and are checked twice a second."""
import json, os, re, shutil, signal, subprocess, sys, time, urllib.request
os.makedirs("kvprobe", exist_ok=False)
base = json.load(open("swap-baseline.json"))["swap"]
sh = lambda *c: subprocess.run(c, capture_output=True, text=True).stdout
def limit():
    n, u = re.search(r"used = ([\d.]+)([MG])", sh("sysctl", "-n", "vm.swapusage")).groups()
    if float(n) * {"M": 2**20, "G": 2**30}[u] - base > 4 * 2**30: return "swap"
    if int(sh("sysctl", "-n", "kern.memorystatus_vm_pressure_level")) >= 4: return "pressure"
    if shutil.disk_usage("/System/Volumes/Data").free < 10 * 2**30: return "disk"
for c in "ABCD":
    info = json.load(open("run/8b-%s-b0-llama/info.json" % c))
    assert info["engine"] == "llama" and info["model"] == "8b"
    port = "18977"
    cmd = [x.replace("{port}", port) for x in info["cmd"]] + ["-lv", "5"]
    log = "kvprobe/8b-%s.log" % c
    ok, why, t = False, limit(), time.time()
    if why: sys.exit("not started: " + why)
    with open(log, "w") as f:
        p = subprocess.Popen(cmd, stdout=f, stderr=f, env={**os.environ, **info["env"]}, start_new_session=True)
        try:
            while time.time() - t < 120 and p.poll() is None and not ok:
                why = limit()
                if why: break
                try: ok = urllib.request.urlopen("http://127.0.0.1:%s/health" % port, timeout=1).status == 200
                except Exception: time.sleep(.5)
        finally:
            if p.poll() is None: os.killpg(p.pid, signal.SIGTERM)
            try: p.wait(20)
            except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL); p.wait()
    print(c, "ready" if ok else "NOT READY", "limit", why, "cmd", " ".join(cmd), info["env"], flush=True)
    for l in open(log, errors="replace"):
        if re.search(r"type_k|type_v|K \(|cache_type|kv_unified|disabling kv_rows|n_seq_max|n_ctx +=", l): print("   ", l.strip()[:220])
    if why or not ok: sys.exit("stopped")
