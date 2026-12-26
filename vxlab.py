#!/usr/bin/env python3
"""vxlab — preflight + cluster.toml patching for Virtax on an ephemeral runner.

Stdlib only. Two jobs:
  preflight   decide, with numbers, whether this host can run a single-node
              Virtax cluster (kernel, KVM, RAM, and the disk reserve the
              worker keeps free — the failure that otherwise shows up only
              as a machine hanging at its first write).
  patch       rewrite the five host-specific values in the single-node
              cluster.toml that `virtax-install init --example single-node`
              writes, from what this host actually is.
"""
import argparse, json, os, platform, re, shutil, socket, subprocess, sys

GIB = 1024 ** 3
# The worker holds machine writes while free space is under this reserve
# (20 GiB, or 2% of the filesystem when that is more).
RESERVE_GIB = 20


def kernel_tuple(release):
    m = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?", release or "")
    return tuple(int(x or 0) for x in m.groups()) if m else (0, 0, 0)


def kernel_ok(release, minimum=(6, 17, 0)):
    return kernel_tuple(release) >= minimum


def disk_verdict(free_gib, pool_gib, reserve_gib=RESERVE_GIB):
    """Free space must cover the pool file AND the reserve left after it."""
    need = pool_gib + reserve_gib
    return {"free_gib": round(free_gib, 1), "pool_gib": pool_gib,
            "reserve_gib": reserve_gib, "need_gib": need,
            "ok": free_gib >= need,
            "short_gib": round(max(0.0, need - free_gib), 1)}


def default_route():
    """(card, ipv4) of the route out, or (None, None)."""
    try:
        out = subprocess.run(["ip", "-j", "route", "get", "1.1.1.1"],
                             capture_output=True, text=True, timeout=5).stdout
        r = json.loads(out)[0]
        return r.get("dev"), r.get("prefsrc")
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("1.1.1.1", 80))
        ip = s.getsockname()[0]
        s.close()
        return None, ip
    except Exception:
        return None, None


def preflight(pool_gib=8, path="/"):
    checks = []
    rel = platform.release()
    checks.append({"name": "kernel>=6.17", "value": rel, "ok": kernel_ok(rel)})
    kvm = os.path.exists("/dev/kvm")
    checks.append({"name": "/dev/kvm", "value": "present" if kvm else "absent",
                   "ok": kvm and os.access("/dev/kvm", os.R_OK | os.W_OK)})
    checks.append({"name": "arch", "value": platform.machine(),
                   "ok": platform.machine() in ("x86_64", "aarch64")})
    mem_gib = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / GIB
    checks.append({"name": "ram>=4GiB", "value": round(mem_gib, 1), "ok": mem_gib >= 4})
    free_gib = shutil.disk_usage(path).free / GIB
    dv = disk_verdict(free_gib, pool_gib)
    checks.append({"name": "disk pool+reserve", "value": dv, "ok": dv["ok"]})
    card, ip = default_route()
    checks.append({"name": "outside card/ip", "value": [card, ip],
                   "ok": bool(card and ip)})
    return {"ok": all(c["ok"] for c in checks), "checks": checks,
            "card": card, "ip": ip, "pool_gib": pool_gib}


def patch_cluster(text, ssh, ip, card, pool_gib=8):
    """Rewrite host-specific values in a single-node cluster.toml.

    Only lines the one-server guide says to change, plus pool size.
    Everything else (node names, ranges' ports, optional parts) is left
    exactly as `init` wrote it.
    """
    def sub1(pattern, repl, s, what):
        s2, n = re.subn(pattern, repl, s, count=1, flags=re.M)
        if n == 0:
            raise ValueError(f"cluster.toml: no line to patch for {what}")
        return s2

    text = sub1(r'^(\s*ssh\s*=\s*)"[^"]*"', rf'\g<1>"{ssh}"', text, "ssh")
    text = sub1(r'^(\s*at\s*=\s*)"[^"]*"', rf'\g<1>"{ip}"', text, "at")
    # both ranges' blocks
    text, n = re.subn(r'^(\s*blocks\s*=\s*)\[[^\]]*\]',
                      rf'\g<1>["{ip}/32"]', text, flags=re.M)
    if n == 0:
        raise ValueError("cluster.toml: no range blocks to patch")
    text = sub1(r'^(\s*addresses\s*=\s*)\[[^\]]*\]',
                rf'\g<1>["{ip}"]', text, "ingress addresses")
    if re.search(r'^\s*outside\s*=', text, re.M):
        text = sub1(r'^(\s*outside\s*=\s*)"[^"]*"', rf'\g<1>"{card}"',
                    text, "outside")
    else:
        text = sub1(r'^(\[cluster\.worker\]\s*)$',
                    rf'\g<1>\noutside = "{card}"', text, "[cluster.worker]")
    if re.search(r'^\s*size\s*=\s*"[\d.]+ ?GiB"', text, re.M):
        text = sub1(r'^(\s*size\s*=\s*)"[\d.]+ ?GiB"',
                    rf'\g<1>"{pool_gib}GiB"', text, "pool size")
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(prog="vxlab")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("preflight")
    p.add_argument("--pool-gib", type=int, default=8)
    p.add_argument("--path", default="/")
    q = sub.add_parser("patch")
    q.add_argument("file")
    q.add_argument("--ssh", required=True)
    q.add_argument("--ip", required=True)
    q.add_argument("--card", required=True)
    q.add_argument("--pool-gib", type=int, default=8)
    a = ap.parse_args(argv)
    if a.cmd == "preflight":
        r = preflight(a.pool_gib, a.path)
        print(json.dumps(r, indent=2))
        return 0 if r["ok"] else 1
    with open(a.file) as f:
        text = f.read()
    with open(a.file, "w") as f:
        f.write(patch_cluster(text, a.ssh, a.ip, a.card, a.pool_gib))
    print(f"patched {a.file}: ssh={a.ssh} ip={a.ip} card={a.card} pool={a.pool_gib}GiB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
