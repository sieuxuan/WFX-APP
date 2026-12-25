# WFX Catalog automation — đặc tả hành vi chuẩn

## Sản phẩm thật

Dự án này là **desktop app pywebview** (`wfx_panel/`) tự động hoá
WorldFashionExchange qua Playwright/CDP, đóng gói bằng PyInstaller
(`build-panel.ps1` → `dist/WFX-Panel/`), đóng thành bộ cài Inno Setup
(`build-installer.ps1` → `dist/installer/`) và tự cập nhật từ GitHub Release.
Mọi code sản phẩm nằm trong `wfx_panel/`. Khi sửa code, luôn sửa trong
`wfx_panel/` (nguồn), không sửa mỗi file trong `dist/`.

Bản đồ nhanh — bốn tầng, phụ thuộc chỉ đi một chiều từ trên xuống:

| Tầng | Ở đâu | Trách nhiệm |
| --- | --- | --- |
| Vỏ desktop | `wfx_panel/panel_app.py` + `wfx_panel/app/` | cửa sổ pywebview, tray, bubble, hộp thoại file, Manual |
| Bridge | `wfx_panel/panel_api.py` + `wfx_panel/controllers/` | bề mặt JS gọi tới; mỗi màn nghiệp vụ một controller |
| Automation | `wfx_panel/automation/` | mọi thao tác Playwright/CDP trên WFX |
| Dữ liệu | `wfx_panel/workbooks/`, `wfx_panel/stores/` | Excel và dữ liệu tham chiếu, Python thuần |

- `wfx_panel/automation/` — lớp Playwright. Bốn module lớn đã tách thành
  package cùng tên: `costing/`, `modules/`, `catalog/`, `sale_asn_create/`. Mỗi
  `__init__.py` re-export nguyên bề mặt cũ nên caller và test không đổi hợp
  đồng import. `login.py` chỉ còn shim re-export để tương thích ngược.
- `wfx_panel/automation/runtime.py` — worker tuần tự duy nhất sở hữu Playwright
  sync + CDP connection bền vững và cờ cancel theo checkpoint.
- `wfx_panel/panel_api.py` — bridge `PanelAPI`: hạ tầng dùng chung (`_run` kèm
  khóa + lịch sử, phiên, Division, telemetry) và delegator mỏng sang controller.
- `wfx_panel/controllers/` — một file cho mỗi màn nghiệp vụ: `catalog`,
  `catalog_folders`, `catalog_style`, `catalog_files`, `catalog_consumption`,
  `costing`,
  `costing_options`, `oc`, `sale_asn`, `inventory` (RMPO + GRN), `modules`
  (List/New/Search dùng chung + GDN), `sample_import`, `reports`, `finance`, `directory`,
  `session`, `access`, `settings`, `jobs`. Mỗi controller sở hữu state nghiệp
  vụ của nó và mượn hạ tầng qua tham chiếu `panel`.
- `wfx_panel/run_engine.py` — engine chạy một flow: khóa, hủy theo checkpoint,
  lịch sử, telemetry. `wfx_panel/run_policy.py` là luật phân loại kết quả: mã
  nào là mất phiên, mã nào không gửi telemetry, method nào được chụp ảnh.
- `wfx_panel/paths.py` — `RESOURCE_DIR` (tài nguyên chỉ đọc) và `DATA_DIR` (nơi
  ghi). PHẢI nằm ngay trong `wfx_panel/` vì neo theo `__file__.parent.parent`.
- Hợp đồng JS ↔ bridge được canh bằng `tests/test_bridge_contract.py`: mọi tên
  method JavaScript gọi phải tồn tại trên `PanelAPI` hoặc `PanelApp`. Một
  delegator bị sót không làm test nào khác đỏ.
- `wfx_panel/workbooks/` — `costing`, `oc`, `asn`, `sale_asn`, `style`,
  `sample`, `consumption`, `costing_planner`. Python thuần, không chạm Playwright: đây là nơi test được
  toàn bộ luật file Excel mà không cần Chrome.
- `wfx_panel/stores/` — `article_library`, `style_options`, `reference_sync`,
  `report_parameters`, `sale_asn_buyers`: dữ liệu sống lâu hơn một phiên.
- `wfx_panel/automation/oc.py` — mở report Revise OC, điều khiển EDI Buyer PO
  tới Create Transaction, Confirm tuần tự theo Style và Reject All trên tab mở.
- `wfx_panel/panel_app.py` — orchestrator: pywebview + tray + hotkey toàn cục +
  vòng lặp nền. `wfx_panel/app/` giữ `dialogs`, `bubble`, `placement`,
  `manual_window`, `bridges`, `helpers`, `layout`; `win32_window.py` là lớp
  Win32.
- `wfx_panel/prefs.py` + `wfx_panel/secret.py` — settings và mật khẩu (DPAPI).
  Cache cây folder/option Costing nằm ở `wfx_panel/stores/panel_cache.py`.
- `wfx_panel/ui/panel/` — panel.js đã tách thành 18 script cổ điển chia chung
  global scope, nạp theo đúng thứ tự `index.html` khai báo. Hoisting chỉ còn
  trong từng file, nên khai báo top-level KHÔNG được đọc hàm của file nạp sau;
  bảng tra nằm ở `module_actions.js`, nạp áp chót trước `bootstrap.js`.
  `tests/test_panel_script_contract.py` canh đúng ràng buộc này.

## Trạng thái sản phẩm hiện tại

WFX Smart là panel automation desktop cho người dùng WFX. Danh sách chức năng
dành cho người dùng nằm trong `wfx_panel/manual/` và được sinh ra
`docs/USER_FEATURES.md` bằng `python scripts/generate_user_features.py`. Không
sửa tay `docs/USER_FEATURES.md`. `README.md` là hướng dẫn cài/chạy/build ngắn
gọn.

Thay đổi hành vi sản phẩm phải cập nhật `wfx_panel/manual/` trong cùng lần sửa:
thêm module, thêm nút thao tác, thêm công tắc cài đặt hoặc thêm mã lỗi mà chưa
có mục hướng dẫn phủ thì `tests/test_manual.py` sẽ đỏ. Cách viết nằm ở
`docs/MANUAL_AUTHORING.md`.

### Hành vi giao diện

- Launcher 48×48 logical mở panel; native bounds phải scale theo DPI của HWND
  (48/60/72/96 physical tại 100/125/150/200%), kể cả khi cửa sổ đang hidden.
  Hotkey mặc định là `Ctrl+Shift+X`.
- `Khởi động cùng Windows` mặc định TẮT; chỉ bật khi người dùng tự bật công tắc
  (`prefs.autostart_chosen`). Bản cũ mặc định bật và ghi `autostart: true` cho
  mọi người, nên giá trị đó không kèm `autostart_chosen` được coi là tắt và lần
  mở kế tiếp xóa Windows Run key. Bản EXE đồng bộ Run key sau khi giữ được
  single-instance lock và luôn giữ lựa chọn của người dùng. Chạy source development không được tự đăng
  ký Python/Pythonw vào startup.
- Menu khay hệ thống có hai lựa chọn thoát rõ ràng: `Thoát và đóng trình duyệt`
  gửi CDP `Browser.close` tới đúng Chrome automation để giải phóng RAM, còn
  `Thoát, giữ trình duyệt` chỉ đóng app. Không kill process theo tên.
- Panel tự thu khi mất focus, kể cả khi automation đang chạy, để user có thể
  thu nhỏ UI hoặc chuyển sang Chrome theo dõi WFX mà không dừng task. Ngoài
  `window.blur`, monitor foreground Win32 là fallback bắt buộc vì WebView2 đôi
  khi bỏ lỡ blur. Trạng thái pointer của WebView phải được đồng bộ sang native;
  không được thu panel chỉ vì automation vừa đưa Chrome lên foreground khi con
  trỏ vẫn đang thao tác trong UI.
- Chuyển giữa List/module và thanh tiến trình dùng animation ngắn chỉ với
  transform/opacity; phải tôn trọng `prefers-reduced-motion`. Nút vừa kích hoạt
  giữ highlight trong khi tác vụ chạy để người dùng biết flow nào đang xử lý.
- Bootstrap bình thường do `PanelApp._startup()` inject một lần; JavaScript chỉ
  gọi `get_initial_state` sau 600 ms làm fallback nếu chưa nhận state, tránh đọc
  prefs và render module trùng lúc mở app.
- Nút Manual ở top nav mở một cửa sổ Hướng dẫn sử dụng riêng 1000×720, đọc nội
  dung đã đóng gói trong `wfx_panel/manual/`. Cửa sổ này chạy offline hoàn toàn:
  không gọi mạng, không cần Chrome, không cần phiên WFX. Bấm lần hai đưa cửa sổ
  đang mở lên trước, không tạo cửa sổ trùng. Cửa sổ Manual không tham gia logic
  tự thu của panel và luôn là cửa sổ thường (`on_top=False`), không theo công
  tắc `Luôn trên cùng`: user đọc hướng dẫn song song với Chrome nên không được
  để nó che trình duyệt làm việc. Mỗi màn module có nút dấu hỏi mở đúng mục của module đó, và
  thanh trạng thái hiện nút trợ giúp khi lỗi có mục hướng dẫn. Sau khi ứng dụng
  tự cập nhật, nút Manual hiện badge `Mới` có nhãn rõ ràng và mở thẳng phần Có
  gì mới. Nút Log dùng badge cảnh báo `!` màu vàng khi có lỗi mới; không dùng
  chấm đỏ không nhãn dễ bị hiểu là lỗi render.
- App luôn nhớ đúng màn module người dùng đang làm sau khi tác vụ hoàn tất.
- Module được ghim bằng nút ngôi sao sẽ nằm trong `Yêu thích` ở đầu vùng cuộn,
  ngay sau ô tìm kiếm cố định. Khu vực này dùng chung scrollbar với danh sách;
  module đã ghim không lặp lại trong nhóm bên dưới và luôn giữ cùng độ rộng hai
  cột để thao tác ghim không làm layout nhảy hoặc đẩy ô tìm kiếm xuống.
- Tab Tài khoản ở trạng thái đã đăng nhập chỉ hiện kết nối hiện tại và nút `Đổi
  tài khoản`; form User ID/password chỉ mở khi người dùng muốn đổi hoặc cần xác
  thực lại.
- Sau khi đã có một phiên đăng nhập thành công, app kiểm tra/duy trì phiên nền
  mỗi 4 phút khi Chrome rảnh. Nếu một flow phát hiện `NOT_LOGGED_IN`, app dùng
  credential đã lưu để login lại và retry toàn bộ flow đúng một lần; không retry
  từng bước ghi dữ liệu và không lặp vô hạn. Các probe chỉ đọc session/Division/
  quyền và ảnh chẩn đoán phải dùng `bring_to_front=False`, không được kéo user
  khỏi tab Costing.
- Khi kết nối CDP timeout, runtime thử kết nối lại đúng một lần với trình
  duyệt đang mở. Hết cả hai lượt thì kiểm tra phiên và đăng nhập trả
  `CDP_CONNECT_TIMEOUT`, giữ trạng thái đã xác nhận để heartbeat vẫn chạy
  ở chu kỳ tiếp theo và bỏ qua chụp ảnh cần kết nối lại. Đo thật 19/12/2026:
  một alert/confirm đang mở ở bất kỳ tab nào chặn `connect_over_cdp` tới khi
  người dùng bấm, nên câu lỗi phải nhắc bấm OK trên hộp thông báo WFX.
  Driver Playwright thoát sớm lúc khởi động (`AttributeError _playwright`) được
  khởi động lại đúng một lần. Trong cùng một lượt chạy, khi lần kết nối đầu đã
  hết cả hai lượt thì các bước sau báo lỗi ngay, không chờ lại. Flow chưa từng
  kết nối được Chrome phải trả `CDP_CONNECT_TIMEOUT`
  (`failed_stage=connect_browser`), không phải mã riêng của nó như
  `CATALOG_NOT_OPEN`. Kiểm tra nền gặp lỗi này liên tiếp chỉ ghi lịch sử và gửi
  webhook ở lần đầu của mỗi đợt; các lần sau chỉ thử kết nối 10 giây. Đợt kết
  thúc khi có một lượt kết nối được.
- Alert `Login expired please login again` là alert duy nhất app được tự đóng
  (`_attach_dialog_handler`): chỉ có nút OK và để mở thì mọi lượt kết nối sau
  đều treo. Sau đó flow hỏng được đổi thành `NOT_LOGGED_IN` để đăng nhập lại và
  chạy lại đúng một lần, nhưng chỉ với method trong
  `run_policy.LOGIN_EXPIRED_RETRY_METHODS` (mở màn, tìm, đọc). Không bao giờ
  thêm flow ghi dữ liệu vào danh sách này.
- Nếu một flow do user kích hoạt phát hiện `CHROME_CLOSED`, app phải tự mở lại
  trình duyệt làm việc, đăng nhập bằng credential đã lưu và retry toàn bộ flow
  đúng một lần. Heartbeat nền không tự mở lại Chrome khi user chủ động đóng.
- App phải biết phiên Chrome hiện tại thuộc User ID nào. WFX không cho đọc
  chắc chắn giá trị đó, nên app tự nhớ chủ phiên mỗi lần chính nó đăng nhập và
  lưu xuống `prefs.session_user_id` để sống qua lần mở app sau. `session.run`
  nhận `session_owner`: trùng User ID thì mới được trả `SESSION_REUSED`, khác
  thì phải mở lại màn đăng nhập WFX và đăng nhập bằng tài khoản mới. Nếu WFX
  không nhả phiên cũ, trả `SESSION_USER_MISMATCH` và dừng — tuyệt đối không
  chạy tiếp automation bằng tài khoản người khác.
- Lưu tài khoản với User ID khác User ID đang lưu thì bắt buộc nhập mật khẩu
  của chính tài khoản đó; không được kế thừa mật khẩu cũ. Cùng một User ID mà
  để trống mật khẩu thì vẫn giữ mật khẩu đã lưu. Khi User ID đổi, app phải hạ
  ngay `session_active`, Division, quyền Admin và cache Catalog theo tài khoản.
- Mật khẩu chỉ nằm trong `.env` đã mã hóa DPAPI. Tuyệt đối không ghi mật khẩu
  vào `os.environ`: Chrome automation là tiến trình con nên kế thừa environment
  của panel, và mọi tiến trình cùng tài khoản Windows đều đọc được nó.
- Khi WFX đã từ chối đúng bộ User ID + mật khẩu đang lưu (`LOGIN_FAILED`), app
  không được tự đăng nhập lại bằng đúng bộ đó nữa cho tới khi người dùng lưu
  credential mới hoặc chủ động bấm đăng nhập. Mỗi lần thử lại là một lần nhập
  sai trên WFX và đủ nhiều thì tài khoản bị khóa. Trình duyệt/tab bị đóng giữa
  lúc đăng nhập hoặc kiểm tra phiên (`Target page, context or browser has been
  closed`) phải trả `CHROME_CLOSED`, không phải `LOGIN_FAILED`/
  `SESSION_CHECK_FAILED`, để không khóa nhầm mật khẩu đúng.
  Tương tự, lỗi mạng của Chromium (`net::ERR_*`, ví dụ
  `ERR_INTERNET_DISCONNECTED`) khi đăng nhập trả `NETWORK_UNAVAILABLE`
  (lỗi môi trường, không gửi telemetry), không bao giờ là `LOGIN_FAILED`.
  Lỗi trước khi bám được tab WFX cũng không bao giờ là `LOGIN_FAILED` vì chưa
  gửi mật khẩu: cổng CDP từ chối (`connect_over_cdp: connect ECONNREFUSED`,
  Chrome vừa tắt, thường lúc Windows shutdown) trả `CHROME_CLOSED`, không tìm
  thấy trình duyệt trả `BROWSER_NOT_FOUND`, còn lại (Chrome không mở cổng
  điều khiển) trả `CHROME_OPEN_FAILED`, đều kèm `failed_stage=connect_browser`.
  WFX báo kết quả đăng nhập bằng `wfx_home.aspx?<mã>&UserID=…` + alert, và dựng
  OTP (`#txtMFA`), captcha (`#txtCaptcha`), đổi mật khẩu (`#txtCnfrmPassword`)
  ngay trên trang. Mỗi bước chờ sau Next/Log In phải đọc URL TRƯỚC (alert chặn
  JS trong trang; probe DOM dùng `wait_for` có trần, không `count()`), rồi mới
  probe: `?Error`/`?FailedCount^n…` → `LOGIN_FAILED`; khóa 15 phút, hết hạn
  mật khẩu, chặn IP, OTP/captcha/đổi mật khẩu → `LOGIN_ACTION_REQUIRED` (không
  gửi telemetry); `?MultipleLogin` → `SESSION_USER_MISMATCH`. Không bao giờ chờ
  đủ 45 giây rồi báo `LOGIN_TIMEOUT` cho các trường hợp này. Cả hai mã đều khóa
  tự đăng nhập lại (kể cả khi đến từ lượt `login`/`open_chrome`) cho tới khi
  người dùng lưu credential mới hoặc bấm Đăng nhập; lượt bị chặn trả lại đúng
  mã/câu cũ.
  WFX cũng báo sai mật khẩu bằng alert `Invalid user credentials` mà KHÔNG đổi
  URL. `login()` nghe đúng alert này, đóng nó, chờ tối đa 1,5 giây xem có
  `?FailedCount^n…` rồi trả `LOGIN_FAILED`; mọi hộp thoại khác giữ nguyên.
- Kết quả gửi sang UI phải kèm `method` của flow sinh ra nó. Kiểm tra nền
  (`maintain_session`) thất bại chỉ được đổi trạng thái phiên, dòng trạng thái và ghi
  đúng một dòng `jobs.json`; không được ép mở sheet Tài khoản đang bị khóa
  giữa lúc người dùng làm việc khác. Heartbeat thành công vẫn im lặng tuyệt
  đối. `SESSION_RESTORED` phải xóa prompt đăng nhập như các mã đăng nhập khác.
- Form góp ý chỉ cho gửi từ 5 ký tự và hiển thị bộ đếm trên giới hạn 2.000 ký tự.
- Bộ chọn Division là segmented control gọn để dành thêm chiều cao cho module.
- Đổi Division (chủ động hoặc tự đổi theo chứng từ) phải kiểm tra menu Division
  được WFX cấp cho tài khoản hiện tại trước khi click. Menu đã tải nhưng không
  có Division đích thì trả `DIVISION_ACCESS_DENIED`, báo rõ Division và hướng
  dẫn liên hệ quản trị viên; giữ Division hiện tại và dừng flow. Menu chưa đọc
  được, mất phiên hoặc đóng trình duyệt không được kết luận là thiếu quyền.
  Thiếu quyền là kết quả nghiệp vụ, không gửi lỗi automation tự động.
- Chỉ thanh footer dưới cùng hiển thị trạng thái tác vụ; không lặp status bên
  trong màn module. Câu status bị cắt `…` phải đọc được nguyên văn khi hover:
  `setStatus` gắn `data-tooltip` + `data-tooltip-clipped`/`data-tooltip-wide`,
  tooltip chỉ hiện khi chữ thật sự bị cắt và cập nhật tại chỗ khi câu đổi.
  Footer không hiển thị hai chấm trạng thái trình duyệt/phiên WFX; giữ nút
  kiểm tra lại trạng thái. Trạng thái đăng nhập nằm trong thẻ Tài khoản.
- Result sink từ backend phải nhả trạng thái busy của UI độc lập với Promise
  pywebview. Nếu Promise bridge bị kẹt sau khi backend đã ghi kết quả, các nút
  workflow vẫn phải hoạt động lại ngay.
- Các form Search/Cancel nhiều điều kiện phải disable hành động khi toàn bộ ô
  liên quan còn trống, hiện gợi ý ngay tại form và chỉ nhận Enter khi hợp lệ;
  backend vẫn giữ validation như lớp bảo vệ cuối.
- Mọi form Tìm module (OC, Sample, Sale ASN, RMPO, Tìm GRN, Indent, Advance PR,
  Supplier Inv, Expense Inv, Supplier, Buyer) có hàng `Gần đây` giống Catalog.
  Delegator `PanelAPI` bọc kết quả qua `SearchRecentController.remember`: chỉ
  lượt `ok` mới được ghi (`stores/search_recent.py`, `search-recent.json`), theo
  User ID + nhóm form trùng tên nhóm `INPUT_VALIDATION_GROUPS`, tối đa 6, mới
  nhất trước, giá trị đúng thứ tự ô kèm `kind` (kiểu lọc, Category Supplier,
  module Indent, `files` cho Xem file Sample). Nhóm lạ bị từ chối. Bấm chip điền
  lại đủ ô + kind rồi chạy đúng nút của form; Cancel Supplier Invoice là thao tác
  phá hủy nên KHÔNG có hàng Gần đây.
- `Lịch sử hoạt động` chỉ gồm danh sách `Tất cả tác vụ` (nút `Làm mới`, `Xóa
  lịch sử`); không còn thẻ `Log kỹ thuật` và không tách thẻ `Cần xử lý`.
  Người dùng không xem log trong app: log đi thẳng lên webhook (xem mục
  Webhook). Heartbeat `maintain_session` thành công không ghi `jobs.json`,
  không thêm log RUN, không gửi webhook và không thay footer.
