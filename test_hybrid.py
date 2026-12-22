"""Regression tests. All API responses mocked; no calls, no API key, no production DB."""
import unittest
import datetime as dt
import json
from unittest.mock import patch
from bot import Bot
from train import huan_luyen
from nlp import bay_gio, tach
from llm import Gemini, FIELDS

def plan(action, **kw):
    p={k:0 if k=='task_id' else '' for k in FIELDS}; p.update(action=action,**kw); return p

class FakeGemini:
    enabled=True
    error=''
    def __init__(self, plans): self.plans=list(plans); self.calls=[]
    def interpret(self,*args): self.calls.append(args); return self.plans.pop(0) if self.plans else None

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.model=huan_luyen()
    def setUp(self):
        self.b=Bot(':memory:',model=self.model,chu='alice')
        self.today=bay_gio().date(); self.tomorrow=self.today+dt.timedelta(days=1)
        for name,day,time,priority,done,user,no in (
            ('ăn sáng',self.today,'00:00','Cao',0,'alice',1),
            ('đi tập thể dục',self.tomorrow,'15:00','Trung bình',0,'alice',2),
            ('nộp bài tập java',self.today,'12:00','Cao',1,'alice',3),
            ('bí mật Bob',self.today,'23:59','Cao',0,'bob',1),
        ):
            self.b.chay('INSERT INTO viec(ten,ngay,gio,uu_tien,xong,chu,so) VALUES(?,?,?,?,?,?,?)',(name,day.isoformat(),time,priority,done,user,no))
    def tearDown(self): self.b.db.close()
    def test_pending_only(self):
        r=self.b.tra_loi('danh sách công việc cần làm là gì')
        self.assertIn('ăn sáng',r); self.assertIn('đi tập thể dục',r); self.assertNotIn('java',r); self.assertNotIn('bí mật',r)
    def test_completed_only(self):
        r=self.b.tra_loi('việc đã hoàn thành là gì'); self.assertIn('java',r); self.assertNotIn('ăn sáng',r)
    def test_all(self):
        r=self.b.tra_loi('xem tất cả deadline'); self.assertIn('java',r); self.assertIn('ăn sáng',r)
    def test_count(self):
        r=self.b.tra_loi('có bao nhiêu việc chưa hoàn thành'); self.assertIn('2 công việc',r); self.assertNotIn('ăn sáng',r)
    def test_date_followup(self):
        self.assertIn('ăn sáng',self.b.tra_loi('hôm nay có deadline gì'))
        r=self.b.tra_loi('thế còn ngày mai?'); self.assertIn('đi tập thể dục',r); self.assertNotIn('ăn sáng',r)
    def test_overdue(self):
        r=self.b.tra_loi('việc nào quá hạn'); self.assertIn('ăn sáng',r); self.assertNotIn('java',r)
    def test_urgent_only_one(self):
        r=self.b.tra_loi('việc nào cần làm trước'); self.assertIn('ăn sáng',r); self.assertNotIn('đi tập thể dục',r)
    def test_query_named_and_priority(self):
        self.assertIn('java',self.b.tra_loi('tìm deadline bài tập java'))
        r=self.b.tra_loi('việc nào ưu tiên cao'); self.assertIn('ăn sáng',r); self.assertNotIn('java',r)
    def test_status_question_not_mutation(self):
        r=self.b.tra_loi('hoàn thành việc 1 chưa?'); self.assertIn('Không',r); self.assertEqual(self.b.ds('so=1')[0][5],0)
    def test_local_mutations(self):
        self.b.tra_loi('thêm báo cáo AI thứ sáu 8 giờ sáng'); self.assertIn('báo cáo AI',[r[1] for r in self.b.ds()])
        self.b.tra_loi('sửa việc 2 sang 19h'); self.assertEqual(self.b.ds('so=2')[0][3],'19:00')
        self.b.tra_loi('hoàn thành việc 2'); self.assertEqual(self.b.ds('so=2')[0][5],1)
        self.b.tra_loi('xóa việc 2'); self.assertFalse(self.b.ds('so=2'))
    def test_llm_context_update(self):
        g=FakeGemini([plan('sua',task_id=2,time='17:00')]); self.b.gemini=g
        self.b.tra_loi('ngày mai có việc gì')
        r=self.b.tra_loi('Bạn có thể dời việc đó sang 17h được không?'); self.assertIn('17:00',r); self.assertEqual(self.b.ds('so=2')[0][3],'17:00')
        self.assertEqual(self.b.last_engine,'ML + Gemini'); self.assertIn('confidence',g.calls[0][2])
    def test_llm_create_and_followup(self):
        g=FakeGemini([plan('them',name='đọc tài liệu'),plan('them',name='đọc tài liệu',date=self.tomorrow.isoformat(),time='20:00')]); self.b.gemini=g
        self.assertIn('ngày',self.b.tra_loi('ghi giúp mình đọc tài liệu'))
        self.assertIn('đọc tài liệu',self.b.tra_loi('mai 20h')); self.assertIn('đọc tài liệu',[x[1] for x in self.b.ds()])
    def test_llm_write_guard(self):
        self.b.gemini=FakeGemini([plan('xoa',task_id=1)])
        self.b.tra_loi('tìm deadline ăn sáng'); self.assertTrue(self.b.ds('so=1'))
    def test_llm_invalid_time(self):
        self.b.gemini=FakeGemini([plan('sua',task_id=1,time='99:00')])
        self.assertIn('chưa hợp lệ',self.b.tra_loi('sửa việc 1 giờ 99:00')); self.assertEqual(self.b.ds('so=1')[0][3],'00:00')
    def test_llm_deletion_confirmation(self):
        self.b.gemini=FakeGemini([plan('xoa',target='ăn sáng')])
        self.assertIn('đồng ý',self.b.tra_loi('xóa ăn sáng')); self.assertTrue(self.b.ds('so=1'))
        self.b.tra_loi('đồng ý'); self.assertFalse(self.b.ds('so=1'))
        self.assertEqual(self.b.db.execute("SELECT count(*) FROM viec WHERE chu='bob'").fetchone()[0],1)
    def test_api_failure(self):
        self.b.gemini=FakeGemini([None])
        self.assertIn('ăn sáng',self.b.tra_loi('tìm deadline ăn sáng và ưu tiên cao')); self.assertIn('không khả dụng',self.b.last_engine)
    def test_time_parser(self):
        e=tach('thêm báo cáo 8h 30/12'); self.assertEqual(e['gio'],'08:00'); self.assertTrue(e['ngay'].endswith('12-30'))
    def test_screenshot_fast_create(self):
        g=FakeGemini([]); self.b.gemini=g
        self.assertIn('nộp bài tập ai',self.b.tra_loi('nộp bài tập ai vào ngày mai lúc 8h tối'))
        row=next(r for r in self.b.ds() if r[1]=='nộp bài tập ai')
        self.assertEqual((row[2],row[3]),(self.tomorrow.isoformat(),'20:00'))
        self.assertEqual(g.calls,[])
    def test_fast_create_missing_fields(self):
        g=FakeGemini([]); self.b.gemini=g
        self.assertIn('tên công việc',self.b.tra_loi('thêm'))
        self.assertIn('ngày đến hạn',self.b.tra_loi('nộp báo cáo AI'))
        self.assertIn('20:00',self.b.tra_loi('mai 8h tối'))
        self.assertEqual(g.calls,[])
    def test_fast_pending_after_query(self):
        g=FakeGemini([]); self.b.gemini=g
        self.b.tra_loi('hôm nay có deadline gì')
        self.b.tra_loi('thêm báo cáo AI')
        self.assertIn('báo cáo AI',self.b.tra_loi('mai'))
        self.assertEqual(g.calls,[])
    def test_fast_explicit_ops(self):
        g=FakeGemini([]); self.b.gemini=g
        self.b.tra_loi('sửa việc 2 sang 17h')
        self.assertEqual(self.b.ds('so=2')[0][3],'17:00')
        self.b.tra_loi('hoàn thành việc 2'); self.assertEqual(self.b.ds('so=2')[0][5],1)
        self.b.tra_loi('xóa việc 2'); self.assertFalse(self.b.ds('so=2'))
        self.assertEqual(g.calls,[])
    def test_local_greeting(self):
        g=FakeGemini([]); self.b.gemini=g
        self.assertLess(len(self.b.tra_loi('xin chào')),100); self.assertEqual(g.calls,[])
    def test_query_not_create(self):
        g=FakeGemini([plan('them',name='nộp bài tập AI',date=self.tomorrow.isoformat())]); self.b.gemini=g
        before=self.b.ds()
        self.b.tra_loi('nộp bài tập AI ngày mai có đúng không?')
        self.assertEqual(self.b.ds(),before)
    def test_cooldown(self):
        g=FakeGemini([None]); self.b.gemini=g
        self.b.tra_loi('tìm deadline ăn sáng và ưu tiên cao')
        self.b.tra_loi('tìm deadline ăn sáng và ưu tiên cao')
        self.assertEqual(len(g.calls),1)
    def test_exact_java_and_reordered_time(self):
        g=FakeGemini([]); self.b.gemini=g
        for c in ('nộp bài tập java vào 8h tối mai','mai 8h tối nộp báo cáo AI','bài tập AI 20h mai'):
            r=self.b.tra_loi(c)
            self.assertIn('20:00',r)
            self.assertIn(self.tomorrow.strftime('%d/%m/%Y'),r)
        self.assertEqual(g.calls,[])

    def test_implicit_without_date(self):
        g=FakeGemini([]); self.b.gemini=g
        self.assertIn('ngày đến hạn',self.b.tra_loi('nộp bài tập AI'))
        self.assertIn('20:00',self.b.tra_loi('mai 20h'))
        self.assertEqual(g.calls,[])

    def test_reply_name_keeps_date(self):
        g=FakeGemini([]); self.b.gemini=g
        self.assertIn('tên công việc',self.b.tra_loi('thêm mai 20h'))
        self.assertIn('20:00',self.b.tra_loi('nộp bài tập AI'))
        self.assertEqual(g.calls,[])
    def test_screenshot_synonym_queries_are_same(self):
        g=FakeGemini([]); self.b.gemini=g
        before=self.b.ds()
        for c in ('danh sách công việc hiện tại cần làm là gì','việc cần làm hiện tại là gì','danh sách công việc','hiện tại cần làm gì','còn việc gì cần làm không'):
            r=self.b.tra_loi(c)
            self.assertIn('ăn sáng',r); self.assertIn('đi tập thể dục',r); self.assertNotIn('java',r)
        self.assertEqual(self.b.ds(),before);self.assertEqual(g.calls,[])

    def test_question_never_creates_new_task(self):
        g=FakeGemini([]); self.b.gemini=g
        before=self.b.ds()
        self.assertIn('đi tập thể dục',self.b.tra_loi('ngày mai cần làm gì'))
        self.assertIn('đi tập thể dục',self.b.tra_loi('mai phải nộp gì'))
        self.assertIn('ăn sáng',self.b.tra_loi('hôm nay phải làm những việc gì'))
        self.assertEqual(self.b.ds(),before);self.assertEqual(g.calls,[])

    def test_current_count(self):
        self.assertIn('2 công việc',self.b.tra_loi('hiện tại có bao nhiêu công việc chưa hoàn thành'))
    def test_priority_question_screenshot(self):
        g=FakeGemini([]); self.b.gemini=g
        self.b.chay("UPDATE viec SET xong=1 WHERE chu=? AND so=1",("alice",))
        before=self.b.ds()
        for c in ("công việc cần ưu tiên hiện tại là gì","công việc cần ưu tiên","cần ưu tiên việc nào"):
            r=self.b.tra_loi(c)
            self.assertIn("đi tập thể dục",r); self.assertNotIn("java",r)
        self.assertEqual(self.b.ds(),before); self.assertEqual(g.calls,[])
    def test_faq_priority_no_query(self):
        g=FakeGemini([]); self.b.gemini=g
        before=self.b.ds()
        for c in ("bot tính toán ưu tiên công việc thông qua điều kiện gì","tính toán ưu tiên công việc thông qua điều kiện gì","tiêu chí xếp ưu tiên là gì"):
            r=self.b.tra_loi(c)
            self.assertIn("Cao đứng trước",r); self.assertIn("hạn sớm hơn",r)
            self.assertNotIn("ăn sáng",r)
        self.assertEqual(self.b.ds(),before); self.assertEqual(g.calls,[])
    def test_faq_capabilities(self):
        g=FakeGemini([]); self.b.gemini=g
        self.assertIn("Machine Learning",self.b.tra_loi("bot dùng công nghệ gì"))
        self.assertIn("giúp bạn ghi nhớ",self.b.tra_loi("bot đáp ứng nhu cầu gì"))
        self.assertIn("Ví dụ",self.b.tra_loi("cách tạo deadline"))
        self.assertEqual(g.calls,[])
    def test_faq_gemini_cannot_write(self):
        g=FakeGemini([plan("xoa",task_id=1)]); self.b.gemini=g
        before=self.b.ds()
        self.b.tra_loi("giải thích cách hệ thống deadlinebot hoạt động khi nhận một câu không rõ")
        self.assertEqual(self.b.ds(),before)
    def test_completion_followup_across_requests(self):
        g=FakeGemini([]); self.b.gemini=g
        self.assertIn("công việc nào",self.b.tra_loi("hoàn thành việc rồi"))
        self.assertEqual(self.b.context["pending"]["action"],"hoan_thanh")
        # Simulate Flask creating a new Bot and restoring serialized session context.
        b=Bot(model=self.model,chu="alice",gemini=g,connection=self.b.db)
        b.context=json.loads(json.dumps(self.b.context))
        self.assertIn("không tìm thấy",b.tra_loi("999"))
        self.assertIn("đã hoàn thành",b.tra_loi("1"))
        self.assertEqual(b.ds("so=1")[0][5],1)
        self.assertEqual(b.ds("so=2")[0][5],0)
        self.assertNotIn("pending",b.context); self.assertEqual(g.calls,[])
    def test_completion_followup_name_and_cancel(self):
        g=FakeGemini([]); self.b.gemini=g
        self.b.tra_loi("hoàn thành việc rồi")
        self.b.tra_loi("hủy")
        self.assertEqual(self.b.ds("so=1")[0][5],0)
        self.b.tra_loi("hoàn thành việc rồi")
        self.assertIn("đã hoàn thành",self.b.tra_loi("đi tập thể dục"))
        self.assertEqual(self.b.ds("so=2")[0][5],1)
        self.assertEqual(g.calls,[])
    def test_empty_list_and_count_are_explicit(self):
        self.b.chay("DELETE FROM viec WHERE chu=?",("alice",))
        for phrase in ("danh sách công việc hiện tại là gì","danh sách công việc"):
            self.assertIn("chưa có công việc nào trong danh sách",self.b.tra_loi(phrase))
        self.assertIn("0 công việc",self.b.tra_loi("có bao nhiêu công việc chưa hoàn thành"))
        self.assertIn("chưa có việc cần ưu tiên",self.b.tra_loi("công việc cần ưu tiên hiện tại là gì"))
    def test_empty_filtered_results_are_specific(self):
        self.b.chay("UPDATE viec SET xong=1 WHERE chu=? AND so=2",("alice",))
        r=self.b.tra_loi("danh sách công việc cần làm ngày mai là gì")
        self.assertIn("ngày mai",r);self.assertIn("không có công việc cần làm",r)
        self.b.chay("UPDATE viec SET xong=1 WHERE chu=?",("alice",))
        self.assertIn("đã hoàn thành tất cả",self.b.tra_loi("danh sách công việc cần làm"))
        self.assertIn("không có công việc nào quá hạn",self.b.tra_loi("việc nào quá hạn"))
        self.assertIn("mức ưu tiên cao",self.b.tra_loi("việc nào ưu tiên cao"))
    def test_screenshot_database_subject_is_new_task(self):
        g=FakeGemini([]);self.b.gemini=g
        self.b.context["pending"]={"action":"sua","task_id":2,"target":"đi tập thể dục"}
        old=self.b.ds("so=2")[0]
        with patch("bot.bay_gio",return_value=dt.datetime(2026,12,22,10)):
            r=self.b.tra_loi("Ôn thi cơ sở dữ liệu lúc 7h tối thứ Sáu tuần này.")
        self.assertIn("Ôn thi cơ sở dữ liệu",r)
        row=next(r for r in self.b.ds() if r[1]=="Ôn thi cơ sở dữ liệu")
        self.assertEqual(row[2:5],("2026-12-25","19:00","Trung bình"))
        self.assertEqual(self.b.ds("so=2")[0],old);self.assertEqual(g.calls,[])
        self.assertIn("lưu trong cơ sở dữ liệu",self.b.tra_loi("dữ liệu của mình có bị mất không"))
    def test_screenshot_batch_preserves_previous_task(self):
        g=FakeGemini([plan("uu_tien",task_id=2,priority="Cao")]);self.b.gemini=g
        self.b.context["pending"]={"action":"sua","task_id":2,"target":"đi tập thể dục"}
        before=self.b.ds()
        with patch("bot.bay_gio",return_value=dt.datetime(2026,12,22,10)):
            r=self.b.tra_loi("Sáng mai 8h họp nhóm làm đồ án, ưu tiên cao.\nCuối tuần phải hoàn thành slide thuyết trình.\nĐóng học phí trước 17h ngày 30/12, việc này khá gấp.\nĐọc tài liệu tiếng Anh vào 3 ngày nữa, ưu tiên thấp.")
        self.assertIn("4 deadline mới",r)
        actual={x[1]:x[2:5] for x in self.b.ds() if x not in before}
        self.assertEqual(actual,{
            "họp nhóm làm đồ án":("2026-12-23","08:00","Cao"),
            "hoàn thành slide thuyết trình":("2026-12-27","23:59","Trung bình"),
            "Đóng học phí":("2026-12-30","17:00","Cao"),
            "Đọc tài liệu tiếng Anh":("2026-12-25","23:59","Thấp")})
        for row in before:self.assertIn(row,self.b.ds())
        self.assertEqual(g.calls,[]);self.assertNotIn("pending",self.b.context)
    def test_batch_invalid_never_mutates(self):
        before=self.b.ds()
        r=self.b.tra_loi("Thêm báo cáo AI ngày mai\nXóa việc 1")
        self.assertIn("chưa thay đổi công việc nào",r);self.assertEqual(self.b.ds(),before)
        r=self.b.tra_loi("Thêm báo cáo AI ngày mai\nĐọc sách")
        self.assertIn("dòng 2",r);self.assertEqual(self.b.ds(),before)
    def test_batch_sqlite_rolls_back_on_error(self):
        import sqlite3
        before=self.b.ds()
        self.b.db.execute("CREATE TRIGGER fail_batch BEFORE INSERT ON viec WHEN NEW.ten='Đọc sách' BEGIN SELECT RAISE(ABORT, 'test'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.b.tra_loi("Thêm báo cáo AI ngày mai\nĐọc sách ngày mai")
        self.assertEqual(self.b.ds(),before)
    def test_declarative_completion_screenshot(self):
        g=FakeGemini([]);self.b.gemini=g
        r=self.b.tra_loi("Tôi đã làm xong công việc số 1.")
        self.assertIn("đã đánh dấu hoàn thành",r)
        self.assertEqual(self.b.ds("so=1")[0][5],1)
        self.assertEqual(self.b.ds("so=2")[0][5],0)
        self.assertEqual(g.calls,[])
        self.assertIn("từ trước",self.b.tra_loi("Tôi đã làm xong công việc số 1."))
    def test_completion_declarations_by_name_and_subject(self):
        g=FakeGemini([]);self.b.gemini=g
        self.assertIn("đã đánh dấu hoàn thành",self.b.tra_loi("Mình đã làm xong đi tập thể dục rồi"))
        self.assertIn("đã đánh dấu hoàn thành",self.b.tra_loi("Công việc số 1 đã hoàn thành"))
        self.assertEqual(g.calls,[])
    def test_completion_question_never_mutates(self):
        g=FakeGemini([plan("hoan_thanh",task_id=1)]);self.b.gemini=g
        before=self.b.ds()
        for c in ("Tôi đã làm xong công việc số 1 chưa?","Tôi chưa làm xong công việc số 1","Việc nào đã hoàn thành?"):
            self.b.tra_loi(c)
            self.assertEqual(self.b.ds(),before)
    def test_priority_selection_reordered_words_and_reason(self):
        g=FakeGemini([]);self.b.gemini=g
        for c in ("Tôi nên ưu tiên công việc nào trước?","Nên làm công việc nào trước?","Việc gì cần ưu tiên?","Tôi nên ưu tiên việc nào?"):
            r=self.b.tra_loi(c)
            self.assertIn("Bạn nên ưu tiên",r);self.assertIn("ăn sáng",r)
            self.assertNotIn("đi tập thể dục",r)
        reason=self.b.tra_loi("Tại sao công việc đó lại được ưu tiên?")
        self.assertIn("ăn sáng",reason);self.assertIn("mức ưu tiên Cao",reason)
        self.assertEqual(g.calls,[])
    def test_shifted_time_prefix(self):
        g=FakeGemini([]);self.b.gemini=g
        now=dt.datetime(2026,12,22,10)
        with patch("bot.bay_gio",return_value=now):
            self.b.tra_loi("Sáng thứ Sáu tuần này lúc 9h họp nhóm, ưu tiên cao.")
            self.b.tra_loi("Chiều thứ Sáu tuần này lúc 3h tập thể dục.")
        rows={r[1]:r[2:5] for r in self.b.ds()}
        self.assertEqual(rows["họp nhóm"],("2026-12-25","09:00","Cao"))
        self.assertEqual(rows["tập thể dục"],("2026-12-25","15:00","Trung bình"))
        self.assertEqual(g.calls,[])
    def test_followup_all_requires_confirmation(self):
        g=FakeGemini([]);self.b.gemini=g;before=self.b.ds()
        self.b.tra_loi("Tôi đã làm xong công việc rồi")
        self.assertIn("2 công việc",self.b.tra_loi("tất cả"))
        self.assertEqual(self.b.ds(),before)
        self.assertIn("đã đánh dấu hoàn thành 2",self.b.tra_loi("đồng ý"))
        self.assertTrue(all(r[5] for r in self.b.ds()))
        self.assertEqual(self.b.db.execute("SELECT xong FROM viec WHERE chu='bob'").fetchone()[0],0)
        self.assertEqual(g.calls,[])
    def test_completion_multiple_dates_screenshot(self):
        g=FakeGemini([]);self.b.gemini=g
        self.b.chay("UPDATE viec SET ngay=? WHERE chu=? AND so=1",("2026-12-23","alice"))
        self.b.chay("UPDATE viec SET ngay=? WHERE chu=? AND so=2",("2026-12-27","alice"))
        self.b.chay("INSERT INTO viec(ten,ngay,gio,uu_tien,xong,chu,so) VALUES(?,?,?,?,?,?,?)",("học phí","2026-12-30","17:00","Cao",0,"alice",4))
        before=self.b.ds()
        with patch("bot.bay_gio",return_value=dt.datetime(2026,12,22,10)):
            r=self.b.tra_loi("Tôi đã làm xong công việc ngày mai và hôm 27 rồi")
        self.assertIn("2 công việc",r);self.assertIn("ăn sáng",r);self.assertIn("đi tập thể dục",r)
        self.assertNotIn("học phí",r);self.assertEqual(self.b.ds(),before)
        self.assertIn("đã đánh dấu hoàn thành 2",self.b.tra_loi("đồng ý"))
        self.assertEqual(self.b.ds("so=4")[0][5],0);self.assertEqual(g.calls,[])
    def test_bulk_confirmation_cancel_and_changed_data(self):
        self.b.tra_loi("Tôi đã làm xong tất cả công việc")
        self.b.tra_loi("hủy")
        self.assertEqual(len(self.b.ds("xong=0")),2)
        self.b.tra_loi("Tôi đã làm xong tất cả công việc")
        self.b.chay("UPDATE viec SET gio=? WHERE chu=? AND so=2",("22:00","alice"))
        r=self.b.tra_loi("đồng ý")
        self.assertIn("đã thay đổi",r);self.assertEqual(len(self.b.ds("xong=0")),2)
    def test_api_http_payload(self):
        class Resp:
            def __enter__(self): return self
            def __exit__(self,*a): pass
            def read(self): return json.dumps({'candidates':[{'content':{'parts':[{'text':json.dumps(plan('hoi_dap',reply='Chào bạn'))}]}}]}).encode()
        with patch('urllib.request.urlopen',return_value=Resp()) as call:
            g=Gemini('test-key'); result=g.interpret('chào',bay_gio(),{'intent':'khac','confidence':0.5})
            self.assertEqual(result['action'],'hoi_dap'); req=call.call_args.args[0]; self.assertNotIn('test-key',req.full_url)
            payload=json.loads(req.data); self.assertEqual(payload['generationConfig']['responseMimeType'],'application/json')
            self.assertNotIn('test-key',req.data.decode())
if __name__=='__main__': unittest.main()
