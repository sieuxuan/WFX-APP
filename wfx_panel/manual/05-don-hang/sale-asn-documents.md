## Dùng để làm gì

Tải Packing List và Buyer Invoice của một Sale ASN rồi ghép thành một file
Excel để gửi hoặc lưu trữ.

## Các bước

1. Mở module Sale ASN.
2. Chọn Invoice No. và nhập số Invoice.
3. Bấm `Tải Packing List + Buyer Invoice`.
4. Chờ ứng dụng mở đúng dòng Sale ASN và tải hai báo cáo.
5. Chọn nơi lưu file Excel.
6. Chờ thư mục chứa file tự mở. Các cửa sổ Docs/report do lượt tải vừa mở sẽ tự đóng.
7. Mở file và kiểm tra hai sheet Packing List và Buyer Invoice.

## Mẹo

> [!meo]
> Tên file mặc định là Invoice No. thực tế đọc được trên WFX.

> [!meo]
> Hai sheet giữ nguyên cách trình bày của báo cáo nguồn.

> [!meo]
> Ứng dụng tải trực tiếp đúng file Excel từ Report Viewer bằng phiên WFX đang
> đăng nhập và kiểm tra nội dung từng file trước khi ghép. Vì vậy Packing List
> không thể bị dùng nhầm làm Buyer Invoice và không tạo hai file PKL thừa trong
> thư mục Downloads.

> [!meo]
> Nếu WFX chưa trả file Excel ở lần tải đầu, ứng dụng tự chờ rồi tải lại từ cùng
> báo cáo trong giới hạn ba phút. Bạn không cần bấm nút xuất lần thứ hai.

> [!meo]
> Các dòng chi tiết Style/PO trong mỗi sheet Invoice và Packing List được cân
> cùng chiều cao, tối thiểu 24 pt, để dễ đọc và in. Nếu có nội dung xuống dòng,
> tất cả dòng chi tiết cùng tăng đủ chỗ để không cắt chữ. Tiêu đề nhóm hàng và
> phần tổng cộng giữ cách trình bày riêng.

> [!meo]
> Các cột `No of Pcs`, `Net Wt`, `Gross Wt`, `No of Carton` và `CBM` tự được nới
> đủ để thấy hết header và số liệu. Khổ in A4 cùng hướng dọc/ngang của report vẫn
> được giữ nguyên.

> [!meo]
> Mọi sheet đã ghép dùng khổ A4, giữ đúng hướng dọc/ngang từ report WFX và vừa
> một trang theo chiều ngang khi in.

> [!meo]
> Trong Commercial Invoice, các dòng liền nhau cùng PO và Style được gộp dọc
> bốn cột Net Wt, Gross Wt, No of Carton và CBM nếu cả bốn số liệu giống nhau.
> Màu, Qty và phần tổng vẫn giữ số gốc. Sheet có công thức giữ nguyên từng ô
> để bảo toàn số liệu tính toán.

> [!meo]
> Docs nhận diện J.Lindeberg theo tên `J.LINDEBERG` hoặc mã `JLD` trên Sale ASN List.
> Với Packing List có header `JL PO#`, các dòng liền nhau cùng PO và
> Style sẽ tự gộp dọc Net Wt, Gross Wt, No of Carton và CBM khi số liệu giống nhau.
> Nếu WFX tách OC, app đưa dòng có cả bốn chỉ số bằng 0 về cuối nhóm cùng Style
> trong cùng một dải PO liên tục khi có duy nhất một bộ số liệu đầy đủ.
> Mỗi dòng vẫn giữ màu và số lượng riêng.
> PUMA (mã `PUM`) dùng cùng quy tắc khi có đủ cột PO, Style và bốn chỉ số đóng gói.
> Cả J.LINDEBERG, PUMA và TRUEWERK đều giữ riêng các Style khác nhau trong cùng PO.
> Nếu Packing List chưa gộp, xem Buyer trong Log của lần chạy Docs. Khi không
> đọc được Buyer, hãy hiện cột Buyer trong Sale ASN List rồi chạy lại Docs.

> [!meo]
> Với Packing List CORPORATE OFFICE - TRUEWERK (mã `TW`), cặp dòng liền nhau cùng Style có
> PO gốc và PO hậu tố `ADD` hoặc `- ADD` tự gộp dọc Net-Weight, Gross-Weight,
> Qty Cartons và CBM khi mỗi cột chỉ có một giá trị khác 0. Giá trị đó tự được đưa
> lên ô đầu vùng gộp, dù đang nằm ở dòng PO hay `ADD`; Qty/Unit được giữ riêng.
> Nếu cùng một cột có hai số khác 0 hoặc hai dòng không liền nhau, app giữ nguyên
> để không làm mất số liệu hay đổi thứ tự Packing List.
> Hai cách gộp trên chỉ áp dụng đúng Buyer J.Lindeberg hoặc CORPORATE OFFICE -
> TRUEWERK. Packing List của Buyer khác, gồm cả BIRDDOGS, luôn giữ nguyên từng dòng.

> [!meo]
> Nếu file cùng tên đang mở trong Excel, ứng dụng tự lưu thành tên kế tiếp như
> `INV-001 (2).xlsx`, không cần tải lại report.

> [!meo]
> Bạn có thể kéo cột Docs tới vị trí bất kỳ; ứng dụng sẽ tự quét ngang bảng để
> tìm cột, không yêu cầu đưa Docs về vị trí mặc định.

> [!meo]
> Nếu ô tìm kiếm để trống, hãy chọn đúng một dòng trên WFX. Ứng dụng đọc
> Invoice No. từ chính dòng đã chọn, kể cả khi cột này đang nằm ngoài màn hình.

## Gặp lỗi thì sao

| Hiện tượng | Cách xử lý |
|---|---|
| Không tìm thấy Invoice No. | Kiểm tra số Invoice, xóa bộ lọc cũ trên WFX rồi thử lại. |
| Có nhiều dòng phù hợp | Chọn đúng một dòng trên WFX rồi bấm tải lại. |
| Đã tìm thấy Invoice nhưng không có nút Docs | Kiểm tra dòng đã chọn, trạng thái Sale ASN và quyền Documents của tài khoản trên WFX. |
| Một báo cáo chưa sẵn sàng | Chờ WFX tạo báo cáo xong rồi tải lại. |
| Không ghép hoặc lưu được file | Chọn một thư mục bạn có quyền ghi và bảo đảm file cũ không đang mở trong Excel. |
| Lượt tải bị lỗi nhưng còn popup Docs/report | App tự đóng các popup được mở từ lượt bấm Docs đó; các tab WFX đã mở sẵn vẫn được giữ. |