- Toast hoàn tất phải hiện MỖI khi tác vụ xong, bất kể panel đang mở/foreground,
  đang thu hay người dùng ở WFX/cửa sổ khác. Không được chặn toast theo
  foreground: chặn như vậy làm flow giữ user ở panel im lặng còn flow đưa
  Chrome lên thì có báo, người dùng thấy "chỗ báo chỗ không". Nếu
  tray Windows đã sẵn sàng, dùng notification native để không tốn thêm một
  WebView2 hidden và vẫn lưu ở Notification Center. Nếu tray chưa sẵn sàng,
  giữ thông báo mới nhất rồi phát ngay sau callback setup. Settings có nút thử
  toast; toast không được lấy focus.
  Mặc định flow qua `_run()` phát toast khi xong (thành công hay cần kiểm tra).
  `_on_result` dùng danh sách loại trừ `SILENT_RESULT_METHODS` trong
  `app/layout.py`, không dùng danh sách cho phép, để flow mới không bị sót.
  Kiểm tra phiên nền, `auto_prepare_catalog`, `switch_division`, bước dạo đầu
  `inspect_active_catalog_costing` và `cancel_oc_upload_review` được im lặng.
  Riêng Tạo Style dùng panel cho kiểm tra file, quét dropdown và các lượt chuẩn
  bị thành công hoặc đã dừng. Windows chỉ báo lỗi khi chuẩn bị Style. Flow còn
  lại phải có nhãn trong `NOTIFICATION_ACTION_LABELS`;
  `tests/test_notifications_controller.py` quét AST mọi lời gọi `_run()` để canh.
  Bấm vào THÂN toast phải mở lại panel qua `show_from_tray()`, vì đó là lý do
  người dùng bấm. Toast native gửi `NIN_BALLOONUSERCLICK` (`0x0405`) chứ không
  phải `WM_LBUTTONUP`, và pystray không xử lý message này, nên
  `_WfxTrayIcon._on_notify` phải tự bắt.
- WebView2 có thể chết giữa chừng mà pywebview 5.4 không báo: browser process
  chết làm bubble thành ô một màu `#0f9fb2` (đôi khi đen), `evaluate_js` treo
  vĩnh viễn và kéo automation worker treo theo, `destroy()` cũng treo.
  `app/webview2_watchdog.py` đăng ký `ProcessFailed` trên từng cửa sổ và thay
  `Semaphore` của `edgechromium` để gỡ thread đang kẹt. Fatal là
  `BrowserProcessExited` ở mọi cửa sổ, hoặc `RenderProcessExited` ở panel/bubble;
  loại khác chỉ ghi `crash.log`. `app/webview2_recovery.py` chờ flow đang chạy
  kết thúc (không có trần thời gian: cắt ngang Save/Create Transaction là không
  biết WFX ghi tới đâu), giữ nguyên Chrome rồi mở lại app với
  `--recovered-from-webview2`: bubble hiện, panel không tự bung, có toast. Tối
  đa 3 lần trong 10 phút (`webview2-restarts.json`), quá thì dừng và báo user
  thoát thủ công. Windows đang tắt/log off (`GetSystemMetrics(SM_SHUTTINGDOWN)`)
  thì chỉ ghi `crash.log`: không báo lỗi, không toast, không mở lại. Exit code
  `0x40010004` (Windows tự kết thúc process) vẫn mở lại app nhưng không gửi
  `automation_error`: log thật cho thấy mọi báo cáo WebView2 đều là mã này lúc
  tắt máy, không phải lỗi của app. `quit()` đóng cửa sổ có trần 10 giây rồi `os._exit`.
  Lượt tự mở lại phải thử lấy khóa single-instance lặp lại tối đa 15 giây:
  exe khởi động nhanh hơn bản cũ thoát, và cửa sổ của bản đang chết làm
  `_activate_legacy_window` báo nhầm đã có instance khác (nhánh này chỉ chạy
  với cổng thật nên phải kiểm chứng trên bản đóng gói, không chỉ từ source).
- Updater chờ instance hiện tại tự đóng 15 giây. Nếu pywebview/WebView2 còn giữ
  process cha, helper chỉ được force-stop đúng PID sau khi xác minh đường dẫn
  process trùng exact `WFX-Panel.exe` đang cập nhật; tuyệt đối không kill theo
  tên process. Chỉ tải/thay file sau khi PID đã biến mất. Khởi chạy helper
  PowerShell với `CREATE_NO_WINDOW` để chỉ hiện cửa sổ tiến trình WinForms.
- Settings hiển thị nút `Kiểm tra ngay` cạnh trạng thái cập nhật tự động để
  người dùng chủ động kiểm tra release mới, ngoài lịch nền mỗi 4 giờ.
- Tài khoản có quyền quản trị chỉ thấy công tắc `Chế độ quản trị`. Thẻ `Dữ liệu
  Article & Style`, các hàng chẩn đoán/`Lấy Article từ WFX` và nhóm module
  Admin chỉ hiện khi công tắc đang BẬT (`adminMode`, không phải `adminAccess`);
  backend cũng từ chối lưu Admin key, publish, extract và probe bằng
  `ADMIN_ACCESS_DENIED` qua `PanelAPI._admin_mode_error()` khi công tắc tắt.
- Release phải phát hành song song `WFX-Smart-Setup-v<version>.exe` và ZIP
  portable. Installer dùng AppId cố định, cài per-user vào
  `%LocalAppData%\Programs\WFX Smart`, không yêu cầu Admin, mặc định tạo shortcut
  Desktop/Start Menu và dùng Restart Manager để đóng app khi nâng cấp. Không
  được xóa dữ liệu `%LocalAppData%\WFX-Panel` khi cài, upgrade hoặc uninstall.
  Uninstall phải tự đóng đúng `{app}\WFX-Panel.exe` (theo đường dẫn, không theo
  tên), xóa shortcut Desktop/Start Menu, xóa value `WFXPanel` trong HKCU Run
  khi nó trỏ đúng exe đang gỡ (bản portable dùng chung tên value) và xóa cả
  thư mục `{app}`, nhưng chỉ khi tên thư mục đúng là `WFX Smart` vì bản cài cũ
  từng cho chọn thư mục.
  Updater phải nhận diện kiểu cài đặt hiện tại: bản đã cài bằng Setup luôn tải,
  xác minh và chạy asset Setup để Inno Setup nâng cấp/giữ registry, shortcut và
  Uninstall; chỉ bản portable chạy `WFX-Panel.exe` trực tiếp mới tải ZIP và tự
  thay `WFX-Panel.exe`/`_internal` như luồng updater hiện tại.
- Catalog tách `Tìm Style` và `Costing` thành hai workspace trong cùng module.
  Khi mở Costing hoặc upload/import XLSX, panel tự chuyển hẳn sang workspace
  Costing; không bắt người dùng cuộn xuống dưới form tìm kiếm. Hai workspace
  không có hero/block hướng dẫn lặp lại. Nút mở List luôn ghi `Mở Catalog`;
  vị trí Apparel mặc định được chỉnh bằng nút icon nhỏ nằm cạnh nút này.
- Catalog chỉ có MỘT ô tìm, không còn nút chọn kiểu Article Code/Buyer
  Reference. UI gửi `filter_kind="auto"`; `controllers/catalog_query.py` đổi
  thành kiểu cụ thể trước khi chạm automation: khớp exact một Code trong Thư
  viện Article → Code; Apparel bắt đầu `SWV`/`SKN`/`PS[WKG]`+số, Category khác
  dạng chữ + ≥4 số, hoặc đúng 4 chữ số → Code; Article Name khớp
  exact chỉ một Code → tìm thẳng Code đó; còn lại tìm theo Article Name ở mọi
  Category (đo trên WFX thật 23/12/2026: ô lọc `Name Filter Input`, cột
  `lnkArticleName`). Ô tìm KHÔNG dò Buyer Reference. Apparel KHÔNG dùng luật
  chữ + số chung vì tên có chứa mã dạng `GMPA08941`. Kiểu tìm truyền rõ (Gần đây,
  dòng kết quả) giữ nguyên. Gợi ý `suggest_articles(..., "auto", ...)` theo
  cùng luật.
- Công tắc `Tự mở Catalog khi vào màn này` (`prefs.catalog_auto_prepare`, mặc
  định TẮT) cho phép vào module/đổi Category là chạy `auto_prepare_catalog`.
  Lượt này chỉ chạy khi phiên đang sống, nằm trong
  `AUTO_RELOGIN_EXCLUDED_METHODS` (không mở lại Chrome, không đăng nhập hộ),
  không đưa Chrome lên foreground, không ghi `jobs.json` và không qua result
  sink. Automation (`auto_prepare_catalog_master`) trả
  `CATALOG_AUTO_PREPARE_SKIPPED` và KHÔNG điều hướng khi tab WFX chính không
  ở Catalog mà còn ô input/textarea có dữ liệu (trừ ô lọc AG Grid) hoặc không
  đọc được frame. Tab WFX có `document.visibilityState === "hidden"` (Chrome
  thu nhỏ/bị che kín) cũng bỏ qua ngay, kể cả khi đang ở Catalog: lượt này
  không đưa Chrome lên mà grid chỉ được nhận khi tab hiển thị, nên chạy tiếp
  là chắc chắn hết timeout (~40 giây) và chặn lượt Tìm kế tiếp. JS `call()` chờ lượt tự mở xong trước mọi bridge call; việc
  không phải Catalog thì gửi `cancel_current_action` trước để người dùng không
  nhận `ACTION_IN_PROGRESS`.
- Khi bấm lại `Mở Catalog` cho cùng Category, automation được tái sử dụng
  Master hiện tại chỉ khi đã xác nhận đúng Category, Catalog Grid còn tương tác,
  Floating Filter đang bật và dữ liệu đã ổn định. Nếu bất kỳ probe nào không
  đạt (đặc biệt sau khi user chuyển module/màn hình), phải mở lại đầy đủ.
- Sau khi tìm Article để mở Costing/BOM, popup phải được xác nhận bằng exact
  Article Code trong `#lblArticleNameValue`; không chờ cứng khi header đã đúng.
  Probe popup mới tối đa 4 giây, sau đó recycle CDP không activate tab
  Catalog và recovery cuối tối đa 18 giây. Nếu trước khi mở Style đã có popup
  Article (có `ArticleTop`), WFX tái dùng cửa sổ tên `ArticleDetail` và CDP
  hiện tại không thấy document mới (đo trên WFX: probe luôn trượt, driver mới
  thấy ngay), nên recycle ngay đúng một lần, không probe trước.
- Khi automation đang chạy, footer hiện nút `Stop`. Nút chỉ đặt cờ hủy; flow
  dừng ở checkpoint kế tiếp và trả `ACTION_CANCELLED`. Không đóng browser hoặc
  Playwright để ép dừng. Đoạn click/chờ Save phải dùng `cancellation_deferred()`
  để không trả trạng thái hủy khi WFX còn đang ghi dữ liệu.
- Log kỹ thuật không còn đẩy sang WebView (`wfxPushLog`/`pushLog` đã gỡ;
  `PanelApp._push_log` chỉ ghi vào `PanelAPI._log`). `_log` giữ 300 dòng trong
  bộ nhớ, ghi file xoay vòng `DATA_DIR/logs/wfx-panel.log` (2 MB × 3 bản cũ,
  `log_file.py`, ngày giờ tới mili giây, đã `sanitize_log_text`) và buffer theo
  Run ID tối đa `RUN_LOG_LINES` dòng. Dòng của Run ID có dạng
  `[HH:MM:SS.mmm] +1.25s [TAG] nội dung` (`format_run_log_line`). Engine ghi:
  `[RUN] Bắt đầu <method> · <request đã che>` (`request_log_summary`: chỉ in
  giá trị của key whitelist là hằng số/số đếm, key khác chỉ in TÊN), mỗi lần
  bước/trạng thái/bộ đếm progress đổi một dòng `[STEP n/m stage] state a/b`
  (KHÔNG in câu progress vì có số PO/Invoice), và khi hỏng thêm `Lý do:` dòng
  đầu của message, tối đa 6 dòng Playwright `Call log` và `Bước hỏng:` trước
  dòng `Kết thúc`/`Kiểm tra nền cần chú ý` (dòng này mang cả thời gian chạy).
- Nội dung hiển thị cho người dùng phải là tiếng Việt Unicode NFC, dùng nhất
  quán `xóa`, `hủy`, `hóa`. Ưu tiên “bảng điều khiển”, “khay hệ thống” và
  “trình duyệt làm việc”; chỉ giữ tiếng Anh khi đó là tên nghiệp vụ hoặc nhãn
  chính thức trên WFX.

### Quy tắc flow List → thao tác

Mỗi nút trong module là một flow riêng:

1. `List` mở đúng màn danh sách và, nếu cần, bật Floating Filter.
2. `New` mặc định dùng màn List hiện tại. Riêng QA Request, Advance Payment
   Request và Expense Invoice phải click trực tiếp menu `New` tương ứng, không
   yêu cầu mở List trước. `Đổi FOC` tự mở Company Setup nếu context hiện tại đã
   đổi sang module khác, rồi mới mở Miscellaneous Settings.
   `New` chỉ được báo thành công khi thấy đúng trang đích đọc từ chính link menu
   (`.aspx` cuối cùng trong href hoặc `MenuName=`), hoặc khi đã đặt được dropdown
   mặc định của màn New. Một frame đổi document không đủ vì menu WFX cũng tự
   reload sau cú click.
3. `Search` ưu tiên đúng List hiện tại. Nếu List chưa mở hoặc context chưa sẵn
   sàng, automation phải tự click đúng menu List, chờ grid/Floating Filter ổn
   định rồi mới điền điều kiện; người dùng không cần bấm List trước.
4. Trước khi điền, automation phải xác nhận context riêng của module trong cùng
   frame. Không được dùng chỉ `#txtArticle` hoặc `#txtCompanyName`, vì OC/Sample/
   Sale ASN và Buyer/Supplier có selector trùng nhau. Supplier Inv List và
   Expense Inv List là hai trang riêng nhưng chung id ô `#txtSearchSupplier`/
   `#txtSearchCreatedBy`, nên context chỉ được nhận khi frame có grid/titlebar
   và đủ bộ cột filter riêng của đúng module (Supplier cần PO No. và ASN/GRN
   No.; Expense cần Created By và Status) và marker trang không thuộc module
   kia; thiếu thì phải tự mở lại
   đúng List, tuyệt đối không Search hay Cancel trên màn của module kia.
   Đo trên WFX thật (29/10/2026):
   - Supplier Inv: `WFXAPInvoiceList.aspx`, title `Supplier Invoices`,
     `#titlebarAPInvoiceList` + `gridAPInvoiceList`; ô lọc
     `#txtSearchSupplier`, `#txtSearchInvoiceNum`, `#txtPoNumber`, `#txtASNGRN`
     (cột `ASN No.`/`#txtASN` là cột khác); ô dòng có id
     `colInvoiceNo`/`colPoNumber`/`colASNGRN`/`colStatus`.
   - Expense Inv: `WFXExpenseInvoiceList.aspx`, title `Expense Invoices`,
     `#titlebarExpenseInvoiceList` + `gridExpenseInvoiceList`; ô lọc
     `#txtSearchSupplier`, `#txtSearchInvoiceNo`, `#txtSearchCreatedBy`,
     `#txtSearchStatus` trong ô `..._trSearch_td_Col<Cột>` (C hoa).
   Cả hai là bảng ASP.NET cổ điển (dòng `tr.trContent`, pager
   `View a - b of N`), không phải AG Grid, nên Search tự đếm
   (`modules/ap_invoice_grid.py`): chụp chữ ký pager + id dòng trước Enter, chờ
   bảng vẽ lại, 0 dòng → `MODULE_SEARCH_NO_RESULTS`, có dòng → báo số dòng. Chọn
   dòng để Delete/Cancel Supplier Invoice phải bỏ tick mọi dòng khác vì WFX áp
   nút lên mọi dòng đang tick.
   Với AG Grid có Floating Filter, automation phải quét toàn bộ scroll ngang để
   tìm cột dù user đã kéo đổi thứ tự; đồng thời xóa các filter cũ ở cả cột đang
   bị virtualize trước khi điền điều kiện mới. Sau cùng giữ cột đích trong
   viewport để user thấy điều kiện đang áp dụng.
5. Mọi lối vào menu WFX — nút `List`, `New`, Search tự mở List, Buyer/Company —
   dùng chung một hàm mở menu: click đúng node đầu tiên khớp selector, chờ xác
   nhận navigation 5 giây, rồi mở thẳng `href` trong frame `target` nếu click im
   lặng và cache route đó theo xpath cho tới khi login/Division đổi.
6. Search và Đổi FOC không được trả `*_LIST_NOT_OPEN` hay hướng dẫn bấm List.
   Nếu đã tự mở
   nhưng List/search vẫn không sẵn sàng, trả lỗi kỹ thuật cụ thể kèm trạng thái
   tự mở thất bại. `*_LIST_NOT_OPEN` chỉ còn dùng cho các thao tác làm thay đổi
   dữ liệu như New khi người dùng chưa mở đúng List.
   Footer hiện nguyên `message`, nên câu lỗi Search do `_search_failure` dựng
   theo bước hỏng (mở List / thiếu ô / WFX không nhận giá trị / bảng còn tải);
   selector và lỗi Playwright gốc chỉ được ghi vào log. Với AG Grid có Floating
   Filter, thiếu ô lọc phải gợi ý người dùng hiện lại cột đã ẩn. Search xong mà
   AG Grid của chính frame List hiện overlay no-rows ở hai lần đọc cách nhau
   400 ms thì trả `MODULE_SEARCH_NO_RESULTS` (không gửi telemetry); bảng ASP.NET
   cổ điển không có overlay đó nên không được đoán số dòng.
   Đo trên WFX thật (Sale ASN + Sample, 27/10/2026): Floating Filter gửi
   `WFXCommon/GetData` ~1 giây sau lượt gõ và KHÔNG hiện lớp loading nào; ngay
   lúc gửi, AG Grid đã xóa dòng và bật overlay no-rows, còn kết quả thật về sau
   thêm 1–4,7 giây (có lúc hơn 15 giây). Vì vậy cả "hết loading" lẫn "overlay
   rỗng" đều không phải là có kết quả. `_wait_grid_reflects_search` nhận
   `_GridRequests` theo dõi đúng request `GetData` của frame grid: chỉ xong khi
   request đã gửi, đã về hết và bảng đứng yên sau đó; không có request trong
   4 giây nghĩa là WFX không lọc lại. Request còn treo sau 30 giây thì trả
   False và caller KHÔNG được báo `MODULE_SEARCH_NO_RESULTS` (Sample Check File
   dừng ở lỗi chưa xác nhận thay vì đọc bảng). Sample đi đúng luật này — đọc dòng
   cũ là mở nhầm Style. Ô đích
   không bị xóa riêng (gắn `data-wfx-search-target`, `fill` ghi đè), vì mỗi lần
   xóa là một lượt lọc server về xen giữa; khi có ô của CỘT KHÁC vừa bị xóa thì
   chờ lượt tải lại đó vẽ xong rồi mới gõ. Không có kết quả là kết quả bình
   thường: `MODULE_SEARCH_NO_RESULTS` nằm trong `_NON_ACTIONABLE_CODES` của
   `job_history` nên không hiện nút `Báo lỗi`.
7. Flow KHÔNG giành cửa sổ hay tab người dùng đang dùng. Công tắc `Tự chuyển
   sang Chrome` (`prefs.focus_chrome_on_module`) mặc định TẮT; giá trị `true`
   không kèm `focus_chrome_chosen` là mặc định của bản cũ nên coi là tắt.
   `run_engine` đọc lại công tắc mỗi lượt. Mọi module chỉ được đi qua
   `automation/focus.py`: `activate_page(page)` thay cho `bring_to_front()`,
   `open_work_page(context)` thay cho `context.new_page()`. Khi tắt, hai hàm
   này bật `Emulation.setFocusEmulationEnabled` cho đúng tab đó và popup mở
   sau, và mở tab bằng `Target.createTarget background=true`. Đo trên Chrome
   159 (23/12/2026): tab nền hoặc cửa sổ thu nhỏ không có emulation thì
   `visibilityState=hidden`, `requestAnimationFrame` đứng và `locator.click()`
   hết giờ; có emulation thì click/điền/chọn dropdown bình thường, cửa sổ vẫn
   thu nhỏ. Lệnh emulation phải gửi không chờ: trang đang mở alert không trả
   lời và `CDPSession.send` không có timeout. Ngoại lệ duy nhất được gọi
   `bring_to_front()` là hộp thoại WFX đang chờ chính người dùng bấm
   (`tests/test_background_focus.py` canh bằng AST). Khi cả trình duyệt bị
   che/thu nhỏ và chỉ có đúng một tab Costing thì được dùng tab đó; nhiều tab
   thì không đoán.
   Khi công tắc bật, bridge backend vẫn phải được gọi trước; thao tác đưa Chrome
   lên foreground chạy song song và không nằm trên critical path. Poll trạng
   thái grid ở 150 ms, nhưng chỉ chấp nhận Floating Filter sau khi visible/enabled
   ổn định ít nhất 0,5 giây và đúng context để vừa nhanh vừa tránh grid cũ.
8. Mọi flow từ `PanelAPI._run()` chạy trên automation worker duy nhất. Các lời
   gọi `sync_playwright().start()/stop()` trong workflow chỉ là lease; TRONG một
   flow runtime cache một Playwright process và một CDP Browser để các sub-op
   dùng chung. Nhưng NGAY khi flow kết thúc, runtime nhả driver/CDP (không giữ
   attach giữa các flow); Chrome ngoài và phiên đăng nhập vẫn được giữ, flow sau
   tự kết nối lại. Lý do KHÔNG giữ persistent connection giữa các flow: khi CDP
   còn attach, tab người dùng tự mở trong Chrome bị auto-attach
   `waitForDebuggerOnStart` pause ("Debugger paused in another tab") và có thể
   treo Chrome khi đóng tab đó. Việc "dùng lại grid Master đang mở" vẫn chạy vì
   nó tái dùng DOM đang mở trong Chrome, không phụ thuộc Playwright có giữ kết
   nối. Không dùng object Playwright sync từ thread khác.
