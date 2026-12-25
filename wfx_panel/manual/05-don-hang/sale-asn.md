## Dùng để làm gì

Tạo Sale ASN mới từ file Excel, tìm Sale ASN cũ, hoặc mở một form New trống.
Chứng từ đã được thêm PO thủ công thì bỏ tích bước `Thêm PO` rồi chạy các bước
còn lại bằng chính form Sale ASN.

Module có đúng hai thẻ. `Tạo mới` là thẻ mặc định và là nơi làm việc chính.
`Tra cứu` dùng để tìm chứng từ và xuất Buyer Invoice + Packing List. Nút mở
`Sale ASN List` nằm ở góc phải thanh trên nên bấm được từ cả hai thẻ.

## Các bước

### Tạo Sale ASN từ Excel

1. Mở module `Sale ASN`. Ứng dụng vào sẵn thẻ `Tạo mới`.
2. Bấm `↻` nếu danh sách Buyer chưa có hoặc cần cập nhật.
3. Bấm mũi tên trong ô để mở toàn bộ danh sách Buyer, hoặc gõ ít nhất hai ký tự
   để lọc nhanh, rồi chọn đúng Buyer.
   Khi đã khớp chính xác, ô Buyer hiện dấu ✓ ở bên phải.
4. Bấm `Tải form trống` nếu bạn chưa có form Sale ASN.
5. Điền dữ liệu theo thứ tự từ trên xuống dưới trong file rồi lưu lại.
   Nếu tách số lượng theo màu, bạn có thể để trống cả `Style No` và `PO No`
   ở dòng tiếp theo rồi chỉ nhập `Qty`. Ứng dụng cộng Qty của các dòng này vào
   PO/Style gần nhất phía trên, ví dụ `264` và `84` thành `348`, rồi import
   bằng tổng đó. Các thông tin khác lấy từ dòng có PO/Style. Dòng chỉ có Qty
   phải nằm sau một dòng có đủ PO và Style.
   Nếu từng màu có giá riêng, hãy ghi đủ `PO No` và `Style No` trên mỗi dòng.
   Ứng dụng giữ riêng Qty, giá và các số liệu của từng dòng, kể cả PO + Style
   giống nhau; không dùng dòng chỉ có Qty trong trường hợp cần giữ giá riêng.
6. Bấm `Chọn file & kiểm tra`.
7. Kiểm tra Invoice No., số PO, số Style và các dữ liệu cần điền trong thẻ review.
   Với J.LINDEBERG, PUMA và TRUEWERK, app kiểm tra cả PO và Style khi tự chọn
   đơn và điền Order Details, kể cả khi WFX chỉ trả về một dòng.
   Từ lúc này, ô Buyer, nút chọn file và `Tùy chọn nâng cao` thu lại thành một
   dòng gọn ở trên cùng ghi Buyer và tên file. Bấm `Đổi` trên dòng đó để quay về
   chọn Buyer/file khác.
8. Bấm `Bắt đầu tạo Sale ASN` để chạy liền các bước đã chọn. Nếu muốn kiểm tra
   trên WFX giữa các bước, bấm `Chạy từng bước`. Khi một bước xong, ứng dụng
   dừng và hiện nút `Chạy bước này` tại bước tiếp theo.
   Với Buyer `ONEILL`, ứng dụng luôn kiểm tra và tự chuyển sang Division `PSSG`
   trước khi mở form, thêm PO hoặc điền dữ liệu. Mỗi lần tiếp tục cũng kiểm tra
   lại; nếu đã ở PSSG thì giữ nguyên. Nếu không chuyển được, ứng dụng dừng import
   để bạn kiểm tra Division và thử lại.
9. Theo dõi thẻ `Tiến độ Sale ASN`: năm bước `Thêm PO`, `Order Details`,
   `Style Details`, `Shipping Info` và bước cuối `Check giá / Qty` sáng dần theo
   đúng bước ứng dụng đang làm.
   Ba bước đầu hiện thêm số dòng đang xử lý. Khi thêm PO, thanh trạng thái dưới
   cùng hiện cả mã PO, ví dụ `Thêm PO PO0003760 · 5/12`.
