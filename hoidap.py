"""Dữ liệu hỏi đáp: mỗi chủ đề gồm các câu huấn luyện (cách nhau bằng |) và câu trả lời."""
from sklearn.metrics.pairwise import cosine_similarity
from train import vec, doc_csv
from nlp import bo_dau
import re

DU_LIEU = [
("công việc ưu tiên tính dựa theo gì|cách tính ưu tiên|sao bạn biết việc nào cần làm trước|tiêu chí xếp ưu tiên là gì|ưu tiên được xếp như thế nào|vì sao chọn việc này làm trước|bạn dựa vào đâu để sắp xếp|bot tính toán ưu tiên công việc thông qua điều kiện gì|tính toán ưu tiên công việc thông qua điều kiện gì|mức ưu tiên được xác định dựa trên tiêu chí nào|cách bot sắp xếp công việc ưu tiên|quy tắc xếp hạng deadline",
 "Mình xếp theo hai bước:\n1. Mức ưu tiên bạn đặt: Cao đứng trước, rồi Trung bình, rồi Thấp.\n2. Nếu cùng mức thì việc có hạn sớm hơn đứng trước.\n\nMình chỉ xét các công việc chưa hoàn thành. Nếu bạn không chỉ định mức ưu tiên, công việc mặc định là Trung bình. Khi hỏi việc cần ưu tiên, mình chọn việc đứng đầu theo hai tiêu chí này."),
("thêm deadline bằng cách nào|làm sao để thêm deadline|cách tạo công việc mới|hướng dẫn thêm việc|muốn ghi một hạn nộp thì làm thế nào|tạo deadline kiểu gì|thêm việc như thế nào",
 "Bạn nhắn trong một câu: yêu cầu tạo, tên công việc và ngày hạn, có thể thêm giờ và mức ưu tiên. Ví dụ: thêm nộp báo cáo mai 20h ưu tiên cao."),
("muốn xóa một việc thì làm sao|làm sao để xóa công việc|cách sửa deadline|hướng dẫn cập nhật hạn|muốn đổi giờ thì làm thế nào|đánh dấu hoàn thành kiểu gì|mã số công việc là gì|lấy mã số ở đâu",
 "Mỗi công việc có một mã số, bạn xem ở cột bên trái hoặc hỏi danh sách công việc. Sau đó nhắn yêu cầu kèm mã số, ví dụ: xóa việc 1, sửa việc 1 sang 30/12, hoàn thành việc 1."),
("nhập ngày như thế nào|bạn hiểu ngày giờ kiểu nào|có những cách ghi ngày nào|nhập thời gian ra sao|định dạng ngày là gì|ghi giờ thế nào",
 "Mình hiểu: hôm nay, mai, ngày kia, 3 ngày nữa, thứ 6, thứ 2 tuần sau, chủ nhật, 30/12. Giờ ghi như 20h, 20:30 hoặc 8h tối. Nếu không ghi giờ, mình lấy 23:59."),
("bạn có nhắc nhở không|đến hạn có báo cho mình không|có gửi thông báo không|bạn nhắc trước được không|có chuông báo không",
 "Hiện mình chưa tự gửi thông báo nhắc hạn. Bạn vào xem danh sách, mình sẽ ghi rõ việc nào còn mấy ngày và việc nào đã quá hạn."),
("dữ liệu của mình có bị mất không|công việc được lưu ở đâu|người khác có xem được việc của mình không|thông tin có an toàn không|tài khoản khách có lưu không",
 "Mỗi tài khoản chỉ thấy công việc của mình. Ở bản web hiện tại, dữ liệu tài khoản đăng ký được lưu trong cơ sở dữ liệu. Công việc của tài khoản khách bị xóa khi đăng xuất hoặc tải lại trang; phiên khách chỉ dùng tạm thời."),
("bạn là ai|bạn tên gì|giới thiệu về bạn đi|bạn là người hay máy|ai tạo ra bạn",
 "Mình là DeadlineBot, một chatbot giúp quản lý công việc cá nhân. Mình là chương trình máy tính, không phải người thật."),
("bạn làm được gì|bạn giúp được gì cho mình|chức năng của bạn là gì|hướng dẫn sử dụng|mình chưa biết dùng|giúp mình với",
 None),
("bạn khỏe không|hôm nay bạn thế nào|bạn đang làm gì đó",
 "Mình vẫn ổn và sẵn sàng ghi deadline cho bạn. Hôm nay bạn có việc gì cần theo dõi không?"),
("mình mệt quá|nhiều deadline quá nản ghê|mình bị áp lực vì bài tập|không kịp deadline mất|chán không muốn làm",
 "Nghe có vẻ bạn đang khá mệt. Bạn thử chọn một việc nhỏ nhất làm trước nhé. Bạn có thể hỏi mình việc nào cần ưu tiên để đỡ phải tự sắp xếp."),
("kể chuyện cười đi|thời tiết hôm nay thế nào|hát một bài đi|giải toán giúp mình|bạn biết nấu ăn không",
 "Phần này nằm ngoài khả năng của mình. Mình chỉ hỗ trợ quản lý công việc và deadline, bạn cần ghi hay tra cứu hạn nào không?"),
]
DU_LIEU.append(("bot dùng công nghệ gì|bot hoạt động như thế nào|mô hình của chatbot là gì|machine learning và gemini có vai trò gì|tại sao bot dùng ai",
 "DeadlineBot sử dụng mô hình kết hợp Machine Learning và Gemini.\n1. Machine Learning: phân loại ý định từ câu tiếng Việt.\n2. Bộ luật: nhận diện ngày giờ, lọc và xử lý các yêu cầu rõ ràng.\n3. Gemini: hỗ trợ hiểu câu phức tạp khi cần.\nDữ liệu và thao tác công việc do chương trình kiểm tra và xử lý, không để Gemini tự thay đổi dữ liệu."))
