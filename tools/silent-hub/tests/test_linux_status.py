import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import core_status

@unittest.skipIf(os.name == "nt", "linux adapter")
class LinuxStatusTest(unittest.TestCase):
    def test_list_processes_shape(self):
        procs = core_status._list_processes_linux(["python3"])
        self.assertTrue(all(set(p) == {"pid", "name", "cmd"} for p in procs))
    def test_unit_states_missing(self):
        states = core_status._systemd_unit_states(["no-such-unit-xyz.service"])
        self.assertIn("no-such-unit-xyz.service", states)
        self.assertNotEqual(states["no-such-unit-xyz.service"], "Running")
    def test_find_matches_linux_name(self):
        svc = {"process": "gmediarender", "match": "gmediarender"}
        procs = [{"pid": 1, "name": "gmediarender", "cmd": "gmediarender -f Speaker"}]
        self.assertEqual(len(core_status.find_matches(svc, procs)), 1)

if __name__ == "__main__":
    unittest.main()