10. Khi hoàn tất, ứng dụng tự đưa thẻ kết quả vào tầm nhìn. Thẻ này hiện Invoice
    No., số cảnh báo Shipping Info, kết quả đối chiếu và các nút xuất.
11. Sau khi ứng dụng điền xong, kiểm tra toàn bộ Sale ASN trên WFX rồi tự bấm
    `Save`.
12. Bước `Check giá / Qty` tự chạy trước Save. Dòng trống `Price` chỉ đối chiếu
    `Qty`. Nếu có dòng trống `Price`, `Summary Total` chỉ đối chiếu tổng Qty.
    Ứng dụng đối chiếu từng `PO No` + `Style No` trong file với `PO` được tách từ
    `Order No.` dạng `mã hệ thống/PO` + `Article` ở `Shipment Details`, sau đó tổng
    kết `Total Quantity`, `Value In Doc Currency` và `Net Value In Doc Currency`
    của `Summary Total`. Kết quả hiện gọn trong app: một hàng chip
    `n khớp`, `n lệch`, `Summary ✓` hoặc `✕`; chỉ các dòng lệch được liệt kê sẵn
    theo dạng `File → WFX`, còn các dòng khớp nằm trong mục `n dòng khớp` bấm để
    mở ra. Bấm `Xuất kết quả check` để lưu file Excel gồm hai sheet
    `PO + Style` và `Summary Total`, tô rõ các dòng khớp hoặc cần kiểm tra.
13. Sau khi đã Save, bấm `Xuất Invoice + PKL` trong thẻ kết quả để sang thẳng thẻ
    `Tra cứu` với Invoice No. đã điền sẵn.

> [!luuy]
> Ứng dụng không tự bấm Save. Bạn luôn có bước kiểm tra cuối trên WFX. Nút
> `Xuất Invoice + PKL` chỉ chuyển thẻ và điền sẵn Invoice No.; nó không tự chạy
> xuất báo cáo, vì bạn phải Save trên WFX trước.

> [!meo]
> Nếu Sale ASN New đã mở sẵn hoặc đã chọn Buyer, ứng dụng refresh form trước khi
> bắt đầu để danh sách PO được tải mới.
>
> Ứng dụng dùng `Add & Continue` cho các PO trước. Với PO cuối, ứng dụng giữ
> dòng đang chọn rồi bấm `OK` để vừa thêm PO cuối vừa đóng Add Order Details.
> Nếu WFX tự đóng Add Order Details giữa danh sách, ứng dụng xác nhận các dòng
> đã thêm, mở lại popup và tiếp tục từ dòng kế tiếp. Bạn có thể chuyển sang phần
> mềm khác trong lúc chạy; task không phụ thuộc Chrome đang ở foreground và
> không phụ thuộc vị trí scroll hiện tại của WFX.

Ứng dụng đọc đúng PO trong ô `OC No./Buyer Order Ref.` dạng `mã OC/PO` trên
WFX. Với `PO0003760` có Qty `2.375`, ứng dụng ưu tiên chọn `475 + 1.900`.
Nếu không có tổ hợp khớp từ PO gốc, ứng dụng xét thêm dòng `ADD`/`- ADD` của
cùng PO để chọn tổng đúng, ví dụ `1.500 + 725 + 150 = 2.375`. Khi có nhiều tổ
hợp cùng khớp, bạn vẫn cần chọn trong ứng dụng. Nếu file đã có dòng ADD riêng,
ứng dụng giữ riêng dòng đó để không lấy trùng cho PO gốc. Bước `Check giá / Qty`
cũng cộng phần ADD vào PO gốc khi file không ghi riêng ADD.

Nếu WFX có một dòng tổng, ứng dụng có thể thêm dòng đó một lần cho nhiều dòng
Excel cùng PO và Style, kể cả các dòng nằm cách nhau. Ví dụ năm dòng có Qty 1
khớp với một dòng WFX có Qty 5. Khi WFX có các dòng riêng xác định được, ứng dụng
ưu tiên chọn theo Qty riêng. Bước `Check giá / Qty` tính tiền theo Qty và giá gốc của
từng dòng Excel. Nếu WFX chỉ hiện một giá cho dòng tổng, ứng dụng báo cần
kiểm tra giá khi Excel có hai giá khác nhau.

