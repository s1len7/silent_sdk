import os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agent_sessions import HermesAdapter

class HermesTest(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db"); os.close(fd)
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE sessions (id TEXT, source TEXT, model TEXT, title TEXT, started_at REAL, ended_at REAL, message_count INTEGER)")
        con.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, timestamp REAL, tool_name TEXT)")
        con.execute("INSERT INTO sessions VALUES ('s1','local','m1','t',100,200,2)")
        con.execute("INSERT INTO messages (session_id,role,content,timestamp,tool_name) VALUES ('s1','user','hi',100,'')")
        con.execute("INSERT INTO messages (session_id,role,content,timestamp,tool_name) VALUES ('s1','assistant','yo',101,'')")
        con.commit(); con.close()
    def tearDown(self): os.unlink(self.db)
    def test_list_and_read(self):
        a = HermesAdapter(self.db)
        s = a.list_sessions(); self.assertEqual(s[0].id, "s1"); self.assertEqual(s[0].message_count, 2)
        m = a.read_session("s1"); self.assertEqual([x.content for x in m], ["hi", "yo"])
    def test_missing_db(self):
        with self.assertRaises(FileNotFoundError): HermesAdapter(self.db + ".nope").list_sessions()

if __name__ == "__main__": unittest.main()
