import re, unicodedata, datetime as dt
from zoneinfo import ZoneInfo

def bo_dau(s):
    s = unicodedata.normalize("NFC", s.lower()).replace("đ", "d")
    return "".join(unicodedata.normalize("NFD", c)[0] for c in s)

def bay_gio():
    return dt.datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).replace(tzinfo=None)

def tach(text, now=None):
    """Tách mã số, ngày, giờ, mức ưu tiên, tên việc. Trả về dict."""
    now = now or bay_gio()
    goc = unicodedata.normalize("NFC", text.strip())
    s, spans, r = bo_dau(goc), [], {}
    def tim(p):
        for m in re.finditer(p, s):
            if not any(m.start() < b and a < m.end() for a, b in spans):
                spans.append(m.span()); return m
    m = tim(r"(?:#|\b(?:so|ma|id|viec|deadline) (?:so )?)(\d+)\b(?!\s*(?:[/:h]|gio\b))")
    if m: r["id"] = int(m[1])
    m = tim(r"\b(?:(?:muc )?(?:do )?uu tien(?: (?:la|thanh|len|xuong))? |(?:la|len|xuong) )(cao|trung binh|thap|gap|khan)\b|\b(gap|khan)(?= lam\b| cap\b)(?: lam| cap)")
    if m: r["uu_tien"] = {"trung binh": "Trung bình", "thap": "Thấp"}.get(m[1] or m[2], "Cao")
    elif m := tim(r"(?:[,;]\s*)?\b(?:viec (?:nay|do) )?(?:kha|rat|hoi|hoi bi) (?:gap|khan cap)\b"):
        r["uu_tien"] = "Cao"
    buoi_ngay = None
    # A leading time-of-day can precede a weekday/date (e.g. "Chiều thứ Sáu lúc 3h ...").
    prefix_period = re.match(r"^(sang|trua|chieu|toi|dem)\s+(?:(?:ngay )?(?:mai|nay|kia|thu\b|chu nhat|hom nay|hom mai)|\d{1,2}(?:h| gio|/))",s)
    prefix = prefix_period[1] if prefix_period and not goc.lower().startswith("tôi ") else None
    if m := tim(r"\b(?:(?:vao|luc|truoc) )*(?<!trong )\b(\d{1,2})\s*(?:h|:|gio\b)(?:\s*(\d{2})(?![\d/]))?( ruoi)?(?: (sang|trua|chieu|toi|dem)(?: (nay|mai))?)?"):
        h, ph, b = int(m[1]), int(m[2] or (30 if m[3] else 0)), m[4] or prefix
        if (b in ("chieu", "toi") and h < 12) or (b == "trua" and h < 5) or (b == "dem" and 6 <= h < 12): h += 12
        if b == "dem" and h == 12: h, ph = 23, 59
        if h < 24 and ph < 60: r["gio"] = f"{h:02d}:{ph:02d}"
        else: r["loi"] = "Giờ không hợp lệ."
        if m[5]: buoi_ngay = now.date() + dt.timedelta(1 if m[5] == "mai" else 0)
    day = None
    try:
        if m := tim(r"\b(?:ngay )?(\d{1,2})/(\d{1,2})(?:/(\d{4}))?"):
            day = dt.date(int(m[3] or now.year), int(m[2]), int(m[1]))
            if not m[3] and day < now.date(): day = day.replace(year=now.year + 1)
        elif m := tim(r"\b(\d+) ngay nua\b"): day = now.date() + dt.timedelta(int(m[1]))
        elif m := tim(r"\b(hom nay|(?:sang|trua|chieu|toi|dem) (?:nay|mai)|(?:ngay )?mai|ngay kia|mot)\b"):
            day = now.date() + dt.timedelta(0 if m[1].endswith(" nay") else 2 if m[1] in ("ngay kia", "mot") else 1)
        elif m := tim(r"\b(?:thu ([2-7]|hai|ba|tu|nam|sau|bay)|chu nhat)( tuan sau| tuan nay)?\b"):
            wd = (int(m[1]) - 2 if m[1].isdigit() else {"hai":0, "ba":1, "tu":2, "nam":3, "sau":4, "bay":5}[m[1]]) if m[1] else 6
            if m[2] == " tuan sau": day = now.date() + dt.timedelta(7 - now.weekday() + wd)
            elif m[2] == " tuan nay": day = now.date() + dt.timedelta(wd - now.weekday())
            else: day = now.date() + dt.timedelta((wd - now.weekday()) % 7)
        elif m := tim(r"\bcuoi tuan( sau| nay)?\b"):
            day = now.date() + dt.timedelta((7 if m[1] == " sau" else 0) + 6 - now.weekday())
    except (ValueError, OverflowError):
        r["loi"] = "Ngày không hợp lệ."
    day = day or buoi_ngay
    if day: r["ngay"] = day.isoformat()
    if prefix and day:
        spans.append(prefix_period.span(1))
    t = "".join(" " if any(a <= i < b for a, b in spans) else c for i, c in enumerate(goc))
    t = re.sub(r"(?i)^\s*(?:(?:hãy|giúp|cho|mình|tôi|tao|thêm|tạo|đặt|ghi|nhắc|lưu|mới|deadline|công việc|việc|them|tao|nhac)\b[\s:]*)+", "", t)
    t = " ".join(t.split()).strip(" ,.:-;!?")
    t = re.sub(r"(?i)(\s+(hạn|han|vào|vao|lúc|trước|đến|ưu tiên|nhé|nha))+\s*$", "", t)
    r["ten"] = t.strip(" ,.:-")
    return r