Khi cả file và WFX có hai dòng Qty `2` cùng PO, Style và điểm đến, ứng dụng
có thể thêm cả hai trong một lượt và vẫn lưu hai dòng riêng. Các dòng trùng
Qty phải có cùng giá, ngày, Container/ Seal no và số liệu đóng gói không mâu
thuẫn. Kết quả tìm chỉ theo `Style` vẫn có thể được thêm cùng lượt nếu ứng
dụng xác nhận được đúng mã PO. Bước `Check giá / Qty` đối chiếu riêng mỗi
dòng đã thêm, kể cả khi cùng một OC có cả Qty giống nhau và Qty khác nhau.

Ứng dụng mặc định tìm PO theo thứ tự `PO` → `Style` → `Destination`. Nếu một
bước chỉ còn một dòng, ứng dụng chọn và thêm ngay. Nếu tìm theo `PO` có đúng
hai dòng hợp lệ và tổng `Dispatched Qty` bằng `Qty` của dòng Excel, ứng dụng
thêm cả hai ngay nếu chúng cùng Style. Nếu kết quả có hai Style khác nhau
hoặc Qty chưa xác định được dòng cần chọn, ứng dụng thử lọc theo `Style` nếu
tiêu chí này được bật. Nếu sau bước `Style` có
nhiều dòng và `Qty` trong file xác định được đúng một dòng theo
`Dispatched Qty`, ứng dụng thêm dòng đó ngay và bỏ qua `Destination`.
Nếu dùng hết các tiêu chí mà vẫn còn nhiều dòng, ứng dụng so `Qty` trong file
với `Dispatched Qty`. Nếu chỉ có một dòng hoặc một tập dòng duy nhất cho tổng
đúng, ứng dụng tự chọn tập đó;
nếu tổng toàn bộ dòng đúng thì tự chọn tất cả. Chỉ khi thiếu Qty, không có tập
khớp hoặc có nhiều tập cùng khớp, các dòng phù hợp mới hiện thành checkbox ngay
trong ứng dụng. Bạn chọn dòng cần thêm rồi bấm `Thêm
dòng đã chọn`; ứng dụng tự tick và bấm `Add & Continue` hoặc `OK` trên WFX. Bạn có thể mở
`Tùy chọn nâng cao` > `Tiêu chí tìm PO` ngay trong module Sale ASN để tắt từng
tiêu chí không muốn dùng. Ứng dụng nhớ lựa chọn cho những lần sau; khi bỏ tích
cả ba, ứng dụng tự bật lại cả ba để tránh chạy không có điều kiện tìm. Cột
`Destination` không bắt buộc: nếu để trống ở dòng nào, ứng dụng bỏ qua tiêu chí
Destination của dòng đó và không thay đổi `Country Of Destination` hoặc
`Final Destination` mặc định trên WFX.

### Khi ứng dụng dừng giữa chừng

Mọi trạng thái chờ và lỗi hiện ngay bên trong dòng bước đang vướng của thẻ tiến
độ, nên bạn luôn thấy đã chạy được tới đâu.

- **Có nhiều dòng PO chưa thể tự quyết định.** Dòng `Thêm PO` chuyển sang màu
  cảnh báo và liệt kê các lựa chọn ngay trong ứng dụng. Tích một hoặc nhiều dòng
  cần thêm rồi bấm `Thêm dòng đã chọn`; ứng dụng tự xử lý popup WFX và chạy tiếp.
  Với PO và Style lặp trong file, tổng `Dispatched Qty` đã biết không được vượt
  `Qty` của dòng Excel đang xử lý, kể cả khi có dòng WFX thiếu số lượng. Khi
  tất cả dòng đã chọn có số lượng, tổng phải khớp đúng. Nếu danh sách không có
  lựa chọn phù hợp, kiểm tra dữ liệu trên WFX rồi bấm `Tìm lại PO` để tìm lại
  cho dòng Excel đang xử lý.
  Nếu muốn bỏ hẳn lượt này để làm lại từ file khác, bấm
  `Chọn file khác`.
