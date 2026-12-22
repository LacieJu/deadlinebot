"""Deterministic filters and linguistic safety guards shared by Gemini and local ML."""
import datetime as dt
import re
from nlp import bo_dau, tach

def norm(c):
    return ' '.join(bo_dau(c).strip(' .!?').split())

def read_question(c):
    """Question cues guard against accidental mutations, even without '?'. """
    s=norm(c)
    if re.search(r"\b(?:hoan thanh|xong)\b.*\bchua$",s): return True
    # Polite request to modify is not a read question.
    if re.match(r"(?:(?:ban|minh|toi|tao|hay|giup minh|co the|muon|cho minh) )*(?:them|tao|ghi|luu|xoa|sua|doi|chuyen|lui|cap nhat|danh dau|dat uu tien)\b",s):
        return bool(re.search(r"\b(?:lam sao|the nao|nhu the nao|cach nao|khi nao|bao gio|huong dan)\b",s))
    return bool(re.search(r"\b(?:gi|nao|bao nhieu|may viec|khi nao|bao gio|the nao|ra sao|o dau|phai khong|dung khong)\b",s) or re.search(r"\bco\b.*\bkhong$",s) or c.rstrip().endswith("?") or re.match(r"(?:(?:hay|cho minh|giup minh) )?(?:xem|tim|tra cuu|kiem tra|liet ke|danh sach)\b",s))


def completion_statement(c):
    """A declaration of a completed task is a write, not a status question."""
    s=norm(c)
    if read_question(c) or c.rstrip().endswith("?") or re.search(r"\b(?:chua|khong|co phai|gia su|neu|se|can|phai|du dinh|muon)\b",s):
        return False
    done=r"(?:da (?:lam xong|hoan thanh|xong|nop)|(?:lam xong|hoan thanh|nop).+ roi)"
    if re.match(r"^(?:(?:toi|minh|tao|to|em|anh|chi) )?"+done+r"(?:\b|$)",s):
        return True
    # Subject-first declarations require a specific task reference.
    if tach(c).get("id") and re.search(r"\b(?:da (?:lam xong|hoan thanh|xong|nop)|(?:lam xong|hoan thanh|xong) roi)\b",s):
        return bool(re.match(r"^(?:cong viec|viec|deadline|ma|so|#)",s))
    return False


