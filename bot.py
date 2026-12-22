import hashlib, os, re, sqlite3, datetime as dt, time
from functools import lru_cache
from nlp import tach, bo_dau, bay_gio
from train import huan_luyen
from hoidap import HoiDap, DU_LIEU, faq_route
from dialogue import norm, query_info, read_question, completion_statement

HUONG_DAN = """Mình có thể giúp bạn:
1. Tạo deadline: cho mình biết tên việc, ngày hạn, giờ và mức ưu tiên (nếu có).
2. Xem danh sách công việc đang cần làm.
3. Tra cứu deadline theo tên việc hoặc theo ngày.
4. Cập nhật ngày, giờ hoặc tên của một công việc.
5. Đặt mức ưu tiên: cao, trung bình hoặc thấp.
6. Đánh dấu công việc đã hoàn thành.
7. Xóa công việc không còn cần nữa.
Khi sửa, xóa hoặc đánh dấu hoàn thành, bạn nhớ kèm mã số của công việc nhé."""
HELP = "Chào bạn! Mình là DeadlineBot, giúp bạn ghi nhớ và theo dõi các hạn công việc.\n\n" + HUONG_DAN + "\n\nHôm nay bạn muốn mình hỗ trợ việc gì?"
THU = ["thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật"]

@lru_cache(maxsize=1)
def hoi_dap_cache():
    return HoiDap()

