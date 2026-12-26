# vxlab — Virtax on an ephemeral runner

**Run a real single-node Virtax cluster where there is no server:**
on a free GitHub Actions runner, in one workflow, for $0. Then prove it
with a machine, a point, and a fork that diverges.

Virtax needs a Linux host with KVM and kernel ≥ 6.17. Most people trying
it during a hackathon, in CI, or in a classroom do not have a spare
server — and the failures you meet on a borrowed host are silent ones:
a machine that hangs at its first write because the worker is keeping
20 GiB of disk in reserve, an installer that refuses its own documented
address exactly once. vxlab turns those into a preflight with numbers
and a bootstrap that handles them.

## What it does

1. **Preflight with numbers** (`vxlab.py preflight`) — kernel ≥ 6.17,
   `/dev/kvm`, arch, RAM, the outside card/IP, and the disk rule that
   actually bites: free space must cover the pool file **plus** the
   20 GiB reserve the worker holds back, or machine writes wait forever
   with no message naming the disk.
2. **Bootstrap** (`bootstrap.sh`) — self-SSH on the ephemeral host,
   downloads `virtax-install` + `vx` from the official release scripts,
   generates the single-node `cluster.toml`, patches its five
   host-specific values from the host itself (`vxlab.py patch`), dry-runs,
   installs — retrying the same file once, because a fresh single node
   can refuse its documented address on the first `up` and accept it on
   the second — and exports the operator key by path, never printing it.
3. **Demo** (`demo.sh`) — network, boot disk from `busybox:1.37`, a
   machine with egress `none`, state written inside it, a point captured
   while it runs, a fork started from that point (egress restated
   explicitly: a fork does not inherit it), then both machines write
   different lines and each keeps only its own. Timings and ids are
   printed as JSON. `DEMO PASS` only if the fork really diverged.

## How to run

GitHub Actions (the $0 path): push, or run the **vxlab-demo** workflow.
It unit-tests, frees disk, bootstraps Virtax on the runner itself, and
runs the demo. Judges can re-run it from this public repo.

Any Linux host with KVM + kernel ≥ 6.17 + passwordless sudo + systemd:

```sh
python3 -m unittest discover -s tests -v   # local logic, no cluster
bash bootstrap.sh                          # single-node Virtax, here
bash demo.sh                               # machine -> point -> fork
```

## What is new (built during the hackathon, 26 Dec 2026 – 2 Jan 2027)

Everything in this repo: the preflight rules (including the
pool-plus-reserve disk verdict), the `cluster.toml` patcher, the
self-SSH ephemeral bootstrap with the retry-once install, and the
fork-divergence demo. Virtax itself, `vx`, and `virtax-install` are
boxd's; vxlab only drives them through their documented interfaces.
No server was bought or rented: development and the demo run on free
GitHub Actions runners.

## Limits, honestly

- A GitHub runner is ephemeral and nested virtualization there is not
  officially supported; it works today (kernel 7.0, `/dev/kvm` present)
  and can change. vxlab's preflight says so with numbers instead of
  failing halfway.
- Single node: one worker, pool is one file, no live migration.
- The cluster dies with the runner. That is the point — a lab, not
  production.
