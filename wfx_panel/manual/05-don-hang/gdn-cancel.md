## Dùng để làm gì

Hủy nhiều GDN và GDI tương ứng theo Site và khoảng số GDN. App tự xác nhận và điền lý do `x`.

## Các bước

1. Mở module `GDN`. App tải danh sách Site từ WFX.
2. Chọn đúng `Site`. Nếu danh sách chưa có, bấm `Tải lại Site`.
3. Nhập đủ `GDN No. · From` và `GDN No. · To`.
4. Bấm `Cancel GDN + GDI`.
5. Theo dõi thanh dưới. App hủy GDN trước, rồi hủy GDI cùng dòng, qua tất cả trang.
6. Khi cần dừng, bấm `Stop`. App chờ thao tác đang ghi xong rồi dừng.

Ví dụ: chọn `GIAO THUY WAREHOUSE`, From `D-PSW-26-25836`, To `D-PSW-26-25851`.

App tự bỏ tích `GDI Date`, `GDN Date`, chọn `All` trạng thái và bấm `Search`. Hai đầu khoảng phải cùng tiền tố, From không lớn hơn To.

> [!luuy]
> Chỉ chạy với Site và khoảng GDN bạn thực sự muốn hủy. Sau khi hủy, GDN chuyển đỏ và GDI có Status `Cancelled`. Chứng từ đã hủy được bỏ qua khi chạy lại. Nếu nhiều GDN dùng chung GDI, app chờ xử lý GDN cuối rồi mới hủy GDI đó.

## Gặp lỗi thì sao

Nếu app chưa xác nhận được kết quả hoặc bạn đã bấm Stop, kiểm tra chứng từ đang làm trên WFX trước khi tiếp tục. Một GDN có thể đã hủy trong khi GDI chưa hủy. App báo riêng số GDN và GDI đã xác nhận; không tự chạy lại thao tác chưa rõ kết quả.

`GDN_CANCEL_INPUT_INVALID`: kiểm tra Site và đủ hai đầu khoảng. `GDN_CANCEL_FAILED`: xem trạng thái chứng từ và thông báo WFX. `GDN_CANCEL_UNCONFIRMED`: kiểm tra GDN đỏ và Status `Cancelled` của GDI trước khi chạy tiếp.
