## Dùng để làm gì

Tạo nhiều Sample Order từ một file Excel. Hợp với việc làm cùng một yêu cầu
(3D, định mức, pattern) cho cả chương trình. Mỗi dòng ghi rõ Division nên ứng
dụng luôn tạo Sample ở đúng WOVEN, KNIT hoặc PSSG.

## Các bước

1. Mở module Sample Order và chọn thẻ `Tạo hàng loạt`.
2. Lấy form Excel theo một trong hai cách:
   - Style đã từng có Sample: chọn Division chứa các Sample cũ, nhập `Buyer` hoặc
     `Style` rồi bấm `Tải form từ Sample cũ`. Form có sẵn Division, Style, Color,
     Size và MD Remark.
   - Style chưa có Sample: bấm `Tải form trống`.
3. Điền sheet `Tạo Sample`, lưu và đóng file.
4. Bấm `Chọn file Excel`. File sai thì ứng dụng báo đúng dòng cần sửa và chưa
   làm gì trên WFX.
5. Bấm `Điền Sample này`. Ứng dụng chuyển Division nếu cần, mở form New, chép
   thông tin Style rồi điền phần còn lại.
6. Kiểm tra form trên WFX và tự bấm `Save Draft`.
7. Bấm `Đã lưu, điền Sample kế` để làm Sample tiếp theo. Nếu chưa lưu, bấm
   `Bỏ qua, chưa lưu`.

Muốn ứng dụng tự lưu, bật `Tự động Save Draft` rồi bấm `Điền và lưu nháp tất cả`.
Ứng dụng làm liền tới hết danh sách và dừng ngay khi có Sample cần xử lý.

## Cách điền file

| Cột | Cách dùng |
|---|---|
| Division | `WOVEN`, `KNIT` hoặc `PSSG`. |
| Style Code | Mã `SWV…` hoặc `SKN…` đã có trên WFX. Ứng dụng không tạo Style mới. |
| Buyer Style Ref | Nên điền cho Style mới tạo, vì WFX tìm Style theo mã này. |
| Product Group/Sub Category | Chỉ dùng khi WFX không tự điền từ Style, hay gặp ở KNIT. Form từ Sample cũ có sẵn cột này. |
| Sample Type | `3D Sample` cho 3D, `Bulk Consumption` cho định mức. |
| MD Remark | Bộ phận cần làm, ví dụ `PATTERN + FABRIC + TRIM`. |
| Color, Size | Ghi đúng như Style trên WFX. Mỗi dòng một Color và một Size. |
| Buyer Qty, My Qty | Ít nhất một ô lớn hơn 0. |
| Chargeable Price | Cần khi WFX tính phí Sample cho khách, ví dụ ONEILL và J.LINDEBERG. Điền cho từng Sample; ứng dụng không tự đặt giá. |
| Buyer Required Date, RM Inhouse | Bắt buộc. `My Required Date` để trống thì bằng ngày của khách. |

Các dòng cùng Division, Style Code và Sample Type gộp thành một Sample Order.
Division, Sample Type, MD Remark, Embroidery và các ngày để trống thì lấy theo
dòng trên.

## Mẹo

> [!meo]
> Cần ba yêu cầu cho cùng 15 Style thì tải form từ Sample cũ một lần, rồi lưu
> thành ba file, mỗi file đổi `Sample Type`, `MD Remark` và ngày.

> [!luuy]
> `Tự động Save Draft` tắt mỗi lần mở ứng dụng. Ứng dụng chỉ lưu nháp, không bao
> giờ bấm `Confirm`. Sample nháp chưa có Sample Order No., hãy tìm theo Style.

> [!luuy]
> WFX hỏi lại khi Color chưa được duyệt. Ứng dụng luôn trả lời không và dừng ở
> Sample đó để bạn tự quyết định.

## Gặp lỗi thì sao

| Hiện tượng | Cách xử lý |
|---|---|
| Form từ Sample cũ thiếu Style | Style chỉ có Sample nháp được bỏ qua vì chưa rõ Division. Tự thêm dòng đó vào form. |
| Không tìm thấy Style | Điền đúng `Buyer Style Ref` của Style đó trong file rồi chọn lại file. |
| WFX không có Color, Size hoặc MD Remark | Sửa file theo danh sách trong thông báo, hoặc thêm Color/Size cho Style trên WFX. |
| Báo cần `Chargeable Price` | Điền giá cho Sample đó trong file rồi chọn lại file. |
| Báo thiếu `Product Group/Sub Category` | Điền cột này theo danh sách trong thông báo. |
| Báo chưa đổi được Division | Tài khoản có thể chưa có quyền ở Division đó. |
| Báo form đang ở Division khác | Kiểm tra Division trên WFX rồi bấm `Thử lại`. |
| WFX chưa cho lưu | Đọc lý do WFX trong thông báo và xử lý trên form đang mở. |
| Chưa rõ đã lưu hay chưa | Tìm Style trong Sample List. Ứng dụng dừng cả danh sách để không tạo trùng; bỏ Sample đã lưu khỏi file rồi chọn lại file. |