- **Một bước bị lỗi.** Dòng bước đó nêu nguyên nhân, kèm dòng Excel, PO, Style
  hoặc ô WFX nếu xác định được. Giữ mở form đang làm, xử lý nguyên nhân rồi bấm
  `Thử lại bước này`, hoặc bấm
  `Bỏ qua ...` để chuyển sang bước sau. Bỏ qua chỉ áp dụng cho ba bước điền dữ
  liệu; bước thêm PO không thể bỏ qua để tránh tạo chứng từ thiếu đơn hàng.
  Khi bỏ qua, ứng dụng đi thẳng sang bước kế tiếp và không chờ tab của bước vừa
  bỏ, nên bạn dùng được nút này cả khi tab đó đang không mở lên được.
- **Không tìm thấy PO.** Kiểm tra Buyer, PO, Style, Destination và số lượng đã
  xuất trên WFX. Bấm `Thử lại bước này` để tìm lại đúng PO đang vướng. Nếu app
  báo WFX chưa xác nhận lần thêm PO, kiểm tra `Order Details` và bổ sung đúng
  dòng còn thiếu trên WFX trước khi thử lại.
- **Bạn bấm `Stop`.** Bấm `Thử lại bước này` để tiếp tục với file đã kiểm tra.
  App tiếp tục từ PO đang vướng hoặc chạy lại bước điền đang dở. Giữ nguyên
  form Sale ASN đang làm trên WFX trong lúc dừng.

Trong `Shipping Info`, Division PSSG dùng `BILL-ADD - Billing Address` cho
`Consignor Address`. Các Division khác dùng `BILL-ADD - PSHK`.

Từng trường được xử lý độc lập. `Consignee Address`
và `Ship To` có thể nhập gần đúng với nội dung trong danh sách WFX; ứng dụng chọn
dòng gần nhất duy nhất. Nếu không có dòng phù hợp, ứng dụng bỏ qua để bạn tự điền.
Với `FTY`, bạn có thể nhập phần tên gần đúng, ví dụ `giao thuy`. Ứng dụng tìm
không phân biệt hoa/thường, chọn giá trị gần nhất trong danh sách Factory và bỏ
qua các lựa chọn có dấu chấm ở cuối. Nếu file thiếu dữ liệu hoặc WFX không có lựa chọn tương ứng, ứng
dụng bỏ qua đúng trường đó, tiếp tục điền các trường còn lại và liệt kê toàn bộ
cảnh báo trong thẻ kết quả để bạn bổ sung thủ công trước khi Save. Ứng dụng điền
`Shipment Mode` trước, sau đó điền Port of Loading vào cả trường WFX có sẵn:
`AWB Loading Port` và `BL Mother Loading Port`. Chỉ cần một trường tồn tại và
nhận giá trị là bước này thành công. `Notify 1` được giữ nguyên để bạn tự chọn
khi cần. Destination viết tắt như `USA` hoặc `US` được tự đổi sang tên quốc gia
đầy đủ `United States` khi WFX không có lựa chọn đúng chữ viết tắt đó. Nếu `Country Of Destination` vẫn không có lựa chọn khớp, ứng dụng
giữ nguyên `Final Destination` theo giá trị mặc định của `Country Of
Destination`; không đổi riêng `Final Destination`.

### Bỏ Add PO và làm tiếp từ chứng từ đang mở

1. Mở đúng Sale ASN đã được thêm PO thủ công và vào bảng `Order Details`.
2. Mở `Tùy chọn nâng cao` ở cuối thẻ `Tạo mới`.
3. Trong `Các bước app sẽ làm`, bỏ tích `Thêm PO`. Chỉ giữ các bước cần app làm:
   `Order Details`, `Style Details` và/hoặc `Shipping Info`.
4. Bấm `Xuất PO đang mở`. Ứng dụng đọc chứng từ đang mở trên WFX và tạo form
   có sẵn PO No. cùng các giá trị Order Details hiện có, nên bạn không
   phải gõ lại danh sách PO.
