# Tạo Sample Order hàng loạt từ Excel (FR-261113-B3MG)

Trạng thái: đã duyệt ngày 23/12/2026, đang làm. Kế hoạch: `docs/superpowers/plans/2026-12-23-sample-bulk-create.md`.

## Mục tiêu

Ngọc Hà (Marketing) mất 3–5 phút cho mỗi Sample Order. Một chương trình 15 mã
phải tạo lại 15 lệnh cho pattern, 15 lệnh cho 3D, 15 lệnh cho định mức. App đọc
một file Excel rồi tạo lần lượt từng Sample Order, đúng Division.

Không làm: tự Confirm, tạo Style mới, tạo Color/Size/Season còn thiếu, sửa hoặc
xóa Sample đã có.

## Đo trên WFX thật (23/12/2026)

- Form: `WFXSR.aspx?SampleStage=Sampling&GUID=…`. URL thật KHÔNG có `Action=New`.
- `ExecutionDivisionCode` trong `objsectionSR.data.JsonData[0]` cho biết Division
  của form: Woven `7740001`, Knit `7740002`, PSSG `774001040` (trùng `folder_id`
  trong `constants.DIVISIONS`).
- Nhập Buyer Style Ref, bấm `#btnCopyArticle` thì `#sectionStyleList` liệt kê Style
  và các Sample cũ. More → `Copy Style` (`mnuCopyStyleForSWN`) giữ ArticleID có sẵn
  và tự điền Buyer, Department, Season, Supplier, Material Type, Product Group,
  UOM, Currency.
- Các lựa chọn khác trong menu More hoặc gõ tay một mã không khớp để
  `ArticleID = -1`/`0`, khi Save có thể tạo Style mới.
- Còn phải điền: MD Remark (`#ddlGender`), Embroidery (`#ddlEmbroidaryType`), Size
  (`#ddlSize`, nhiều giá trị), My Company Address, Buyer Invoicing Company, và bảng
  chi tiết: Color, Qty theo Size, Buyer/My Required Date, RM Inhouse.
- Yêu cầu nằm ở hai trường: Sample Type (`3D Sample`, `Bulk Consumption` cho định
  mức, `1ST Proto Sample`…) và MD Remark (`PATTERN + FABRIC + TRIM`…).
- MD Remark chỉ nạp sau khi có Buyer và khác nhau giữa các Division: Knit có
  `MAKING 3D SAMPLE`, danh sách Woven đọc được thì không.
- Color là danh sách riêng của từng Style; Size theo Style/Buyer.
- Không suy được Division từ mã Style: `SKN` có cả trong Sample `PSW` (12 dòng) lẫn
  `PSK`; `SWV` có cả trong `PSW` lẫn `PSG` (cả 55 dòng PSSG).
- Một Buyer Style Ref có thể có nhiều Style: `1500178` là `SWV0005789` (FW275) và
  `SWV0005057` (FW275 SMS).
- My Company Address trên Sample cũ (mỗi Division mới xem một Sample):
  Woven `PSHK-KOWLOON-BILL-ADD`, Knit `PRO SPORTS - KNIT HANOI-Hanoi-COM-ADD`,
  PSSG `Pro Sports - Singapore-Singapore-COM-ADD`. Invoicing đều là `My Company`.
- Sample List lấy dữ liệu từ `WFXCommon/GetData`, mỗi dòng có đủ Style Code, Sample
  Type, MD Remark, Color, Size, Qty, ngày và Division.

## Form Excel

| Cột | Bắt buộc | Ghi chú |
| --- | --- | --- |
| Division | Có | WOVEN / KNIT / PSSG |
| Style Code | Có | `SWV…`/`SKN…`, khớp chính xác |
| Buyer Style Ref | Không | Có thì đối chiếu với Style Code |
| Sample Type | Có | Dropdown |
| MD Remark | Có | Dropdown theo Division |
| Embroidery/printing/washing | Không | YES/NO, trống là NO |
| Color | Có | Khớp chính xác tên hoặc mã Color của Style |
| Size | Có | |
| Buyer Qty / My Qty | Ít nhất một ô > 0 | |
| Buyer Required Date | Có | |
| My Required Date | Không | Trống thì lấy Buyer Required Date; không được muộn hơn |
| RM Inhouse | Có | |
| Assign To, Sample Category, Buyer Remarks, Comments | Không | |

- Division, Sample Type, MD Remark, Embroidery và các ngày: ô trống kế thừa dòng
  trên. Style Code, Color, Size, Qty không kế thừa.
- Các dòng cùng Division + Style Code + Sample Type là một Sample Order có nhiều
  Color/Size.

## Cách làm

1. **Điền sẵn từ Sample cũ.** App đọc Sample List theo Buyer/Style và xuất form đã
   có Style, Color, Size, Qty, MD Remark. Người dùng chỉ đổi Sample Type, MD Remark
   và ngày rồi nhập lại. Đây là đường chính cho ca 15 mã × 3 yêu cầu.
2. **Form trống** cho Style chưa từng có Sample.

Phương án đã loại: dùng `Copy Sample Order` của WFX cho từng dòng (kéo theo cả giá,
ghi chú và file của Sample cũ, vẫn phải sửa tay); gọi thẳng API lưu của WFX (bỏ qua
kiểm tra trên form, sai là ghi hỏng dữ liệu).

## Chạy

1. Kiểm tra file tại máy, báo lỗi theo dòng/cột, chưa chạm WFX.
2. Gom theo Division để mỗi Division chỉ phải chuyển một lần. Trước mỗi Sample vẫn
   kiểm tra lại, vì người dùng có thể đổi Division trên WFX giữa chừng.
3. Mỗi Sample: mở New → đối chiếu `ExecutionDivisionCode` → Copy Style đúng Style
   Code → xác nhận `ArticleID` trùng Style → điền → đọc lại mọi trường. Sai bước nào
   thì dừng dòng đó, chưa lưu.
4. `Tự động Save Draft` mặc định tắt: app dừng trước Save để người dùng kiểm tra.
   Khi bật: bấm Save Draft đúng một lần trong `cancellation_deferred()`, chờ WFX xác
   nhận rồi sang dòng kế. App không bao giờ bấm Confirm.
5. Không rõ đã lưu hay chưa thì dừng cả lượt, không tự chạy lại.

Dùng chung với Tạo Style: token review 30 phút, thử lại/bỏ qua từng dòng, tổng kết.

## Sửa kèm

`open_sample_new` đang chờ URL có `action=new`. Lượt khảo sát chờ cùng điều kiện đó
hết 20 giây không thấy, dù form đã mở, nên nút New có thể báo lỗi sai. Đổi sang xác
nhận bằng form trống có `#txtArticleCode` và không có `SRMainID`.

## Đã đo khi làm xong (23/12/2026, WOVEN)

- Save Draft một lần trả `[{"SRMainID":"…","errorMsg":""}]` sau khoảng 4 giây. Bản
  nháp có Status `Saved`, chưa có Sample Order No.
- Đổi Division, đọc Sample cũ và điền form chạy được ở cả ba Division bằng kết nối
  của app. Thêm hai cột tùy chọn: Product Group/Sub Category và Chargeable Price.
- Chargeable Price chỉ bắt buộc khi Sample Type tính phí Buyer.
- Style chưa từng có Sample tìm được theo Buyer Style Ref; tìm theo Style Code ra
  0 dòng.
