# Upload Consumption hàng loạt (FR-261219-SVJY)

Trạng thái: đã duyệt ngày 23/12/2026.

## Mục đích

Sale nhận một file RQ consumption dùng chung cho cả mùa và phải gắn file đó vào
folder CONSUMPTION REQUEST của từng Style (khoảng 90 Style một mùa). Người dùng
chọn một file, chọn danh sách Style rồi bấm Bắt đầu; app lần lượt upload và báo
kết quả từng Style.

## Các cách đã cân nhắc

1. **Điều khiển đúng màn upload của WFX, tuần tự từng Style (đã chọn).** WFX tự
   kiểm tra quyền, loại file và ghi lịch sử. Chậm hơn nhưng mỗi Style xác nhận
   được trên bảng thật.
2. Gọi thẳng endpoint upload/Save: nhanh, nhưng ghi dữ liệu qua đường WFX không
   công bố, sai là khó thấy.
3. Mở nhiều tab song song: nhanh gấp vài lần, nhưng dễ lẫn Style và khó dừng.

## Hành vi

- Workspace `Upload Consumption` trong Catalog, chỉ cho Apparel.
- Danh sách Style lấy theo Mùa từ WFX hoặc từ form Excel hai cột `Style Code`,
  `Style Name` (điền một cột là đủ). Tên khớp nhiều Code thì báo dòng, không đoán.
- Mỗi Style: mở đúng Code, vào folder theo TÊN (`CONSUMPTION REQ…`, vị trí khác
  nhau giữa các Style), kiểm tra file trùng tên, upload, ghi Comment, Save, đọc
  lại bảng. Chỉ báo xong khi WFX đã cấp mã cho dòng file.
- File trùng tên đã có: bỏ qua, không ghi đè.
- Một Style lỗi: ghi lý do rồi làm tiếp. Mất phiên/đóng trình duyệt sau khi đã
  Save ít nhất một Style: dừng, giữ tiến độ.
- Stop: chờ Style đang Save xong rồi dừng.

## Dữ kiện đo trên WFX (chỉ đọc)

- `GetData` lọc được theo `lblSeason` và kết hợp với `lnkArticleCode`, trần 100
  dòng mỗi truy vấn; gọi được từ tab WFX chính, không cần mở Catalog.
- Style phải mở bằng `window.open` từ tab WFX (cần `window.opener`), dùng tên cửa
  sổ riêng để không đụng popup `ArticleDetail` của người dùng.
- Dòng vừa upload chỉ nằm trong trang với `ObjectAttachmentID` âm, `Edited=1`;
  phải bấm Save. WFX bỏ các ký tự `|\{}()[]@^$+*?&,` khỏi tên file và nối dữ liệu
  Save bằng `|`/`~`, nên Comment và tên file không được chứa hai ký tự đó.
- Phiên hết hạn vẫn có thể còn menu và `GetData` vẫn trả dữ liệu; chỉ mở Style
  mới hiện `Login expired please login again`.

## Chưa kiểm chứng

Upload và Save thật. Cần người dùng chỉ định một Style được phép thử.
