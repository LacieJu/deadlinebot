import json, sklearn
from docx import Document
from docx.shared import Pt, Cm
from bot import Bot
from train import doc_csv
from sklearn.metrics import accuracy_score, f1_score
R = json.load(open("results.json"))
b = Bot(":memory:")
X, y = zip(*doc_csv("data/test.csv")); p = [b.phan_loai(c) for c in X]
H = (accuracy_score(y, p), f1_score(y, p, average="macro"))
d = Document()
st = d.styles["Normal"]; st.font.name = "Times New Roman"; st.font.size = Pt(13)
for s in d.sections: s.page_width, s.page_height, s.left_margin, s.right_margin = Cm(21), Cm(29.7), Cm(3), Cm(2)
for n in ("Heading 1", "Heading 2"): d.styles[n].font.name = "Times New Roman"
H1 = lambda t: (d.add_page_break(), d.add_heading(t, 1))
H2 = lambda t: d.add_heading(t, 2)
P = d.add_paragraph
def L(*a):
    for t in a: d.add_paragraph(t, style="List Bullet")
def T(cap, rows):
    P(cap).alignment = 1
    t = d.add_table(rows=len(rows), cols=len(rows[0])); t.style = "Table Grid"
    for i, r in enumerate(rows):
        for j, v in enumerate(r): t.cell(i, j).text = str(v)
pc = lambda v: f"{v*100:.1f}%"
ms = lambda v: f"{v:.3f} ms"
so = R["so"]; tong = sum(so.values()); lr = R["mh"]["Logistic Regression"]; tr = R["truoc"]
P("BÁO CÁO ĐỀ TÀI\nCHATBOT QUẢN LÝ DEADLINE CÁ NHÂN\n\nSinh viên: [điền tên]\nLớp: [điền lớp]\nGiảng viên: [điền tên]").alignment = 1
H2_goc = H2
def H2(t):
    H2_goc(t)
    k = t.split()[0]
    for x in THEM.get(k, []): P(x)
    if k == "1.3.":
        T("Bảng 1.1. Ví dụ dữ liệu thô", [["Câu", "Nhãn"]] + [[r[0], r[1]] for r in doc_csv("data/raw.csv")[:1900:240]])
    if k == "3.1.":
        T("Bảng 3.0. Chức năng và câu lệnh mẫu", [["Chức năng", "Ví dụ"], ["Tạo", "thêm nộp báo cáo mai 20h"], ["Xóa", "xóa việc 1"], ["Cập nhật", "sửa việc 1 sang 30/12"], ["Tra cứu", "thứ 6 có deadline gì"], ["Danh sách", "danh sách công việc"], ["Hoàn thành", "hoàn thành việc 1"], ["Ưu tiên", "việc 1 ưu tiên cao"]])
        T("Bảng 3.0b. Cơ sở dữ liệu (bảng viec)", [["Cột", "Ý nghĩa"], ["id", "Mã số tự tăng"], ["ten", "Tên công việc"], ["ngay, gio", "Hạn chót"], ["uu_tien", "Cao, Trung bình, Thấp"], ["xong", "0: chưa xong, 1: đã xong"]])
    if k == "3.4.":
        from train import huan_luyen
        du = huan_luyen().predict(X)
        T("Bảng 3.4. Kết quả theo từng ý định (Logistic Regression)", [["Ý định", "Số câu test", "Đoán đúng"]] + [[n, y.count(n), sum(a == n and z == n for a, z in zip(y, du))] for n in R["phanbo"]])
        sai = [[c, a, z] for c, a, z in zip(X, y, du) if a != z][::4][:5]
        T("Bảng 3.5. Một số câu đoán sai", [["Câu", "Nhãn đúng", "Mô hình đoán"]] + sai)