9. Mọi kết nối Playwright qua CDP phải truyền `no_defaults=True` và tuyệt đối
   KHÔNG gửi `Browser.setDownloadBehavior` với bất kỳ behavior nào, kể cả
   `default`. Lệnh đầu tiên khiến Chromium thay DownloadManagerDelegate của
   profile bằng `DevToolsDownloadManagerDelegate` cho tới khi Chrome thoát;
   delegate này không có `OpenDownload`/`ShowDownloadInShell`/
   `ShouldCompleteDownload`, nên `Mở file`, `Hiện trong thư mục` im lặng và
   cảnh báo download của Chrome biến mất dù file vẫn tải bình thường. Override
   của một phiên CDP tự hết khi phiên đó detach nên không cần "reset".
   Chrome đã từng nhận lệnh này phải được đóng hẳn rồi mở lại mới hết lỗi.
   Chrome phải tự quản lý file theo profile và lưu thẳng vào Windows
   Known Folder Downloads
   (kể cả khi đã redirect/OneDrive), để file thật và Chrome Download history
   cùng một đường dẫn; `Mở file`/`Hiện trong thư
   mục` phải hoạt động cả sau khi runtime nhả CDP. Flow cần dùng file vừa tải phải
   chụp trạng thái bằng `snapshot_downloads()` trước click rồi gọi
   `save_native_download()` để sao chép file native tới đường dẫn nghiệp vụ; không
   dùng `download.save_as()` vì nó kéo download trở lại artifact tạm của Playwright.
10. Các wait dài dùng `_wait()`/`_sleep()` theo lát tối đa 100 ms để đọc cancel;
   không thêm cơ chế terminate/close page từ thread UI.
11. Chỉ tác vụ thật sự chạm Playwright/Chrome mới được bọc `_run()`. Các lời gọi
   HTTP thuần như `sync_reference_data`/`sync_article_library` phải chạy ngoài
   `_run()`: `_run()` giữ `_run_lock` và chiếm automation worker suốt cả timeout
   mạng, nên vòng lặp nền sẽ trả `ACTION_IN_PROGRESS` cho mọi cú bấm của người
   dùng, còn ở lúc khởi động thì auto-login giữ lock khiến chính lượt sync bị bỏ
   qua tới lần poll sau. Chúng cũng không được đẩy dòng nền vào `job_history`,
   vì trần 200 dòng phải dành cho job thật.
   Riêng bundle Reference Sync phải có khóa non-blocking riêng bao phủ toàn bộ
   lần ghi Article + Style + state; lượt manual/background đến sau trả
   `REFERENCE_SYNC_IN_PROGRESS`, không được ghi xen kẽ hai version.

### Giới hạn bộ nhớ

- Chrome automation cũng là trình duyệt làm việc hằng ngày: không ép giới hạn
  renderer, không tắt extension, sync, dịch vụ nền hoặc popup lưu mật khẩu.
  Profile riêng cho phép popup và tải nhiều file từ origin WFX; website khác
  giữ quyền Chrome thông thường. Gỡ cấu hình tắt Password Manager của bản cũ
  đúng một lần, sau đó giữ lựa chọn của người dùng. Trước khi nhả CDP sau mỗi
  flow, runtime yêu cầu GC cho từng page nhưng không reload/đóng tab.
- Ngay khi kết nối CDP, runtime gắn listener dialog ở context để giữ nguyên
  alert/confirm/prompt cho mọi tab và popup mới, kể cả flow chỉ đọc chưa gắn
  handler riêng. Listener chung không tự accept/dismiss hoặc lấy focus (ngoại lệ
  duy nhất của handler theo flow là alert `Login expired`, xem mục phiên). Chỉ
  handler của một thao tác automation cụ thể mới được xử lý xác nhận của nó.
- Chrome/Chromium 150+ trên Windows phải khởi động với
  `--disable-features=LaunchShellExecuteViaExplorer` để tránh hồi quy Chromium
  làm `Mở file` và `Hiện trong thư mục` im lặng không chạy dù download history
  đã trỏ đúng file thật. Cờ này chỉ đổi đường gọi Windows Shell của Chrome,
  không thay download path, sandbox hay các flow automation.
- Reports chỉ dùng một tab report riêng ngoài tab WFX chính. Nếu đúng report
  đang mở và bảng tham số còn sẵn sàng thì phải tái sử dụng DOM hiện tại; khi
  đổi report, điều hướng tab report đó thay vì tạo thêm tab. Probe stale/lỗi
  phải fallback về reload đầy đủ, không được trả thành công từ context cũ.
- Reports tách `ColorCombination Style Wise` (report cũ, một file mỗi style,
  StyleCode mới nhất) và `ColorCombination PO Wise` (report
  `bb9548d2-1fd3-41a6-9f66-e6a424dd9415`). PO Wise chọn PO_No rồi duyệt mọi
  BuyerStyleReference và mọi StyleCode, chọn hết OC Num tự nạp. Thiếu StyleCode
  hoặc OC thì bỏ qua bình thường, không gửi telemetry. File nằm trong thư mục
  con theo PO, tên `PO - StyleRef - StyleCode.xlsx`; không ghi đè file đã có.
- Style Wise và PO Wise không chọn sẵn OC Division/Buyer/Season hay tích sẵn
  PO/Style. Chỉ nút `Lưu tham số` mới ghi bộ lựa chọn theo tài khoản + report;
  chạy tải hoặc chạy lại lỗi không được tự lưu/ghi đè. Bộ tham số tự lưu ở các
  bản cũ không được khôi phục như lựa chọn người dùng đã lưu chủ động.
- WebView2 của panel/bubble dùng tối đa 3 renderer. pywebview 5.x luôn gán
  `CoreWebView2CreationProperties.AdditionalBrowserArguments` nên WebView2 bỏ
  qua biến môi trường `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS`; sửa props sau
  `EdgeChrome.__init__` cũng quá muộn vì chính `__init__` đã gọi
  `EnsureCoreWebView2Async`. Vì vậy `wfx_panel/app/webview2_args.py` thay class
  options trong `webview.platforms.edgechromium` bằng subclass .NET chặn từng
  lần pywebview gán tham số và ghép thêm cờ của app, giữ nguyên cờ pywebview tự
  thêm (`--allow-file-access-from-files`, `--remote-debugging-port`) và gộp danh
  sách `--enable/--disable-features`. `PanelApp.run()` cài patch ngay trước
  `webview.start`; lỗi patch chỉ ghi crash log, không chặn app. App không ghi
  biến môi trường đó nữa (Chrome automation là tiến trình con sẽ kế thừa); nếu
  quản trị viên đã đặt nó từ ngoài thì giá trị đó thay toàn bộ cờ mặc định của
  app. Kiểm chứng bằng command line `msedgewebview2.exe` của bản build.
- Bubble phải có fallback Win32 bắt chuột phải, không chỉ dựa vào sự kiện
  `contextmenu` của WebView. Menu chuột phải là tool-window pywebview riêng
  nhưng chỉ được tạo khi người dùng mở lần đầu, không tạo sẵn lúc startup;
  không dùng `TrackPopupMenu` đồng bộ từ worker/WebView thread vì Windows có thể
  dismiss ngay. Poll loop phải bỏ qua click mở menu, sau đó tự đóng menu khi
  người dùng click ra ngoài. Mọi spinner UI dùng chung chu kỳ 1,25 giây/vòng.
- Tối đa một Playwright driver/CDP connection tồn tại tại một thời điểm và chỉ
  trong lúc một flow đang chạy; runtime nhả driver/CDP ngay khi flow xong (không
  giữ giữa các flow) và phải shutdown khi người dùng thoát. Tại ranh giới
  popup Article (Costing, BOM hoặc File), KHÔNG dựng lại driver/CDP vô điều
  kiện: mỗi `connect_over_cdp` mới re-attach mọi tab và làm Chrome nhấp banner
  "đang bị điều khiển", gây lag. Thay vào đó phải probe popup trên CDP hiện tại
  trước (`_open_article_destination`/`_article_page_for_code`); chỉ khi probe ngắn timeout
  mới `recycle_playwright` đúng một lần rồi thử lại, và không đóng Chrome. Ngoại
  lệ duy nhất: popup Article đã mở từ trước sẽ bị WFX tái dùng (cùng tên
  `ArticleDetail`), driver cũ chắc chắn không thấy trang mới nên recycle ngay. Khi
  driver cũ không thấy popup trong `context.pages`, vẫn phải recycle: không được
  dùng chính danh sách target stale đó để bỏ qua recovery.
  Quy tắc này cũng áp dụng ngay trong flow kết hợp Tìm → Costing/BOM: nếu người
  dùng vừa chọn một dòng sau `MULTIPLE_RESULTS` và WFX tái sử dụng popup Style,
  phải recover popup rồi mở destination, không quay lại Catalog để search lần hai.

Các workflow riêng hiện có:

- Expense Invoice: tải mẫu XLSX 13 cột KHÔNG cần chọn Supplier và không chạm
  Chrome: bấm tải là lưu ngay, kèm dropdown đầy đủ Supplier/Currency/Payment
  Term/Ledger/Brand/Team. Nguồn dropdown theo thứ tự: cache danh sách thật của
  đúng User ID + Division (`expense-options.json` ở data dir) → bộ dữ liệu ban
  đầu đóng gói `assets/templates/Expense-Invoice-options.json` (tạo lại bằng
  `python scripts/seed_expense_options.py` khi đang mở form New) → mẫu không
  dropdown. Cache được làm mới sau mỗi lượt `fill_expense_import` thành công
  bằng `read_expense_options`, chỉ đọc handler dropdown WFX
  (`GetBindDDLData`), không đổi form; lỗi đọc không được làm hỏng lượt điền và
  danh sách không gửi sang UI/lịch sử. Không mousedown `#ddlInvoiceCurrency`
  khi chưa có Supplier (WFX bật hộp "Please select Supplier first"); Currency
  là hợp các `CurrencyCode` của Supplier, Ledger lấy từ handler vì form New
  không có dòng nên không có editor. Dropdown trong Excel chỉ cảnh báo
  (errorStyle warning) để vẫn gõ được Supplier/Ledger mới; WFX đối chiếu
  exact khi điền. UI hiện phần nhập Excel và phần Tra cứu (Search + `Mở Expense
  Inv List`) luôn mở, không gấp. Mỗi
  file một hóa đơn, mỗi dòng một Ledger; thông tin chung trống ở dòng sau kế
  thừa dòng đầu, dữ liệu mâu thuẫn bị từ chối trước khi mở WFX. Local review
  giữ snapshot đã parse bằng mã dùng một lần trong 30 phút; đổi tài khoản hoặc
  Division phải chọn lại file. Điền trên form New trống, không ghi đè draft;
  Invoice Type=General Expense, Sub-Type=ALL OTHER EXPENSES. Phải đối chiếu
  lại header và mọi dòng sau khi điền, không tự Save/Confirm, không dùng native
  Import Expense Invoice. Mẫu nguồn tại
  `wfx_panel/assets/templates/Expense-Invoice.xlsx`; khảo sát và tiến độ nằm
  ở `docs/EXPENSE_INVOICE_SCAN.md`.
  `Export format` yêu cầu đúng một dòng đang chọn trong Expense Inv List,
  mở route `WFXExpenseInvoice.aspx` với `View=1` trong tab đọc riêng (link
  Invoice No. có thể mở BI report nên không dùng để crawl). Xác minh cả ID và
  Invoice No. rồi xuất cùng mẫu import, kiểm tra đọc lại trước khi thay file.
  Sheet `Cost Centers` bổ sung Expense Line/Allocation/Category/Cost Center/
  Percent/Comments, giữ đủ các cấp và nhiều nhóm phân bổ, không mang ID nội bộ
  từ hóa đơn gốc sang New. Mẫu 13 cột cũ vẫn đọc được. Import chọn dropdown
  theo tên thật, kiểm tra IsCostCenterAttached/IsCostCenterMandatory của từng
  Ledger, lưu phân bổ vào bộ nhớ bản New và đối chiếu lại; không gọi API lưu
  hóa đơn hoặc `CostCentreAllocSaveData`. View chỉ đọc không cản tạo New.

