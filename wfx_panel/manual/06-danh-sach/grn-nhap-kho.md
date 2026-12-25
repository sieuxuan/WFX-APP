## Dùng để làm gì

Tạo GRN nhập nguyên phụ liệu theo một RMPO hoặc tìm và mở GRN đã có. Bạn có
thể mở module trực tiếp, hoặc chọn RMPO trong RMPO List rồi bấm `Nhập kho` để
chuyển sẵn RMPO và Supplier sang đây.

Nếu chưa biết số RMPO, bấm `RMPO List` ngay trong module này để sang màn tìm,
chọn đúng dòng rồi bấm `Nhập kho`.

Bạn có thể chỉ nhập phần số cuối, ví dụ `2345`. Nếu RMPO List chỉ trả đúng một
dòng như `PSW-TRM-23-2345`, ứng dụng tự dùng Order No. đầy đủ cho các bước sau.
Nếu có nhiều dòng chứa phần số đó, ứng dụng yêu cầu nhập rõ hơn.

> [!meo]
> RMPO No. đầy đủ dạng `PSG-…`, `PSW-…` hoặc `PSK-…` cho biết Division PSSG,
> Woven hoặc Knit. Ứng dụng tự chuyển Division trước khi tra RMPO, tìm GRN theo
> RMPO và khi bấm `Tiếp tục làm GRN` hay `Next — mở New GRN` thì tự quay về
> Division lúc bắt đầu, kể cả khi bạn đã đổi Division trong lúc làm trên WFX.

> [!meo]
> Ô `Site` nằm cạnh ô RMPO No. Lần đầu cứ để `Tự đọc từ WFX`: ứng dụng đọc danh
> sách Site trên GRN Pending, dừng cho bạn chọn và nhớ danh sách đó theo tài
> khoản và Division. Từ lần sau, chọn sẵn Site trước khi bấm nút luồng thì ứng
> dụng đi thẳng tới New GRN, không dừng hỏi Site nữa. Chọn `Đọc lại Site từ WFX`
> khi WFX vừa có thêm Site mới.

> [!luuy]
> RMPO có Status `Received` đã nhập kho hết, còn `Waiting` là chưa được duyệt.
> Với hai trạng thái này ứng dụng sẽ báo và không cho bắt đầu Sourcing ASN hoặc
> GRN mới. RMPO `Part Received` vẫn nhập tiếp phần còn lại được.

## Các bước

### Nhập đơn hàng nước ngoài

1. Nhập RMPO No., hoặc chuyển RMPO từ RMPO List. Chọn sẵn `Site` nếu đã có
   trong danh sách.
2. Bấm `Đơn hàng nước ngoài`.
3. Ứng dụng mở Sourcing ASN New, chọn Order Type là RMPO, điền đúng Supplier,
   Add RMPO và bấm Add & Close.
4. Trên WFX, tự nhập đủ thông tin và số lượng cần nhận, sau đó bấm Confirm.
5. Quay lại ứng dụng và bấm `Tiếp tục làm GRN`. Chỉ xác nhận hộp hỏi khi bạn
   đã Confirm Sourcing ASN trên WFX.
6. Ứng dụng mở GRN Pending, chọn Receipt Type `ASN from Supplier - Against
   ASN`, Supplier, Imported và Search.
7. Nếu đã chọn Site, ứng dụng chọn Site đó, Search lại, chọn đúng dòng theo
   cột PO No. và bấm New ngay. Nếu chưa chọn, ô Site hiện danh sách vừa đọc từ
   WFX: chọn Site rồi bấm `Next — mở New GRN` để ứng dụng làm tiếp đúng các
   bước đó.
8. Kiểm tra rồi hoàn tất phiếu GRN trên WFX.

> [!canhbao]
> Ứng dụng không tự điền số lượng và không tự Confirm Sourcing ASN. Hãy kiểm tra
> kỹ thông tin nhận hàng trước khi bấm `Tiếp tục làm GRN`.

### Nhập đơn hàng trong nước

1. Nhập hoặc chuyển RMPO vào module.
2. Bấm `Đơn hàng trong nước`.
3. Nếu chưa có Supplier từ RMPO List, ứng dụng tự tra đúng RMPO để lấy Supplier.
4. Ứng dụng mở GRN Pending, chọn Receipt Type `ASN from Supplier - Against PO`,
   chọn Supplier và Search. Luồng này không chọn Imported.
5. Đã chọn sẵn Site thì ứng dụng chọn Site, Search lại, chọn đúng PO No. và mở
   New GRN luôn. Chưa chọn thì chọn Site trong ô Site rồi bấm `Next — mở New GRN`.
6. Kiểm tra và hoàn tất phiếu GRN trên WFX.

### Tìm GRN

1. Chọn `Số Invoice` hoặc `RMPO / Order No.`.
2. Nhập đúng giá trị và bấm `Tìm và mở GRN`.
3. Ứng dụng mở bảng `#ctrlRpt`, bỏ tích Date ở dòng `row_txtFromGRNDate`,
   điền Document No. hoặc Order No. rồi Search.
4. Khi có kết quả, ứng dụng bấm đúng số GRN của dòng dữ liệu (link PrintGRN),
   không bấm tiêu đề `No.`, rồi chờ cửa sổ GRN mở.

## Gặp lỗi thì sao

| Hiện tượng | Cách xử lý |
|---|---|
| Chưa chuẩn bị được nhập kho | Kiểm tra RMPO còn tồn tại, Supplier đúng và WFX đã tải xong. |
| Đã tìm thấy RMPO nhưng chưa đọc được Supplier | Mở lại RMPO List, tìm lại dòng đó rồi thử lại. |
| WFX không mở bảng chọn RMPO sau khi bấm Add | Kiểm tra Supplier trên form Sourcing ASN rồi bấm Add trên WFX. Nếu WFX vẫn không mở bảng, bấm `Báo lỗi`. |
| Không thể tiếp tục sau Sourcing ASN | Kiểm tra Sourcing ASN đã được Confirm rồi thử lại. |
| Không có Site | Kiểm tra Receipt Type, Supplier và kết quả Search trên GRN Pending. |
| Site không có trong danh sách | Chọn lại Site, hoặc chọn `Đọc lại Site từ WFX` để lấy danh sách mới của Division hiện tại. |
| Không mở được New GRN | Kiểm tra Site và dòng có PO No. đúng RMPO trên WFX. Nếu Search theo Site không ra dòng RMPO, RMPO có thể thuộc Site khác. |
| Không tìm thấy GRN | Đổi đúng kiểu Invoice/RMPO, kiểm tra giá trị rồi tìm lại. |
| Chưa đổi được Division của RMPO | Kiểm tra tài khoản có quyền Division đó, chọn Division bằng tay rồi thử lại. |