5. Bổ sung Style/HS Code/Goods Description hoặc Shipping Info trong form nếu các bước đó được
   chọn, lưu file rồi bấm `Chọn file & kiểm tra`.
6. Bấm `Chạy các bước đã chọn`.

Khi bỏ `Thêm PO`, Buyer không còn bắt buộc. App không refresh form, không mở
Add Order Details và không tự thêm PO còn thiếu. Nếu file có PO không tồn tại
trên chứng từ đang mở, app dừng đúng bước Order Details để bạn mở lại đúng Sale
ASN rồi thử tiếp.

> [!meo]
> Ứng dụng nhớ các bước bạn đã tích, kể cả sau khi đóng và mở lại app. Nếu còn
> bước nào đang bỏ tích, lần sau mở module ứng dụng tự bung `Tùy chọn nâng cao`
> để bạn không bị bất ngờ vì app chạy thiếu bước. Trong thẻ tiến độ, bước không
> chạy hiện dạng gạch ngang. Bỏ tích cả bốn bước là không hợp lệ; ứng dụng sẽ
> đưa về đủ bốn bước.

### Mở Sale ASN New trống, không cần upload

1. Mở `Tùy chọn nâng cao` trong thẻ `Tạo mới`.
2. Bấm `Mở Sale ASN New trống`.
3. Tạo chứng từ và thêm PO thủ công trực tiếp trên WFX.

Nút này chỉ mở màn New. Ứng dụng không yêu cầu file Excel và không tự điền dữ
liệu.

## Quy tắc của file Excel

- Mỗi file chỉ chứa một Invoice No. và một FTY.
- Với PO dạng số, ứng dụng đối chiếu được cả khi WFX hiển thị thêm tiền tố `PO `,
  ví dụ `19942` trong Excel khớp với `PO 19942` trên WFX.
- Dòng có `PO No` là một dòng import. Dòng trống cả `PO No` và `Style No`
  nhưng có `Qty` được cộng vào PO/Style gần nhất phía trên; không tạo thêm
  dòng import. Dòng hoàn toàn trống hoặc ghi chú có tên ở ô Style mà không có
  PO được bỏ qua. Tổng Qty được dùng cho tìm PO và `Check giá / Qty`.
- Với mỗi dòng có PO, `Style No` và `FTY` là dữ liệu bắt buộc. `Destination` có
  thể để trống.
- `Style No` được dùng như từ khóa tìm gần đúng. Ví dụ `M Acel Jacket` có thể khớp với Style `JLD-SMOW17905-M ACEL JACKET-MEN` trên WFX.
- Cho phép nhiều dòng cùng `PO No` + `Style No`, ví dụ khác màu hoặc giá.
  Mỗi dòng phải có `Qty` lớn hơn 0. Ứng dụng giữ nguyên dữ liệu từng dòng trong
  file và chọn bản ghi WFX theo Qty riêng hoặc theo tổng Qty khớp trên WFX.
  Ví dụ `GMPA14590` + `PO133360`: Qty `15`, FOB `24.08` và Qty `117`, FOB
  `23.04` được giữ thành hai dòng riêng. Khi không có lựa chọn duy nhất, ứng
  dụng chờ bạn chọn; di chuột lên lựa chọn để đọc đầy đủ thông tin OC/GDN.
- Form có 21 cột theo thứ tự `Style No`, `PO No`, `Qty`, `Price`, `Carton`,
  `NW`, `GW`, `CBM`, `Container/ Seal no`, `Cargo Ready Date`, `HS CODE`,
  `Goods Description`, `Invoice No`, `Invoice Date`,
  `Shipping Bill No`, `Shipping Bill Date`, `Destination`, `FTY`,
  `Consignee Address`, `Ship To`, `Shipping Mode`.
- Nhập `Container/ Seal no` dưới dạng chữ, giống `Style No`. Khi đọc file,
  ứng dụng lấy giá trị gần nhất phía trên để điền các dòng PO đang trống.
  Ví dụ, nếu nhập ở dòng dữ liệu 1 và 5, giá trị dòng 1 dùng cho dòng 1–4,
  giá trị dòng 5 dùng cho dòng 5 trở đi cho đến khi gặp giá trị mới.
  Bạn có thể để trống cả cột.
