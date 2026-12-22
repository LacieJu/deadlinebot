import csv, json, random, re, time, pickle
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from sklearn.ensemble import VotingClassifier
from sklearn.pipeline import make_pipeline
from sklearn.metrics import accuracy_score, f1_score
from sklearn.metrics.pairwise import cosine_similarity
from nlp import bo_dau

# 12 mẫu câu cho mỗi ý định: 8 train, 2 validation, 2 test (chia theo mẫu để tránh lộ đề)
MAU = {
"them":"thêm deadline {t} {d}|tạo việc {t} hạn {d}|nhắc mình {t} vào {d}|ghi lại {t} {d}|đặt lịch {t} {d}|mình có {t} phải nộp {d}|lưu công việc {t} {d}|thêm mới {t} ưu tiên cao {d}|tạo deadline {t} {d}|note giúp mình {t} hạn {d}|{d} mình cần làm {t}|bổ sung việc {t} hạn chót {d}",
"xoa":"xóa việc số {i}|xóa deadline #{i}|bỏ công việc {i} đi|hủy deadline số {i}|gỡ việc {i} khỏi danh sách|xoá cái số {i}|loại bỏ việc #{i}|không cần việc số {i} nữa|xóa giúp mình deadline {i}|hủy việc {i} nhé|bỏ deadline #{i}|delete việc {i}",
"sua":"sửa việc {i} sang {d}|đổi hạn deadline {i} thành {d}|cập nhật công việc số {i} {d}|dời việc #{i} đến {d}|lùi hạn việc {i} sang {d}|chỉnh deadline số {i} thành {d}|thay đổi giờ việc {i} thành {d}|đổi tên việc {i} thành {t}|gia hạn việc {i} tới {d}|sửa lại deadline #{i} {d}|chuyển việc số {i} qua {d}|update việc {i} {d}",
"tra_cuu":"tìm deadline {t}|tra cứu {t}|khi nào phải nộp {t}|hạn của {t} là bao giờ|kiếm việc {t}|{t} hạn ngày nào|{d} có deadline gì|{d} mình phải làm gì|xem deadline của {t}|bao giờ đến hạn {t}|tìm giúp mình {t}|{d} có việc nào không",
"danh_sach":"danh sách công việc|xem tất cả deadline|liệt kê việc cần làm|cho mình xem danh sách|còn những việc gì|hiện toàn bộ công việc|mình đang có deadline nào|show list việc|xem các việc chưa xong|tổng hợp deadline giúp mình|có bao nhiêu việc đang chờ|danh sách deadline của mình",
"hoan_thanh":"hoàn thành việc {i}|đánh dấu xong việc số {i}|mình làm xong việc {i} rồi|việc #{i} đã xong|done {i}|xong deadline số {i}|tick hoàn thành #{i}|đã nộp việc {i}|check xong việc {i}|việc số {i} làm rồi|đánh dấu hoàn thành deadline {i}|mình xử lý xong cái {i}",
"uu_tien":"đặt ưu tiên việc {i} là cao|việc {i} ưu tiên thấp|đổi mức ưu tiên việc số {i} thành trung bình|cho deadline #{i} ưu tiên cao|việc {i} gấp lắm|nâng ưu tiên việc {i} lên cao|hạ ưu tiên deadline {i} xuống thấp|đánh dấu việc số {i} là khẩn|mức độ việc {i} là cao|ưu tiên cao cho việc #{i}|để việc {i} ưu tiên thấp thôi|việc số {i} quan trọng, ưu tiên cao",
"khac":"xin chào|bạn là ai|cảm ơn nhé|hôm nay trời đẹp quá|hướng dẫn sử dụng|bạn làm được gì|tạm biệt|kể chuyện cười đi|chào buổi sáng|giúp mình với|ok được rồi|bạn khỏe không"}
VIEC = "báo cáo AI|bài tập toán|đồ án web|slide thuyết trình|tiểu luận triết|đóng học phí|thi tiếng Anh|họp nhóm|bài lab mạng|đơn thực tập".split("|")
NGAY = "mai|hôm nay|thứ 6|chủ nhật|ngày 25/12|30/12 lúc 20h|3 ngày nữa|thứ 2 tuần sau|ngày kia 8h sáng".split("|")

