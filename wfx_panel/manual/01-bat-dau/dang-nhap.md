## Dùng để làm gì

Lưu tài khoản WFX một lần để ứng dụng tự đăng nhập và tự giữ phiên, bạn không
phải nhập lại mỗi ngày.

## Các bước

1. Bấm biểu tượng bánh răng ở góc trên bảng điều khiển.
2. Chọn thẻ Tài khoản.
3. Nhập User ID và Mật khẩu.
4. Bấm `Lưu và đăng nhập WFX`.
5. Chờ dòng trạng thái dưới cùng báo đã kết nối.

## Đổi sang tài khoản WFX khác

1. Mở thẻ Tài khoản rồi bấm `Đổi tài khoản`.
2. Nhập User ID mới **và** mật khẩu của chính tài khoản đó.
3. Bấm `Lưu và đăng nhập WFX`.

> [!luuy]
> Đổi User ID thì bắt buộc nhập mật khẩu mới. Ứng dụng không dùng lại mật khẩu
> của tài khoản cũ, vì mỗi lần ghép sai là một lần đăng nhập hỏng trên WFX.

> [!luuy]
> Trình duyệt làm việc có thể vẫn đang giữ phiên của tài khoản cũ. Ứng dụng tự
> mở lại màn đăng nhập WFX để đổi hẳn sang tài khoản mới. Nếu WFX không chịu
> nhả phiên cũ, ứng dụng dừng lại và báo `Trình duyệt đang mở tài khoản WFX
> khác` thay vì chạy tiếp bằng tài khoản người khác.

## Mẹo

> [!meo]
> Sau lần đăng nhập đầu tiên, ứng dụng tự kiểm tra và duy trì phiên mỗi bốn
> phút khi trình duyệt đang rảnh. Bạn gần như không bao giờ phải nhập lại.

> [!luuy]
> Mật khẩu được mã hóa và lưu riêng trên máy này, không hiển thị lại và không
> được gửi đi đâu.

## Gặp lỗi thì sao

| Hiện tượng | Cách xử lý |
|---|---|
| Ứng dụng mở lại màn hình nhập tài khoản | WFX đã từ chối phiên cũ. Nhập lại mật khẩu rồi bấm lưu. |
| Báo chưa có trình duyệt | Bấm `Mở trình duyệt` trên dải thông báo màu ở đầu bảng điều khiển. |
| Báo trình duyệt đang mở tài khoản WFX khác | Đăng xuất WFX trong trình duyệt làm việc rồi bấm lưu lại. |
| Báo WFX sai User ID hoặc mật khẩu | WFX đã trả lời là sai thông tin đăng nhập. Ứng dụng ngừng tự thử lại để tài khoản không bị khóa. Kiểm tra lại mật khẩu rồi bấm lưu. |
| Báo WFX cần bạn xử lý thêm khi đăng nhập | WFX đang đòi mã OTP, mã captcha hoặc đổi mật khẩu, hoặc đang khóa tài khoản 15 phút vì nhập sai nhiều lần. Làm tiếp bước đó ngay trên trình duyệt làm việc (bị khóa thì chờ hết 15 phút), xong rồi bấm `Đăng nhập`. Ứng dụng không tự đăng nhập lại cho tới lúc đó. |
| Báo đã từ chối tài khoản đang lưu | Ứng dụng ngừng tự thử lại để WFX không khóa tài khoản. Nhập lại mật khẩu đúng rồi bấm lưu. |
| Báo không mở được trình duyệt làm việc khi đăng nhập | Trình duyệt vừa bị đóng hoặc chưa mở xong, thường ngay lúc tắt máy. Mở lại trình duyệt rồi đăng nhập lại. Mật khẩu đã lưu vẫn giữ nguyên. |
| Báo mất kết nối mạng khi đăng nhập | Máy không vào được WFX. Kiểm tra mạng rồi thử lại. Mật khẩu đã lưu vẫn giữ nguyên, không cần nhập lại. |
| Báo mật khẩu đã lưu không mở được | Dữ liệu cũ được mã hóa theo tài khoản Windows khác. Nhập lại mật khẩu WFX một lần. |
