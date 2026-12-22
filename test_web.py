"""Run after installing requirements.txt; uses an isolated temporary SQLite database."""
import os, tempfile, unittest
from app import app

class WebTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old={k:os.environ.get(k) for k in ("SQLITE_PATH","DATABASE_URL","RENDER","GEMINI_API_KEY")}
        os.environ["SQLITE_PATH"]=self.tmp.name+"/test.db"
        for k in ("DATABASE_URL","RENDER","GEMINI_API_KEY"):os.environ.pop(k,None)
        app.config.update(TESTING=True,SESSION_COOKIE_SECURE=False)
        self.c=app.test_client()
        self.token=self.c.get("/api/session").json["csrf"]
    def tearDown(self):
        for k,v in self.old.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
        self.tmp.cleanup()
    def post(self,path,data):
        r=self.c.post(path,json=data,headers={"X-CSRF-Token":self.token})
        if r.is_json and r.json.get("csrf"):self.token=r.json["csrf"]
        return r
    def test_guest_flow_and_query(self):
        self.assertEqual(self.post("/api/guest",{}).status_code,200)
        r=self.post("/api/chat",{"message":"nộp bài tập java vào 8h tối mai"})
        self.assertEqual(r.status_code,200);self.assertEqual(r.json["tasks"][0]["time"],"20:00")
        for text in ("danh sách công việc hiện tại cần làm là gì","việc cần làm hiện tại là gì","ngày mai cần làm gì"):
            r=self.post("/api/chat",{"message":text})
            self.assertIn("nộp bài tập java",r.json["reply"]);self.assertEqual(len(r.json["tasks"]),1)
        self.assertTrue(self.post("/api/tasks/1/complete",{}).json["tasks"][0]["done"])
        self.assertEqual(self.post("/api/tasks/1/delete",{}).json["tasks"],[])
        self.assertEqual(self.post("/api/logout",{}).status_code,200)
    def test_registration_and_persistence(self):
        r=self.post("/api/auth",{"mode":"register","username":"alice","password":"test123","confirm":"test123"})
        self.assertEqual(r.status_code,200)
        self.post("/api/chat",{"message":"thêm báo cáo AI ngày mai"})
        self.post("/api/logout",{})
        self.assertEqual(self.post("/api/auth",{"mode":"login","username":"alice","password":"test123"}).json["tasks"][0]["name"],"báo cáo AI")
    def test_guest_refresh_clears_data(self):
        self.assertEqual(self.post("/api/guest",{}).status_code,200)
        self.post("/api/chat",{"message":"thêm báo cáo AI ngày mai"})
        with self.c.session_transaction() as sess: old_user=sess["user"]
        self.assertEqual(len(self.c.get("/api/session").json["tasks"]),1)
        self.assertEqual(self.c.post("/api/session",json={}).status_code,403)
        self.assertIsNone(self.post("/api/session",{}).json["user"])
        import sqlite3
        with sqlite3.connect(os.environ["SQLITE_PATH"]) as conn:
            for table in ("viec","web_session"):
                self.assertEqual(conn.execute(f"SELECT count(*) FROM {table} WHERE chu=?",(old_user,)).fetchone()[0],0)
        self.assertEqual(self.post("/api/guest",{}).json["tasks"],[])
    def test_registered_refresh_keeps_data(self):
        self.post("/api/auth",{"mode":"register","username":"alice","password":"test123","confirm":"test123"})
        self.post("/api/chat",{"message":"thêm báo cáo AI ngày mai"})
        state=self.post("/api/session",{}).json
        self.assertEqual(state["user"]["name"],"alice")
        self.assertEqual(state["tasks"][0]["name"],"báo cáo AI")
    def test_security(self):
        self.assertEqual(self.c.post("/api/guest",json={}).status_code,403)
        self.assertEqual(self.post("/api/chat",{"message":"xóa việc 1"}).status_code,401)
        self.assertEqual(self.post("/api/guest",{}).status_code,200)
        other=app.test_client();token=other.get("/api/session").json["csrf"]
        other.post("/api/guest",json={},headers={"X-CSRF-Token":token})
        self.post("/api/chat",{"message":"thêm báo cáo AI ngày mai"})
        self.assertEqual(other.get("/api/session").json["tasks"],[])
if __name__=="__main__":unittest.main()