def query_info(c, now, previous=None):
    if completion_statement(c): return None
    s = norm(c); e = tach(c, now); p = {}
    write = bool(re.match(r'(?:(?:hay|giup minh|minh muon|toi muon|tao muon|ban hay) )*(?:them|tao|ghi|luu|xoa|huy|bo|sua|doi|dieu chinh|cap nhat|doi han|doi ten|danh dau|hoan thanh|dat uu tien|nang|ha)\b', s))
    question = read_question(c) or bool(re.search(r'\b(?:la gi|nhung gi|viec gi|gi can lam|gi phai lam|bao nhieu|may viec|khi nao|bao gio|nao (?:chua|da|can|phai)|chua\?|khong\?|nao khong|chua nhi|xong chua|da xong chua|co .* khong)\b', bo_dau(c))) or c.rstrip().endswith('?') or bool(re.search(r"\b(?:viec nao|deadline nao)\b",s))
    if write and not (re.match(r"hoan thanh\b",s) and re.search(r"\b(?:bao nhieu|chua|khong)\b",s)): return None
    if not question and ('id' in e or re.match(r"viec |deadline ",s)) and re.search(r"\b(?:da xong|da hoan thanh|uu tien (?:cao|thap|trung binh))\b",s) and not re.search(r"\b(?:danh sach|xem|tim|liet ke)\b",s): return None
    if re.search(r'\b(?:cach|lam sao|huong dan|the nao|dua theo gi|dua vao dau|tieu chi)\b', s) and not re.search(r'\b(?:viec nao|lam gi|bao nhieu)\b', s): return None
    if re.search(r'\b(?:chua xong|chua hoan thanh|chua lam|chua nop|can lam|phai lam|dang cho|con lai|con viec|con deadline|dang do)\b', s): p['status']='pending'
    elif re.search(r'\b(?:da hoan thanh|da xong|da lam|da nop|lam xong|hoan thanh roi|xong roi)\b', s): p['status']='done'
    elif re.search(r'\b(?:tat ca|toan bo|ca hai|ca viec da xong)\b', s): p['status']='all'
    if re.search(r'\b(?:da hoan thanh|da xong|da lam)\b',s) and re.search(r'\b(?:chua hoan thanh|chua xong|chua lam|can lam)\b',s) and re.search(r'\b(?:va|ca|tat ca)\b',s): p['status']='all'
    if re.search(r'\b(?:qua han|tre han|tre deadline|lo han)\b', s): p['status']='overdue'
    elif re.search(r'\b(?:sap den han|sap toi han|sap het han|sap toi|sap den)\b',s): p['status']='upcoming'
    if re.search(r'\b(?:bao nhieu|may viec|so luong|dem)\b',s): p['mode']='count'
    elif re.search(r'\b(?:gan nhat|som nhat|deadline tiep theo)\b',s): p['mode']='nearest'
    elif re.search(r'\b(?:viec nao.*(?:lam truoc|uu tien)|lam gi truoc|uu tien (?:cong )?viec (?:nao|gi)|uu tien (?:deadline|cai) nao|(?:cong )?viec (?:nao|gi).*(?:uu tien|lam truoc|truoc tien)|nen lam (?:cong )?viec (?:nao|gi)|nen lam gi|gap nhat|quan trong nhat|(?:cong )?viec (?:can|nen|phai) uu tien|(?:cong )?viec uu tien (?:hien tai|bay gio|la gi)|nen uu tien gi|uu tien gi truoc|lam (?:cong )?viec nao truoc)\b',s): p['mode']='priority_first'
    elif re.search(r'\b(?:sap xep|xep hang|thu tu).*\b(?:uu tien|cong viec)\b',s): p['mode']='priority_order'
    elif re.search(r'\bco\b.*\bkhong\b$',s) or re.search(r'\b(?:hoan thanh|xong)\b.*\bchua$',s): p['mode']='yes_no'; p.setdefault('status','done' if re.search(r'\b(?:hoan thanh|xong)\b.*\bchua$',s) else 'pending')
    if 'uu_tien' in e:
        p['priority']=e['uu_tien']
        if p.get('mode')=='priority_first' and not re.search(r'\b(?:lam truoc|truoc tien|gap nhat|quan trong nhat|nen lam|nao truoc|gi truoc|uu tien nhat)\b',s): p.pop('mode')
    if 'ngay' in e: p['start']=p['end']=e['ngay']
    if 'id' in e: p['task_id']=e['id']
    date=now.date(); mon=date-dt.timedelta(days=date.weekday())
    if re.search(r'\bcuoi tuan(?: nay| sau)?\b',s):
        d=mon+dt.timedelta(days=12 if 'tuan sau' in s else 5); p.update(start=d.isoformat(),end=(d+dt.timedelta(days=1)).isoformat())
    elif re.search(r'\b(?:tuan nay|tuan sau)\b',s) and 'ngay' not in e:
        d=mon+dt.timedelta(days=7 if 'tuan sau' in s else 0); p.update(start=d.isoformat(),end=(d+dt.timedelta(days=6)).isoformat())
    elif re.search(r'\b(?:trong|sap toi|toi)\s*(\d+) ngay(?: toi)?\b',s):
        m=re.search(r'(\d+) ngay',s); p.update(start=date.isoformat(),end=(date+dt.timedelta(days=min(int(m[1]),365))).isoformat())
    elif re.search(r'\bthang nay\b',s):
        start=date.replace(day=1); end=(start.replace(day=28)+dt.timedelta(days=4)).replace(day=1)-dt.timedelta(days=1); p.update(start=start.isoformat(),end=end.isoformat())
    # Date-only follow-up after an earlier list, e.g. 'còn ngày mai?'.
    if previous and ('start' in p) and re.fullmatch(r'(?:(?:the|vay) )?(?:con )?(?:hom nay|(?:ngay )?mai|ngay kia|mot|cuoi tuan(?: nay| sau)?|tuan nay|tuan sau|thu (?:[2-7]|hai|ba|tu|nam|sau|bay)|chu nhat)(?: thi sao)?',s):
        p['status']=previous.get('status','pending'); return p
    broad = ('id' in e and question) or bool(re.search(r'\b(?:(?:can|phai|nen) (?:nop|lam|chuan bi) (?:nhung )?gi|(?:nop|lam) gi|bai tap (?:gi|nao)|bao cao (?:gi|nao)|con nhung gi|han gi|viec can lam|viec phai lam)\b',s)) or bool(re.search(r'\b(?:danh sach|liet ke|xem tat ca|show list|hien toan bo|cong viec|deadline|viec nao|viec gi|nhung viec|viec can|viec da|viec chua|lam gi|bao nhieu|may viec)\b',s))
    explicit_read = bool(re.match(r'(?:hay )?(?:xem|tim|tra cuu|kiem tra|liet ke|danh sach|cho (?:minh|toi|tao) xem|show)\b',s))
    if not (explicit_read or (broad and (question or 'status' in p or 'mode' in p or 'start' in p or 'priority' in p))): return None
    # Named lookup: strip common query framing, but never silently list everything for an unknown name.
    name=norm(e.get('ten',''))
    name=re.sub(r'\b(?:hien tai|bay gio|luc nay|ngay bay gio|tinh den hien tai|ngay luc nay|hien gio|can nop|phai nop|nhung gi|nhung viec gi)\b',' ',name)
    name=re.sub(r'\b(?:trong|toi|sap toi)?\s*\d+ ngay(?: toi)?\b',' ',name)
    if p.get('status')=='overdue': name=re.sub(r'\bqua(?: han)?\b',' ',name)
    if p.get('status')=='upcoming': name=re.sub(r'\b(?:sap den|sap toi|sap het)(?: han)?\b',' ',name)
    for pat in (r'\b(?:chua hoan thanh|da hoan thanh|chua xong|da xong|chua lam|da lam|can lam|phai lam|dang cho|qua han|sap den han|tat ca|toan bo|bao nhieu|may viec|gan nhat|som nhat|uu tien|gap nhat|lam truoc|cuoi tuan|tuan nay|tuan sau|thang nay|co viec nao|co deadline gi|(?:viec|deadline) nao|la gi|khi nao|bao gio|han ngay nao|lam gi|thu tu|sap xep|xep hang|nen lam|co khong)\b',r'\b(?:xem|tim|tra|cuu|kiem|danh|sach|liet|ke|cong|viec|deadline|cua|minh|toi|tao|ban|giup|cho|hay|con|co|nao|gi|la|khong|nhi|nhe|han|ngay|nop|lam|phai|hien|bo|va|ca|show|list|cac|nhung|dang|truoc|the|vay|sao|nay|sau|dem|so|luong|trong|cao|thap|trung|binh|da|chua|xong|hoan|thanh)\b'):
        name=re.sub(pat,' ',name)
    name=' '.join(re.findall(r'[a-z0-9]+',name))
    if name and 'task_id' not in p and p.get('mode') not in ('priority_first','priority_order'): p['target']=name
    p.setdefault('status','all' if (p.get('target') or p.get('task_id')) and not p.get('start') else 'pending')
    if p.get('mode') in ('nearest','priority_first','priority_order') and p['status']=='all': p['status']='pending'
    return p
