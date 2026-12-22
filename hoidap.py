"""Dữ liệu hỏi đáp: mỗi chủ đề gồm các câu huấn luyện (cách nhau bằng |) và câu trả lời."""
from sklearn.metrics.pairwise import cosine_similarity
from train import vec, doc_csv

DU_LIEU = [
("công việc ưu tiên tính dựa theo gì|cách tính ưu tiên|sao bạn biết việc nào cần làm trước|tiêu chí xếp ưu tiên là gì|ưu tiên được xếp như thế nào|vì sao chọn việc này làm trước|bạn dựa vào đâu để sắp xếp",
 "Mình xếp theo hai bước:\n1. Mức ưu tiên bạn đặt: Cao đứng trước, rồi Trung bình, rồi Thấp.\n2. Nếu cùng mức thì việc có hạn sớm hơn đứng trước.\n\nNếu có việc khác đến hạn sớm hơn việc đứng đầu, mình cũng nhắc bạn. Việc chưa đặt mức được tính là Trung bình."),
("thêm deadline bằng cách nào|làm sao để thêm deadline|cách tạo công việc mới|hướng dẫn thêm việc|muốn ghi một hạn nộp thì làm thế nào|tạo deadline kiểu gì|thêm việc như thế nào",
 "Bạn nhắn trong một câu: yêu cầu tạo, tên công việc và ngày hạn, có thể thêm giờ và mức ưu tiên. Ví dụ: thêm nộp báo cáo mai 20h ưu tiên cao."),
("muốn xóa một việc thì làm sao|làm sao để xóa công việc|cách sửa deadline|hướng dẫn cập nhật hạn|muốn đổi giờ thì làm thế nào|đánh dấu hoàn thành kiểu gì|mã số công việc là gì|lấy mã số ở đâu",
 "Mỗi công việc có một mã số, bạn xem ở cột bên trái hoặc hỏi danh sách công việc. Sau đó nhắn yêu cầu kèm mã số, ví dụ: xóa việc 1, sửa việc 1 sang 30/12, hoàn thành việc 1."),
("nhập ngày như thế nào|bạn hiểu ngày giờ kiểu nào|có những cách ghi ngày nào|nhập thời gian ra sao|định dạng ngày là gì|ghi giờ thế nào",
 "Mình hiểu: hôm nay, mai, ngày kia, 3 ngày nữa, thứ 6, thứ 2 tuần sau, chủ nhật, 30/12. Giờ ghi như 20h, 20:30 hoặc 8h tối. Nếu không ghi giờ, mình lấy 23:59."),
("bạn có nhắc nhở không|đến hạn có báo cho mình không|có gửi thông báo không|bạn nhắc trước được không|có chuông báo không",
 "Hiện mình chưa tự gửi thông báo nhắc hạn. Bạn vào xem danh sách, mình sẽ ghi rõ việc nào còn mấy ngày và việc nào đã quá hạn."),
("dữ liệu của mình có bị mất không|công việc được lưu ở đâu|người khác có xem được việc của mình không|thông tin có an toàn không|tài khoản khách có lưu không",
 "Mỗi tài khoản chỉ thấy công việc của mình. Tài khoản khách sẽ không còn việc đã ghi khi thoát hoặc tải lại trang. Web đang dùng hosting miễn phí nên dữ liệu có thể mất khi khởi động lại, bạn đừng chỉ lưu deadline quan trọng ở đây."),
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
