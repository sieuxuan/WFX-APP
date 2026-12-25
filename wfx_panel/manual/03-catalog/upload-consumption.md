## Dùng để làm gì

Upload một file Excel vào folder CONSUMPTION REQUEST của nhiều Style Apparel.
Bạn chọn file một lần, chọn danh sách Style rồi bấm bắt đầu. Ứng dụng lần lượt
mở từng Style, gắn file, bấm Save và báo kết quả của từng dòng.

## Các bước

1. Chọn đúng Division ở đầu bảng điều khiển.
2. Mở module Catalog và chọn Category `Apparel`.
3. Chọn tab `Upload Consumption`.
4. Bấm `Chọn file Consumption` và chọn file Excel cần upload.
5. Nhập `Comment` nếu cần, ví dụ `FOR SMS`.
6. Nhập Mùa giống trên WFX, ví dụ `SS28 SMS`, rồi bấm `Lấy danh sách`.
7. Bỏ chọn các Style không cần. Gõ vào ô tìm để lọc theo code hoặc tên.
8. Bấm `Bắt đầu upload`. Số Style sẽ chạy nằm ngay trên nút.
9. Xem kết quả ở từng dòng khi chạy xong.

## Dùng form Excel thay cho Mùa

1. Bấm `Tải form` và chọn nơi lưu.
2. Điền `Style Code` hoặc `Style Name`, mỗi dòng một Style, tối đa 500 dòng.
3. Bấm `Nhập form` và chọn file vừa điền.

Nên điền `Style Code`. Nếu một tên khớp nhiều Style, ứng dụng báo đúng dòng đó
để bạn điền Code, không tự chọn.

## Kết quả từng dòng

| Kết quả | Ý nghĩa |
|---|---|
| Đã upload | File đã được Save và đã thấy trong folder của Style. |
| Đã có sẵn | Folder đã có file cùng tên nên ứng dụng bỏ qua, không ghi đè. |
| Lỗi | Style này chưa có file. Lý do nằm ngay dưới tên Style. |
| Chưa rõ kết quả | Đã bấm Save nhưng chưa đọc lại được. Chạy lại dòng này là an toàn. |

> [!meo]
> Bấm `Chạy lại dòng lỗi` để chỉ chạy các dòng lỗi hoặc chưa rõ kết quả. Style
> đã xong không bị upload lần hai.

> [!meo]
> Muốn dừng, bấm `Stop` ở cuối bảng điều khiển. Ứng dụng Save xong Style đang
> làm rồi mới dừng. Bấm `Chạy tiếp` để làm phần còn lại.

> [!luuy]
> Muốn thay file cũ bằng bản mới cùng tên, hãy đổi tên file mới hoặc xóa file cũ
> trên WFX trước. Ứng dụng không xóa và không ghi đè file nào.

> [!luuy]
> Trong lúc chạy, đừng đóng cửa sổ Style mà ứng dụng vừa mở trên trình duyệt làm
> việc. Ứng dụng tự đóng cửa sổ đó khi xong từng Style.

## Gặp lỗi thì sao

| Hiện tượng | Cách xử lý |
|---|---|
| Không có Style nào thuộc Mùa vừa nhập | Kiểm tra cách viết Mùa trong cột Season của Catalog rồi lấy lại danh sách. |
| Báo WFX còn Style chưa lấy hết | Nhập Mùa cụ thể hơn, ví dụ `SS28 SMS` thay cho `SS28`. |
| File Consumption chưa dùng được | Chọn file `.xlsx`, `.xls` hoặc `.xlsm` dưới 100 MB. Bỏ ký tự `~` khỏi tên file. |
| Comment chưa hợp lệ | Rút gọn dưới 200 ký tự và bỏ các ký tự gạch đứng hoặc `~`. |
| Style không có folder CONSUMPTION REQUEST | Kiểm tra cây folder của Style trên WFX, rồi nhờ người quản lý thêm folder. |
| Tài khoản không có quyền upload | Nhờ quản trị viên cấp quyền cho folder này rồi chạy lại dòng lỗi. |
| Mất phiên khi đang upload | Đăng nhập lại rồi bấm `Chạy tiếp`. Kết quả các Style đã xong vẫn được giữ. |