- Khi cần nhập giá, bạn có thể tự thêm cột `FOB Price` hoặc `Service Price`
  vào file. Ứng dụng nhận hai cột này theo tên tiêu đề.
- Chỉ điền `Shipping Mode` tại dòng dữ liệu đầu tiên. Ô này bắt buộc khi chạy
  bước Shipping Info và chỉ nhận `AIR`, `SEA` hoặc `COURIER`; các dòng sau có thể
  để trống vì ứng dụng dùng mode của dòng đầu cho toàn bộ chứng từ.
- `Destination`, `HS CODE`, `Goods Description`, `Qty`, `Price`, `Carton`, `NW`, `GW`,
  `CBM`, `FOB Price`, `Service Price`, `Cargo Ready Date`, `Consignee Address`
  và `Ship To` có thể để trống. Khi chạy `Style Details`, app xóa toàn bộ
  `Goods Description` trên form đang làm trước. App chỉ điền lại mô tả có trong
  Excel sau khi điền xong HS Code của Style nếu có mã. Nếu HS Code lỗi, mô tả
  của Style đó giữ trống và app báo dòng Excel, Style, mã HS và nguyên nhân.
  App đối chiếu bằng cột
  `Style`; nếu WFX tách cùng Style thành nhiều dòng theo `Style Description`
  (chẳng hạn SLIM FIT/CLASSIC FIT), HS Code và Goods Description được cập nhật
  cho tất cả các dòng cùng Style đó.
- Ba cột `Cargo Ready Date`, `Invoice Date` và `Shipping Bill Date` cho phép chọn
  ngày và sẽ báo nếu giá trị không phải ngày hợp lệ.
- Nếu file chỉ có một dòng cho PO + Style và WFX tách thành nhiều dòng Order Details, ứng dụng điền
  `Carton`, `NW`, `GW`, `CBM`, `Container/ Seal no` và các giá tùy chọn vào
  dòng khớp trên cùng.
  Nếu file có nhiều dòng cùng PO + Style, ứng dụng điền từng dòng vào đúng OC
  đã chọn riêng, giữ giá riêng và không ghi đè lên cùng một dòng WFX. Khi chạy
  tiếp sau lỗi, ứng dụng vẫn nhớ các dòng đã chọn và không thêm trùng.
  Bước `Check giá / Qty` cũng đối chiếu riêng từng dòng khi có `Price`.
- Nếu cả file không có `Cargo Ready Date`, ứng dụng giữ trống toàn bộ và không
  lấy ngày hiện tại. Nếu bạn nhập ngày ở một dòng, ứng dụng dùng ngày có dữ liệu
  đầu tiên để điền tất cả dòng còn trống. Trên WFX, ngày được điền cho toàn bộ
  dòng Order Details, kể cả PO tách thành nhiều dòng và các dòng `ADD`/`- ADD`.
  Khi cả bảng dùng chung một ngày, ứng dụng dùng nút `Copy Below` cạnh ô ngày
  đầu tiên để điền nhanh các dòng bên dưới.
  Nếu file có ngày riêng theo PO/Style, ứng dụng giữ ngày tương ứng; dòng `ADD`
  dùng ngày của PO gốc khi không có ngày riêng trong file.
- `Invoice Date` và `Shipping Bill Date` trống vẫn lấy ngày có dữ liệu đầu tiên trong file; nếu cả file không có thì dùng ngày hiện tại.
- Nếu Shipping Bill No. bị trống, ứng dụng dùng Invoice No.
- PO luôn được xử lý đúng thứ tự dòng trong file.

Ứng dụng chọn chính Shipping Mode trên WFX, rồi tự điền Port of Loading và
Delivery Terms theo mode đó:

| Shipping Mode | Port of Loading | Delivery Terms |
|---|---|---|
| `AIR` | `HAN - Hanoi` | `FCA HANOI, VIET NAM` |
| `SEA` | `HPH - Haiphong` | `FOB HAIPHONG, VIETNAM` |
| `COURIER` | `HAN - Hanoi` | `EXW` |