- Catalog: Category/folder, Master, Article Code hoặc Article Name; Costing, BOM,
  file đính kèm và Costing file import/export XLSX.
  Tìm theo Article Code đi đường nhanh GetData (xem mục "Đường nhanh tìm theo
  Code" ở cuối file) rồi mới dự phòng bằng state machine DOM; Article Name gõ tự do luôn đi DOM vì server chỉ lọc được theo Code.
- Catalog có workspace `Tạo Style` riêng cho Apparel. User phải quét/chọn một
  node đúng loại Group rồi mới Import form XLSX. Form gồm Type New/Copy, Style
  copy và các trường Style; Style copy có dropdown lấy Article Name từ Article
  List, chỉ nhận `Article Category = Apparel`, và luôn tìm trên WFX bằng
  `ArticleCode/Name` (không tìm Buyer Reference). Copy mặc định chọn CostSheet
  và Copy as Variant; nhiều kết quả phải để user chọn trong app. Mỗi lần chỉ chuẩn bị một
  dòng, đặt Purchase UOM=Pcs, Price Per=Article và Color Definition=Single
  Colors. Toggle `Tự động Save` luôn mặc định off: khi off, app dừng trước Save
  và chỉ sang dòng kế sau khi user xác nhận đã tự kiểm tra/Save trên WFX; khi on,
  automation click đúng Save một lần sau khi điền xong rồi chuyển sang dòng kế.
  Chuẩn bị dòng kế là thao tác riêng. Nếu lỗi của dòng xảy ra trước Save và có
  thể tiếp tục, user được thử lại hoặc bỏ qua dòng đó. Cuối lượt báo số dòng app
  đã bấm Save, số dòng user xác nhận Save và số dòng bỏ qua kèm lý do theo dòng
  Excel. Màn Tạo Style chỉ hiện phần chọn Group/file hoặc phần xử lý từng dòng.
  Trong danh sách, hiển thị thứ tự Style cùng số dòng Excel và chỉ dẫn của bước
  hiện tại. Tổng kết hiện cuối lượt, với lý do bỏ qua trong phần mở rộng. Footer
  dùng cho tác vụ đang chạy và kết quả kiểm tra file lỗi, không lặp bước xử lý
  đã hiện trong danh sách. Dropdown WFX nạp
  khi mở phải được kích hoạt và chờ option khớp trước
  khi kết luận không điền được trường.
  Group dùng picker có tìm kiếm theo tên/đường dẫn thay cho select dài; nút quét
  Group là icon nhỏ nằm cùng hàng. Form Excel có dropdown từ snapshot GitHub/cache
  30 ngày cho Material Type, Buyer, Division, Product Group, Color Card, Size
  Range và Season; Sub-Category phụ thuộc Product Group. Khi snapshot hết hạn,
  app quét read-only form WFX trong Group đã chọn, không Save, lưu local và ghi
  `data/style-options.json` qua GitHub Contents API khi máy quản trị có token.
  Bản phát hành thường chỉ có quyền đọc GitHub Raw, không nhúng token ghi.
  `Tải form Excel` phải hỏi nơi lưu TRƯỚC khi lấy dropdown, vì bước lấy dropdown
  có thể gọi GitHub hoặc chạy nguyên một lượt quét WFX. Lượt quét để lại một form
  New Style điền dở nên phải đóng đúng những popup chính nó mở (so với snapshot
  `context.pages`), kể cả khi lỗi hoặc bị Stop; popup của `prepare_style_row` thì
  giữ nguyên vì đó là kết quả user cần kiểm tra và tự Save.
  Không dùng `expect_page` chờ blocking khi mở New: WFX đặt tên cửa sổ
  `CatalogDetail` nên từ dòng thứ hai trở đi `window.open` tái dùng cửa sổ đang
  mở và Chromium không phát page event, làm mỗi dòng mất trọn timeout. Frame scan
  là nguồn xác nhận và nhận được cả hai trường hợp. Sau khi xác định popup chứa
  form chọn New/Copy, mọi lần tìm editor, đọc dropdown, điền và Save chỉ dùng
  các frame thuộc popup đó, kể cả khi WFX tải lại editor sau Material Type.
- Catalog có workspace `Upload Consumption` (chỉ Apparel): một file Excel vào
  folder CONSUMPTION REQUEST của nhiều Style, tuần tự từng Style
  (`automation/catalog/consumption.py`, `controllers/catalog_consumption.py`,
  `workbooks/consumption.py`). Danh sách lấy theo Mùa hoặc từ form Excel hai cột
  `Style Code`/`Style Name` (điền một cột là đủ; tên khớp nhiều Code thì báo
  dòng, không đoán). Tra tên và đọc form chạy ngoài `_run()`.
  Đo trên WFX thật (23/12/2026, chỉ đọc): `GetData` gọi được từ tab WFX chính,
  lọc kết hợp `lblSeason` + `lnkArticleCode`, trần 100 dòng nên truy vấn đầy
  phải chia nhỏ theo đầu Code. WFX trả các truy vấn cùng phiên lần lượt nên mỗi
  truy vấn chờ tối đa 60 giây (`SS27` có 823 Style, mất khoảng 65 giây). Style chỉ mở được bằng `window.open` từ tab WFX
  (điều hướng trực tiếp trả `ERR_ABORTED`), dùng tên cửa sổ riêng để không đụng
  popup `ArticleDetail` của người dùng, và luôn tự đóng. Vị trí và id folder khác
  nhau giữa các Style nên phải chọn theo tên `CONSUMPTION REQ…`; nhiều folder
  khớp mà không có đúng một `-ALL` thì báo lỗi dòng. Dòng vừa gắn mang
  `ObjectAttachmentID` âm và chỉ nằm trong trang; CHỈ được báo `uploaded` khi
  dòng đúng tên có id dương. File trùng tên thì bỏ qua (`exists`), không ghi đè,
  không bao giờ bấm Delete. WFX nối dữ liệu Save bằng `|`/`~` nên tên file và
  Comment chứa hai ký tự này bị từ chối trước. Save bấm một lần trong
  `cancellation_deferred()`; không thấy phản hồi thì mở lại folder đọc server,
  vẫn không đọc được là `unconfirmed` (chạy lại an toàn nhờ luật trùng tên).
  Một Style lỗi không dừng lượt. Phiên hết hạn vẫn còn menu và `GetData` vẫn trả
  dữ liệu, chỉ mở Style mới hiện alert `Login expired`: chưa Save gì thì tải lại
  tab WFX và trả `NOT_LOGGED_IN` để engine đăng nhập lại; đã bắt đầu Save thì trả
  `CONSUMPTION_SESSION_LOST`, giữ kết quả từng dòng. `start_consumption_upload`
  không được vào `LOGIN_EXPIRED_RETRY_METHODS`. File được chụp lại trước khi
  chạy (`consumption-upload-cache`, xóa sau lượt). Không ghi tên file vào log.
- Costing file chỉ áp dụng cho Apparel và luôn chạy hai phase:
  1. scan live + validate file + dry-run, cache plan bằng opaque token tối đa
     15 phút, chưa ghi WFX;
  2. re-scan/chống stale, apply plan server-side, Save trong
     `cancellation_deferred()` và đọc lại field đã đổi để xác nhận.
- File Costing không được cung cấp selector cho automation. Blank giữ nguyên,
  `__CLEAR__` mới là xóa giá trị, Action trống là UPSERT; chỉ `DELETE` rõ ràng
  mới được chọn đúng row rồi dùng `#imgDelete`.
- Export được phép ở mọi Costing status. Import và Apply chỉ được bật khi
  Costing hiện tại có status chính xác là `Open`; nếu status khác `Open` hoặc
  chưa có Costing, app dừng với `COSTING_NOT_OPEN` và người dùng phải tự
  tạo/mở Costing trong WFX trước.
- Add Article chỉ dùng `#imgAdd` và Material Search: ưu tiên exact Article Code,
  fallback Article Name; 0 kết quả thì skip/báo, nhiều kết quả thì chờ user
  resolve, không tự chọn dòng đầu. Dùng Continue cho item chưa phải cuối và
  Finish cho item cuối.
- Mọi editable field Minutes phải được đặt thành `1`. Save Cost Sheet chỉ dùng
  `//*[@id="titlebarCostSheet"]/tbody/tr/td[3]/span/div[1]`.
- Field Supplier và các editor WFX dùng Select2 có backing
  `select2-hidden-accessible` 1×1: không dùng Playwright `select_option()` vì
  actionability có thể timeout; gán exact option value trên backing select và
  phát native `change` để chạy nguyên onchange/xOnBlur của WFX.
- Một Article có thể chiếm nhiều dòng DOM; dòng tiếp nối hiển thị `>>`.
  Chỉ kế thừa Article khi chính `#lblArticle` của dòng `>>` đang visible; nhãn
  `>>` ẩn trên subtotal/total không phải dòng split.
  Inventory phải kế thừa Article của dòng trước nhưng tạo `item_key` riêng cho
  từng dòng. Planner ưu tiên exact `item_key`; với workbook cũ từng gộp các
  dòng, phải ánh xạ từng field về dòng live thực sự chứa field đó.
- Khi file có cùng Article trên các dòng liền nhau nhiều hơn số dòng live,
  Apply phải click đúng `#imgSplitterForUsage` của dòng Article để tạo đủ dòng
  `>>` trước khi điền field; không Add lại cùng Article cho từng dòng.
- Export phải scan Material Color/Size theo từng Article và nội dung popup
  Dependency Table. Workbook có `Color Mapping`/`Size Mapping`, mỗi dòng theo
  cú pháp `Material => Style 1 | Style 2`; Apply tự đặt `[Table]`, mở đúng
  `#lnkColorDependency`/`#lnkSizeDependency` và tick exact theo từng dòng nguồn.
  Material Color/Size có dropdown từ giá trị item đã scan; option Style nằm
  trong comment ô Mapping.
- Khi Apply gặp Material Color/Size chưa có trong option của đúng Article,
  automation phải mở editor dòng Costing rồi dùng đúng
  `#imgMaterialColorAdd`/`#imgMaterialSizeAdd`. Trong Article Color/Size List,
  giữ card hiện tại, điền Search ở vùng `form/table[3].../tr[2]`, click
  `#btnShow`, chọn exact rồi `#btnAdd`. Nếu card chưa có giá trị thì dùng link
  Search and Add tại `form/table[3].../tr[4]/td[1]/a`; riêng Size được fallback
  sang card `Sample` rồi tìm lại. Sau Add phải click Save tại
  `form/table[1].../td[2]/a`, xác nhận option đã xuất hiện lại trong editor
  Costing, và không xóa/đổi Color Card, Size Card hay mapping đang có.
- Style Name lấy từ `#lblArticleNameValue`, chính xác phần sau dấu `/` trong
  ngoặc. Form có thêm hai cột đỏ chỉ đọc `Cons. Qty. Incl. Waste` và
  `Value in (USD)`; export giá trị live nhưng import không được tạo field đổi
  cho hai cột công thức này.
- `Purchase Officer` bắt buộc không được chờ tới Save mới phát hiện. Workbook
  cung cấp dropdown từ giá trị live; dry-run dừng với
  `COSTING_REQUIRED_FIELD_MISSING` nếu cả file và dòng live vẫn trống.
- Export/Import/Apply phải tái sử dụng đúng Costing đang mở cho cùng style,
  không mở lại destination, không đưa Chrome lên foreground và không reload
  frame sau Save. Workbook có đúng hai sheet: `Hướng dẫn` và `Costing`.
  Khi có nhiều tab/popup Costing, phải ưu tiên target đang hoạt động gần nhất,
  không dùng thứ tự tạo trong `context.pages`. Trước hộp thoại export phải quét
  nhanh Style Code/Style Name/status, hiển thị ngay trong thẻ Costing và dùng
  Style Name đặt tên file. Hộp thoại nhớ thư mục export gần nhất; Settings dùng
  một tùy chọn chung để mở mọi file Excel sau khi tải từ app. Thư mục chứa file
  luôn tự mở sau mọi download/export thành công. Nút `Kiểm tra file` chỉ
  validate XLSX và trả lỗi sheet/ô, không scan WFX hoặc tạo dry-run.
  `Costing` luôn có bộ cột form chuẩn để nhập trực tiếp, chỉ round-trip field
  item `editable=true`. Cuối form có đúng 1 dòng CM Costs, 1 dòng Production
  Costs và 2 dòng Indirect Costs; scan option Article từ editor đúng block,
  Curr. CM/Indirect là USD, dòng trống không Add. Production đặt Minutes=1 ở
  parent và child, rồi Value parent trước Rate child. Không có sheet `Cost Sheet`,
  `Sections`, `_Fields`, `_Meta`; hộp thoại chỉ hỗ trợ `.xlsx`.
- Ba danh sách dùng chung của CM Costs/Production Costs/Indirect Costs chỉ scan
  một lần trong 7 ngày, cache theo User ID + Division. Công tắc `Quét lại danh
  sách chi phí` nằm cùng hàng với `Clear All Dependency`, mặc định off, chỉ ép lần Export/Import
  Costing kế tiếp và tự off sau khi scan + lưu cache thành công. Việc này không
  được bỏ qua scan Color/Size, dependency mapping hoặc field riêng của Style.
- Article Library là danh sách toàn cục bốn cột `Article Code`/`Article Name`/
  `Buyer Reference`/`Article Category`, mặc định phát hành từ
  `Article List.csv` kèm manifest version + SHA-256.
  App tự kiểm tra lúc mở và mỗi giờ, chỉ tải khi version đổi, ghi cache atomic
  tại data dir và tiếp tục dùng bản gần nhất khi offline. User không scan WFX,
  chọn file hoặc cập nhật thủ công. Workflow server tự tạo lại manifest khi CSV
  trên nhánh main đổi. Catalog chỉ gợi ý trong Category đang chọn: Article Code
  theo code, nội dung còn lại theo Article Name ở mọi Category.
  Costing lọc `Textiles/Fabric` + prefix F cho section Fabric và `Trims` +
  prefix T cho section Trim. Excel tạo dropdown theo cặp Code/Name và công thức
  lookup an toàn để Article Name đổi theo Article Code; khi chưa có cache vẫn
  cho nhập tay. Khi người dùng chọn Article Name trong workbook, lúc đọc/import
  app phải đồng bộ ngược Article Code nếu tên chỉ khớp đúng một mã; tên trùng
  nhiều mã phải báo chọn Article Code, không tự đoán. Mọi gợi ý bắt đầu sau 2 ký
  tự, tối đa 20 kết quả. Typeahead không được quét lại cả kho trên từng ký tự:
  chuẩn hóa và khử trùng đúng một lần cho mỗi cặp (Category, field) qua
  `article_library.suggestion_index`, gắn vào chính document trong cache để index
  tự mất hiệu lực khi file cache đổi.
- Catalog nhớ tối đa 8 Style vừa mở (`RESULT_OPENED`, `CATALOG_DESTINATION_OPENED`,
  `CATALOG_FILES_SCANNED`) theo User ID + Category trong
  `stores/catalog_recent.py` (`catalog-recent.json` ở data dir), mới nhất trước,
  gộp Code không phân biệt hoa/thường. Không có User ID thì không ghi. Hàng
  `Gần đây` dưới các nút Costing/BOM/File mở lại Style bằng flow Tìm theo Code.
  Danh sách nhiều Code hiện thêm Buyer Reference/Article Name: đường nhanh lấy từ
  GetData, luồng DOM bù từ Article Library, không ghi đè tên server đã trả. Khi
  danh sách bị cắt ở 20 phải báo tổng số (`total_codes`; `total_capped` khi
  server trả đủ 100 dòng). Mở một dòng bị lỗi thì vẽ lại đúng danh sách cũ và
  giữ đích Costing/BOM/File, không bắt tìm lại.
- Khi user chọn một gợi ý từ Article Name, UI phải lấy
  exact `Article Code` của chính dòng đó, chuyển filter sang Code và tìm bằng
  code; không lọc lại Name khiến user phải chọn Article lần hai.
  Nếu floating filter Code dạng contains vẫn render nhiều code gần giống, exact
  code duy nhất phải được mở trực tiếp.
- Costing tuyệt đối không click `#colBodyType label span`, `#imgDeleteSection`,
  `#imgEditSection` hoặc `#imgCopySection`.
- Nút `Clear All Dependency` nằm dưới nhóm Import Costing, chỉ chạy với tab
  CostSheet `Open`, phải hỏi xác nhận ở UI, click toàn bộ link trùng id
  `#lnkClearDependency` trong đúng frame Costing rồi Save một lần. Không tự chạy
  khi người dùng chỉ Export/Import bình thường.
- OC List: tìm theo OC No. hoặc Style; tìm theo OC No. có tiền tố `PSG-`/
  `PSW-`/`PSK-` phải tự đổi sang PSSG/Woven/Knit trước khi tìm
  (`controllers/oc_division.py`), đổi thất bại thì dừng, không tìm ở Division
  sai; tải form `OC INPUT` một hàng header;
  Upload OC New và Revise OC qua EDI Buyer PO.
- Workspace OC gom nút mở `OC List` và Search trong cùng card; selector OC
  No./Style, ô nhập và nút Tìm nằm trên một hàng gọn. Hai card `Upload OC New`
  và `Revise OC` cân bằng hai cột, chữ/nút không nhỏ hơn phần thao tác chính của
  panel; New giữ cặp tải mẫu/chọn file và Revise giữ cặp mở report/chọn file.
  Hai nút action trong mỗi card xếp dọc để nhãn không tràn ở chiều rộng panel.
- Form OC mới chỉ để user nhập trên sheet visible `OC INPUT`; sheet
  `REFERENCES` phải `veryHidden`, chỉ chứa nguồn dropdown. App phải tự sinh
  workbook tạm chỉ có `Sheet1` với đúng 51 header EDI, không công thức, không
  macro và không phụ thuộc phiên bản Excel. Vẫn đọc được `UPLOAD FORM.xlsx` cũ
  gồm `FORM`/`THONG TIN` để chuyển tiếp, nhưng không phát hành form cũ cho user.
- Mỗi file OC New/Revise chỉ được chứa một Buyer. Trước khi mở WFX phải kiểm tra
  extension/ZIP an toàn, schema/header, số dòng tối đa, ô lỗi công thức, trường
  bắt buộc, ngày, Selling Price, Units, Extra Production, dòng trùng và tự tính
  lại `Total Qty` theo PO/delivery/style. Buyer/Factory trong form là danh sách
  gợi ý có thể nhập thêm để không chặn master data mới; Buyer vẫn phải khớp
  exact trên WFX và Factory được WFX kiểm tra ở Process Package. Với OC New,
  Buyer/Season/Order Type/Currency chỉ bắt buộc ở dòng dữ liệu đầu tiên; dòng
  sau để trống phải kế thừa bốn giá trị này, còn giá trị nhập rõ vẫn được giữ.
  Destination nhận cả tên quốc gia lẫn ref Buyer, phải chuẩn hóa thành Country
  và Market theo bảng mapping trong `oc_workbook.py`. Revise phải giữ đủ định
  danh OC gốc như `DeliveryOCID`.
- Review Upload OC chỉ sống 30 phút và gắn với User ID + Division lúc chọn
  file; quá hạn hoặc đổi tài khoản/Division thì `OC_UPLOAD_REVIEW_EXPIRED`.
  Thư mục `oc-upload-cache` bị bỏ lại quá 1 ngày được dọn ở lượt review sau.
- Sau validate local phải hiện review và chưa được mở EDI: Buyer, Season, số PO
  distinct theo `Summary Buyer Order Ref`, số Style distinct theo `Article`,
  `Sum of Units` và số dòng. Workbook tạm dùng token một lần; chỉ nút `Xác nhận
  Upload` mới chạy EDI, còn Huỷ phải xoá review và không chạm WFX.
- Mỗi lần user chọn workbook, kể cả chọn lại cùng tên/đường dẫn sau khi Huỷ,
  backend phải snapshot lại bytes hiện tại vào thư mục review mới và tính
  SHA-256; không dùng lại workbook đã chuẩn hoá hoặc kết quả review trước. UI
  dùng selection revision để kết quả bất đồng bộ cũ không render đè lần mới.
- Form OC có dropdown Order Type `Confirmed`/`Forecast`/`SMS` và Payment Terms
  theo danh sách WFX chuẩn. Dòng `Units = 0` được bỏ khỏi Sheet1 và review;
  Units âm/không nguyên vẫn là lỗi. Zone trống mặc định `FOB`, Extra Production
  trống mặc định `0`. New và Revise đều phải kiểm tra nghiêm ngặt
  `Buyer Order Date < Raw Material ETA < Buyer Delivery Date = OC Delivery Date`.
- EDI OC phải chọn exact Buyer từ file và package value `1`/
  `StandardSalesOrder`, upload file chuẩn hoá, bấm `Process Package` rồi đọc
  cả `Data Imported`, `Data Validated`, `Mapping Resolved`. Chỉ khi tất cả đều
  Success mới chọn transaction đầu tiên và bấm `Create Transaction`; New đi
  tab `New`, Revise đi tab `Revision`.
- Mỗi lượt upload gửi bản sao tên riêng `OC-New|Revise-<yyyymmdd-hhmmss>.xlsx`
  (`_unique_upload_copy`). Trạng thái và link `Pending` chỉ được lấy từ dòng
  package có đúng tên file đó (`PackageTarget`, `_STATUS_JS` gắn
  `data-wfx-oc-package-row`); WFX không hiện tên file thì chỉ nhận dòng đầu khi
  nó không trùng dòng nào đã có trước Process Package. Không bao giờ click
  `Pending` đầu tiên bất kỳ trên trang. Một `_DialogCollector` sống từ Process
  Package tới khi click Pending (alert tới sau postback), rồi gỡ trước Create
  Transaction vì thao tác đó có handler riêng. Banner thành công chỉ là xác
  nhận Create Transaction khi nó đang hiển thị và không có sẵn trước cú click
  (hoặc đã biến mất rồi hiện lại).
- Chỉ đọc package mới nhất trong Error Resolution. Bất kỳ trạng thái `InProgress`/
  `In Progress` hoặc Fail nào ở Imported/Validated/Mapping đều được coi là lỗi
  ngay, không chờ timeout. Automation click đúng link trạng thái, đọc popup
  `Failed Record` (Mapping Code, Doc No., Mapping Details, InActive), trả chi
  tiết cho UI, giữ popup để chụp ảnh vào Lịch sử và không click Create Transaction.
- `ddlBuyer` và `ddlPackage` của WFX chỉ bind đủ option sau `mousedown`; automation
  phải dispatch sự kiện này, tìm option theo label/title exact và xác nhận lại
  control sau postback trước khi đi tiếp.
- `Create Transaction` là ranh giới không idempotent. Nếu đã click nhưng không
  đọc được xác nhận, trả `OC_TRANSACTION_UNCONFIRMED` và tuyệt đối không retry
  tự động. Lỗi validate file là lỗi người dùng, không gửi telemetry hệ thống.
- Nút mở Revise phải click Reporting & Analytic `0004_0110`, tìm đúng report
  `Upload OC from OC_Sale` node `258`. User tự chọn tham số và Export Excel
  trên report WFX; app không tự động hoá bước download này. App tiếp tục từ
  file người dùng đã sửa và chọn lại ở card Revise OC.
- Workspace OC luôn hiện riêng hai nút `Confirm New` và `Confirm Revision`, kể
  cả khi OC được upload ngoài app. Flow phải đổi page size EDI Buyer PO thành
  100 và xử lý tuần tự từng Style. New chọn selector của Style rồi Confirm;
  Revision kiểm tra từng dòng trong Style: không có WFX Sales Order thì bỏ qua,
  có đúng một option thì chọn option đó không cần khớp PO của dòng, có nhiều
  option thì dừng trước Confirm để user chọn thủ công. Mỗi Style được bấm
  Confirm tối đa hai lượt; sau lượt đầu phải xác nhận vẫn là cùng Style trước
  khi bấm lại. Sau Confirm phải chờ Style biến mất khỏi tab New/Revision và
  bảng ổn định tối đa 180 giây rồi mới chuyển Style tiếp theo. Nếu kết quả chưa
  rõ hoặc quá thời gian, dừng toàn bộ flow và không tự retry.
- Reject All khi WFX chưa mở EDI Buyer PO (không frame nào có `#tabNew` và
  `#tabRevision`) trả `OC_REJECT_ALL_TAB_REQUIRED`, không gửi telemetry. Đã ở
  EDI mà không đọc được tab đang chọn thì vẫn là `OC_REJECT_ALL_NOT_READY`.
- Confirm/Reject: `_CONFIRM_GROUPS_JS` trả `null` khi bảng chưa render, khác
  bảng rỗng; vòng lặp chờ/resolve lại frame (`_read_pending`) chứ không kết luận
  "đã hết". Collector hộp thoại sống suốt click + chờ; alert từ chối (không phải
  câu thành công, hoặc có phủ định như `cannot`/`already`) dừng ngay với
  `OC_FAST_CONFIRM_REFUSED`/`OC_REJECT_ALL_REFUSED`, không bấm lượt hai. Lỗi
  giữa chừng sau khi đã xử lý ít nhất một Style/PO phải trả kết quả giữ nguyên
  `confirmed_styles`/`rejected_rows`.
- Nút `Reject All · tab đang mở` chỉ xử lý tab New hoặc Revision hiện đang được
  chọn trên WFX, không tự chuyển tab. Sau xác nhận ở UI, flow đổi page size thành
  100, chọn đúng dòng/nhóm đầu tiên, click Reject theo
  `//*[@id="sectionEDIBuyerPO"]/tbody/tr/td[2]/span/div[5]/a` đúng một lần rồi
  chờ dòng đó biến mất và bảng ổn định tối đa 180 giây trước khi tiếp tục. Lặp
  tới khi tab hết dữ liệu. Nếu không xác định được tab, kết quả chưa rõ hoặc quá
  thời gian thì dừng; sau khi đã dispatch Reject tuyệt đối không tự retry.
- Sample List: List + Floating Filter, tìm theo Sample Order No./Style/
  Created By, và New Sample Order. Nút `Check File` chạy đúng flow Search trước;
  nếu chỉ có một dòng thì tự click Style Code, quét bốn mục file giống Catalog
  và trả danh sách tải trực tiếp. Nếu có nhiều dòng, panel hiển thị lựa chọn
  Sample; sau khi user chọn, app tiếp tục từ grid đang mở, không tìm lại.
  File thuộc Style nên khi đã thấy MỌI dòng (không dòng bị ảo hóa — tổng từ
  `aria-rowcount` — và dòng nào cũng có Style Code) mà tất cả cùng một Style
  Code (không phân biệt hoa/thường) thì mở luôn, không hỏi chọn. Dòng đọc theo
  thứ tự `row-index`; có nhiều hơn 20 dòng hoặc còn dòng ảo hóa thì trả
  `truncated` và báo thêm điều kiện. Token lựa chọn vẫn còn hiệu lực sau khi mở
  thành công để user `← Chọn Sample khác` không phải tìm lại (mỗi lần vẫn đối
  chiếu row key + Style Code trên grid); chỉ `SAMPLE_RESULT_EXPIRED`, lượt tìm
  mới hoặc reset context mới xóa. Trước cú click Style Code, automation ghi
  `article_popup_reused` nếu đã có popup `ArticleTop`; `scan_catalog_files(...,
  popup_reused=True)` khi đó recycle CDP ngay (giống luật `ArticleDetail` của
  Catalog), nút File của Catalog cũng truyền cờ này. Mục file click không xác
  nhận được phải được nêu trong message (`Chưa đọc được: …`).
  Sample Order No. có tiền tố `PSG-`/`PSW-`/`PSK-` thuộc Division PSSG/Woven/
  Knit: cả Search lẫn Check File gọi `switch_division` trong CÙNG flow trước khi
  tìm (`controllers/sample_division.py`), reset route menu + context Catalog khi
  đã đổi, gộp `current_division` vào kết quả cuối và báo `Đã tự chuyển sang
  Division …`. Đổi không được thì dừng, không tìm ở Division sai;
  `CHROME_CLOSED`/`NOT_LOGGED_IN` giữ nguyên để run engine tự retry.
- Tạo Sample hàng loạt (thẻ `Tạo hàng loạt` trong module Sample Order):
  `workbooks/sample.py` (form 19 cột, kiểm tra tại máy),
  `automation/bulk_sample/` (điền form), `controllers/sample_import.py` (token
  30 phút, Division, chống lưu hai lần). Các dòng cùng Division + Style Code +
  Sample Type là một Sample Order. Không suy Division từ mã Style.
  Đo trên WFX thật (23/12/2026):
  - Form New là `WFXSR.aspx?SampleStage=Sampling&GUID=…`, KHÔNG có `Action=New`;
    Sample đã có thì URL mang `SRMainID=`. `open_sample_new` và flow này dùng
    chung `_open_sample_form`: document mới, có `#txtArticleCode`.
  - Bấm New mở trang tạm `Action=New` khoảng 2 giây (trông y hệt form) rồi mới
    chuyển sang URL thật; không được nhận trang tạm. Đổi Division xong, frame
    `body` đứng ở `wfx_BaseSetting.aspx` 1–3 giây rồi tự mở lại trang vừa dùng,
    nên phải chờ `_wait_division_page_left` trước khi bấm menu. Catalog và GDN
    Search giữ nguyên URL BaseSetting: nhận diện trang chuyển tiếp bằng script
    `window.location.href=…`, không chờ URL đổi.
  - Copy Style có thể không mang theo Product Group/Sub Category (gặp ở KNIT):
    khi đó lấy từ file, `TOP-TEE` của Sample List là `TOP - TEE` trên form; WFX
    đã tự điền thì giữ nguyên. Sample Type có `ChargeableToBuyer = Yes` (ONEILL,
    J.LINDEBERG) bắt buộc Chargeable Price; chỉ lấy từ file, không tự đặt giá và
    không kế thừa dòng trên.
  - Mỗi Sample: `align_division` → mở New → `ExecutionDivisionCode` phải bằng
    `DIVISIONS[key]["folder_id"]`, khác thì `SAMPLE_DIVISION_MISMATCH` và chưa
    điền gì. Tìm Style bằng Buyer Style Ref trong file, rồi trong Article
    Library, rồi chính Style Code; chỉ nhận dòng có Style Code đúng tuyệt đối.
    WFX tìm kiểu chứa chuỗi trên Buyer Style Ref; gõ Style Code trả 0 dòng, và
    một mã có thể trả nhiều Style (`BSJ215` ra ba Style Code).
  - Chỉ dùng menu More → `Copy Style` (`mnuCopyStyleForSWN`). `ArticleID` phải
    bằng StyleID vừa chọn: ID `-1`/`0` mà Save là WFX tạo Style mới.
  - Invoicing Company chỉ có option sau khi đã thêm Sample Type. Cột Qty sinh
    theo Size; Qty và ngày ghi bằng `$(grid).UpdateCell` của WFX.
  Trước khi lưu phải đọc lại toàn bộ form so với file rồi gọi `ValidateSRData`
  của WFX (chỉ kiểm tra, không ghi). `Tự động Save Draft` mặc định tắt mỗi lần
  mở app; bật thì bấm Save Draft đúng một lần trong `cancellation_deferred()` và
  chạy liền tới hết danh sách, dừng ở lỗi đầu tiên. Không bao giờ bấm Confirm.
  Kết quả lưu đọc từ câu trả lời `MethodName=SaveData` của chính form; không đọc
  được thì `SAMPLE_SAVE_UNCONFIRMED`, khóa cả danh sách, không chạy lại.
  Đo bằng một bản nháp thật: WFX trả `[{"SRMainID":"…","errorMsg":""}]` trong
  khoảng 4 giây rồi frame chuyển sang Sample List; bản nháp có Status `Saved` và
  CHƯA có Sample Order No., nên tìm lại theo Style. `Tải form từ Sample cũ` bỏ
  qua bản nháp vì chưa rõ Division và báo số Style bị bỏ qua, không đoán.
  `confirm` của WFX trong lúc điền luôn trả lời Hủy. `prepare_sample_order`
  không được vào `LOGIN_EXPIRED_RETRY_METHODS`. `Tải form từ Sample cũ` lọc
  Sample List rồi đọc chính response `GetData` của trang (tối đa 100 dòng), lấy
  Sample mới nhất của mỗi Style; Sample Type và ngày để trống. Toast chỉ hiện
  khi có Sample cần xử lý hoặc đã xong Sample cuối.
- Sale ASN: List + Floating Filter, tìm theo Invoice No./Buyer Order Ref/OC
  No., New từ Excel, và tải Documents. Workspace có đúng MỘT tầng tab gồm
  `Tạo mới` (mặc định) và `Tra cứu`. Khi import với Buyer exact `ONEILL` (không phân biệt hoa/thường,
  bỏ khoảng trắng hai đầu), mọi lượt Bắt đầu/Tiếp tục phải kiểm tra và chuyển
  Division sang `PSSG` trong cùng flow, trước mọi thao tác mở/refresh form,
  chọn Buyer, thêm PO hay điền dữ liệu, kể cả khi bỏ bước Thêm PO. Đã ở PSSG
  thì không đổi lại; đổi thất bại phải dừng import, giữ mã lỗi phiên/Chrome để
  engine tự retry. Dùng `align_division`, reset cache khi đổi và gộp trạng thái
  Division vào kết quả để panel đồng bộ. Nút mở `Sale ASN List` là icon nằm trên
  thanh trên nên dùng được ở cả hai thẻ. Không được thêm tầng tab thứ hai bên
  trong thẻ Tạo mới. Thẻ `Tạo mới` là một cột dọc Buyer → file → review → chạy.
  Buyer được quét từ `#Cell_Buyer`, cache lại, và dùng listbox gợi ý (không dùng
  `<datalist>`): gõ từ 2 ký tự thì lọc tối đa 20 kết quả; nút dropdown mở toàn bộ
  Buyer đã cache; khớp exact thì hiện dấu ✓ và chưa khớp thì viền cảnh báo ngay
  tại ô. Chọn bước chạy, tiêu chí tìm PO và nút `Mở Sale ASN New trống` nằm
  trong khối gấp `Tùy chọn nâng cao`, mặc định đóng và tự bung khi có bước đang
  bỏ tích. KHÔNG có luồng `Chỉ điền Order Details` 8 cột: form 8 cột, hai nút
  `Xuất form từ WFX`/`Chọn file 8 cột` và các API
  `read/write_sale_asn_order_details_*`, `prepare/start/cancel_sale_asn_order_details`,
  `run_sale_asn_order_details` đã bị gỡ. Chứng từ đã có sẵn PO thì bỏ tích bước
  `Thêm PO`, bấm `Xuất PO đang mở` để lấy form đã điền sẵn PO rồi chạy
  các bước còn lại. Nút đó chạy `scan_sale_asn_order_details` (chỉ đọc grid
  Order Details đang mở) rồi `save_sale_asn_continue_template` (ghi form Excel);
  hai hàm này phải được giữ lại.
  Thẻ `Tạo mới` chỉ hiện đúng phần của giai đoạn hiện tại qua
  `data-stage-view` (`idle`/`review`/`running`/`done`) do `setSaleAsnStageView`
  đặt: từ `review` trở đi, hàng Buyer, nút chọn file và `Tùy chọn nâng cao` thu
  về một dòng ngữ cảnh `Buyer · tên file` kèm nút `Đổi`. Mở lại module phải giữ
  thẻ tiến độ nếu review còn lượt đang dở, hoặc về `idle` khi đã hết review.
  `.sale-asn-inline-status` nằm TRONG khối setup nên chỉ sống ở
  `idle`: nó là hướng dẫn chọn Buyer/file, không phải trạng thái tác vụ (footer
  mới là nơi đó). Không được ghi lại vào nó câu mà thẻ review/kết quả đã in.
  Thông điệp khi lượt chạy dừng đi vào `.sale-asn-review-note` cạnh nút Bắt đầu.
  Thẻ `Tra cứu` gom bộ lọc Search và nút xuất
  Buyer Invoice + Packing List trong cùng một bề mặt, không tách thêm card.
  Trong lúc chạy, panel hiện thẻ tiến độ năm bước theo `SALE_ASN_STAGE_ORDER`;
  `run_sale_asn_create` bắn progress qua callback tùy chọn `progress` và
  `PanelAPI._progress` phải mang `method` của flow đang chạy để
  `wfxHandleBackendProgress` rẽ đúng thẻ, không đè thẻ GDN. Mọi bước chạy theo
  vòng lặp từng dòng (`po`, `order_details`, `style_details`) phải kết thúc
  message bằng `n/m`; UI đọc đúng hậu tố đó để hiện bộ đếm, nên không được đổi
  định dạng này khi thêm bước mới. Khi thêm PO tự động hoặc sau khi user chọn
  dòng, footer phải hiện mã PO đang xử lý trước bộ đếm.
  Lựa chọn bước được nhớ qua `prefs.sale_asn_stages`; `_clean_sale_asn_stages`
  luôn trả về đủ bốn bước khi danh sách rỗng hoặc hỏng, vì lưu trạng thái rỗng
  sẽ khiến user mở app ra mà không chạy được gì. Hộp thoại chọn file nhớ thư mục
  gần nhất qua `prefs.sale_asn_import_dir`.
  Tuyệt đối KHÔNG tự chạy `scan_sale_asn_buyers` khi user mở module: hàm này mở
  hoặc refresh hẳn form Sale ASN New trên Chrome, tức kéo user khỏi tab đang làm.
  Khi kho Buyer còn rỗng, chỉ được làm nút quét nổi bật để user tự bấm. Progress chỉ để hiển
  thị: giá trị trả về của flow vẫn là nguồn sự thật và ghi đè trạng thái dòng
  bước. Vì progress đi bằng `evaluate_js` còn kết quả flow về đường khác, UI
  phải có cờ `saleAsnRunActive` bao quanh đúng từng lời gọi và bỏ qua mọi
  payload ngoài lúc đó; không có cờ thì một payload đến trễ sẽ xóa thẻ kết quả
  và kéo bộ đếm lùi lại. Thẻ kết quả cũ phải bị ẩn trong `resetSaleAsnProgress`
  để lần mở module sau không còn nút handoff trỏ vào Invoice của lượt trước.
  Trạng thái chờ chọn PO và lỗi từng bước phải hiện trong đúng dòng bước
  của thẻ tiến độ, không dùng thẻ pending rời. Vì bước `po` không cho `Bỏ qua`,
  thẻ hành động luôn phải có lối thoát `Bỏ lượt này và chọn file khác`; nếu
  không, người dùng kẹt ở trạng thái chờ chọn PO mà chỉ còn nút Tiếp tục. Khi flow trả
  `SALE_ASN_FORM_COMPLETED`, thẻ kết quả liệt kê cảnh báo Shipping Info và có nút
  chuyển sang thẻ `Tra cứu` với Invoice No. điền sẵn; nút đó không được tự chạy
  xuất báo cáo vì user còn phải Save trên WFX. Ngay khi thẻ kết quả hiện, UI phải
  tự scroll thẻ đó vào viewport của module để user không phải kéo xuống tìm.
  `Chạy từng bước` dừng sau mỗi bước được chọn để user kiểm tra WFX trước khi
  tiếp tục. Khi lỗi hoặc Stop, giữ file review, bước đang dở và vị trí PO.
  Retry phải dùng đúng form của lượt hiện tại; nếu form không còn thì báo rõ.
  Nếu chưa rõ cú Add PO đã ghi nhận hay chưa, kiểm tra dòng trong Order Details
  trước khi đi tiếp, không bấm Add lần nữa. Lỗi phải nêu nguyên nhân cùng bước,
  dòng Excel, PO, Style hoặc trường WFX khi xác định được.
  Form Excel có đúng 21 cột theo thứ tự `Style No`, `PO No`, `Qty`, `Price`, `Carton`,
  `NW`, `GW`, `CBM`, `Container/ Seal no`, `Cargo Ready Date`,
  `HS CODE`, `Goods Description`, `Invoice No`, `Invoice Date`, `Shipping Bill No`, `Shipping Bill Date`,
  `Destination`, `FTY`, `Consignee Address`, `Ship To`, `Shipping Mode`; bỏ
  `SEASON`/cột `DESCRIPTION` cũ. Import vẫn nhận `FOB Price` và `Service Price`
  nếu người dùng tự thêm các tiêu đề đó, và vẫn đọc được form cũ.
  `Container/ Seal no` là dữ liệu text giống Style No. Khi đọc file theo thứ tự,
  điền dòng PO trống bằng giá trị gần nhất phía trên, nếu có. Mỗi giá trị mới
  thay giá trị kế thừa cho các dòng phía dưới. Cả cột có thể để trống.
  Mỗi file chỉ chứa một Invoice No. và một FTY, xử lý PO
  đúng thứ tự dòng. Một PO có thể có nhiều Style. Các dòng ghi đủ PO No. + Style
  No. giống nhau (ví dụ khác màu) phải giữ riêng Qty, Price, FOB Price, Service
  Price, Carton/NW/GW/CBM và ngày của từng dòng khi đọc file.
  Các dòng lặp cặp PO + Style bắt buộc có Qty > 0 để đối chiếu riêng.
  Style No./PO No./FTY bắt buộc, Destination là tùy chọn;
  riêng dòng trống cả Style No. và PO No. nhưng có Qty là dòng tách màu:
  cộng Qty vào PO/Style gần nhất phía trên, không tạo dòng automation mới,
  giữ thông tin khác của dòng cha. Hỗ trợ nhiều dòng màu liên tiếp, bỏ qua
  dòng hoàn toàn trống; Qty vẫn phải là số nguyên không âm và tổng không
  vượt giới hạn số. Dòng Qty chưa có cha đủ PO/Style phải báo lỗi dòng.
  Tổng Qty dùng xuyên suốt tìm PO và Check giá/Qty. Chỉ dòng để trống cả PO và
  Style mới dùng luật cộng Qty; dòng ghi đủ PO/Style luôn giữ giá và Qty riêng.
  Với cặp PO + Style lặp, ưu tiên tìm OC/GDN riêng theo Qty từng dòng. Nếu
  số dòng và từng Qty, kể cả số lần Qty lặp, khớp toàn bộ nhóm còn lại cùng
  Destination, có thể thêm nhóm trong một lượt và lưu binding riêng. Với Qty
  bằng nhau, dùng thứ tự dòng WFX nếu giá, ngày, Container/ Seal no giống nhau
  và các số liệu đóng gói có dữ liệu không mâu thuẫn. Khi chọn thủ công cho
  một dòng, tổng Dispatched Qty đã biết không được vượt Qty Excel. Nếu đọc
  đủ Qty thì tổng phải khớp đúng. Nút `Tìm lại PO` chạy lại tìm kiếm ở đúng
  dòng đang chờ và giữ form cùng các dòng đã thêm. Khi
  không có cách khớp riêng cho dòng hiện tại, được dùng một OC/GDN duy nhất
  có Dispatched Qty bằng tổng của nhiều dòng chưa xử lý cùng PO + Style,
  kể cả khi chúng nằm cách nhau. Chỉ xét tổng theo thứ tự dòng của nhóm.
  Thêm OC/GDN tổng đúng một lần và ghi nhận các dòng ghép trong review.
  Value checkbox popup là `<OrderId>_<rowId>`, một dòng popup gộp nhiều
  shipment line thì nối bằng `|`; phải lấy mọi rowId (`_selection_row_ids`).
  Nếu WFX tách nhóm thành các dòng không chia được theo Qty từng dòng file
  (ví dụ 3 màu → 2 dòng), áp luật một dòng file ↔ nhiều dòng WFX: số liệu tổng
  chỉ ghi vào dòng WFX trên cùng, không báo lỗi ghép dòng.
  Binding giữ qua checkpoint và retry. Trước khi điền Order Details, xác
  nhận identity và tổng Qty trên WFX. Nếu WFX giữ một dòng tổng, cộng các số
  liệu đóng gói và giữ nguyên ô WFX khi giá, ngày hoặc Container/ Seal no
  khác nhau giữa hai dòng. Nếu WFX tách ra, chỉ điền riêng khi xác định được
  đích bằng Qty.
  Shipping Mode chỉ
  bắt buộc và chỉ được đọc ở dòng dữ liệu đầu tiên khi chạy Shipping Info, chỉ
  nhận AIR/SEA/COURIER; các dòng sau không cần điền và không được ghi đè mode đầu;
  HS Code/Goods Description/Qty/Price/Carton/NW/GW/CBM/FOB Price/Service Price/Cargo Ready Date/
  Consignee Address/Ship To được phép trống. Nếu cả file không có Cargo Ready
  Date thì giữ trống và không dùng ngày hiện tại; nếu có ngày ở một dòng thì
  dùng ngày có dữ liệu đầu tiên để điền mọi dòng còn trống. Bước Order Details
  phải điền Cargo Ready Date cho TẤT CẢ dòng WFX, kể cả nhiều dòng cùng PO và
  dòng hậu tố `ADD`/`- ADD` không có dòng riêng trong file. Nếu file ghi ngày
  riêng cho từng PO/Style thì giữ ngày đó; dòng ADD kế thừa ngày của PO gốc,
  dòng khác dùng ngày có dữ liệu đầu tiên. Khi mọi dòng dùng chung một ngày,
  điền ô đầu rồi dùng `Copy Below` (`#imgCopyBelowFFDate1`) và kiểm tra đủ các
  dòng. Nếu nút không có hoặc chưa copy đủ, điền từng ô còn thiếu. Không áp
  dụng copy toàn bảng cho Carton/NW/GW/CBM/FOB Price/Service Price/Container/ Seal no. Ba cột Cargo
  Ready Date/Invoice Date/Shipping Bill Date phải có date validation trong form
  Excel và cho phép để trống. Invoice Date/Shipping Bill Date vẫn kế thừa ngày
  đầu tiên, không có nữa mới dùng ngày hiện tại; Shipping Bill No. trống thì dùng
  Invoice No.
  Automation chọn Buyer, mở Add Order Details và tìm tuần tự theo các tiêu chí
  đang bật trong `prefs.sale_asn_po_search_fields`, thứ tự cố định PO → Style →
  Destination. Mặc định bật đủ ba; dữ liệu hỏng hoặc danh sách rỗng phải quay về
  đủ ba. Destination trống phải tự bỏ qua tiêu chí này cho đúng dòng đó, đồng
  thời không làm thay đổi cặp Country Of Destination/Final Destination mặc định.
  Với J.LINDEBERG, PUMA và TRUEWERK (CORPORATE OFFICE - TRUEWERK), luôn
  kiểm tra cả PO và Style khi tự chọn PO và ghi Order Details dù chỉ có một dòng.
  Vì Search PO của WFX là tìm chứa chuỗi, kết quả phải được lọc lại theo PO No.
  exact trước khi chọn. Kết quả tìm theo Style hoặc Destination cũng xác nhận
  mã PO từ bảng để ghép được nhóm. Nếu đã tìm theo PO và không có PO gốc
  hoặc ADD hợp lệ, có thể dùng mã PO gần giống chứa mã cần tìm, như
  `779A` cho `779`, khi chỉ một tập dòng cùng mã PO khớp Qty. Mã gần giống
  đã có dòng riêng trong file phải dành cho dòng đó. Giữ mã WFX đã chọn
  qua lần tiếp tục để điền Order Details và đối chiếu Shipment Details.
  Với Buyer Ref chỉ gồm số, `PO 19942` trên WFX khớp `19942` trong file ở
  các bước tìm PO, Order Details và Check giá / Qty. Giữ nguyên hậu tố ADD.
  Ô gộp `OC No./Buyer Order Ref.` dạng `PSW-…/PO0003760` phải tách phần
  Buyer Order Ref sau mã OC để lọc exact. Ưu tiên tổ hợp duy nhất chỉ gồm PO
  gốc, ví dụ `475 + 1900 = 2375`. Nếu không có tổ hợp đó, được xét thêm đúng
  hậu tố `ADD`/`- ADD` của cùng PO, ví dụ `1500 + 725 + 150 = 2375`; vẫn phải
  duy nhất và khớp tổng Qty. Không nhận PO gần giống như `PO0003760A`. Nếu file
  có dòng ADD riêng thì dành dòng WFX đó cho đúng dòng file, không cộng vào PO
  gốc. Danh sách chờ chọn phải giữ đúng nhãn ADD, không đổi thành nhãn PO gốc.
  Style từ file là từ khóa gần đúng (ví dụ `M Acel Jacket` phải khớp được
  `JLD-SMOW17905-M ACEL JACKET-MEN` trên WFX), không phải mã exact. Sau mỗi lần
  thêm điều kiện, nếu chỉ còn một dòng thì chọn và add ngay. Riêng ở bước tìm
  theo PO, nếu có đúng hai dòng hợp lệ cùng Style thì dùng Qty để chọn tại bước đó.
  Nếu hai Style khác nhau hoặc Qty chưa xác định được lựa chọn, thử lọc theo
  Style trước khi yêu cầu user chọn, nếu tiêu chí này được bật. Nếu có hơn hai
  dòng hợp lệ và đã bật Style, tìm tiếp theo Style trước khi chọn. Sau bước Style,
  nếu Qty file xác định duy nhất một dòng theo Dispatched Qty thì add dòng đó
  ngay và bỏ qua Destination. Nếu dùng hết tiêu chí mà vẫn còn nhiều dòng thì
  dùng Qty file và Dispatched Qty để tìm một dòng hoặc một tập dòng duy nhất
  có tổng khớp. Khi chỉ có một
  đáp án thì tự select tập đó rồi Add & Continue/OK đúng một lần; tổng của toàn
  bộ kết quả khớp cũng là một đáp án hợp lệ. Nếu đã tìm theo PO mà WFX không
  đọc được Buyer Order Ref, có thể đối chiếu Qty trên các dòng chưa đọc được
  khi không có kết quả PO gốc hoặc ADD hợp lệ. Khi
  thiếu Dispatched Qty, không có tổ hợp khớp hoặc có nhiều tổ hợp cùng khớp,
  phải trả danh sách checkbox vào app. User chọn một hoặc nhiều dòng trong app rồi
  backend xác thực identity từ review token, tự tick đúng checkbox WFX và bấm
  Add & Continue/OK; không bắt user thao tác popup thủ công. Một dòng hợp lệ vẫn
  phải tự add ngay, không hiện checkpoint. Nếu 0 kết quả, báo PO và dòng Excel
  đang vướng, giữ form để user kiểm tra và tìm lại đúng dòng khi bấm thử lại.
  Bộ tiêu chí phải được snapshot vào review
  token để thay đổi Settings giữa lượt không đổi hành vi của lượt đang chạy.
  Trước một lượt tạo mới, nếu
  frame Sale ASN New đang mở — kể
  cả đang trống hoặc đã chọn Buyer — phải reload chính frame `WFXSalesASN.aspx`
  rồi mới chọn Buyer để không dùng datasource PO stale.
  Các PO trước dùng
  `Add & Continue`; ở PO cuối phải giữ checkbox đang chọn và click đúng link
  `OK` bên trong cell action để WFX vừa add PO cuối vừa đóng popup. Không click
  theo tọa độ/viewport: Search, Add và action popup phải hoạt động khi WFX bị
  scroll hoặc Chrome không ở foreground. Mọi lượt Search đều làm popup thay
  document; phần phục hồi nhận "0 kết quả" khi popup mới giữ đúng PO vừa tìm
  trong `#txtOCNo`, không còn loading và rỗng liên tục 1,5 giây, thay vì tìm
  lại tới hết 40 giây rồi báo `SALE_ASN_PO_SEARCH_NOT_READY`. "Rỗng" chỉ được
  nhận khi document đã `complete`, popup không còn request document/xhr/fetch
  đang chạy (còn thì chờ tiếp, không bấm Search lại) và lượt tìm lại lần hai
  cùng bộ tiêu chí vẫn rỗng. Mỗi lần nhận được kết quả của bộ tiêu chí dài hơn
  thì tính lại 40 giây. Menu New gặp alert `Login expired` thì app đóng đúng
  alert đó và trả `NOT_LOGGED_IN` để đăng nhập lại rồi chạy lại cả flow. Ô Order
  Details hết giờ vì WFX vẽ lại bảng thì đánh dấu lại đúng ô, tối đa 3 lượt, kể
  cả ô Cargo Ready Date. Ô chưa có nhãn sửa phải chờ 2 giây rồi mới được kết
  luận `SALE_ASN_FIELD_NOT_EDITABLE`. Bấm Tiếp tục sau một lượt lỗi thì chờ bảng
  Order Details hiện lại tối đa 15 giây.
  Nếu WFX tự đóng popup giữa hai PO,
  automation phải xác nhận các dòng vừa thêm trong Order Details, mở lại Add
  Order Details và tiếp tục đúng dòng kế, không thêm lại dòng đã có. Không click
  cell `td` bao ngoài, và không bấm `Add & Continue` trước `OK` vì thao tác đó
  xóa selection khiến WFX báo `Please select a record`. Sau click `OK`, popup
  có thể đóng/dispose frame ngay; không wait trên frame popup nữa mà resolve lại
  trang Sale ASN chính rồi điền Order Details, map Style gần đúng để điền
  HS Code/Goods Description. Khi file chỉ có một dòng cho PO + Style nhưng
  Order Details có nhiều dòng cùng cặp đó,
  chỉ điền Carton/NW/GW/CBM/FOB Price/Service Price/Container/ Seal no vào dòng khớp trên cùng;
  không phân bổ hoặc nhân bản số sang các dòng phía dưới. Khi file có nhiều
  dòng cùng PO + Style thì mỗi dòng ghi vào các OC đã gắn riêng, không cùng ghi
  đè lên dòng đầu. Cargo Ready Date theo đúng dòng đã gắn nếu có ngày riêng;
  các dòng khác vẫn theo quy tắc ngày chung. Style Details phải map bằng cột Style, không dùng
  Style Description. Trước khi điền HS Code, xóa Goods Description trên toàn
  bộ bảng Style Details của form hiện tại. Chỉ điền lại mô tả có dữ liệu trong
  Excel, sau khi xác nhận HS Code của Style nếu có. Khi nhập HS Code lỗi, báo
  dòng Excel, Style, mã đã nhập và nguyên nhân. Mô tả của Style đó giữ trống.
  Khi WFX có nhiều dòng cùng khớp mạnh một Style (ví dụ các
  biến thể SLIM FIT/CLASSIC FIT), áp dụng cùng dữ liệu Style cho tất cả; chỉ
  dừng ambiguous khi nhiều kết quả chỉ khớp token yếu. Sau đó điền Shipping
  Info với Consignor Address `BILL-ADD - Billing Address` khi Division đang là
  PSSG và `BILL-ADD - PSHK` ở các Division khác,
  Factory theo FTY bằng lựa chọn gần đúng tốt nhất, không phân biệt hoa/thường,
  và bỏ qua mọi option Factory có dấu chấm ở cuối. Không tự điền Notify 1.
  Shipment Mode phải
  điền exact vào `#ddlShipmentMode` trước Port of Loading; Port of Loading phải
  thử điền cả `#Cell_AWBLoadingPort` và `#Cell_BLMotherLoadingPort`; chỉ cần một
  host tồn tại và nhận giá trị là thành công. Consignee Address và Ship To
  lấy option gần đúng tốt nhất duy nhất trong dropdown; không có hoặc đồng hạng
  thì bỏ qua có warning. Shipping Mode sinh Port of Loading/Delivery Terms:
  AIR → `HAN - Hanoi`/`FCA HANOI, VIET NAM`; SEA → `HPH - Haiphong`/
  `FOB HAIPHONG, VIETNAM`; COURIER → `HAN - Hanoi`/`EXW`. Field Shipping Info
  không có option tương ứng được bỏ qua có warning. Destination viết tắt
  (`USA`/`US`/`UK`…, bảng `DESTINATION_COUNTRY_ALIASES`) thử giá trị gốc trước,
  không có option exact mới thử tên quốc gia đầy đủ; Final Destination dùng đúng
  tên Country đã được nhận. Nếu Country Of Destination
  vẫn không khớp, phải giữ nguyên Final Destination
  theo giá trị mặc định ban đầu; không được đổi riêng Final Destination. Luồng
  luôn dừng trước Save để user kiểm tra trên WFX.
  Sau bốn bước tạo, task cuối `Check giá / Qty` tự mở Shipment Details rồi map
  PO No.+Style No. theo PO tách từ Order No. dạng mã hệ thống/PO + Article, so
  sánh Shipping Qty và Price (USD) từng dòng. Khi file không có dòng ADD riêng,
  phải cộng Shipment Details của ADD cùng PO/Style vào PO gốc; khi có dòng
  riêng thì đối chiếu riêng, không tính hai lần. Khi file lặp PO + Style, phải
  giữ kết quả riêng theo từng dòng, trừ nhóm đã được xác nhận dùng một
  OC/GDN tổng. Với nhóm đó, đối chiếu tổng Qty một lần và kiểm Qty theo từng
  giá nếu Shipment Details có đủ dữ liệu. Nếu WFX gộp thành một giá, báo cần
  kiểm tra giá riêng. Các OC đã gắn ở Order
  Details là bằng chứng ưu tiên khi so khớp. Với các dòng đã thêm theo nhóm có
  gắn đích riêng, ưu tiên Shipment Details cùng Qty trước khi xét tổng nhiều
  dòng. Tổng tiền là tổng Qty×Price từng dòng.
  Tổng Qty và Qty×Price file phải được so với Total Quantity, Value In Doc Currency và Net Value In
  Doc Currency ở Summary Total; có nút xuất workbook kết quả và không sửa dữ
  liệu WFX. Dòng trống Price chỉ đối chiếu Qty. Nếu thiếu Price ở bất kỳ dòng nào,
  chỉ đối chiếu Total Quantity trong Summary Total và đánh dấu hai mục tiền là bỏ qua.
  Panel chỉ rộng 440px nên kết quả trong app phải rút gọn: một hàng
  chip `n khớp`/`n lệch`/`Summary ✓|✕`, chỉ dòng `status != "ok"` và các
  Summary lệch hiện sẵn dạng `File → WFX`, dòng khớp nằm trong `<details>`.
  Dòng không so được Qty/Price (`shipment_not_found`, `file_value_missing`,
  `system_value_missing`, `system_price_ambiguous`) chỉ hiện `message`, không in
  cặp giá trị rỗng. Workbook xuất vẫn giữ đầy đủ mọi dòng.
  Nhãn nút `Xuất Invoice + PKL` là cố định; Invoice No. hiện ở đầu thẻ kết quả,
  tuyệt đối không nhét vào nhãn nút vì `.special-primary-button` là
  `white-space: nowrap` nên số invoice dài sẽ tràn khỏi thẻ.
  Luồng Documents chờ đúng request `GetData` như Search module; WFX chưa trả lời
  thì trả `SALE_ASN_REPORT_NOT_READY`, không đọc bảng rỗng thành không có Invoice.
  Luồng Documents nhận Invoice No. đang nhập
  hoặc đúng một dòng đang chọn; xác nhận invoice độc lập với cột Docs rồi quét
  ngang AG Grid để tìm/click Docs theo metadata vì mỗi user có thể kéo cột tới
  vị trí khác nhau; tải lần lượt Packing List và Buyer Invoice qua đúng URL
  `EXCELOPENXML` do Report Viewer vừa mở cung cấp, dùng fetch bất đồng bộ trong
  chính Report Viewer với phiên đang đăng nhập thay vì bấm menu Excel qua
  `window.open` (Chrome có thể chặn im lặng hoặc tạo download trễ/trùng). Trong
  lúc SSRS tạo file, worker phải poll theo lát có checkpoint hủy và log định kỳ;
  không được chặn một `request.get` tới hết timeout ba phút. Sau mỗi lượt tải,
  nhận diện nội dung
  workbook để chặn Packing List bị dùng nhầm làm Buyer Invoice hoặc ngược lại,
  rồi ghép thành một
  workbook giữ nguyên format report nguồn; nếu mỗi report có nhiều sheet thì xếp
  xen kẽ Invoice 1, PKL 1, Invoice 2, PKL 2 cho đến hết, Invoice luôn đứng trước
  PKL. Sau đó mới mở Save As với tên mặc định là Invoice No. thực tế và tự mở
  Explorer, chọn đúng file khi lưu thành công. Sau khi bấm Docs, luôn tự đóng mọi
  popup Docs/report được tạo từ lượt này, kể cả khi download/ghép gặp lỗi, nhưng
  giữ nguyên các Page đã có trước đó. Khi ghép, tăng chiều cao các hàng wrap text
  theo nội dung và độ rộng cột để không cắt dòng trong Excel; riêng No of Pcs,
  Net Wt, Gross Wt, No of Carton và CBM được nới đủ để thấy trọn header/số liệu.
  Các dòng detail có Style + PO
  trong mỗi sheet Invoice/PKL phải cùng chiều cao: tối thiểu 24 pt, tăng đồng
  loạt nếu nội dung wrap cần nhiều chỗ hơn. Tính lại từ nội dung, không lấy
  chiều cao SSRS bất thường làm chuẩn; giữ riêng tiêu đề nhóm hàng và footer.
  Mọi sheet đặt A4, giữ hướng dọc/ngang từ report WFX, fit vừa một trang theo
  chiều ngang và tự phân trang theo chiều dọc. Với Commercial Invoice, gộp
  dọc Net Wt, Gross Wt, No of Carton và CBM khi các dòng liền nhau cùng PO +
  Style lặp lại đủ cả bốn số liệu. Giữ riêng màu, Qty và giữ nguyên phần tổng.
  Chỉ áp dụng cho sheet lấy từ Buyer Invoice và bỏ qua sheet có công thức.
  Với Packing List J.Lindeberg (nhận diện bằng header `JL PO#`), gộp dọc Net Wt,
  Gross Wt, No of Carton và CBM cho các dòng liền nhau có cùng JL PO# + Style No;
  chỉ gộp khi giá trị cột đó giống nhau để không làm mất số liệu. Trước khi gộp,
  trong cùng dải PO liên tục, xếp dòng tách OC có cả bốn số bằng 0 sau nhóm
  cùng Style có duy nhất một bộ số liệu đầy đủ khác 0 và dùng chung bộ số đó.
  Giữ riêng màu và Qty, không đổi bố cục merge ngang, bỏ qua sheet có công thức.
  Với Packing List CORPORATE OFFICE - TRUEWERK, các cặp dòng liền nhau cùng Style
  và PO gốc/PO hậu tố `ADD` hoặc `- ADD` tự gộp dọc Net-Weight, Gross-Weight,
  Qty Cartons và CBM khi mỗi cột chỉ có một giá trị khác 0; app chuyển giá trị đó
  lên ô đầu vùng gộp dù nó nằm ở dòng PO hay dòng `ADD`. Qty/Unit vẫn giữ riêng.
  Nếu cùng một cột có hai số khác 0 hoặc hai dòng bị tách xa nhau thì giữ nguyên
  để không làm mất số liệu/đổi thứ tự Packing List.
  Hai quy tắc gộp đặc biệt phải được khóa theo Buyer exact đọc từ dòng Sale ASN:
  `J.LINDEBERG` (mã `JLD`) và `PUMA` (mã `PUM`) dùng luật PO + Style (PUMA cần đủ hai khóa và bốn
  cột số liệu), `CORPORATE OFFICE - TRUEWERK` (mã `TW`) dùng luật PO + Style + ADD. Buyer khác,
  kể cả BIRDDOGS có report dùng bộ header giống TRUEWERK, phải giữ nguyên từng dòng.
  Nếu file đích cùng tên đang mở/khóa trong Excel, không báo lỗi hoặc bắt tải lại:
  tự lưu sibling kế tiếp theo dạng `Invoice (2).xlsx` và trả đúng tên đã lưu.
  Khi copy sheet giữa hai workbook, phải tạo merged range trước rồi mới phục hồi style từng ô để không mất border/
  khung report do WFX xuất; style của row/column dimension phải được ánh xạ lại
  theo thuộc tính, không được mang nguyên style index từ workbook nguồn sang.
- `GDN`: module riêng cho Cancel GDN/GDI. Tải Site từ Search
  `mnuGDNSearch` (`wfx_StockGDISearch.aspx?Type=GDNList`), bỏ `chk_6`
  (GDI Date) và `chk_8` (GDN Date). Bắt buộc Site và đủ From/To cùng tiền tố,
  From ≤ To. Điền `txtFromGDNNum`, tick `chk_7`, rồi điền `txtToGDNNum`: WFX
  bỏ tick nếu cả hai ô trống và onclick checkbox xóa ô To. Nhận cả route Search
  trực tiếp `wfx_StockGDISearch.aspx?Type=GDNList`. Chọn All của `chkStatus`, đọc lại cả hai đầu
  khoảng rồi mới Search. Quét tất cả trang trước khi hủy; chỉ nhận GDN đúng
  khoảng và GDI trong cùng hàng/nhóm rowspan. Mỗi dòng mở GDNView → Cancel GDN
  → tự OK → `frameStockGDNView`/`txtRemarks=x` → OK; sau đó GDIView → Cancel GDI
  → tự OK → `frameStockGDIView`/`txtRemarks=x` → OK. GDI có thể tự đóng cửa sổ.
  Xác nhận GDN có `clsDeleted`, GDI có Status Cancel/Cancelled; làm mới List
  qua form action với `FromGDNView=1` và giữ Page hiện tại (reload thường giữ
  dữ liệu cũ). Bỏ qua chứng từ đã hủy; GDI dùng chung chỉ hủy sau GDN cuối.
  Chỉ handler gắn riêng cho popup đích được tự xác nhận dialog; không đổi
  listener chung của trình duyệt. Stop chờ đoạn ghi/xác nhận xong rồi dừng,
  báo riêng số GDN/GDI đã xác nhận. Không tự retry khi chưa rõ kết quả ghi.
- `(GDN) Dispatch`: UI phải cảnh báo và bắt user xác nhận GRN nhập kho thành
  phẩm đã hoàn tất ít nhất 15 phút trước khi Submit. Flow nhận một Invoice GRN,
  mở report `BuyerDispatchOrder_Invoice`, điền `Doc No.`, chờ report load thật,
  export Excel Open XML rồi reload/save lại thành XLSX. Sau đó mở EDI Production
  Order, chọn `PackageType=Import` và package
  `DecisionOne_BuyerOrderDispatch`, upload và `Process Package`. Chỉ chọn dòng
  package MỚI của lượt chạy hiện tại có `Transaction Detail=Pending`; nếu dòng
  đầu đang `InProgress` phải bỏ qua và chọn Pending mới nhất theo `Processed ON`.
  `Create Transaction` là ranh giới không idempotent: sau khi click không tự
  retry, phải chờ WFX xác nhận thành công/lỗi; nếu mất xác nhận trả mã
  `GDN_TRANSACTION_UNCONFIRMED` và hướng dẫn kiểm tra WFX để tránh tạo trùng.
  Backend phải stream sáu bước `report`/`download`/`workbook`/`edi`/`package`/
  `transaction` tới UI. Lỗi từ bước Process Package trở đi là checkpoint cần
  kiểm tra EDI, không gợi ý Submit lại; thẻ tiến độ cung cấp hành động read-only
  mở đúng `DecisionOne_BuyerOrderDispatch` mà không tạo transaction.
- Supplier List: đổi Category, mở Master, tìm trong tất cả Category. Cả hai thao
  tác đều tự mở Supplier List khi WFX chưa mở, nên UI không được đánh số bước hay
  bắt người dùng bấm List trước; nút List chỉ là lối tắt và chỉ có một nút chính
  duy nhất trong màn.
- Trong cùng một màn module, không được có hai nút trùng nhãn. Riêng OC, hai nút
  chọn file phải ghi rõ `Chọn file OC mới` và `Chọn file Revise`: chúng đi vào
  hai tab EDI khác nhau và `Create Transaction` không idempotent, nên bấm nhầm
  là tạo sai chứng từ.
- Buyer List: tự mở đúng Buyer List khi cần rồi mở Edit đầu tiên.
- Company Setup: Đổi FOC tự mở đúng List nếu cần, mở Miscellaneous Settings rồi
  mới đổi/lưu nơi áp dụng FOC.
- Mọi flow `List` chỉ trả thành công sau khi WFX đổi page/frame/document thật;
  một cú click menu đơn thuần không được coi là `MODULE_OPENED`. Nếu link WFX
  có `target=body` nhưng click không navigation sau 5 giây, app được phép mở
  chính `href` đã đọc từ menu trong đúng frame `body`, chờ tối đa 12 giây rồi
  mới báo thành công/thất bại và phải log rõ đang ở bước fallback.
  Nếu một module đã phải dùng fallback này, app được cache route trong bộ nhớ
  của đúng phiên để lần sau bỏ qua 5 giây chờ click không phản hồi. Cache chỉ
  nhận URL cùng origin, tự xóa khi login/session/Division thay đổi và phải
  fallback về click bình thường ngay nếu route cache không còn hợp lệ.
- RMPO List: tìm kết hợp theo Supplier và RMPO No. trên đúng grid
  `gridRMPO`, sau đó đưa các dòng về app với Status, Supplier, Order No., Last
  Created và Qty để user chọn. `Kiểm tra PO` click `#colOCNo` của đúng dòng;
  `Sửa PO` click `#colOrderNo`, chờ cửa sổ tải tối đa 3 phút rồi click Revise
  tại `//*[@id="titlebarRMPO"]/tbody/tr/td[2]/span/div[9]`.
  RMPO khác Received hiện `Nhập kho` để chuyển RMPO, Supplier và token lựa chọn
  sang module `(GRN) Nhập kho`. Received và Part Received hiện `Check Received`
  để click `#colRecv`; Part Received hiện đồng thời cả hai nút.
- `(GRN) Nhập kho`: nhận RMPO trực tiếp hoặc từ RMPO List. Nếu nhập trực tiếp,
  phải tra RMPO List và chỉ tiếp tục khi xác định được duy nhất Supplier của đúng
  Order No.; UI có nút `RMPO List` để chuyển sang màn tìm/chọn RMPO trong app.
  Nút này là nút phụ nhỏ cùng hàng với tiêu đề `Nhập kho RMPO`. Nếu user chỉ
  nhập một phần số như `2345`, được dùng Order No. đầy đủ từ kết quả khi và chỉ
  khi RMPO List trả đúng một dòng chứa chuỗi đó; nhiều dòng phải yêu cầu nhập rõ
  hơn. Nếu đã tìm đúng Order No. nhưng chưa đọc được Supplier ở dòng đó, phải
  dừng với `GRN_RMPO_SUPPLIER_NOT_FOUND`, không được đoán hoặc mở GRN. Trước mọi
  luồng nhập kho, Status `Received` phải trả
  `GRN_ALREADY_RECEIVED` và không được mở Sourcing ASN/GRN.
  Khi search, phải nhận diện lớp loading WFX (`blockUI`/progress) và chờ bảng
  RMPO hoặc trạng thái No records ổn định; không báo thiếu `gridRMPO` khi Header
  và Content được WFX render thành hai table độc lập. Luồng nước ngoài mở Sourcing ASN New
  `//*[@id="0005_0105_1200_0010"]/a`, chọn Order Type `RMPO`, Supplier, Add,
  chọn đúng RMPO theo Order No. trong `#sectionRMPOList` rồi Add & Close. Bấm Add
  mà bảng chọn RMPO không mở thì câu lỗi phải nêu đúng bước Add và log ghi tên
  trang `.aspx` đang mở (không ghi query). Đây là
  checkpoint bắt buộc: user tự nhập số lượng/thông tin và Confirm Sourcing ASN;
  app không tự Confirm và chỉ mở GRN sau khi user xác nhận `Tiếp tục làm GRN`.
  GRN Pending mở bằng `//*[@id="0050_0020_0380"]/a`: nước ngoài chọn Receipt
  Type `ASN from Supplier - Against ASN` và Imported; trong nước chọn
  `ASN from Supplier - Against PO` và không chọn Imported. Cả hai chọn From là
  Supplier rồi Search. Site được chọn ngay trong app từ danh sách nhớ theo User
  ID + Division (`stores/grn_sites.py`, `grn-sites.json`); controller chỉ nhận
  Site có trong danh sách đó (khác thì `GRN_SITE_INVALID`, không chạm Chrome).
  Chưa chọn Site thì đọc dropdown `#CellID11` về app (WFX chỉ bind option sau
  `mousedown`, không gom `select.clsCombo` của control khác), lưu lại danh sách
  rồi dừng cho user chọn. Có Site thì chọn Site, BẤM SEARCH LẠI (đổi Site không
  tự tải lại bảng), chờ cả lớp `blockUI`/`UpdateProgress`, poll tới khi có duy
  nhất dòng PO No. đúng RMPO trong `#sectionOrderShipment` (nhiều dòng thì dừng
  ngay) rồi click New tại
  `//*[@id="titlebarGRNPending"]/tbody/tr/td[2]/span/div[1]`. Luồng nước ngoài
  giữ Site trong phiên và chỉ dùng sau checkpoint Sourcing ASN. RMPO List chỉ
  có một kết quả thì app tự chọn dòng đó và chỉ hiện thẻ thao tác.
  Tìm GRN mở `//*[@id="0050_0020_0010"]/a`, nhận Invoice ở `#row_txtDocNum`
  (checkbox `#chk_8` + ô `#txtDocNum`) hoặc RMPO/Order No. ở
  `#row_txtOrderNum` (checkbox `#chk_9` + ô `#txtOrderNum`), luôn bỏ tích Date
  ở dòng `#row_txtFromGRNDate` (checkbox `#chk_6`), Search trong
  `#ctrlRpt > table` (không phụ thuộc số thứ tự dòng). Bảng kết quả có hai hàng
  header; không click link `No.` gọi `ReOrder('GRNNum')`. Phải click link GRN
  của dòng dữ liệu có `onclick="PrintGRN(...)"` và chỉ trả thành công sau khi
  popup/document GRN mới đã thực sự mở.
- Indent List/User Indent: tìm kết hợp theo Supplier, Article, Indent No. và
  Style trên đúng grid `gridMOLList`.
- QA List, Advance PR List và Expense Inv List: List + New; New click trực tiếp
  menu QA Inspection Request New, Advance Payment Request New hoặc Expense
  Invoice New và phải xác nhận navigation, không phụ thuộc màn List hiện tại.
  Advance PR hỗ trợ tìm kết hợp theo Buyer Name, Supplier, Invoice Number và
  Order No. trên `gridAdvancePaymentRequestList`.
- Expense Inv, Supplier Inv và Advance PR đều có nút `In ĐNTT`: nhập exact
  Invoice No. hoặc để trống để dùng đúng một dòng đã chọn trên WFX. Tự mở đúng
  List khi tìm, không in khi số invoice mơ hồ. Khi để trống invoice, ưu tiên
  đúng List đang focus/visible, rồi tương tác chọn dòng gần nhất và dấu highlight
  của WFX; radio còn tick ở tab cũ không được chặn dòng vừa chọn. Probe không
  được activate tab WFX chính trước khi xác định List. Trong List được chọn
  vẫn phải có đúng một dòng; chưa xác định được tab thì yêu cầu chọn lại, không
  đoán theo thứ tự tạo tab. Click BI Print → Payment Request Form, xác nhận TXNID trùng dòng,
  đọc tham số Requester/tỷ giá từ report thật rồi View Report và Export Excel
  bằng luồng download native. Không dùng quy tắc ctl05/ctl07 ngày của Shipment
  cho Payment Request Form. Tham số trong từng module độc lập với Reports;
  TXNID không được sửa từ UI. Mã báo cáo gắn tài khoản/Division và document
  report hiện tại, hết hạn sau 30 phút hoặc khi mở ĐNTT khác.
  Requester có ô nhập sẵn trong cả ba module, đồng bộ hai chiều với các ô tên
  trong phần tham số. Tự lưu theo User ID (không phụ thuộc Division) tại
  `report-parameters.json` / `payment_request.requester`; nhập một lần và giữ
  sau khi mở lại app. Mở report tự điền Requester đã nhớ, đổi tài khoản không
  mang tên cũ sang tài khoản mới.
- Các module generic còn lại thuộc nhóm Finance/Admin theo quyền tài khoản.

### Webhook và quyền riêng tư

- MỖI lượt chạy qua `_run()` gửi ĐÚNG MỘT event kèm log: lỗi reportable là
  `automation_error`, mọi lượt còn lại (thành công, lỗi nghiệp vụ, Stop) là
  `run_log` (`_report_run_log`: method/label/module, `ok`, code, message đã
  redaction, Run ID, thời gian, `failed_stage` khi hỏng, `request_keys` chỉ
  TÊN key, tài khoản, máy, `log_tail`). Chỉ lượt THÀNH CÔNG của
  `SILENT_SUCCESS_RUN_LOG_METHODS` (`maintain_session`) không gửi. Outbox giữ
  tối đa 300 event và khi đầy bỏ `run_log` cũ nhất trước lỗi/báo lỗi.
  Mỗi POST chờ `WEBHOOK_TIMEOUT_S` (20 giây): n8n chỉ trả 200 sau khi ghi
  xong Sheet, chờ ngắn hơn làm app gửi lại event đã ghi và Sheet nhận trùng.
- Lỗi automation gửi `method_label`, `error_title`, `error_detail`,
  `suggestion`, mã kỹ thuật, Run ID và context tài khoản gồm User ID, Company,
  Division. Câu lỗi cho người dùng cố ý bỏ selector/lỗi Playwright gốc, nên lỗi
  TỰ ĐỘNG cũng phải mang đủ chẩn đoán như Báo lỗi một chạm: `log_tail` của đúng
  Run ID qua `redact_log_lines` (`MAX_REPORT_LOG_LINES` = 150 dòng × 500 ký tự), `started_at`,
  `has_screenshot`, bước hỏng `failed_stage`/`failed_step`/`progress_total` và
  `diagnostics` từ `telemetry.diagnostics()` (whitelist trạng thái trình duyệt,
  phiên, Division, máy + 5 job gần nhất; hai loại tin dùng chung hàm này). Bước
  hỏng lấy từ `failed_stage` flow trả về, không có thì từ progress cuối mà
  `AutomationRunEngine` thấy; chỉ nhận định danh `[a-z][a-z0-9_]*`, tuyệt đối
  không gửi câu progress (có số PO/Invoice). Bước hỏng cũng được lưu trong
  `jobs.json` để Báo lỗi một chạm gửi lại được. `PANEL_ERROR` ghi vị trí
  exception (`file.py:dòng in hàm`, không đường dẫn) vào log của Run ID.
- Nếu `result.message`, `module` hoặc `filter_kind` bị trống, telemetry phải suy
  ra mô tả cụ thể từ `method` và metadata request đã whitelist (`module_id`,
  `filter_kind`, `division_key`); không dùng fallback chung chung kiểu
  `Automation không trả về mô tả chi tiết`.
- Background flush phải nhận endpoint đã resolve tại thời điểm lên lịch. Không
  được resolve lại `DEFAULT_WEBHOOK_URL` bên trong thread chạy trễ, vì có thể
  làm payload test bị gửi sang production sau khi monkeypatch/config được hoàn
  nguyên.
- Pytest phải có autouse fixture tắt `DEFAULT_WEBHOOK_URL` và xoá override
  environment. Test giao nhận chỉ được bật endpoint giả; không test nào được
  phép gọi webhook production.
- Mọi URL máy chủ do cấu hình cung cấp (`article_library`, `style_options`,
  `reference_sync`) phải qua kiểm tra scheme HTTPS + có hostname trước khi gọi
  `urlopen`. Read key và admin key nằm trong header nên một cấu hình nhầm
  `http://` đủ để đẩy chúng qua mạng dưới dạng rõ, còn `file://` biến chính hàm
  đọc JSON thành trình đọc file cục bộ.
- Không gửi password, cookie, SessionID, LoginID, URL WFX đầy đủ hoặc nội dung
  tìm kiếm. Mọi mô tả lỗi phải qua `redact_telemetry_text`. URL chỉ được giữ
  tên trang dạng `[URL đã ẩn: WFXSalesASN.aspx]` (đoạn cuối có đuôi `.aspx`,
  `.ashx`…); host, thư mục, query, fragment luôn bỏ, và đoạn cuối không phải
  tên trang (REST path có thể mang mã Style) thì ẩn cả URL. Luật này áp cả
  cho `ws://`/`wss://` (Playwright call log mang GUID phiên DevTools). Node
  n8n phải dùng đúng luật này.
- `notification_text` của n8n tối đa 4.000 ký tự nhưng KHÔNG được cắt từ đầu
  cả tin: phần đầu giữ nguyên, log được thêm từ dòng mới nhất ngược lên tới
  khi hết chỗ, vì lỗi gốc nằm ở các dòng cuối. Đủ log vẫn nằm trong trường
  `log_tail` của output.
- Lỗi nhập liệu/trình tự như thiếu query, chưa mở List, không có kết quả hoặc
  filter không hợp lệ phải nằm trong `NON_REPORTABLE_FAILURES`.
- Mỗi error code có khả năng gửi phải có mô tả và hướng xử lý trong
  `telemetry.ERROR_CODE_INFO`; test phải bảo đảm không còn code reportable bị
  thiếu mapping.
- Code node n8n chuẩn nằm ở `n8n/wfx-app-normalize-code.js`; workflow import
  hoàn chỉnh nằm ở `n8n/wfx-app-webhook.json`. Hai file phải cùng trả
  `notification_text`, `telegram_html`, `notify_telegram`, `sheet_run`,
  `log_rows`, không giữ `raw_payload`, và trường `message` của lỗi automation
  cũng phải là bản đã redaction. Workflow: chuẩn hóa → `sheet_run` vào tab
  Google Sheet `Runs` → `log_rows` (một dòng log một hàng: Run ID, số dòng,
  thời gian, `+giây`, tag, nội dung) vào tab `Logs` → phản hồi 200 → Telegram
  chỉ cho `automation_error`/`user_feedback`. Nhánh Logs đặt cao hơn nhánh phản
  hồi trên canvas: thứ tự thực thi v1 chạy nhánh trên trước, nên app chỉ nhận
  200 khi log đã vào Sheet (Sheet lỗi → 500 → outbox gửi lại). Node Telegram
  1.2 mặc định `parse_mode=HTML`, nên PHẢI dùng `telegram_html` (đã escape
  `& < >`, log trong `<pre>`); gửi `notification_text` thô làm Telegram từ chối
  mọi tin có `<ws preparing>`/`<bước>`. Không escape MarkdownV2 bằng biểu thức.
- Buyer/Supplier chỉ được resolve lại frame cùng PartyType với flow ban đầu.
  Search tất cả Supplier Category phải tiếp tục khi một Category lỗi, báo rõ
  kết quả một phần và đếm tổng trước khi giới hạn danh sách hiển thị.
- Crash log phải sanitize exception/stack trước khi ghi xuống ổ đĩa.
- Báo lỗi cho user phải là MỘT CHẠM: kết quả lỗi có `requires_attention` hiện
  nút `Báo lỗi` ở footer, thẻ lỗi trong `Tất cả tác vụ` cũng có nút này (đã báo
  thì thành `Đã báo`, mỗi Run ID chỉ gửi một lần qua `jobs.json.reported`). User
  không phải nhập mô tả; `report_job(run_id)` tự gửi event `user_feedback`
  `source=one_click` ĐẦY ĐỦ cho người hỗ trợ: method, module/filter, mã lỗi,
  tiêu đề/chi tiết/hướng xử lý từ `ERROR_CODE_INFO`, Run ID, thời gian chạy,
  tài khoản, phiên bản, Windows, trạng thái Chrome/phiên, 5 job gần nhất và tối
  đa 40 dòng log cuối của đúng lần chạy qua `redact_log_lines`. Form Góp ý vẫn
  giữ cho nội dung tự do.
- Lần chạy HỎNG lưu `log_tail` (tối đa 40 dòng đã sanitize) trong `jobs.json`
  để báo được cả sau khi mở lại app; lần chạy thành công không lưu log. Thẻ lịch
  sử hiện tiêu đề + hướng xử lý dễ hiểu, message kỹ thuật chỉ nằm trong tooltip.
- Lỗi automation tự động cùng method + mã + phiên bản + User ID đang chờ trong
  outbox được gộp bằng `repeat_count`/`last_run_id`, không xếp thêm tin. Outbox
  được thử gửi lại lúc khởi động và mỗi giờ trong vòng lặp Article Library.

## Mục tiêu

File này là đặc tả hành vi bắt buộc cho lớp automation Catalog trong
`wfx_panel/automation/catalog/`. Không được coi việc “đã click”, “đã tìm thấy
frame” hoặc “đã thấy input” là thành công nếu trạng thái thật trên UI chưa được
xác nhận.

## Kết luận từ log 1.7.1 lúc 23:01:30

1. `Catalog` và Category `Apparel` đã mở đúng.
2. Lần click `Master` đầu tiên làm frame `left` reload/chuyển trạng thái
   (`FromRefresh=1` thành `FromRefresh=`), nhưng chưa tạo Catalog Grid.
3. Script tiếp tục thử `img` và `li` là sai hướng. Tới lần 4, khi nó lấy lại document
   mới và click lại đúng `span` có `onclick`, `wfxcataloglist` mới được tạo.
4. Sau khi `.ag-root-wrapper` xuất hiện, log ghi:
   `rawRows=0`, `rawButtons=0`, `renderedButtons=0`.
5. Dù chưa có row và chưa có bằng chứng nút `#showfloatingfilter` đã được click,
   script vẫn báo `Code Filter đã sẵn sàng` rồi kết thúc mode `prepare`.

Vì vậy có hai lỗi độc lập:

- **Master:** giữ candidate/document cũ quá lâu và thử cả node không có action đúng.
- **Floating Filter:** chỉ kiểm tra input tồn tại/usable, không kiểm tra grid đã nạp
  dữ liệu và filter thật sự đang hiển thị trong grid mới.

## State machine bắt buộc

```text
HOME
  -> click Catalog
  -> NEW_CATALOG_TREE_FRAME
  -> CATEGORY_CONFIRMED
  -> click exact actionable "Master"
  -> nếu left document reload: reacquire left rồi click lại exact Master
  -> NEW_CATALOG_GRID
  -> GRID_DATA_SETTLED
  -> click #showfloatingfilter nếu Code Filter chưa visible
  -> FILTER_VISIBLE
  -> fill query
  -> FILTER_VALUE_CONFIRMED
  -> FILTER_RESULTS_SETTLED
  -> 0 / 1 / nhiều unique Code
  -> chỉ click Article khi đúng 1 unique Code
```

Không được nhảy state. Mode `prepare` chỉ thành công tại `FILTER_VISIBLE` sau khi
`GRID_DATA_SETTLED`, không phải ngay khi tìm thấy một input ẩn hoặc input thuộc grid cũ.

## Đường nhanh tìm theo Code (GetData)

Đo trên WFX thật (27/10/2026): nút Code của grid chỉ gọi
`window.open('/wfx/wfx_ArticleDetail.aspx?ID=<ArticleID>&GroupID=<CGID>&ArticleSelection=&CatalogType=<CatalogType của URL grid>&CatalogCompany=<sessionStorage.CompanyCode>&ComboCode=<Category>&StyleSheet=wfx_Style', 'ArticleDetail')`,
và grid lấy dữ liệu từ `GET /WFXERPAPI/api/WFXCommon/GetData` (server lọc
`contains` theo `lnkArticleCode`, tối đa 100 dòng). `catalog/quick_find.py` dùng
đúng hai thứ đó: lọc mất ~1 giây thay vì ~3 giây quét Floating Filter + debounce.

- Chỉ áp dụng cho `filter_kind == "code"`, sau khi controller đã chuẩn bị Master
  như cũ (frame grid và GUID chắc chắn có). Không đổi bước prepare.
- `fetch` và `window.open` chạy TRONG frame grid để cookie, GUID và
  `window.opener` y hệt khi người dùng tự click. Không điều hướng, không ghi.
- Kết quả giữ đúng luật DOM: 0 Code → `NO_RESULTS`, không mở; nhiều Code không
  có exact duy nhất → `MULTIPLE_RESULTS` (tối đa 20, kèm Season/CostsheetStatus);
  đúng một exact Code, hoặc đúng một Code, mới mở popup. Gộp Code không phân
  biệt hoa/thường.
- Trả `None` để rơi về state machine DOM khi: không có frame grid sống, thiếu
  GUID/CompanyCode, fetch lỗi/timeout 10 giây/`Status=Fail`, server trả dòng
  nhưng không dòng nào chứa query (điều kiện lọc bị bỏ qua — tuyệt đối không
  kết luận `NO_RESULTS` từ danh sách "mới nhất"), Style có
  `DisableCatalogLink`, ArticleID/CGID/CatalogType/CompanyCode không hợp lệ, hoặc
  `window.open` bị chặn.
- Popup mở bằng đường nhanh vẫn phải xác nhận exact Article Code trong
  `#lblArticleNameValue` trước khi click Costing/BOM; khi probe trượt thì recycle
  CDP, không có bước click lại Style trên grid vì grid chưa được lọc.

## Điều kiện xác nhận

### Mở Master

- Trước khi click Catalog, snapshot document của frame cây (thường tên `left`) và
  Catalog Grid cũ.
- Sau khi click Catalog, nhận diện frame cây mới theo `#ddlCategory`; ưu tiên
  nhưng không phụ thuộc cứng vào tên `left`.
- Nếu sau 3 giây trang trung gian `wfx_BaseSetting.aspx` chưa tạo frame cây, lấy
  `RedirURL` từ link menu, chỉ chấp nhận URL cùng origin và đích
  `WFX_CatalogMain.aspx`, rồi điều hướng frame `body` trực tiếp tới URL đó.
- Chỉ click node có text chuẩn hóa đúng bằng `Master` và có action trực tiếp
  (`onclick`, `a`, `button`, hoặc `role=button`).
- Ưu tiên đúng node `span[onclick]` như log; không click `img` collapse và không click
  container `li` chỉ vì nó chứa text Master.
- Sau mỗi click, chờ tối đa 4–5 giây:
  - nếu grid mới xuất hiện thì sang bước kế tiếp;
  - nếu document `left` đổi thì lấy lại frame/document và click lại đúng Master;
  - nếu không đổi gì thì retry đúng Master, không chuyển sang node cha/con ngẫu nhiên.
- Chỉ log `MASTER_OPENED` khi grid mới, URL chứa `wfxcataloglist`, đã xuất hiện.
- Header và Floating Filter xuất hiện trước datasource không phải là grid ready.
  Nếu center container còn cao 1px, không có row và cũng không có no-rows thật,
  phải tiếp tục chờ. Nếu filter đã nhận value trong trạng thái rỗng giả này,
  clear/refill đúng một lần sau khi datasource bind rồi mới kết luận timeout.

### Grid mới và dữ liệu đã ổn định

Grid hợp lệ phải đồng thời thỏa:

- thuộc frame/document mới so với snapshot trước khi click Catalog;
- URL chứa `wfxcataloglist`;
- có `.ag-root-wrapper`;
- không còn loading overlay hiển thị;
- có ít nhất một row dữ liệu thật, **hoặc** no-rows overlay đang hiển thị ổn định.

Không dùng tổng số node trong DOM làm số kết quả. AG Grid giữ virtual buffer, pinned
column và có thể clone row. Chỉ lấy row cắt với viewport hiện tại rồi deduplicate theo
Code không phân biệt hoa/thường.

### Floating Filter

- Tìm Code Filter bên trong chính `.ag-root-wrapper` đã xác nhận, không quét toàn bộ
  mọi frame rồi lấy input có score cao nhất.
- Không giả định Code/Buyer Reference/Article Name đang ở viewport đầu tiên:
  quét các vị trí scroll ngang của grid vì layout cột được lưu riêng theo user.
- Nếu Code Filter chưa visible, click `#showfloatingfilter` trong cùng grid frame.
- Sau click, resolve lại grid/frame vì Angular có thể thay document.
- Xác nhận `Code Filter Input` visible, enabled và thuộc grid mới.
- Không log thành công nếu `rawRows=0` mà cũng không có no-rows overlay.

### Lọc

- Xóa cả Code Filter và Buyer Reference Filter bằng thao tác tương đương
  Playwright `locator.fill("")`; phải quét ngang để xóa cả filter đang bị
  AG Grid virtualize ngoài viewport.
- Điền query bằng thao tác tương đương `locator.fill(query)`, không chỉ gán `.value`.
- Xác nhận `input.value === query`.
- Chờ debounce và chờ loading kết thúc.
- Chụp trạng thái row TRƯỚC khi gõ. Kết quả trùng hệt trạng thái đó chỉ được
  nhận khi đã thấy grid loading hoặc sau 2,5 giây: row của lần tìm trước có thể
  tình cờ chứa query mới (tìm `PSG` rồi `0000`) và thỏa điều kiện dưới đây
  trước khi server trả lời — đã mở nhầm Style cũ trên WFX thật.
- Với Code: mọi Code đang render phải chứa query.
- Với Buyer Reference: mọi Buyer Reference đang render phải chứa query.
- Đếm `unique Code`, không đếm DOM button.
- `0`: không click.
- `1`: resolve lại button của đúng Code ngay trước click rồi mới click.
- `>=2`: giữ grid mở để người dùng chọn.

## Python tham chiếu đầy đủ

Đây là mã tham chiếu độc lập cho riêng pipeline Catalog. Nó dùng Chrome CDP giống
`login.py`, không chứa mật khẩu cứng. Chrome cần được mở với
`--remote-debugging-port=9222`; nếu chưa có session thì truyền `WFX_USER_ID` và
`WFX_PASSWORD`.

```python
from __future__ import annotations

import argparse
import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any, Callable

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Error as PlaywrightError,
    Frame,
    Page,
    Playwright,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)


HOME_URL = "https://prosports.worldfashionexchange.com/wfx_Home.aspx"
CDP_URL = os.getenv("WFX_CDP_URL", "http://127.0.0.1:9222")
COMPANY_ID = os.getenv("WFX_COMPANY_ID", "psh")
CATALOG_XPATH = '//*[@id="0003_6200"]/a'
TIMEOUT_MS = 20_000


def emit(stage: str, message: str, **data: Any) -> None:
    payload = {
        "time": time.strftime("%H:%M:%S"),
        "stage": stage,
        "message": message,
    }
    if data:
        payload["data"] = data
    print(json.dumps(payload, ensure_ascii=False, default=str), flush=True)


def result(ok: bool, code: str, message: str, **data: Any) -> dict[str, Any]:
    return {"ok": ok, "code": code, "message": message, **data}


def normalize(value: str | None) -> str:
    return " ".join((value or "").split())


def connect(playwright: Playwright) -> tuple[Browser, BrowserContext, Page]:
    browser = playwright.chromium.connect_over_cdp(CDP_URL)
    if not browser.contexts:
        raise RuntimeError("CDP_NO_CONTEXT")
    context = browser.contexts[0]
    context.set_default_timeout(TIMEOUT_MS)
    page = next(
        (p for p in context.pages if "/wfx/default.aspx" in p.url.lower()),
        None,
    )
    page = page or next(
        (p for p in context.pages if "worldfashionexchange.com" in p.url.lower()),
        None,
    )
    page = page or context.new_page()
    page.bring_to_front()
    return browser, context, page


def click(locator: Any) -> None:
    locator.wait_for(state="attached")
    try:
        locator.click(timeout=3_000)
    except PlaywrightTimeoutError:
        locator.evaluate("element => element.click()")


def session_active(page: Page) -> bool:
    try:
        return page.locator(f"xpath={CATALOG_XPATH}").count() > 0
    except PlaywrightError:
        return False


def login_if_needed(page: Page) -> None:
    if session_active(page):
        emit("SESSION", "Dùng lại phiên WFX đang đăng nhập")
        return
    user_id = os.getenv("WFX_USER_ID", "").strip()
    password = os.getenv("WFX_PASSWORD", "")
    if not user_id or not password:
        raise RuntimeError("MISSING_CREDENTIALS")
    page.goto(HOME_URL, wait_until="domcontentloaded")
    page.locator("#txtUserID").fill(user_id)
    page.locator("#txtCompany").fill(COMPANY_ID)
    click(page.locator("#btlLogin[value='Next']"))
    page.locator("#txtPassword").fill(password)
    click(page.locator("#btlLogin[value='Log In']"))
    page.locator(f"xpath={CATALOG_XPATH}").wait_for(state="attached")
    emit("SESSION", "Đăng nhập thành công")


@dataclass
class DocumentSnapshot:
    frame: Frame | None
    url: str
    marker: str


def mark_document(frame: Frame | None, prefix: str) -> DocumentSnapshot:
    marker = f"{prefix}-{time.monotonic_ns()}"
    if frame is None:
        return DocumentSnapshot(None, "", marker)
    try:
        frame.evaluate(
            "(marker) => { window.__wfxAutomationDocumentMarker = marker; }",
            marker,
        )
    except PlaywrightError:
        pass
    return DocumentSnapshot(frame, frame.url, marker)


def document_is_new(frame: Frame, old: DocumentSnapshot | None) -> bool:
    if old is None or old.frame is None:
        return True
    if frame != old.frame:
        return True
    try:
        marker = frame.evaluate("() => window.__wfxAutomationDocumentMarker || ''")
        return marker != old.marker
    except PlaywrightError:
        return True


def current_grid_frame(page: Page) -> Frame | None:
    for frame in page.frames:
        if "wfxcataloglist" not in frame.url.lower():
            continue
        try:
            if frame.locator(".ag-root-wrapper").count() > 0:
                return frame
        except PlaywrightError:
            continue
    return None


def wait_new_left(page: Page, old: DocumentSnapshot, timeout_s: float = 15) -> Frame:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        frame = page.frame(name="left")
        if frame is not None:
            try:
                if (
                    document_is_new(frame, old)
                    and frame.locator("#ddlCategory").count() > 0
                ):
                    emit("LEFT_READY", "Đã nhận frame left mới", url=frame.url)
                    return frame
            except PlaywrightError:
                pass
        page.wait_for_timeout(200)
    raise PlaywrightTimeoutError("CATALOG_LEFT_NOT_FOUND")


def select_category(
    page: Page,
    frame: Frame,
    category_name: str,
    category_value: str,
) -> None:
    selector = frame.locator("#ddlCategory")
    if selector.input_value() != category_value:
        selector.dispatch_event("mousedown")
        selector.locator(f'option[value="{category_value}"]').wait_for(
            state="attached",
            timeout=5_000,
        )
        selector.select_option(value=category_value, timeout=5_000)

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        current = page.frame(name="left")
        try:
            if (
                current is not None
                and current.locator("#ddlCategory").input_value(timeout=500)
                == category_value
            ):
                emit(
                    "CATEGORY_CONFIRMED",
                    f"Đã chọn {category_name}",
                    value=category_value,
                )
                return
        except PlaywrightError:
            pass
        page.wait_for_timeout(200)
    raise PlaywrightTimeoutError("CATEGORY_NOT_CONFIRMED")


def exact_actionable_master(frame: Frame):
    # WFX hiện dùng span text Master có onclick. Chỉ fallback sang action trực tiếp
    # khác; tuyệt đối không click img collapse hoặc li/div container.
    direct = frame.locator(
        'span[onclick], a, button, [role="button"], input[type="button"]'
    ).filter(has_text=re.compile(r"^\s*Master\s*$", re.IGNORECASE))
    for index in range(direct.count()):
        node = direct.nth(index)
        try:
            text = normalize(node.inner_text(timeout=500))
            if text.casefold() == "master":
                return node
        except PlaywrightError:
            continue
    return None


def wait_new_grid(
    page: Page,
    old_grid: DocumentSnapshot,
    timeout_s: float,
) -> Frame | None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for frame in page.frames:
            if "wfxcataloglist" not in frame.url.lower():
                continue
            try:
                if (
                    document_is_new(frame, old_grid)
                    and frame.locator(".ag-root-wrapper").count() > 0
                ):
                    return frame
            except PlaywrightError:
                continue
        page.wait_for_timeout(200)
    return None


def click_master_until_grid(
    page: Page,
    old_grid: DocumentSnapshot,
    timeout_s: float = 50,
) -> Frame:
    deadline = time.monotonic() + timeout_s
    attempt = 0
    last_left_marker = ""

    while time.monotonic() < deadline:
        frame = page.frame(name="left")
        if frame is None:
            page.wait_for_timeout(200)
            continue
        try:
            if frame.locator("#ddlCategory").count() == 0:
                page.wait_for_timeout(200)
                continue
            marker = frame.evaluate(
                """() => {
                    if (!window.__wfxMasterAttemptMarker) {
                        window.__wfxMasterAttemptMarker =
                            'left-' + Date.now() + '-' + Math.random();
                    }
                    return window.__wfxMasterAttemptMarker;
                }"""
            )
            if marker != last_left_marker:
                last_left_marker = marker
                emit("MASTER_FRAME", "Đã resolve document left", url=frame.url)

            master = exact_actionable_master(frame)
            if master is None:
                page.wait_for_timeout(250)
                continue

            attempt += 1
            emit(
                "MASTER_CLICK",
                "Click exact actionable Master",
                attempt=attempt,
                tag=master.evaluate("e => e.tagName"),
                onclick=bool(master.get_attribute("onclick")),
                left_marker=marker,
            )
            master.evaluate("element => element.click()")

            # Click đầu có thể chỉ reload left. Khi đó vòng sau sẽ resolve document
            # mới và click lại đúng Master. Không thử IMG/LI.
            grid = wait_new_grid(
                page,
                old_grid,
                timeout_s=min(4.5, max(0.2, deadline - time.monotonic())),
            )
            if grid is not None:
                emit(
                    "MASTER_OPENED",
                    "Master đã tạo Catalog Grid mới",
                    attempt=attempt,
                    grid_url=grid.url,
                )
                return grid
        except PlaywrightError as exc:
            emit("MASTER_RETRY", "Frame/node đổi trong lúc click", error=str(exc))
        page.wait_for_timeout(250)

    raise PlaywrightTimeoutError("MASTER_CLICK_NO_NAVIGATION")


def visible(locator: Any) -> bool:
    try:
        return locator.count() > 0 and locator.first.is_visible()
    except PlaywrightError:
        return False


def grid_state(grid: Frame) -> dict[str, Any]:
    return grid.locator(".ag-root-wrapper").first.evaluate(
        """root => {
            const shown = element => {
                if (!element || !element.isConnected) return false;
                const style = getComputedStyle(element);
                const rect = element.getBoundingClientRect();
                return style.display !== 'none' &&
                    style.visibility !== 'hidden' &&
                    Number(style.opacity || 1) !== 0 &&
                    rect.width > 0 && rect.height > 0;
            };
            const loadingSelectors = [
                '.ag-overlay-loading-wrapper',
                '.ag-loading',
                '.ag-row-loading'
            ];
            const noRowSelectors = [
                '.ag-overlay-no-rows-wrapper',
                '.ag-overlay-no-rows-center'
            ];
            const loading = loadingSelectors.some(selector =>
                [...root.querySelectorAll(selector)].some(shown)
            );
            const noRows = noRowSelectors.some(selector =>
                [...root.querySelectorAll(selector)].some(shown)
            );
            const rows = [...root.querySelectorAll(
                '.ag-center-cols-container .ag-row[row-index], ' +
                '.ag-center-cols-container [role="row"][row-index]'
            )].filter(row => {
                if (!shown(row)) return false;
                if (row.classList.contains('ag-row-loading') ||
                    row.classList.contains('ag-row-ghost') ||
                    row.getAttribute('aria-hidden') === 'true') return false;
                const viewport = row.closest(
                    '.ag-center-cols-viewport, .ag-body-viewport'
                );
                if (!viewport) return true;
                const r = row.getBoundingClientRect();
                const v = viewport.getBoundingClientRect();
                return r.bottom > v.top + 0.5 && r.top < v.bottom - 0.5;
            });
            return {loading, noRows, renderedRows: rows.length};
        }"""
    )


def wait_grid_settled(grid: Frame, timeout_s: float = 35) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    stable_key = None
    stable_since = 0.0
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        try:
            last = grid_state(grid)
            ready = (
                not last["loading"]
                and (last["renderedRows"] > 0 or last["noRows"])
            )
            key = (
                last["loading"],
                last["noRows"],
                last["renderedRows"],
            )
            if ready and key == stable_key:
                if time.monotonic() - stable_since >= 0.7:
                    emit("GRID_SETTLED", "Grid đã ổn định", **last)
                    return last
            else:
                stable_key = key
                stable_since = time.monotonic()
        except PlaywrightError:
            pass
        grid.wait_for_timeout(200)
    emit("GRID_TIMEOUT", "Grid chưa ổn định", **last)
    raise PlaywrightTimeoutError("CATALOG_DATA_NOT_READY")


def ensure_floating_filter(page: Page, grid: Frame) -> Frame:
    deadline = time.monotonic() + 25
    last_click = 0.0
    while time.monotonic() < deadline:
        try:
            code_input = grid.locator('input[aria-label="Code Filter Input"]')
            if visible(code_input) and code_input.first.is_enabled():
                emit("FILTER_VISIBLE", "Code Filter hiển thị và enabled")
                return grid

            button = grid.locator("#showfloatingfilter")
            if visible(button) and time.monotonic() - last_click >= 2:
                last_click = time.monotonic()
                emit("FILTER_CLICK", "Click Show Floating Filters")
                button.first.click(timeout=3_000)
        except PlaywrightError:
            # Angular có thể thay document sau click. Chỉ nhận lại đúng Catalog Grid.
            candidate = current_grid_frame(page)
            if candidate is not None:
                grid = candidate
        page.wait_for_timeout(200)
    raise PlaywrightTimeoutError("FLOATING_FILTER_NOT_READY")


READ_RESULTS_JS = """(root, filterKind) => {
    const shown = element => {
        if (!element || !element.isConnected) return false;
        const style = getComputedStyle(element);
        const rect = element.getBoundingClientRect();
        return style.display !== 'none' &&
            style.visibility !== 'hidden' &&
            Number(style.opacity || 1) !== 0 &&
            rect.width > 0 && rect.height > 0;
    };
    const rendered = element => {
        if (!shown(element)) return false;
        const row = element.closest('.ag-row, [role="row"]');
        if (!row || row.classList.contains('ag-row-loading') ||
            row.classList.contains('ag-row-ghost') ||
            row.getAttribute('aria-hidden') === 'true') return false;
        const viewport = row.closest(
            '.ag-center-cols-viewport, .ag-body-viewport, ' +
            '.ag-pinned-left-cols-viewport, .ag-pinned-right-cols-viewport'
        );
        if (!viewport) return true;
        const r = row.getBoundingClientRect();
        const v = viewport.getBoundingClientRect();
        return r.bottom > v.top + 0.5 && r.top < v.bottom - 0.5;
    };
    const valueColumn =
        filterKind === 'buyer_reference' ? 'lblBuyerReference' : 'lnkArticleCode';
    const valueNodes = [...root.querySelectorAll(
        `[role="gridcell"][col-id="${valueColumn}"]`
    )].filter(rendered);
    const buttonNodes = [...root.querySelectorAll(
        '[role="gridcell"][col-id="lnkArticleCode"] input[type="button"]'
    )].filter(rendered);
    const values = valueNodes.map(cell => {
        if (valueColumn === 'lnkArticleCode') {
            return (cell.querySelector('input[type="button"]')?.value || '').trim();
        }
        return (cell.textContent || '').trim();
    }).filter(Boolean);
    const codes = buttonNodes.map(button => (button.value || '').trim()).filter(Boolean);
    const unique = values => [...new Map(
        values.map(value => [value.toLocaleLowerCase('vi'), value])
    ).values()];
    return {
        values: unique(values),
        codes: unique(codes),
        rawValueNodes: valueNodes.length,
        rawButtonNodes: buttonNodes.length
    };
}"""


def read_results(grid: Frame, filter_kind: str) -> dict[str, Any]:
    root = grid.locator(".ag-root-wrapper").first
    return root.evaluate(READ_RESULTS_JS, filter_kind)


def filter_catalog(
    grid: Frame,
    filter_kind: str,
    query: str,
) -> dict[str, Any]:
    definitions = {
        "code": ("Code", 'input[aria-label="Code Filter Input"]'),
        "buyer_reference": (
            "Buyer Reference",
            'input[aria-label="Buyer Reference Filter Input"]',
        ),
    }
    if filter_kind not in definitions:
        return result(False, "INVALID_FILTER", f"Filter không hỗ trợ: {filter_kind}")
    label, selector = definitions[filter_kind]

    for field_selector in (
        'input[aria-label="Code Filter Input"]',
        'input[aria-label="Buyer Reference Filter Input"]',
    ):
        field = grid.locator(field_selector)
        if visible(field):
            field.first.fill("")

    field = grid.locator(selector).first
    field.wait_for(state="visible")
    field.fill(query)
    if field.input_value() != query:
        raise RuntimeError("FILTER_VALUE_NOT_CONFIRMED")
    emit("FILTER_FILLED", f"Đã điền {label}", query=query)

    grid.wait_for_timeout(1_000)
    deadline = time.monotonic() + 25
    last: dict[str, Any] = {}
    query_folded = query.casefold()
    while time.monotonic() < deadline:
        state = grid_state(grid)
        last = read_results(grid, filter_kind)
        values = last["values"]
        applied = bool(values) and all(
            query_folded in value.casefold() for value in values
        )
        if not state["loading"] and (applied or state["noRows"]):
            break
        grid.wait_for_timeout(250)
    else:
        emit("FILTER_TIMEOUT", "Kết quả filter chưa ổn định", results=last)
        raise PlaywrightTimeoutError("FILTER_RESULTS_NOT_READY")

    codes = last["codes"]
    emit(
        "FILTER_RESULTS",
        "Đã đọc kết quả đang render",
        unique_count=len(codes),
        codes=codes,
        diagnostics=last,
    )
    if not codes:
        return result(False, "NO_RESULTS", f"Không tìm thấy {label}: {query}", codes=[])
    if len(codes) > 1:
        return result(
            True,
            "MULTIPLE_RESULTS",
            f"Có {len(codes)} kết quả; giữ grid để người dùng chọn.",
            codes=codes,
        )

    target_code = codes[0]
    buttons = grid.locator(
        '[role="gridcell"][col-id="lnkArticleCode"] input[type="button"]'
    )
    for index in range(buttons.count()):
        button = buttons.nth(index)
        try:
            if (
                button.is_visible()
                and normalize(button.input_value(timeout=500)).casefold()
                == target_code.casefold()
            ):
                button.click(timeout=5_000)
                emit("ARTICLE_CLICK", "Đã click unique Code", code=target_code)
                return result(
                    True,
                    "RESULT_OPENED",
                    f"Đã mở style {target_code}.",
                    article_code=target_code,
                    codes=codes,
                )
        except PlaywrightError:
            continue
    return result(False, "RESULT_DETACHED", "Row đổi trước thời điểm click.")


def open_destination(
    context: BrowserContext,
    destination: str,
    old_states: list[tuple[Page, str, str]],
) -> str:
    label, selector = {
        "costsheet": ("Costsheet", "#CostSheet"),
        "bom": ("BOM", "#BOMMaster"),
    }[destination]
    started = time.monotonic()
    deadline = started + 40
    while time.monotonic() < deadline:
        for page in reversed(context.pages):
            top = page.frame(name="ArticleTop")
            if top is None:
                continue
            old = next((item for item in old_states if item[0] is page), None)
            changed = old is None or page.url != old[1] or top.url != old[2]
            if not changed and time.monotonic() - started < 4:
                continue
            target = top.locator(selector)
            try:
                if target.count() > 0:
                    target.wait_for(state="attached", timeout=1_000)
                    page.bring_to_front()
                    target.evaluate("element => element.click()")
                    emit("DESTINATION_OPENED", f"Đã mở {label}")
                    return label
            except PlaywrightError:
                continue
        time.sleep(0.25)
    raise PlaywrightTimeoutError("ARTICLE_DESTINATION_NOT_FOUND")


def run_catalog(
    category_name: str,
    category_value: str,
    filter_kind: str | None = None,
    query: str | None = None,
    destination: str | None = None,
) -> dict[str, Any]:
    with sync_playwright() as playwright:
        _browser, context, page = connect(playwright)
        # Alert nghiệp vụ phải còn hiển thị trên Chrome để người dùng đọc và
        # xác nhận; không auto accept/dismiss mọi dialog.
        page.on(
            "dialog",
            lambda dialog: emit(
                "DIALOG",
                "Chờ người dùng xác nhận",
                text=dialog.message[:120],
            ),
        )
        login_if_needed(page)

        old_left = mark_document(page.frame(name="left"), "old-left")
        old_grid = mark_document(current_grid_frame(page), "old-grid")
        old_article_states = [
            (p, p.url, p.frame(name="ArticleTop").url)
            for p in context.pages
            if p.frame(name="ArticleTop") is not None
        ]

        catalog = page.locator(f"xpath={CATALOG_XPATH}")
        catalog.wait_for(state="attached", timeout=8_000)
        click(catalog)
        emit("CATALOG_CLICK", "Đã click Catalog")

        left = wait_new_left(page, old_left)
        select_category(page, left, category_name, category_value)
        grid = click_master_until_grid(page, old_grid)
        wait_grid_settled(grid)
        grid = ensure_floating_filter(page, grid)

        if not query:
            return result(
                True,
                "CATALOG_PREPARED",
                "Catalog, Master, grid data và Floating Filter đã sẵn sàng.",
            )

        filtered = filter_catalog(grid, filter_kind or "code", query.strip())
        if destination and filtered.get("code") == "RESULT_OPENED":
            label = open_destination(context, destination, old_article_states)
            filtered["destination"] = destination
            filtered["message"] = (
                f"Đã mở style {filtered['article_code']} → {label}."
            )
        return filtered


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--category-name", default="Apparel")
    parser.add_argument("--category-value", default="01")
    parser.add_argument("--filter", choices=["code", "buyer_reference"])
    parser.add_argument("--query")
    parser.add_argument("--destination", choices=["costsheet", "bom"])
    args = parser.parse_args()
    output = run_catalog(
        category_name=args.category_name,
        category_value=args.category_value,
        filter_kind=args.filter,
        query=args.query,
        destination=args.destination,
    )
    print(json.dumps(output, ensure_ascii=False, indent=2))
    raise SystemExit(0 if output["ok"] else 1)


if __name__ == "__main__":
    main()
```

Ví dụ:

```powershell
python wfx_catalog_reference.py
python wfx_catalog_reference.py --filter code --query "ABC123"
python wfx_catalog_reference.py --filter buyer_reference --query "PO-99"
python wfx_catalog_reference.py --filter code --query "ABC123" --destination bom
```

## Yêu cầu log automation Catalog

Mỗi run phải có `runId`. Mỗi event ghi tối thiểu:

- timestamp, version, runId, stage, elapsedMs;
- frame name và URL đã loại query nhạy cảm;
- document generation/marker;
- selector/action đã dùng;
- Master attempt và lý do retry;
- grid loading/noRows/renderedRows;
- filter visible/enabled/value;
- raw node count, rendered node count, unique Code count;
- danh sách unique Code tối đa 20 item;
- error code riêng cho từng state.

Không ghi password, cookie, SessionID, LoginID, IP hoặc toàn bộ URL có query nhạy cảm.

Các error code tối thiểu:

```text
CATALOG_MENU_NOT_FOUND
CATALOG_LEFT_NOT_FOUND
CATEGORY_OPTION_NOT_FOUND
CATEGORY_NOT_CONFIRMED
MASTER_NOT_FOUND
MASTER_CLICK_NO_NAVIGATION
CATALOG_GRID_NOT_FOUND
CATALOG_DATA_NOT_READY
FLOATING_FILTER_NOT_READY
FILTER_VALUE_NOT_CONFIRMED
FILTER_RESULTS_NOT_READY
RESULT_DETACHED
ARTICLE_OPEN_NOT_CONFIRMED
ARTICLE_DESTINATION_NOT_FOUND
```

## Hotkey

Hotkey toàn cục mặc định `Ctrl+Shift+X` do
`wfx_panel/hotkey.py` + thư viện `keyboard` bắt ở cấp hệ điều hành, nên nhận được
kể cả khi focus nằm trong iframe của WFX trên Chrome. Đổi được trong Settings. Giới
hạn: nếu cửa sổ đang focus chạy quyền Administrator cao hơn app thì global hook có
thể không nhận phím — khi đó dùng launcher/tray để mở panel.

## Tiêu chí nghiệm thu

1. Master có thể cần click lại sau frame reload, nhưng không click IMG/LI và không báo
   lỗi trước timeout tổng.
2. Mode prepare không báo thành công khi `rawRows=0`, trừ khi no-rows overlay thật sự
   visible và ổn định.
3. Nếu filter chưa mở, UI/log phải nói đang click `#showfloatingfilter`; chỉ báo xong
   khi input visible + enabled.
4. UI hiển thị 1 Code thì kết quả phải là 1, dù DOM giữ 32 node clone/buffer.
5. Code và Buyer Reference đều fill được và có xác nhận giá trị.
6. Một unique Code tự mở Article; nhiều Code không tự mở.
7. Costsheet/BOM chờ đúng popup `ArticleTop`.
8. `Ctrl+Shift+X` mở/đóng desktop panel ngay cả khi focus đang nằm trong iframe
   của WFX.
9. Sửa code trong `wfx_panel/` (nguồn) và build lại bằng `build-panel.ps1`; không
   chỉnh trực tiếp file trong `dist/`. `python -m pytest` và `ruff check .` phải xanh.