THEM = {
"1.": ["Công việc học tập thường nằm rải rác ở tin nhắn, lịch và ghi chú. Ghi deadline bằng một câu chat nhanh hơn điền biểu mẫu nhiều ô, nên đề tài chọn hình thức chatbot."],
"1.1.": ["Tám ý định gồm: thêm, xóa, sửa, tra cứu, xem danh sách, hoàn thành, đặt ưu tiên và nhóm khác (chào hỏi, câu ngoài phạm vi). Nhóm khác giúp bot không thực hiện lệnh khi người dùng chỉ trò chuyện."],
"1.2.": ["Mỗi mẫu câu được điền 20 lần với tên việc, ngày và mã số chọn ngẫu nhiên. Cách này nhanh và nhãn luôn khớp mẫu, nhưng câu chữ kém đa dạng hơn người thật."],
"2.1.": ["Trùng lặp nhiều vì các câu không có chỗ trống để điền, ví dụ lời chào, lặp lại y hệt nhau. Chuẩn hóa được làm trước để các câu chỉ khác chữ hoa hoặc dấu câu cũng được nhận ra là trùng."],
"2.3.": ["Validation dùng để so sánh và chọn mô hình. Test chỉ dùng để báo cáo kết quả."],
"3.1.": ["Luồng xử lý: (1) người dùng nhập câu; (2) xác định ý định; (3) tách mã số, mức ưu tiên, ngày, giờ, phần còn lại là tên việc; (4) kiểm tra thiếu thông tin hoặc mã không tồn tại; (5) ghi hoặc đọc cơ sở dữ liệu; (6) trả lời. Thiếu giờ thì lấy 23:59, thiếu ưu tiên thì lấy Trung bình. Thời gian tính theo múi giờ Việt Nam."],
"3.3.": ["TF-IDF biến mỗi câu thành vectơ số dựa trên các cụm 2 đến 4 ký tự, nên chịu được lỗi gõ nhỏ. Logistic Regression học trọng số của các cụm này cho từng ý định. Accuracy là tỷ lệ câu đoán đúng; F1 macro là trung bình F1 của các ý định, coi mỗi ý định quan trọng như nhau."],
}
H1("MỤC LỤC")
for t in "Mở đầu|Chương 1. Thu thập dữ liệu|Chương 2. Phân loại và xử lý dữ liệu|Chương 3. Xây dựng chương trình và kết quả|Chương 4. Cải tiến và so sánh|Chương 5. Kết luận|Tài liệu tham khảo|Phụ lục".split("|"): P(t)
H1("MỞ ĐẦU")
H2("1. Giới thiệu chung"); P("Sinh viên có nhiều hạn nộp bài và dễ quên. Chatbot cho phép quản lý deadline bằng câu tiếng Việt thông thường.")
H2("2. Mục tiêu đề tài"); P("Tạo, xóa, cập nhật, tra cứu, liệt kê deadline, đánh dấu hoàn thành và đặt mức ưu tiên trên giao diện web.")
H2("3. Phạm vi và đối tượng"); P("Đối tượng là cá nhân, chủ yếu là sinh viên. Bot hiểu các câu lệnh ngắn, mỗi câu một yêu cầu; chưa gửi thông báo nhắc hạn.")
H1("CHƯƠNG 1. THU THẬP DỮ LIỆU")
H2("1.1. Nguồn dữ liệu"); P("Dữ liệu tổng hợp (synthetic), sinh từ 12 mẫu câu cho mỗi trong 8 ý định, ghép với tên việc, ngày và mã số. Đây không phải dữ liệu khảo sát người dùng thật.")
H2("1.2. Phương pháp thu thập"); P("Hàm sinh() trong train.py, seed = 42. Nhiễu được thêm có chủ ý: bỏ dấu, viết hoa, thừa khoảng trắng và dấu câu, dòng rỗng.")
H2("1.3. Kết quả thu thập"); P(f"{R['buoc'][0][1]} dòng thô (data/raw.csv), còn {tong} dòng sau làm sạch.")
H1("CHƯƠNG 2. PHÂN LOẠI VÀ XỬ LÝ DỮ LIỆU")
H2("2.1. Làm sạch dữ liệu"); import re
from train import sinh
doi = sum(" ".join(re.sub(r"[!?.]+", " ", c).lower().split()) != c for c, _, _ in sinh())
T("Bảng 2.1. Số mẫu qua các bước", [["Bước", "Số mẫu trước", "Số mẫu sau", "Ghi chú"]] + [[n, a, z, f"Sửa nội dung {doi} dòng, không xóa dòng" if i == 0 else f"Loại {a - z} dòng"] for i, (n, a, z) in enumerate(R["buoc"])])
H2("2.2. Phân loại dữ liệu"); P("Nhãn là ý định của câu, được gán tự động theo mẫu câu.")
T("Bảng 2.2. Phân bố nhãn", [["Nhãn", "Số mẫu", "Tỷ lệ"]] + [[k, v, pc(v/tong)] for k, v in R["phanbo"].items()])
H2("2.3. Chia tập dữ liệu"); P("Chia theo mẫu câu (8/2/2 mẫu mỗi nhãn) để mẫu trong tập test không xuất hiện khi huấn luyện.")
T("Bảng 2.3. Các tập", [["Tập", "Số mẫu", "Mục đích"], ["Train", so["train"], "Huấn luyện"], ["Validation", so["val"], "Chọn mô hình"], ["Test", so["test"], "Đánh giá cuối"]])
H1("CHƯƠNG 3. XÂY DỰNG CHƯƠNG TRÌNH VÀ KẾT QUẢ")
H2("3.1. Kiến trúc hệ thống"); T("Hình 3.1. Sơ đồ kiến trúc", [["Giao diện Streamlit → Phân loại ý định (TF-IDF + Logistic Regression + luật) → Tách ngày, giờ, mã số, ưu tiên (regex) → SQLite → Câu trả lời"]])
H2("3.2. Công cụ và thư viện"); T("Bảng 3.1. Công cụ", [["Thành phần", "Công cụ", "Vai trò"], ["Ngôn ngữ", "Python", "Viết chương trình"], ["Mô hình", f"scikit-learn {sklearn.__version__}", "Phân loại ý định"], ["Giao diện", "Streamlit", "Web chat"], ["Lưu trữ", "SQLite", "Lưu công việc"]])
H2("3.3. Quá trình huấn luyện / cài đặt"); P("TF-IDF ký tự n-gram 2–4, bỏ dấu; Logistic Regression C=10, max_iter=2000; chạy trên CPU. Ngưỡng tin cậy 0,35. Mô hình huấn luyện lại khi ứng dụng khởi động.")
H2("3.4. Kết quả thực hiện"); P("[Chèn ảnh chụp giao diện sau khi chạy ứng dụng]")
vd = ["thêm nộp báo cáo AI mai 20h ưu tiên cao", "sửa việc 1 sang 30/12", "hoàn thành việc 1"]
T("Bảng 3.2. Ví dụ đầu vào, đầu ra", [["Đầu vào", "Đầu ra"]] + [[c, b.tra_loi(c).replace("**", "")] for c in vd])
T("Bảng 3.3. Đánh giá trên tập test", [["Chỉ số", "Giá trị"], ["Accuracy", pc(lr["acc"])], ["F1 macro", pc(lr["f1"])], ["BLEU/ROUGE", "Không áp dụng (không sinh văn bản)"], ["Thời gian phân loại/câu", ms(lr["ms"])]])
P(f"Lưu ý: tập test có {so['test']} câu nhưng chỉ sinh từ 16 mẫu câu, nên số liệu chưa đại diện cho người dùng thật. Số liệu chỉ đo phân loại ý định, chưa đo độ đúng khi tách ngày giờ.")
H1("CHƯƠNG 4. CẢI TIẾN VÀ SO SÁNH")
H2("4.1. So sánh trước và sau khi train (bắt buộc)"); P("Trước train: so độ giống TF-IDF giữa câu và tên nhãn, không học từ nhãn của câu.")
T("Bảng 4.1", [["Chỉ số", "Trước", "Sau", "Chênh lệch"]] + [[n, pc(tr[k]), pc(lr[k]), f"{(lr[k]-tr[k])*100:+.1f} điểm %"] for n, k in (("Accuracy", "acc"), ("F1", "f1"))] + [["Thời gian", ms(tr["ms"]), ms(lr["ms"]), f"{lr['ms']-tr['ms']:+.3f} ms"]])
T("Bảng 4.2. Ví dụ", [["Đầu vào", "Nhãn đúng", "Trước", "Sau"]] + [[c, g, t, s] for (c, g, s), t in zip(R["vidu"], R["vidu_truoc"])])
P(f"Nhận xét: huấn luyện nâng accuracy từ {pc(tr['acc'])} lên {pc(lr['acc'])}.")
H2("4.2. So sánh với phương pháp khác")
T("Bảng 4.3", [["Phương pháp", "Accuracy", "F1", "Ưu / nhược"], ["Luật từ khóa", pc(R["luat"]["acc"]), pc(R["luat"]["f1"]), "Nhanh / dễ sót cách nói"], ["Học máy (LR)", pc(lr["acc"]), pc(lr["f1"]), "Linh hoạt / cần dữ liệu"], ["Kết hợp của nhóm", pc(H[0]), pc(H[1]), "Kiểm soát được lệnh rõ / điểm test thấp hơn LR"]])
P("Prompt, RAG và fine-tune LLM không được thử nghiệm vì bài toán dùng mô hình phân loại nhỏ, không dùng LLM. Cần hỏi giảng viên nếu yêu cầu bắt buộc dùng LLM.")
H2("4.3. Chạy thử trên nhiều mô hình")
T("Bảng 4.4", [["Mô hình", "Kích thước", "Val", "Accuracy", "F1", "Thời gian"]] + [[n, f"{m['kb']:.0f} KB", pc(m["val"]), pc(m["acc"]), pc(m["f1"]), ms(m["ms"])] for n, m in R["mh"].items()])
H2("4.4. Kết hợp nhiều phương pháp"); e = R["mh"]["Ensemble (voting)"]
P(f"Voting 3 mô hình đạt {pc(e['acc'])}, so với LR {pc(lr['acc'])}. Mô hình kết hợp luật đầu câu đạt {pc(H[0])}.")
H2("4.5. Đề xuất cải tiến riêng"); P(f"Bỏ dấu trước khi phân loại để hiểu cả khi gõ không dấu. Trên tập test đã bỏ dấu: không dùng cải tiến đạt {pc(R['khong_bo_dau']['acc'])}, có dùng đạt {pc(R['co_bo_dau']['acc'])}.")
H2("4.6. Nhận xét chung"); P(f"Trên validation, LR, SVM và Ensemble bằng điểm. Nhóm chọn LR vì nhỏ gọn và cho xác suất để đặt ngưỡng. Trên test, LR đạt {pc(lr["acc"])}, còn bản kết hợp đang dùng trong ứng dụng (luật + ngưỡng 0,35) chỉ đạt {pc(H[0])}, tức là chưa cải thiện so với LR thuần.")
H1("CHƯƠNG 5. KẾT LUẬN")
H2("5.1. Kết quả đạt được"); P("Hoàn thành đủ 7 chức năng, giao diện web và quy trình dữ liệu, huấn luyện, đánh giá.")
H2("5.2. Hạn chế"); L("Dữ liệu tổng hợp, ít đa dạng.", "Chưa hiểu mọi cách nói ngày giờ (ví dụ “cuối tuần”).", "Lưu trữ trên hosting miễn phí có thể mất khi khởi động lại; chưa tách tài khoản.", "Chưa có nhắc hạn tự động.")
H2("5.3. Hướng phát triển"); L("Thu thập câu thật từ người dùng.", "Dùng cơ sở dữ liệu đám mây, đăng nhập, gửi email nhắc hạn.")
H1("TÀI LIỆU THAM KHẢO")
L("Pedregosa et al., “Scikit-learn: Machine Learning in Python,” JMLR 12, 2011.", "Streamlit documentation, https://docs.streamlit.io", "SQLite documentation, https://sqlite.org/docs.html")
H1("PHỤ LỤC")
P("Mã nguồn: app.py, bot.py, nlp.py, train.py. Link GitHub: [điền]. Link demo: [điền].\nChạy: pip install -r requirements.txt; python train.py; streamlit run app.py")
d.save("BaoCao_ChatbotDeadline.docx"); print("hybrid", H)
