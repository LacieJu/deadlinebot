# DeadlineBot — Flask + Render + Supabase

Ứng dụng web độc lập, không có logo hoặc menu Streamlit. HTML/CSS/JS gửi JSON tới Flask bằng fetch, chỉ cập nhật vùng chat và danh sách công việc. ML + Gemini + hệ luật giữ nguyên; truy vấn rõ ràng chạy cục bộ, Gemini dùng cho câu phức tạp. Câu hỏi không được phép tạo công việc. Có nút sáng/tối trên thanh đầu trang, ghi nhớ trên trình duyệt, và sidebar thu gọn trên màn hình nhỏ.

## Chạy thử trên máy

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Mở http://127.0.0.1:5000. Mặc định dùng SQLite cục bộ và ML + luật nếu không có GEMINI_API_KEY. Thư mục data/ được sinh từ train.py gốc; có thể giữ data/ cũ nếu đã tùy chỉnh. Không cần chạy train.py trước khi chạy web nếu data/train.csv đã có. Mô hình học máy được cache trong tiến trình sau lần đầu. Không đặt dữ liệu cá nhân, database .db, hoặc key vào GitHub.

## Bước 1 — Tạo Supabase

1. Mở https://supabase.com/dashboard và tạo project riêng cho DeadlineBot (không cần sửa project SweetStars).
2. Lưu mật khẩu database.
3. Trong project chọn **Connect** > **Session pooler**. Sao chép URI PostgreSQL thật (port 5432) và thay placeholder password bằng mật khẩu DB đã lưu. Nếu mật khẩu chứa ký tự đặc biệt, URL-encode phần mật khẩu; thêm sslmode=require vào query string nếu URI chưa có.
4. Giữ URI kín. **Không dùng Project URL hoặc Publishable Key thay cho DATABASE_URL.**
5. Code tự tạo schema riêng deadlinebot, bảng tài khoản tk, công việc viec và web_session cho ngữ cảnh chat khi kết nối lần đầu. Schema không được đưa ra Supabase Data API, RLS được bật và backend dùng kết nối server-side. Không cần tạo bảng thủ công hoặc mở quyền anon.

Đây là Supabase PostgreSQL, không phải Supabase Auth. Mật khẩu tài khoản ứng dụng được băm PBKDF2 có salt như bản cũ. Phiên chat server-side lưu tối đa 80 tin nhắn và ngữ cảnh; xóa khi đăng xuất, dọn phiên cũ sau 7 ngày khi có đăng nhập mới. Tài khoản khách không đăng ký; công việc xóa khi thoát hoặc khi phiên cũ được dọn. Đăng nhập và tài khoản khách dùng cookie phiên ký, CSRF và xác minh owner khi thao tác.

Tài liệu: https://supabase.com/docs/guides/database/connecting-to-postgres

## Bước 2 — GitHub

Tạo repository mới (khuyến nghị để giữ nguyên bản Streamlit), giải nén toàn bộ ZIP, đưa **nội dung bên trong thư mục DeadlineBot_Flask** lên root repository. Repo cần có app.py, render.yaml, requirements.txt, templates/, static/, data/, bot.py, dialogue.py, nlp.py, llm.py, storage.py, train.py, hoidap.py. File .gitignore không được bỏ sót. Các file test chỉ dành cho kiểm thử.

Không commit API key, DATABASE_URL, SECRET_KEY, database hoặc .env.

## Bước 3 — Render

1. Vào https://dashboard.render.com/ > New > Web Service > chọn repo GitHub mới.
2. Chọn Python; root directory để trống nếu app.py tại root. Build Command:
```
pip install -r requirements.txt
```
3. Start Command:
```
gunicorn --workers 1 --threads 4 --timeout 45 --bind 0.0.0.0:$PORT app:app
```
4. Chọn compute Free nếu muốn thử nghiệm miễn phí. Hoặc sử dụng Blueprint render.yaml đi kèm (Render sinh SECRET_KEY).
5. Trong Environment Variables đặt:
- SECRET_KEY: chuỗi ngẫu nhiên bí mật ít nhất 32 ký tự. Tạo trên máy bằng python -c "import secrets; print(secrets.token_hex(32))". Giữ nguyên giữa các lần deploy.
- DATABASE_URL: URI Supabase session pooler từ bước 1.
- GEMINI_API_KEY: key Gemini hiện có, không cần tạo mới nếu key còn dùng được.
- GEMINI_MODEL: gemini-3.5-flash-lite (hoặc Gemini model mà key của bạn hỗ trợ).
6. Deploy. Mở URL onrender.com. Tạo tài khoản và thử chat. RAM/CPU và thời gian mở app phụ thuộc compute; gói free có thể ngủ khi không dùng, mất khoảng một phút khi đánh thức. Supabase lưu dữ liệu qua redeploy miễn là project DB vẫn hoạt động. API Gemini có hạn mức/chi phí riêng; xem dashboard Google.

Tài liệu: https://render.com/docs/deploy-flask và https://render.com/docs/free

## Dữ liệu từ phiên bản cũ

Không tự chuyển dữ liệu từ Streamlit vì chưa có file database đời trước. Nếu còn file deadline_v2.db thật (không đưa lên GitHub), có thể chạy ở máy riêng đã cài requirements, đặt DATABASE_URL tới Supabase và chạy:
```
python migrate_sqlite.py path/to/deadline_v2.db
```
Script không nhập tài khoản khách, không thay đổi dữ liệu cũ và sẽ hủy nếu có tài khoản trùng tên khác mật khẩu. Nên chạy trên DB mới, sao lưu database cũ trước.

## Kiểm tra

- python -m unittest test_hybrid -v (31 bài test NLP/ML/luật/Gemini mô phỏng đã đạt).
- python -m unittest test_web -v (kiểm tra endpoint Flask bằng SQLite tạm sau khi cài đủ Flask; chưa chạy trong môi trường tạo code này).
- node --check static/app.js và python -m py_compile *.py đã đạt.
- Đã thử lưu lại SQLite, kiểm tra mật khẩu và phân tách dữ liệu người dùng.
- Chưa kiểm tra trực tiếp Flask UI, Supabase hoặc Gemini thật do môi trường không cài được Flask/psycopg và không có credential; chưa triển khai lên Render. Cần xác nhận trên lần deploy thật. Không lấy kết quả thực nghiệm ML cũ làm độ chính xác của mô hình Hybrid mới.

Câu thử:
1. nộp bài tập Java vào 8h tối mai
2. danh sách công việc hiện tại cần làm là gì
3. việc cần làm hiện tại là gì
4. ngày mai cần làm gì
5. hiện tại có bao nhiêu công việc chưa hoàn thành
6. dời việc đó sang 17h (nếu chỉ có một công việc được nhắc)
7. bật sáng/tối, đăng xuất, đăng nhập lại.
