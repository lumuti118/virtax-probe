import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import vxlab

SAMPLE = '''
[cluster]
ssh = "ubuntu@203.0.113.10"
at = "203.0.113.10"

[[cluster.ranges]]
name = "ports"
blocks = ["203.0.113.10/32"]
only = ["30000-32767"]

[[cluster.ranges]]
name = "hosts"
blocks = ["203.0.113.10/32"]

[cluster.worker]
# outside = "eth0"

[[control]]
name = "ctl-0"

[[worker]]
name = "worker-0"
[worker.storage.pools.local]
file = "/var/lib/virtax/pool"
size = "64GiB"

[[ingress]]
name = "ingress-0"
addresses = ["203.0.113.10"]
'''


class Kernel(unittest.TestCase):
    def test_ok(self):
        self.assertTrue(vxlab.kernel_ok("7.0.0-1020-azure"))
        self.assertTrue(vxlab.kernel_ok("6.17.0"))
        self.assertTrue(vxlab.kernel_ok("6.18.0-boxd6"))

    def test_old(self):
        self.assertFalse(vxlab.kernel_ok("6.8.0-31-generic"))
        self.assertFalse(vxlab.kernel_ok("6.12.1"))
        self.assertFalse(vxlab.kernel_ok(""))


class Disk(unittest.TestCase):
    def test_pool_plus_reserve(self):
        self.assertTrue(vxlab.disk_verdict(40, 8)["ok"])
        self.assertTrue(vxlab.disk_verdict(28, 8)["ok"])

    def test_hang_case(self):
        # 14 GiB free with a 16 GiB pool: install passes, machine hangs.
        v = vxlab.disk_verdict(14, 16)
        self.assertFalse(v["ok"])
        self.assertEqual(v["short_gib"], 22.0)


class Patch(unittest.TestCase):
    def test_patch(self):
        out = vxlab.patch_cluster(SAMPLE, "vxlab-self", "10.1.2.3", "eth0", 8)
        self.assertIn('ssh = "vxlab-self"', out)
        self.assertIn('at = "10.1.2.3"', out)
        self.assertEqual(out.count('blocks = ["10.1.2.3/32"]'), 2)
        self.assertIn('addresses = ["10.1.2.3"]', out)
        self.assertIn('outside = "eth0"', out)
        self.assertIn('size = "8GiB"', out)
        self.assertNotIn("203.0.113.10", out)
        # untouched parts survive
        self.assertIn('only = ["30000-32767"]', out)
        self.assertIn('name = "ctl-0"', out)

    def test_patch_missing_line_raises(self):
        with self.assertRaises(ValueError):
            vxlab.patch_cluster("[cluster]\n", "s", "1.2.3.4", "eth0")


if __name__ == "__main__":
    unittest.main()