## Tìm Sale ASN và tải Documents

1. Chọn thẻ `Tra cứu`.
2. Chọn `Invoice No.` hoặc `Buyer Order Ref/OC`.
3. Nhập nội dung rồi bấm `Tìm`.
4. Bấm `Xuất Invoice + PKL` để lấy hai báo cáo trong cùng một file Excel.

> [!luuy]
> Report WFX có thể tải chậm. Ứng dụng chờ tối đa ba phút cho từng Packing List
> hoặc Buyer Invoice và cập nhật log định kỳ khi WFX vẫn đang tạo Excel; không
> bấm xuất lại khi trạng thái vẫn đang chạy. Nếu bấm Stop, lượt tải đang chờ sẽ
> được hủy ở checkpoint gần nhất và các cửa sổ report của lượt đó sẽ tự đóng.

> [!meo]
> Khi gộp file, ứng dụng giữ nguyên tên sheet do WFX xuất. Chỉ khi hai report có
> sheet trùng tên, chúng được đổi theo dạng `PKL 1083.26.PS.PSHK_7` và
> `INVOICE 1083.26.PS.PSHK_7` để Excel chấp nhận. Nếu report có nhiều sheet,
> ứng dụng xếp xen kẽ `Invoice 1`, `PKL 1`, `Invoice 2`, `PKL 2` cho đến hết;
> Invoice luôn đứng trước PKL. Sau khi lưu thành công, Explorer sẽ tự mở và chọn
> đúng file vừa lưu. Các cửa sổ Docs/report do chính lượt tải mở sẽ tự đóng; các
> cửa sổ WFX đã có từ trước vẫn được giữ nguyên. Khung, rich text, merged cell
> và định dạng gốc của cả Invoice lẫn PKL được giữ nguyên khi ghép. Các dòng
> chi tiết Style/PO trong mỗi sheet được cân cùng chiều cao, tối thiểu 24 pt.
> Nếu có nội dung xuống dòng, tất cả dòng chi tiết cùng tăng đủ chỗ để không
> bị cắt chữ. Tiêu đề nhóm hàng và phần tổng cộng giữ cách trình bày riêng.
> Các cột No of Pcs, Net Wt, Gross Wt, No of Carton và CBM cũng được nới để thấy
> trọn header/số liệu. Mỗi sheet vẫn đặt A4, giữ đúng hướng dọc/ngang từ report
> WFX và fit vừa một trang theo chiều ngang khi in. Popup Docs/report do lượt
> bấm Docs mở sẽ luôn tự đóng sau lượt tải, kể cả khi có lỗi; tab WFX có sẵn được giữ.

> Ứng dụng tải trực tiếp đúng file Excel từ URL do Report Viewer cung cấp và
> kiểm tra nội dung từng workbook trước khi ghép. Packing List không thể bị dùng
> nhầm làm Buyer Invoice và không tạo hai file PKL thừa trong Downloads.

> [!meo]
> Packing List J.Lindeberg có header `JL PO#` tự gộp dọc Net Wt, Gross Wt, No of
> Carton và CBM cho các dòng liền nhau cùng PO + Style khi số liệu giống nhau.
> Khi WFX tách OC trong cùng một dải PO liên tục, dòng có cả bốn số bằng 0
> được xếp sau các dòng cùng Style nếu chỉ có một bộ số liệu đầy đủ.
> PUMA dùng cùng quy tắc khi có đủ cột PO, Style và bốn chỉ số đóng gói.
> Packing List CORPORATE OFFICE - TRUEWERK chỉ gộp khi cùng Style ở dòng PO và
> `ADD`/`- ADD` liền nhau khi mỗi cột chỉ có một số khác 0, rồi đưa số đó lên ô đầu
> vùng gộp. Buyer khác, gồm cả BIRDDOGS, không dùng hai quy tắc gộp đặc biệt này.