DU_LIEU.append(("deadlinebot giúp ích gì|tại sao nên dùng deadlinebot|bot đáp ứng nhu cầu gì|mục đích của chatbot là gì|lợi ích của chatbot là gì",
 "DeadlineBot giúp bạn ghi nhớ hạn công việc, tra cứu nhanh bằng tiếng Việt, theo dõi tiến độ và biết nên ưu tiên việc nào. Mục tiêu là giảm việc ghi chép thủ công và hạn chế bỏ sót deadline."))
 
def faq_route(c):
    """Identify system/usage questions before task retrieval. Return (is_faq, topic)."""
    s = ' '.join(bo_dau(c).strip(' .!?').split())
    def has(p): return bool(re.search(p,s))
    explanation = has(r"\b(?:cach|lam sao|the nao|ra sao|tieu chi|dieu kien|co che|thuat toan|dua (?:vao|tren|theo)|tinh toan|vi sao|tai sao|giai thich|huong dan|bang cach nao|quy tac|y nghia)\b")
    bot_subject = has(r"\b(?:bot|chatbot|deadlinebot|he thong|tro ly|ban)\b")
    if has(r"\buu tien\b") and (explanation or has(r"\bmuc uu tien (?:la gi|co nghia gi)\b")):
        # User asks how ranking works, rather than which specific task to prioritize.
        if not has(r"\b(?:xem|liet ke|tim|cho minh xem)\b") and not has(r"\b(?:viec nao|lam gi|uu tien viec nao)\b"):
            return True,0
    if has(r"\b(?:machine learning|gemini|llm|mo hinh|cong nghe|tri tue nhan tao)\b") and (explanation or has(r"\b(?:gi|nao|khong)\b")):
        return True,11
    if has(r"\b(?:muc dich|loi ich|giup ich|dap ung|tai sao nen dung)\b") and (bot_subject or has(r"\bdeadline\b")):
        return True,12
    if bot_subject and has(r"\b(?:lam duoc gi|co the lam gi|giup duoc gi|chuc nang|tinh nang)\b"):
        return True,7
    if has(r"\b(?:nhac nho|nhac truoc|thong bao|chuong bao|tu dong nhac)\b") and (explanation or has(r"\b(?:co|duoc|khong)\b")) and not has(r"\b(?:vao|luc|hom nay|ngay mai|mai)\b"):
        return True,4
    if has(r"\b(?:du lieu|bao mat|luu o dau|mat du lieu|tai khoan khach)\b") and (explanation or has(r"\b(?:o dau|bi mat|mat du lieu|luu|bao mat|an toan|ai xem)\b") or has(r"\bco\b.*\bkhong$")):
        return True,5
    if explanation:
        if has(r"\b(?:nhap|ghi|dinh dang|hieu)\b") and has(r"\b(?:ngay|gio|thoi gian)\b") and not has(r"\b(?:them|tao|sua|doi|xoa)\b"):
            return True,3
        if has(r"\b(?:them|tao|ghi)\b") and has(r"\b(?:deadline|viec|cong viec)\b"): return True,1
        if has(r"\b(?:xoa|sua|doi|cap nhat|hoan thanh|ma so)\b") and has(r"\b(?:deadline|viec|han|gio|ma so)\b"): return True,2
        if bot_subject or has(r"\b(?:deadline|quan ly cong viec)\b"): return True,None
    if bot_subject and has(r"\b(?:la ai|ten gi|ban la gi)\b"): return True,6
    return False,None

CAU = [(c, i) for i, (cs, _) in enumerate(DU_LIEU) for c in cs.split("|")]

class HoiDap:
    def __init__(self):
        lenh = [c for c, y in doc_csv("data/train.csv") if y != "khac"]
        self.v = vec().fit([c for c, _ in CAU] + lenh)
        self.hoi = self.v.transform([c for c, _ in CAU])
        self.lenh = self.v.transform(lenh)

    def tim(self, cau):
        """Trả về số thứ tự chủ đề, hoặc None nếu câu giống lệnh hơn hay không đủ giống."""
        x = self.v.transform([cau])
        s = cosine_similarity(x, self.hoi)[0]
        if s.max() < .45 or s.max() <= cosine_similarity(x, self.lenh).max(): return None
        return CAU[s.argmax()][1]