class Bot:
    def __init__(self, db="deadline_v2.db", model=None, chu="", gemini=None, connection=None):
        self.chu = chu
        self.gemini = gemini
        self.context = {}
        self.last_engine = "ML + luật"
        self.db = connection if connection is not None else sqlite3.connect(db, check_same_thread=False)
        if connection is None:
            self.db.execute("CREATE TABLE IF NOT EXISTS viec(id INTEGER PRIMARY KEY AUTOINCREMENT, ten TEXT, ngay TEXT, gio TEXT, uu_tien TEXT, xong INTEGER DEFAULT 0, chu TEXT)")
            self.db.execute("CREATE TABLE IF NOT EXISTS tk(ten TEXT PRIMARY KEY, muoi BLOB, mk BLOB)")
            self.nang_cap()
        self.hoidap = hoi_dap_cache()
        self.model = model or huan_luyen()

    def nang_cap(self):
        if "so" not in [c[1] for c in self.db.execute("PRAGMA table_info(viec)")]:
            self.chay("ALTER TABLE viec ADD COLUMN so INTEGER", ())
            self.chay("UPDATE viec SET so=id", ())

    def xong_viec(self, so):
        self.chay("UPDATE viec SET xong=1 WHERE so=? AND chu=?", (so, self.chu))

    def xoa_viec(self, so):
        self.chay("DELETE FROM viec WHERE so=? AND chu=?", (so, self.chu))

    def ds(self, where="TRUE", args=()):
        return self.db.execute(f"SELECT so,ten,ngay,gio,uu_tien,xong FROM viec WHERE chu=? AND ({where}) ORDER BY xong, ngay, gio", (self.chu, *args)).fetchall()

    def _bam(self, mk, muoi):
        return hashlib.pbkdf2_hmac("sha256", mk.encode(), muoi, 100_000)

    def dang_ky(self, ten, mk):
        if not ten or len(mk) < 6: return False
        muoi = os.urandom(16)
        try: self.chay("INSERT INTO tk VALUES(?,?,?)", (ten, muoi, self._bam(mk, muoi)))
        except sqlite3.IntegrityError: return False
        return True

    def dang_nhap(self, ten, mk):
        r = self.db.execute("SELECT muoi, mk FROM tk WHERE ten=?", (ten,)).fetchone()
        return bool(r) and __import__("hmac").compare_digest(self._bam(mk, bytes(r[0])), bytes(r[1]))

    def chay(self, sql, args):
        self.db.execute(sql, args); self.db.commit()

    def hien(self, rows):
        if not rows: return "Hiện không có công việc nào phù hợp."
        out, nay = [], bay_gio()
        for i, ten, ngay, gio, ut, xong in rows:
            d = dt.date.fromisoformat(ngay); n = (d - nay.date()).days
            if xong: tt = "đã hoàn thành"
            elif f"{ngay} {gio}" < nay.strftime("%Y-%m-%d %H:%M"): tt = "chưa hoàn thành, ĐÃ QUÁ HẠN"
            else: tt = "chưa hoàn thành, " + ("hạn ngay hôm nay" if n == 0 else f"còn {n} ngày")
            out.append(f"Công việc {'đã hoàn thành' if xong else 'cần làm'}: {ten}\n   Mã số: {i}\n   Hạn: {gio}, {THU[d.weekday()]} ngày {d:%d/%m/%Y}\n   Mức ưu tiên: {ut}\n   Tình trạng: {tt}")
        return "\n\n".join(out)

    def y_dinh(self, c):
        p = self.model.predict_proba([c])[0]
        return self.model.classes_[p.argmax()] if p.max() >= .35 else "khac"

    def phan_loai(self, c):
        y, e, s = self.y_dinh(c), tach(c), bo_dau(c).strip()
        # luật ưu tiên cho các lệnh rõ ràng ở đầu câu (phương pháp kết hợp)
        for p, v in (("them ", "them"), ("tao ", "them"), ("xoa ", "xoa"), ("sua ", "sua"), ("doi ", "sua"), ("tim ", "tra_cuu"), ("hoan thanh ", "hoan_thanh")):
            if s.startswith(p): y = v
        if y == "sua" and "uu_tien" in e and "ngay" not in e and "gio" not in e: y = "uu_tien"
        return y

    BO = set("xoa sua doi cap nhat hoan thanh danh dau xong viec cong deadline uu tien muc do cao thap trung binh gap khan sang thanh ten gio ngay han "
             "minh toi da roi r nhe nha di cho cai giup hay len xuong la de bo huy muon can vao luc den lai o".split())

    def tim_theo_ten(self, c, y):
        """Tìm việc mà tên chứa TẤT CẢ các từ nội dung người dùng nhắc đến."""
        if y == "sua" and "tên" in c.lower() and "thành" in c.lower(): c = c[:c.lower().index("thành")]
        tu = {w for w in re.findall(r"[a-z0-9]+", bo_dau(tach(c)["ten"])) if w not in self.BO}
        rows = self.ds("xong=0" if y == "hoan_thanh" else "TRUE")
        for bo in (set(), {"nop", "lam"}):
            can = tu - bo
            kq = [r for r in rows if can and can <= set(re.findall(r"[a-z0-9]+", bo_dau(r[1])))]
            if kq: return [r for r in kq if not r[5]] or kq   # ưu tiên việc chưa xong
        return []

    dang_cho = None   # (ý định, câu gốc) đang chờ người dùng bổ sung thông tin

    def _tra_loi_cu(self, c):
        cho, self.dang_cho = self.dang_cho, None
        s = bo_dau(c).strip(" .!?")
        so = re.fullmatch(r"(?:(?:cong )?viec |ma |deadline )?(?:so )?#?(\d+)(?: nhe| nha| di)?", s)
        if cho:
            y, goc = cho
            if s in ("huy", "thoi", "khong", "bo qua", "khong can nua"):
                return "Được rồi, mình đã bỏ qua yêu cầu đó. Bạn cần gì cứ nhắn mình nhé."
            e = tach(c)
            lenh = s.startswith(("them ", "tao ", "tim ", "xoa ", "sua ", "hoan thanh ", "danh sach", "xem "))
            if so and y != "them": return self._xu_ly(f"{goc} việc {so[1]}", y)
            if not lenh and "id" not in e:
                tim = self.tim_theo_ten(c, y) if y != "them" else []
                if len(tim) == 1: return self._xu_ly(f"{goc} việc {tim[0][0]}", y)
                if y == "them" and (not tach(goc)["ten"] or "ngay" in e or "gio" in e): return self._xu_ly(f"{goc} {c}", y)
                if y == "sua" and {"ngay", "gio", "uu_tien"} & e.keys(): return self._xu_ly(f"{goc} {c}", y)
        if so:
            rows = self.ds("so=?", (int(so[1]),))
            if rows: return self.hien(rows) + "\n\nBạn muốn làm gì với công việc này: hoàn thành, sửa hay xóa?"
        return self._xu_ly(c)

    def _xu_ly(self, c, ep=None):
        y, e, s = ep or self.phan_loai(c), tach(c), bo_dau(c).strip()
        ngan = len(s.split()) <= 5
        lenh = s.startswith(("them ", "tao ", "tim ", "xoa ", "sua ", "hoan thanh ", "danh sach"))
        if not lenh and "id" not in e and "ngay" not in e and "gio" not in e and (k := self.hoidap.tim(c)) is not None and (k == 0 or not re.search(r"uu tien|gap nhat|lam truoc", s)):
            return DU_LIEU[k][1] or HUONG_DAN
        if ngan and re.match(r"(xin chao|chao|hello|hi|alo|hey)\b", s): return HELP
        if ngan and re.search(r"cam on|thank", s): return "Không có gì đâu bạn. Khi có thêm hạn công việc mới, bạn cứ nhắn cho mình nhé."
        if ngan and re.search(r"tam biet|bye", s): return "Tạm biệt bạn, chúc bạn hoàn thành công việc đúng hạn!"
        trung = []
        if y in ("xoa", "sua", "hoan_thanh", "uu_tien") and "id" not in e:
            trung = self.tim_theo_ten(c, y)
            if len(trung) == 1: e["id"] = trung[0][0]
        if "loi" in e: return e["loi"] + " Bạn kiểm tra lại rồi nhắn giúp mình nhé."
        if y == "them":
            if not e["ten"] or "ngay" not in e:
                self.dang_cho = ("them", c)
                return ("Mình chưa thể tạo deadline vì còn thiếu " + ("tên công việc" if not e["ten"] else "ngày đến hạn") + ". Bạn chỉ cần nhắn thêm phần còn thiếu nhé.")
            self.chay("INSERT INTO viec(ten,ngay,gio,uu_tien,chu,so) VALUES(?,?,?,?,?,(SELECT COALESCE(MAX(so),0)+1 FROM viec WHERE chu=?))", (e["ten"], e["ngay"], e.get("gio", "23:59"), e.get("uu_tien", "Trung bình"), self.chu, self.chu))
            return "Mình đã ghi lại deadline mới cho bạn:\n\n" + self.hien(self.ds("so=(SELECT MAX(so) FROM viec WHERE chu=?)", (self.chu,)))
        if y in ("danh_sach", "xoa", "sua", "hoan_thanh", "uu_tien") and not self.ds():
            return "Hiện tại bạn chưa có công việc nào trong danh sách. Khi có deadline mới, bạn nhắn cho mình để ghi lại nhé."
        if y == "uu_tien" and "id" not in e and "uu_tien" not in e and re.search(r"uu tien|gap nhat|lam truoc|quan trong nhat|khan cap", s):
            return self.loc_viec({"status":"pending", "mode":"priority_first"})
        if y in ("danh_sach", "tra_cuu"):
            p = query_info(c, bay_gio(), self.context.get("last_query"))
            if p is not None: return self.loc_viec(p)
            if y == "danh_sach": return self.loc_viec({"status":"pending"})
            if "id" in e: return self.loc_viec({"task_id":e["id"], "status":"all"})
            if "ngay" in e: return self.loc_viec({"date":e["ngay"], "status":"pending"})
            return "Bạn muốn tra cứu công việc nào hoặc ngày nào?"
        if y in ("xoa", "sua", "hoan_thanh", "uu_tien"):
            if "id" not in e:
                self.dang_cho = (y, c)
                if trung: return "Mình thấy có nhiều công việc khớp với tên bạn nhắc. Bạn chọn giúp mình bằng mã số nhé.\n\n" + self.hien(trung)
                viec = {"xoa": "xóa", "sua": "sửa", "hoan_thanh": "đánh dấu hoàn thành", "uu_tien": "đổi mức ưu tiên"}[y]
                return f"Bạn muốn {viec} công việc nào? Bạn nhắn tên công việc hoặc mã số đều được.\n\n" + self.hien(self.ds() if y == "xoa" else self.ds("xong=0"))
            i = e["id"]
            if not self.ds("so=?", (i,)): return f"Mình không tìm thấy công việc số {i}. Bạn hãy xem lại danh sách công việc để lấy đúng mã số nhé."
            if y == "xoa":
                self.xoa_viec(i); return f"Mình đã xóa công việc số {i} khỏi danh sách của bạn."
            if y == "hoan_thanh": moi = {"xong": 1}
            elif y == "uu_tien": moi = {k: e[k] for k in ["uu_tien"] if k in e}
            else:
                moi = {k: e[k] for k in ("ngay", "gio", "uu_tien") if k in e}
                if "thành" in c.lower() and "tên" in c.lower(): moi = {"ten": c[c.lower().index("thành") + 5:].strip()}
            if not moi:
                self.dang_cho = ("sua", f"sửa việc {i}")
                return "Bạn muốn thay đổi điều gì ở công việc này: ngày, giờ, tên hay mức ưu tiên? Hãy nhắn lại kèm nội dung mới nhé."
            for k, v in moi.items(): self.chay(f"UPDATE viec SET {k}=? WHERE so=? AND chu=?", (v, i, self.chu))
            return ("Chúc mừng bạn đã hoàn thành công việc!\n\n" if y == "hoan_thanh" else "Mình đã cập nhật công việc cho bạn:\n\n") + self.hien(self.ds("so=?", (i,)))
        return "Mình chưa hiểu yêu cầu này. Bạn thử nói rõ tên công việc hoặc thao tác muốn thực hiện nhé."

    def ml_goi_y(self, c):
        p = self.model.predict_proba([c])[0]
        return {"intent": str(self.model.classes_[p.argmax()]), "confidence": round(float(p.max()), 3)}

    def loc_viec(self, p):
        """All reads are scoped to the signed-in user and use bound parameters."""
        all_rows = self.ds()
        rows = all_rows[:]
        now = bay_gio()
        status = p.get("status") or ("all" if p.get("target") or p.get("task_id") else "pending")
        if status == "pending": rows = [r for r in rows if not r[5]]
        elif status == "done": rows = [r for r in rows if r[5]]
        elif status == "overdue": rows = [r for r in rows if not r[5] and dt.datetime.fromisoformat(f"{r[2]} {r[3]}") < now]
        elif status == "upcoming": rows = [r for r in rows if not r[5] and now <= dt.datetime.fromisoformat(f"{r[2]} {r[3]}") <= now + dt.timedelta(days=7)]
        if p.get("task_id"): rows = [r for r in rows if r[0] == p["task_id"]]
        if p.get("target"):
            terms = set(re.findall(r"[a-z0-9]+", bo_dau(p["target"])))
            rows = [r for r in rows if terms and terms <= set(re.findall(r"[a-z0-9]+", bo_dau(r[1])))]
        start, end = p.get("start") or p.get("date"), p.get("end") or p.get("date")
        if start: rows = [r for r in rows if r[2] >= start]
        if end: rows = [r for r in rows if r[2] <= end]
        if p.get("priority"): rows = [r for r in rows if r[4] == p["priority"]]
        mode = p.get("mode")
        if mode in ("priority_first", "priority_order"):
            rows.sort(key=lambda r: ({"Cao":0,"Trung bình":1,"Thấp":2}.get(r[4],1), r[2], r[3]))
        elif mode == "nearest": rows.sort(key=lambda r: (r[2],r[3]))
        if mode in ("nearest","priority_first"): rows = rows[:1]
        if mode=="priority_first":
            self.context["last_ranked"]={"id":rows[0][0],"priority":rows[0][4],"date":rows[0][2],"time":rows[0][3]} if rows else {}
        self.context["last_ids"] = [r[0] for r in rows[:30]]
        self.context["last_query"] = {"status":status, "start":start or "", "end":end or ""}
        label = {"pending":"cần làm","done":"đã hoàn thành","all":"trong danh sách","overdue":"quá hạn","upcoming":"sắp đến hạn (7 ngày tới)"}.get(status,"phù hợp")
        if not rows:
            if not all_rows:
                message = "Hiện tại bạn chưa có công việc nào trong danh sách."
                if mode == "count": return f"Bạn có 0 công việc {label}. " + message
                if mode == "yes_no": return "Không. " + message
                if mode in ("priority_first","priority_order","nearest"):
                    return message + " Bạn chưa có việc cần ưu tiên." if mode != "nearest" else message
                return message + " Bạn có thể nhắn tên công việc và hạn để mình tạo deadline mới."
            # Explain what is empty rather than claiming the entire task list is empty.
            if p.get("task_id"):
                message = f"Không có công việc mã số {p['task_id']} phù hợp với điều kiện bạn yêu cầu."
            elif p.get("target"):
                message = "Mình không tìm thấy công việc khớp với tên và điều kiện bạn vừa yêu cầu."
            else:
                def fmt(value): return dt.date.fromisoformat(value).strftime("%d/%m/%Y")
                when = ""
                if start and end and start == end:
                    when = ("hôm nay" if start == now.date().isoformat() else
                            "ngày mai" if start == (now.date()+dt.timedelta(days=1)).isoformat() else
                            "ngày " + fmt(start))
                elif start and end: when = f"từ {fmt(start)} đến {fmt(end)}"
                elif start: when = f"từ ngày {fmt(start)} trở đi"
                elif end: when = f"đến hết ngày {fmt(end)}"
                if status == "all": description = "công việc"
                else: description = "công việc " + label
                if p.get("priority"): description += " mức ưu tiên " + p["priority"].lower()
                if when:
                    message = f"Bạn không có {description} {when}."
                elif p.get("priority"):
                    message = f"Hiện tại bạn không có {description}."
                elif status == "pending" and all(r[5] for r in all_rows):
                    message = "Bạn đã hoàn thành tất cả công việc. Hiện không còn công việc nào cần làm."
                elif status == "done":
                    message = "Bạn chưa có công việc nào đã hoàn thành."
                elif status == "overdue":
                    message = "Hiện tại bạn không có công việc nào quá hạn."
                elif status == "upcoming":
                    message = "Bạn không có công việc nào sắp đến hạn trong 7 ngày tới."
                else:
                    message = f"Hiện tại bạn không có {description}."
                if mode in ("priority_first","priority_order"):
                    message += " Chưa có công việc cần ưu tiên trong phạm vi này."
            if mode == "count": return f"Số công việc {label}: 0. " + message
            if mode == "yes_no": return "Không. " + message
            return message
        if mode == "count": return f"Bạn có {len(rows)} công việc {label} phù hợp với yêu cầu này."
        if mode == "yes_no": return f"Có, bạn có {len(rows)} công việc {label}."
        if mode == "nearest": return "Đây là công việc có hạn sớm nhất:\n\n" + self.hien(rows)
        if mode == "priority_first": return "Bạn nên ưu tiên công việc này trước:\n\n" + self.hien(rows)
        if mode == "priority_order": return "Các công việc theo thứ tự ưu tiên:\n\n" + self.hien(rows)
        return f"Bạn có {len(rows)} công việc {label} phù hợp với yêu cầu:\n\n" + self.hien(rows)

    def _valid_plan(self, p):
        for k in ("date", "start", "end"):
            if p.get(k):
                try:
                    if dt.date.fromisoformat(p[k]).isoformat() != p[k]: return False
                except (ValueError,TypeError): return False
        if p.get("start") and p.get("end") and p["start"] > p["end"]: return False
        if p.get("time") and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",p["time"]): return False
        return True

    def _target(self, p, c):
        rows = self.ds()
        if p.get("task_id"):
            # An explicit number or a uniquely referenced previous task must support the ID.
            explicit = tach(c).get("id")
            alone = re.fullmatch(r"\s*#?(\d+)\s*",c)
            last = self.context.get("last_ids",[])
            if (explicit is not None and explicit != p["task_id"]) or (alone and int(alone[1]) != p["task_id"]): return []
            reference=bool(re.search(r"\b(?:viec do|cai do|no|viec nay|cai nay|viec ay)\b",norm(c)))
            if (explicit == p["task_id"] or (alone and int(alone[1]) == p["task_id"])
                    or (reference and last == [p["task_id"]])):
                return [r for r in rows if r[0] == p["task_id"]]
            # If the model supplied an unsupported code, only match a stated name.
        if p.get("target"):
            terms = set(re.findall(r"[a-z0-9]+",bo_dau(p["target"])))
            # Do not select a name invented by the model; current input must mention it.
            if terms and terms <= set(re.findall(r"[a-z0-9]+",norm(c))):
                matches = [r for r in rows if terms <= set(re.findall(r"[a-z0-9]+",bo_dau(r[1])))]
                return matches
        if re.search(r"\b(?:viec do|cai do|no|viec nay|cai nay|viec ay)\b",norm(c)):
            last = self.context.get("last_ids",[])
            if len(last)==1: return [r for r in rows if r[0]==last[0]]
        return []

    def _execute_plan(self, p, c):
        a = p["action"]
        if not self._valid_plan(p): return "Ngày hoặc giờ chưa hợp lệ. Bạn nhập lại giúp mình nhé."
        if a in ("tra_cuu","danh_sach","goi_y"):
            self.context.pop("pending",None)
            if a=="goi_y": p["mode"]=p.get("mode") or "priority_first"; p["status"]=p.get("status") or "pending"
            return self.loc_viec(p)
        if a in ("hoi_dap","hoi_lai"):
            return p.get("reply") or "Bạn nói rõ hơn yêu cầu về deadline giúp mình nhé."
        # Protect against unintended writes: user must express a change, or answer a pending question.
        s=norm(c)
        pending=self.context.get("pending") or {}
        action_patterns = {
            "them":r"\b(?:them|tao|ghi|luu|note|dat lich|nhac|can lam|can nop|phai nop|bo sung|can hoan thanh|minh co|toi co|tao co)\b",
            "sua":r"\b(?:sua|doi|cap nhat|dieu chinh|doi han|doi ten|chuyen|lui|doi sang|gia han)\b|\bdoi\b",
            "xoa":r"\b(?:xoa|huy|bo|go|loai bo|delete|khong can nua)\b",
            "hoan_thanh":r"\b(?:hoan thanh|xong|done|da nop|tick)\b",
            "uu_tien":r"\b(?:uu tien|gap|khan|nang|ha)\b"
        }
        if not (re.search(action_patterns[a],s) or pending.get("action")==a or (a=="them" and self._implicit_create(s, c, tach(c)))):
            return "Bạn muốn xem thông tin hay thay đổi công việc? Bạn nói rõ giúp mình nhé."
        if re.search(r"\b(?:dung|khong duoc|khong muon|chua muon|khong can)\s+(?:xoa|sua|doi|tao|them|hoan thanh|danh dau)\b",s):
            return "Được rồi, mình sẽ không thay đổi công việc."
        if a=="them":
            name=p.get("name",""); date=p.get("date","")
            if not name or not date:
                self.context["pending"]={k:v for k,v in p.items() if v}
                return "Bạn cho mình biết " + ("tên công việc" if not name else "ngày đến hạn") + " nhé."
            self.chay("INSERT INTO viec(ten,ngay,gio,uu_tien,chu,so) VALUES(?,?,?,?,?,(SELECT COALESCE(MAX(so),0)+1 FROM viec WHERE chu=?))",(name,date,p.get("time") or "23:59",p.get("priority") or "Trung bình",self.chu,self.chu))
            rows=self.ds("so=(SELECT MAX(so) FROM viec WHERE chu=?)",(self.chu,))
            self.context.update(last_ids=[r[0] for r in rows]); self.context.pop("pending",None)
            return "Mình đã ghi lại deadline mới:\n\n"+self.hien(rows)
        if a=="uu_tien" and tach(c).get("ngay") and not tach(c).get("id") and not re.match(r"^(?:(?:hay|giup minh|ban hay) )*(?:doi|dat|chinh|nang|ha|cap nhat|sua|cho)\b",s):
            return "Bạn muốn tạo công việc mới hay đổi mức ưu tiên của việc đã có? Mình chưa thay đổi công việc nào."
        rows=self._target(p,c)
        if len(rows)!=1:
            self.context["pending"]={k:v for k,v in p.items() if v and k!="task_id"}
            if rows: self.context["last_ids"]=[r[0] for r in rows]
            return "Bạn muốn thay đổi công việc nào? Hãy cho mình mã số hoặc tên chính xác." + ("\n\n"+self.hien(rows) if rows else "")
        i=rows[0][0]
        if a=="xoa":
            # Confirm inferred deletion targets. Explicit ID commands retain existing behavior.
            if tach(c).get("id")!=i and pending.get("action")!="xoa":
                self.context["pending"]={"action":"xoa","task_id":i,"target":rows[0][1],"confirm":True}
                return f"Bạn có muốn xóa công việc số {i}: {rows[0][1]} không? Nhắn 'đồng ý' hoặc 'hủy'."
            self.xoa_viec(i); self.context.pop("pending",None); self.context["last_ids"]=[]
            return f"Mình đã xóa công việc số {i}."
        moi={"xong":1} if a=="hoan_thanh" else {}
        if a=="sua":
            moi={k:p[v] for k,v in {"ten":"name","ngay":"date","gio":"time","uu_tien":"priority"}.items() if p.get(v)}
        if a=="uu_tien" and p.get("priority"): moi={"uu_tien":p["priority"]}
        if not moi:
            self.context["pending"]={"action":a,"task_id":i,"target":rows[0][1]}
            return "Bạn muốn đổi ngày, giờ, tên hay mức ưu tiên của công việc này?"
        for k,v in moi.items(): self.chay(f"UPDATE viec SET {k}=? WHERE so=? AND chu=?",(v,i,self.chu))
        self.context.pop("pending",None); self.context["last_ids"]=[i]
        return ("Mình đã đánh dấu hoàn thành!\n\n" if a=="hoan_thanh" else "Mình đã cập nhật công việc:\n\n")+self.hien(self.ds("so=?",(i,)))

    @staticmethod
    def _implicit_create(s, c, e):
        """Recognize task statements by their extracted task phrase, not word order."""
        name=norm(e.get("ten",""))
        if not name or e.get("id") or read_question(c): return False
        if c.rstrip().endswith("?") or re.search(r"\b(?:khong|chua|da|xong|khi nao|bao gio|bao nhieu|lam sao|the nao|co dung|phai khong|nhu the nao|viec gi|lam gi|gi can lam|deadline gi|viec nao|co phai)\b",s): return False
        # Also guard against questions beginning with a query verb and against updates.
        if re.match(r"(?:(?:hay|giup minh|minh|toi|tao) )*(?:xem|tim|tra cuu|kiem tra|xoa|huy|sua|doi|chuyen|lui|danh dau|hoan thanh viec)\b",s): return False
        name=re.sub(r"^(?:(?:minh|toi|tao|can|phai|muon|se|co viec) )+","",name)
        if e.get("ngay") or e.get("gio"):
            return bool(re.match(r"(?:nop|lam|hoan thanh (?!viec\b|cong viec\b|roi\b)\S+|doc|on|hoc|thi|hop|gui|dong|thanh toan|mua|don|di|tap|chay|giat|lau|quet|rua|nau|an|hen|chuan bi|viet|nhan|tra|gap|bai tap|bao cao|do an|bai lab|slide thuyet trinh|tieu luan|deadline|lich hop)\b",name))
        # A bare imperative with a nonempty task can start a clarification.
        return bool(re.match(r"(?:nop|lam|doc|on|hoc|hop|gui|dong|thanh toan|chuan bi|viet)\s+\S+",name))

    @staticmethod
    def _create_fields(e):
        name=re.sub(r"(?i)^\s*(?:(?:lại|lai|lịch|lich|note|bổ sung|bo sung|cần|can|phải|phai|muốn|muon|mình|minh|tôi|toi|tao|sẽ|se)\b\s*)+", "",e.get("ten","")).strip()
        return {"action":"them","name":name,"date":e.get("ngay",""),"time":e.get("gio",""),"priority":e.get("uu_tien","")}

    def _clear_create_plan(self, c, now):
        """Conservative complete create statement; no question, existing-ID reference or uncertain fields."""
        s=norm(c); e=tach(c,now)
        if read_question(c) or e.get("id") or e.get("loi") or not e.get("ngay"):
            return None
        if re.search(r"\b(?:dung|khong muon|khong can|chua muon|khong duoc|da xong|lam xong|nhac truoc|nhac nho|sac nhac|lap lai|moi ngay|hang ngay|hang tuan|moi tuan|va xoa|va sua|va doi|roi xoa|roi sua)\b",s):
            return None
        explicit=bool(re.match(r"(?:(?:hay|giup minh|minh muon|toi muon|tao muon|ban hay) )*(?:them|tao|ghi|luu|note|nhac|dat lich|bo sung)\b",s))
        if not (explicit or self._implicit_create(s,c,e)):return None
        p=self._create_fields(e)
        if not p["name"] or not self._valid_plan(p):return None
        return p

    def _batch_create(self, c, now):
        parts=[re.sub(r"^\s*(?:[-•*]\s+|\d+[.)]\s+)","",x.strip()) for x in re.split(r"[\r\n;]+",c) if x.strip()]
        if len(parts)<2:return None
        # A list is a new request, not an answer to a pending edit.
        self.context.pop("pending",None);self.dang_cho=None
        if len(parts)>10:
            return "Bạn gửi tối đa 10 công việc mỗi lần nhé. Mình chưa thay đổi công việc nào."
        plans=[self._clear_create_plan(x,now) for x in parts]
        if any(p is None for p in plans):
            bad=", ".join(str(i+1) for i,p in enumerate(plans) if p is None)
            return f"Mình chưa thể ghi cả danh sách vì dòng {bad} chưa rõ tên, ngày hạn hoặc thao tác. Bạn kiểm tra lại hoặc gửi từng việc nhé. Mình chưa thay đổi công việc nào."
        rows=[]
        # Validate the full batch first, then insert atomically in either supported DB.
        transaction=self.db.transaction() if hasattr(self.db,"transaction") else self.db
        with transaction:
            for p in plans:
                self.db.execute("INSERT INTO viec(ten,ngay,gio,uu_tien,chu,so) VALUES(?,?,?,?,?,(SELECT COALESCE(MAX(so),0)+1 FROM viec WHERE chu=?))",
                    (p["name"],p["date"],p["time"] or "23:59",p["priority"] or "Trung bình",self.chu,self.chu))
                rows.extend(self.ds("so=(SELECT MAX(so) FROM viec WHERE chu=?)",(self.chu,)))
        self.context["last_ids"]=[r[0] for r in rows]
        return f"Mình đã ghi lại {len(rows)} deadline mới:\n\n"+self.hien(rows)

    def _fast_write(self, c, now, pending):
        """Return a local response for unambiguous commands, or None for Gemini."""
        s=norm(c); e=tach(c,now)
        if c.rstrip().endswith("?") or re.search(r"\b(?:lam sao|the nao|khi nao|bao gio|bao nhieu|huong dan|co dung|phai khong|co the|khong muon|khong can|dung|chua muon)\b",s):
            return None
        if re.search(r"\b(?:va sau do|sau do|roi them|va them|va xoa|va sua|va doi|va hoan thanh)\b",s):
            return None
        # Recognize simple create commands, including bare task verbs with dates.
        explicit=bool(re.match(r"(?:(?:hay|giup minh|minh muon|toi muon|tao muon|ban hay) )*(?:them|tao|ghi|luu|note|nhac|dat lich|bo sung)\b",s))
        implicit=self._implicit_create(s,c,e)
        if re.search(r"\b(?:nhac truoc|nhac nho|sac nhac|lap lai|moi ngay|hang ngay|hang tuan|moi tuan)\b",s):
            return None
        if explicit and len(s.split())>22: return None
        # If this is a reply to an empty-name prompt, keep the date/time already supplied.
        if implicit and not explicit and pending.get("action")=="them" and not pending.get("name"):
            implicit=False
        if explicit or implicit:
            if e.get("loi"): return e["loi"]+" Bạn nhập lại thời gian nhé."
            p=self._create_fields(e)
            if implicit and not p["name"]: return None
            self.context.pop("pending",None); self.dang_cho=None
            # _execute_plan uses the same validation and SQL path as Gemini.
            return self._execute_plan(p,c)

        # Merge just the missing fields into a known creation; never call API for 'mai 20h'.
        if pending.get("action")=="them" and not pending.get("confirm"):
            if e.get("loi"): return e["loi"]+" Bạn nhập lại thời gian nhé."
            if re.match(r"(?:xoa|sua|doi|cap nhat|hoan thanh|xong|tim|xem|danh sach)\b",s): return None
            p=dict(pending)
            if not p.get("name") and e.get("ten") and not re.search(r"\b(?:khong|chua|cam on)\b",s): p["name"]=e["ten"]
            if not e.get("ten") or not pending.get("name"):
                for a,b in (("date","ngay"),("time","gio"),("priority","uu_tien")):
                    if e.get(b): p[a]=e[b]
            if p!=pending:
                self.dang_cho=None
                return self._execute_plan(p,c)

        # Keep explicit ID operations on-device; allow unambiguous previous-task references.
        action=None
        if re.match(r"(?:sua|doi|cap nhat|chuyen|lui|dieu chinh|gia han)\b",s): action="sua"
        elif re.match(r"(?:xoa|huy|bo|go|delete)\b",s): action="xoa"
        elif re.match(r"(?:hoan thanh|danh dau(?: da)? xong|done|xong)\b",s): action="hoan_thanh"
        elif e.get("uu_tien") and re.search(r"\b(?:uu tien|nang|ha)\b",s): action="uu_tien"
        if not action: return None
        if e.get("loi"): return "Ngày hoặc giờ chưa hợp lệ. Bạn nhập lại giúp mình nhé."
        i=e.get("id"); last=self.context.get("last_ids",[])
        if not i and len(last)==1 and re.search(r"\b(?:viec do|cai do|viec nay|cai nay|viec ay|no)\b",s): i=last[0]
        target=""
        if not i:
            names=[r[1] for r in self.ds() if norm(r[1]) and re.search(r"(?<![a-z0-9])"+re.escape(norm(r[1]))+r"(?![a-z0-9])",s)]
            if len(names)!=1: return None
            target=names[0]
        if action=="sua" and not any(e.get(k) for k in ("ngay","gio","uu_tien")): return None
        if action=="sua" and re.search(r"\bten\b",s): return None
        if action=="uu_tien" and not e.get("uu_tien"): return None
        self.dang_cho=None
        p={"action":action,"task_id":i or 0,"target":target,"date":e.get("ngay",""),"time":e.get("gio",""),"priority":e.get("uu_tien","")}
        return self._execute_plan(p,c)

    def _completion_scope(self,c,now,followup=False):
        """Select only unfinished tasks in an explicitly stated all/date scope."""
        s=norm(c)
        all_scope=bool(re.fullmatch(r"(?:tat ca|toan bo|het)(?: roi)?",s) or
            re.search(r"\b(?:tat ca|toan bo)(?: cac| nhung)? (?:cong viec|viec|deadline)\b",s) or
            re.search(r"\b(?:lam xong|hoan thanh|da xong) (?:tat ca|toan bo|het)(?: roi)?$",s))
        generic_date=bool(re.search(r"\b(?:cong viec|viec|deadline)(?: cua)? (?:hom|ngay|mai|mot|thu|chu nhat|cuoi tuan|tuan)\b",s))
        if followup:
            generic_date=generic_date or bool(re.match(r"^(?:hom|ngay|mai|mot|thu|chu nhat|cuoi tuan|tuan)\b",s))
        if not (all_scope or generic_date):return None
        dates=[]
        if generic_date:
            for part in re.split(r"\s+va\s+|,\s*",s):
                parsed=tach(part,now)
                if parsed.get("loi"):return "Ngày chưa hợp lệ. Bạn nhập lại ngày của công việc muốn hoàn thành nhé."
                value=parsed.get("ngay")
                # A standalone day of month such as 'hôm 27' means this month's 27th.
                if not value:
                    m=re.search(r"\b(?:hom|ngay) (\d{1,2})\b(?!\s*/)",part)
                    if m:
                        try:value=now.date().replace(day=int(m[1])).isoformat()
                        except ValueError:return "Ngày chưa hợp lệ. Bạn nhập lại ngày của công việc muốn hoàn thành nhé."
                if not value:
                    return "Mình chưa xác định được hết ngày bạn nhắc đến. Bạn cho mình ngày cụ thể nhé."
                if value not in dates:dates.append(value)
        rows=[r for r in self.ds("xong=0") if not dates or r[2] in dates]
        if not rows:
            return "Không có công việc chưa hoàn thành trong những ngày bạn chọn." if dates else "Hiện không còn công việc nào cần hoàn thành."
        missing=[dt.date.fromisoformat(d).strftime("%d/%m/%Y") for d in dates if not any(r[2]==d for r in rows)]
        note=("Ngày "+", ".join(missing)+" không có công việc chưa hoàn thành.\n\n") if missing else ""
        if len(rows)==1:
            self.context.pop("pending",None)
            return note+self._execute_plan({"action":"hoan_thanh","task_id":rows[0][0]},f"hoàn thành việc {rows[0][0]}")
        if len(rows)>100:return "Bạn chọn tối đa 100 công việc mỗi lần nhé."
        self.context["pending"]={"action":"bulk_complete","confirm":True,"items":[list(r) for r in rows]}
        self.dang_cho=None
        return note+f"Bạn muốn đánh dấu hoàn thành {len(rows)} công việc sau phải không?\n\n"+self.hien(rows)+"\n\nNhắn 'đồng ý' để xác nhận hoặc 'hủy' để giữ nguyên."

    def _confirm_bulk_complete(self,pending):
        items=pending.get("items") or []
        if not items:return "Không còn công việc nào cần cập nhật."
        transaction=self.db.transaction() if hasattr(self.db,"transaction") else self.db
        try:
            with transaction:
                for i,name,date,clock,priority,done in items:
                    cursor=self.db.execute("UPDATE viec SET xong=1 WHERE so=? AND chu=? AND ten=? AND ngay=? AND gio=? AND uu_tien=? AND xong=0",(i,self.chu,name,date,clock,priority))
                    if cursor.rowcount!=1:raise ValueError("task changed")
        except ValueError:
            return "Danh sách công việc đã thay đổi. Bạn chọn lại những việc muốn hoàn thành nhé; mình chưa cập nhật công việc nào trong lượt này."
        rows=[r for item in items for r in self.ds("so=?",(item[0],))]
        self.context["last_ids"]=[r[0] for r in rows]
        return f"Mình đã đánh dấu hoàn thành {len(rows)} công việc!\n\n"+self.hien(rows)

    def tra_loi(self, c, history=()):
        self.last_engine="ML + luật"
        s=norm(c); now=bay_gio()
        if not s: return "Bạn nhập yêu cầu về deadline nhé."
        if len(c)>1500: return "Bạn chia yêu cầu dài thành từng công việc giúp mình nhé."
        pending=self.context.get("pending") or {}
        if s in ("huy","thoi","khong","bo qua","khong can nua","khong dong y"):
            self.context.pop("pending",None); self.dang_cho=None
            return "Được rồi, mình đã bỏ qua yêu cầu đó."
        if pending.get("confirm"):
            self.context.pop("pending",None)
            if pending.get("action")=="bulk_complete":
                if s in ("dong y","ok","co","xac nhan","hoan thanh di","danh dau di","duoc"):
                    return self._confirm_bulk_complete(pending)
            elif s in ("dong y","ok","co","xac nhan","xoa di","xoa"):
                i=pending["task_id"]
                if any(r[1]==pending.get("target") for r in self.ds("so=?",(i,))):
                    self.xoa_viec(i); self.context["last_ids"]=[]
                    return f"Mình đã xóa công việc số {i}."
                return "Công việc này không còn tồn tại."
            pending = {}
            # A new request cancels the confirmation; unrelated replies do not delete.
        if re.search(r"\b(?:dung|khong duoc|khong muon|chua muon)\s+(?:xoa|sua|doi|tao|them|hoan thanh|danh dau)\b",s):
            return "Được rồi, mình sẽ không thay đổi công việc."
        if re.search(r"\b(?:va|roi|sau do)\s+(?:xoa|sua|them|tao|hoan thanh|danh dau|doi)\b",s) and re.search(r"\b(?:xoa|sua|them|tao|hoan thanh|danh dau|doi)\b",s.split(" va ")[0]):
            return "Bạn nhắn từng yêu cầu một giúp mình để tránh thay đổi nhầm công việc nhé."
        # Handle a multi-line list before any single-intent parser or pending update.
        batch=self._batch_create(c,now)
        if batch is not None:return batch
        # If the bot just asked which task was completed, "all"/a date is a selection, not a new list request.
        if pending.get("action")=="hoan_thanh" and not read_question(c):
            selected=self._completion_scope(c,now,followup=True)
            if selected is not None:return selected
        # Recognize a statement of completion before retrieval or FAQ routing.
        if completion_statement(c):
            self.context.pop("pending",None);self.dang_cho=None
            e=tach(c,now); i=e.get("id")
            if i is None:
                selected=self._completion_scope(c,now)
                if selected is not None:return selected
            if i is not None:
                if not 0<i<2**63:return "Mã số công việc chưa hợp lệ."
                rows=self.ds("so=?",(i,))
                if not rows:return f"Mình không tìm thấy công việc số {i}."
            else:
                rows=[r for r in self.ds() if norm(r[1]) and re.search(r"(?<![a-z0-9])"+re.escape(norm(r[1]))+r"(?![a-z0-9])",s)]
                if not rows and re.search(r"\b(?:viec do|viec nay|viec ay|cai do|cai nay)\b",s) and len(self.context.get("last_ids",[]))==1:
                    rows=self.ds("so=?",(self.context["last_ids"][0],))
            if len(rows)!=1:
                self.context["pending"]={"action":"hoan_thanh"}
                return "Bạn đã hoàn thành công việc nào? Bạn nhắn mã số hoặc tên công việc nhé." + ("\n\n"+self.hien(rows) if rows else "")
            row=rows[0];self.context["last_ids"]=[row[0]]
            if row[5]:return "Công việc này đã được đánh dấu hoàn thành từ trước:\n\n"+self.hien(rows)
            return self._execute_plan({"action":"hoan_thanh","task_id":row[0]},f"hoàn thành việc {row[0]}")
        # A complete new task is never an answer to an unrelated old edit, nor a FAQ.
        create=self._clear_create_plan(c,now)
        if create is not None and not (pending.get("action")=="them" and not pending.get("name") and not re.match(r"(?:them|tao|ghi|luu)\b",s)):
            self.context.pop("pending",None);self.dang_cho=None
            return self._execute_plan(create,"thêm "+c)
        if re.search(r"\b(?:tai sao|vi sao|ly do)\b",s) and re.search(r"\b(?:uu tien|lam truoc|xep truoc|chon)\b",s) and re.search(r"\b(?:viec do|viec nay|viec ay|cai do|cai nay)\b",s):
            ranked=self.context.get("last_ranked") or {}
            if ranked.get("id"):
                rows=self.ds("so=?",(ranked["id"],))
                if rows and not rows[0][5] and rows[0][2:5]==(ranked["date"],ranked["time"],ranked["priority"]):
                    r=rows[0]
                    return f"Mình đã gợi ý {r[1]} (mã số {r[0]}) vì công việc này có mức ưu tiên {r[4]}, hạn {r[3]} ngày {dt.date.fromisoformat(r[2]).strftime('%d/%m/%Y')}.\n\nNguyên tắc: Cao trước Trung bình, Trung bình trước Thấp. Khi cùng mức ưu tiên, việc đến hạn sớm hơn được chọn trước."
            return "Mình xếp việc chưa hoàn thành theo mức ưu tiên, rồi theo hạn sớm nhất. Bạn hỏi mình công việc nên làm trước để xem gợi ý cụ thể nhé."
        is_faq, topic = faq_route(c)
        if is_faq:
            # FAQ never queries or mutates task records. Preserve an unfinished create.
            if topic is None: topic=self.hoidap.tim(c)
            if topic is not None:
                return DU_LIEU[topic][1] or HUONG_DAN
            if self.gemini and self.gemini.enabled and time.time() >= self.context.get("gemini_retry_after",0):
                hint=self.ml_goi_y(c); hint["route"]="hoi_dap_only"
                answer=self.gemini.interpret(c,now,hint,history,{})
                if answer and answer.get("action") in ("hoi_dap","hoi_lai") and answer.get("reply"):
                    self.last_engine="ML + Gemini"
                    return answer["reply"]
                if answer is None: self.context["gemini_retry_after"]=time.time()+30
            return "Bạn muốn mình giải thích cách tạo deadline, cách xếp mức ưu tiên, cách tra cứu hay cách hệ thống hoạt động?"
        local=query_info(c,now,self.context.get("last_query"))
        # A clarification reply is scoped to the action already requested by this user.
        if local is None and pending.get("action") in ("hoan_thanh","xoa","sua","uu_tien") and not read_question(c):
            a=pending["action"]
            label={"hoan_thanh":"hoàn thành","xoa":"xóa","sua":"sửa","uu_tien":"đổi mức ưu tiên"}[a]
            number=re.fullmatch(r"(?:(?:cong )?viec |ma |deadline )?(?:so )?#?(\d{1,18})(?: nhe| nha| di)?",s)
            if number:
                i=int(number[1])
                rows=self.ds("so=?",(i,))
                if not rows:
                    return f"Mình không tìm thấy công việc số {i}. Bạn nhập lại mã số cần {label} nhé."
                p=dict(pending,task_id=i,target=rows[0][1])
                self.dang_cho=None
                return self._execute_plan(p,f"{label} việc {i}")
            if pending.get("task_id") and a in ("sua","uu_tien"):
                e=tach(c,now); p=dict(pending)
                for key,field in (("date","ngay"),("time","gio"),("priority","uu_tien")):
                    if e.get(field):p[key]=e[field]
                if e.get("loi"):return e["loi"]
                remainder=norm(e.get("ten",""))
                field_only=not remainder or bool(re.fullmatch(r"(?:(?:sang|thanh|vao|luc|doi|ngay|gio|uu tien|han|muc|cao|thap|trung binh|nhe|nha)\s*)+",remainder))
                if field_only and not re.match(r"^(?:them|tao|xoa|sua|hoan thanh|danh dau|xem|tim)\b",s) and p!=pending:
                    return self._execute_plan(p,f"{label} việc {pending['task_id']}")
            if not re.match(r"^(?:them|tao|xoa|sua|doi|hoan thanh|danh dau|xong|xem|tim|cam on|chao)\b",s) and not re.search(r"\b(?:khong|chua|huy)\b",s):
                matches=[r for r in self.ds() if norm(r[1])==s]
                if len(matches)==1:
                    i=matches[0][0]
                    self.dang_cho=None
                    # For deletion by name, keep explicit confirmation before writing.
                    if a=="xoa":
                        self.context["pending"]={"action":"xoa","task_id":i,"target":matches[0][1],"confirm":True}
                        return f"Bạn có muốn xóa công việc số {i}: {matches[0][1]} không? Nhắn 'đồng ý' hoặc 'hủy'."
                    return self._execute_plan(dict(pending,task_id=i,target=matches[0][1]),f"{label} việc {i}")
        # Missing object: ask once locally and store the intended action in web_session.
        bare_ops=(
            ("hoan_thanh",r"(?:minh |toi |tao |da )?(?:hoan thanh|lam xong|xong|da xong|danh dau (?:da )?(?:hoan thanh|xong))(?: (?:cong )?viec)?(?: roi)?(?: nhe| nha)?"),
            ("xoa",r"(?:xoa|bo|go|huy) (?:cong )?viec(?: nhe| nha)?"),
            ("sua",r"(?:sua|cap nhat|doi) (?:cong )?viec(?: nhe| nha)?"),
        )
        if local is None and not read_question(c):
            for a,pattern in bare_ops:
                if re.fullmatch(pattern,s):
                    self.context["pending"]={"action":a}; self.dang_cho=None
                    label={"hoan_thanh":"hoàn thành","xoa":"xóa","sua":"sửa"}[a]
                    return f"Bạn muốn {label} công việc nào? Bạn nhắn mã số hoặc tên công việc nhé."
        if pending.get("action")=="them" and not c.rstrip().endswith("?") and not re.search(r"\b(?:co|con|xem|tim|bao nhieu|viec nao|viec gi|deadline nao)\b",s):
            e_pending=tach(c,now)
            if not e_pending.get("ten") and (e_pending.get("ngay") or e_pending.get("gio") or e_pending.get("uu_tien")):
                fast=self._fast_write(c,now,pending)
                if fast is not None: return fast
        e_now=tach(c,now)
        if local is None and not read_question(c) and self._implicit_create(s,c,e_now):
            fast=self._fast_write(c,now,pending)
            if fast is not None: return fast
        number=re.fullmatch(r"(?:(?:cong )?viec |ma |deadline )?(?:so )?#?(\d{1,18})",s)
        if number and not pending and self.dang_cho is None:
            rows=self.ds("so=?",(int(number[1]),))
            if rows:
                self.context["last_ids"]=[rows[0][0]]
                return self.hien(rows)+"\n\nBạn muốn hoàn thành, sửa hay xóa công việc này?"
            return f"Mình không tìm thấy công việc số {number[1]}."
        ml=self.ml_goi_y(c)
        # Obvious local filters need not consume a Gemini call; complex requests go through LLM.
        if local is not None and not re.search(r"\b(?:va|hoac|tru|ngoai)\b",s) and not re.search(r"\bnhưng\b",c.lower()):
            self.context.pop("pending",None); self.dang_cho=None
            return self.loc_viec(local)
        # Simple greetings are handled locally. Do not send credentials in prompts.
        if s in ("hello","hi","xin chao","chao","alo"):
            return "Chào bạn! Hôm nay bạn cần mình hỗ trợ công việc gì?"
        if s in ("cam on","cam on ban","tam biet","bye"):
            return self._tra_loi_cu(c)
        if s in ("help","huong dan","huong dan su dung","ban lam duoc gi","ban co the lam gi","ban la ai"):
            return HELP
        if local is None and not read_question(c):
            fast=self._fast_write(c,now,pending)
            if fast is not None: return fast
        if self.gemini and self.gemini.enabled and time.time() >= self.context.get("gemini_retry_after",0):
            plan=self.gemini.interpret(c,now,ml,history,self.context)
            if plan is not None:
                self.last_engine="ML + Gemini"
                if local is not None and plan["action"] not in ("tra_cuu","danh_sach","goi_y","hoi_lai"):
                    self.context.pop("pending",None)
                    return self.loc_viec(local)
                # Explicit local status/mode must not be diluted by LLM.
                if local is not None and plan["action"] in ("tra_cuu","danh_sach","goi_y"):
                    for k in ("status","mode","start","end","priority","task_id"):
                        if local.get(k): plan[k]=local[k]
                self.dang_cho=None
                if read_question(c) and plan["action"] not in ("tra_cuu","danh_sach","goi_y","hoi_dap","hoi_lai"):
                    return "Bạn muốn xem công việc theo ngày, trạng thái hay tên công việc?"
                return self._execute_plan(plan,c)
            self.last_engine="ML + luật (Gemini không khả dụng)"
            # One failed API call should not delay the next few messages.
            self.context["gemini_retry_after"]=time.time()+30
        if local is not None:
            self.context.pop("pending",None); self.dang_cho=None
            return self.loc_viec(local)
        if read_question(c):
            k=self.hoidap.tim(c)
            if k is not None: return DU_LIEU[k][1] or HUONG_DAN
            return "Bạn muốn xem công việc theo ngày, trạng thái hay tên công việc?"
        # If a Gemini clarification is pending and the API is offline, keep data unchanged.
        if pending and re.match(r"(?:them|tao|sua|doi|xoa|hoan thanh|dat uu tien)\b",s):
            self.context.pop("pending",None); self.dang_cho=None; pending={}
        if pending:
            return "Mình chưa thể tiếp tục yêu cầu trước. Bạn thử lại hoặc nhập đầy đủ lệnh, kèm tên/mã và thông tin mới nhé."
        before={r[0]:r for r in self.ds()}
        result=self._tra_loi_cu(c)
        after={r[0]:r for r in self.ds()}
        changed=[i for i,r in after.items() if before.get(i)!=r]
        if before!=after:
            self.context["last_ids"]=changed
        return result