> [!meo]
> Nếu file cùng tên đang mở trong Excel, app tự lưu tên kế tiếp, ví dụ
> `INV-001 (2).xlsx`; không cần tải lại hai report.

## Gặp lỗi thì sao

| Hiện tượng | Cách xử lý |
|---|---|
| Không có Buyer để chọn | Nút `↻` sẽ nhấp nháy màu vàng khi kho Buyer còn rỗng. Mở đúng phiên WFX rồi bấm `↻`. Ứng dụng không tự quét vì thao tác này mở hẳn form Sale ASN New trên Chrome. |
| Ô Buyer viền vàng, không có dấu ✓ | Tên đang gõ chưa khớp Buyer nào. Gõ lại và chọn đúng dòng trong danh sách gợi ý. |
| Báo WFX chưa tải xong danh sách Buyer | WFX chậm nạp dropdown Buyer trên form New. Bấm `Thử lại bước này`; Buyer trong file vẫn đúng, không cần sửa hay quét lại. |
| File có lỗi | Đọc vị trí ô hoặc dòng trong thông báo, sửa file rồi chọn lại. |
| Báo một ô số `quá lớn` | Ô Qty, Carton, NW, GW, CBM hoặc giá đang chứa giá trị vượt ngoài phạm vi thực tế (thường do dán nhầm hoặc Excel đổi sang dạng `1E+...`). Nhập lại đúng số rồi chọn file lại. |
| Không có mã PO khớp chính xác | Sau khi tìm theo PO, ứng dụng có thể tự dùng mã gần giống, ví dụ `779A` cho `779`, khi chỉ một lựa chọn cùng mã PO có tổng `Dispatched Qty` khớp. Nếu file có dòng riêng cho `779A`, ứng dụng dành mã đó cho dòng riêng. |
| Có nhiều dòng sau tiêu chí cuối | Ứng dụng ưu tiên mã PO khớp chính xác, sau đó dùng `Qty` file để tìm một dòng hoặc một tập dòng duy nhất có tổng `Dispatched Qty` khớp. Nếu phải chọn tay, bấm `Thêm dòng đã chọn` sau khi tích dòng phù hợp hoặc bấm `Tìm lại PO` để cập nhật danh sách. |
| Không tìm thấy PO | Kiểm tra `Tiêu chí tìm PO` trong `Tùy chọn nâng cao` cùng PO No., Style và (nếu có) Destination trong file; bạn có thể tìm và chọn thủ công trên cửa sổ đang mở. |
| Đã đóng cửa sổ Add PO | Hủy phiên đang chuẩn bị và chạy lại từ file để tránh bỏ sót dòng. |
| Không xuất được form Order Details | Mở đúng chứng từ có PO và vào tab Order Details rồi bấm xuất lại. |
| PO trong file Excel không có trên trang | Mở đúng Sale ASN có đủ PO rồi bấm thử lại; app không tự thêm PO khi bước Thêm PO đã được bỏ chọn. |
| Order Details vẫn thiếu PO sau bước Thêm PO | Kiểm tra dòng Excel và mã PO app báo. Bổ sung dòng còn thiếu trên WFX rồi bấm `Thử lại bước này`. |
| Cargo Ready Date không sửa được | Nếu WFX đã hiện đúng ngày, app xác nhận và đi tiếp. Nếu ngày còn trống hoặc khác ngày trong file, kiểm tra ngày của dòng PO trên WFX rồi bấm `Thử lại bước này` sau khi xử lý. |
| Order Details, Style Details hoặc cả tab Shipping Info bị lỗi | Giữ nguyên form WFX, sửa trạng thái/ô đang vướng rồi bấm `Thử lại bước này` ngay trong dòng bước đó; hoặc bấm `Bỏ qua ...` nếu muốn tự điền bước đó. Một field riêng lẻ trong Shipping Info sẽ tự được bỏ qua và báo lại trong thẻ kết quả. |
| Không tìm thấy đúng form đang làm | Quay lại form Sale ASN còn dang dở trên WFX rồi bấm `Thử lại bước này`. Nếu form đã đóng và mất dữ liệu chưa lưu, bấm `Chọn file khác` để bắt đầu lượt mới. |