def sinh():
    random.seed(42); raw = []
    for y, s in MAU.items():
        for j, m in enumerate(s.split("|")):
            tap = "train" if j < 8 else "val" if j < 10 else "test"
            for _ in range(20):
                c = m.format(t=random.choice(VIEC), d=random.choice(NGAY), i=random.randint(1, 30))
                x = random.random()                       # thêm nhiễu giống người gõ thật
                if x < .15: c = bo_dau(c)
                elif x < .22: c = c.upper()
                elif x < .30: c = "  " + c.replace(" ", "  ", 1) + "!!"
                raw.append((c, y, tap))
    return raw + [("", "khac", "train")] * 10

def sach(raw):
    a = [(" ".join(re.sub(r"[!?.]+", " ", c).lower().split()), y, t) for c, y, t in raw]
    b = [r for r in a if r[0]]
    c = list({r[0]: r for r in b}.values())
    return c, [("Chuẩn hóa chữ, dấu câu, khoảng trắng", len(raw), len(a)), ("Loại dòng rỗng", len(a), len(b)), ("Loại trùng lặp", len(b), len(c))]

def vec(prep=bo_dau):
    return TfidfVectorizer(preprocessor=prep, analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)

def luat(c):
    s = bo_dau(c)
    for y, p in [("hoan_thanh", r"hoan thanh|xong|done"), ("xoa", r"xoa|huy|bo "), ("uu_tien", r"uu tien|gap|khan"),
                 ("sua", r"sua|doi|cap nhat|doi han"), ("danh_sach", r"danh sach|tat ca|liet ke"),
                 ("tra_cuu", r"tim|tra cuu|khi nao|bao gio"), ("them", r"them|tao|nhac|dat lich")]:
        if re.search(p, s): return y
    return "khac"

def doc_csv(p):
    with open(p, encoding="utf-8") as f: return list(csv.reader(f))[1:]

def huan_luyen(path="data/train.csv"):
    X, y = zip(*doc_csv(path))
    return make_pipeline(vec(), LogisticRegression(C=10, max_iter=2000)).fit(X, y)

if __name__ == "__main__":
    import os; os.makedirs("data", exist_ok=True)
    def ghi(n, head, rows):
        with open(f"data/{n}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(head); w.writerows(rows)
    raw = sinh(); clean, buoc = sach(raw)
    ghi("raw", ["cau", "y_dinh", "tap"], raw)
    D = {t: [(c, y) for c, y, k in clean if k == t] for t in ("train", "val", "test")}
    for t in D: ghi(t, ["cau", "y_dinh"], D[t])
    X, y = zip(*D["train"]); Xt, yt = zip(*D["test"]); Xv, yv = zip(*D["val"])
    def cham(f, A=Xt, B=yt):
        t0 = time.perf_counter(); p = f(A); ms = (time.perf_counter() - t0) * 1000 / len(A)
        return {"acc": accuracy_score(B, p), "f1": f1_score(B, p, average="macro"), "ms": ms}
    nhan = list(MAU); v = vec().fit(list(X) + [n.replace("_", " ") for n in nhan])
    mota = v.transform([n.replace("_", " ") for n in nhan])
    goc = lambda A: [nhan[i] for i in cosine_similarity(v.transform(A), mota).argmax(1)]
    lr = lambda: LogisticRegression(C=10, max_iter=2000)
    models = {"Naive Bayes": MultinomialNB(), "Logistic Regression": lr(), "Linear SVM": LinearSVC(),
              "Ensemble (voting)": VotingClassifier([("nb", MultinomialNB()), ("lr", lr()), ("svm", LinearSVC())])}
    R = {"truoc": cham(goc), "luat": cham(lambda A: [luat(c) for c in A]), "mh": {}, "buoc": buoc,
         "so": {t: len(D[t]) for t in D}, "phanbo": {n: sum(r[1] == n for r in clean) for n in nhan}}
    for n, m in models.items():
        p = make_pipeline(vec(), m).fit(X, y)
        R["mh"][n] = {**cham(p.predict), "val": cham(p.predict, Xv, yv)["acc"], "kb": len(pickle.dumps(p)) / 1024}
    Xk = [bo_dau(c) for c in Xt]
    for k, prep in (("co_bo_dau", bo_dau), ("khong_bo_dau", str.lower)):
        R[k] = cham(make_pipeline(vec(prep), lr()).fit(X, y).predict, Xk)
    final = huan_luyen()
    R["vidu"] = [(c, g, final.predict([c])[0]) for c, g in zip(Xt[::11], yt[::11])][:4]
    R["vidu_truoc"] = [str(goc([c])[0]) for c, _, _ in R["vidu"]]
    json.dump(R, open("results.json", "w"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: R[k] for k in ("truoc", "luat", "mh", "co_bo_dau", "khong_bo_dau", "so")}, default=str))
