# Chính sách nguồn dữ liệu

## Thứ tự ưu tiên

1. **Nguồn chính thức của nhà phát hành/nhà thiết kế:** rulebook theo edition, FAQ, errata và trang sản phẩm hỗ trợ.
2. **Nguồn tổ chức chính thức:** quy định giải đấu hoặc ruling của đơn vị được nhà phát hành ủy quyền, chỉ áp dụng trong phạm vi tổ chức đó.
3. **Nguồn tham khảo thứ cấp:** trang hướng dẫn độc lập có dẫn nguồn. Dùng để tìm manh mối hoặc bổ sung diễn giải, không gắn nhãn chính thức.
4. **Nguồn cộng đồng:** forum, bài đăng và cách chơi tại bàn. Chỉ trình bày là ý kiến/house rule có nguồn và bối cảnh.

Khi nguồn mâu thuẫn, ưu tiên đúng edition và expansion trước, sau đó mới áp dụng thứ tự nguồn. Không gộp luật của các phiên bản khác nhau. Phân biệt nội dung rulebook, FAQ/errata, ruling giải đấu và diễn giải cộng đồng trong metadata lẫn câu trả lời.

## Provenance và quyền sử dụng

Mỗi tài liệu cần lưu URL nguồn, tên nguồn, ngày thu thập, game, edition/expansion nếu biết, loại tài liệu, ngôn ngữ và cấp nguồn. Citation của chatbot phải trỏ về nguồn gốc; lưu bản tải xuống không thay thế citation.

Trước khi đưa nội dung vào bản phát hành công khai, xác minh quyền truy cập, lưu trữ, trích đoạn và phân phối của từng nguồn theo điều khoản/giấy phép áp dụng hoặc sự cho phép nhận được. Nếu chưa xác minh, đánh dấu `rights_status: pending_review`, giới hạn corpus ở môi trường nội bộ và ưu tiên thay bằng tài liệu chính thức có điều kiện sử dụng phù hợp. Chính sách này là cổng kiểm duyệt nội bộ, không phải kết luận pháp lý.

## Áp dụng cho corpus hiện tại

`data/processed/manifest.jsonl` hiện trỏ 571 tài liệu hoạt động tới `www.ultraboardgames.com`, một nguồn tham khảo thứ cấp trong phân loại của dự án. Không xem các nhãn `base_rules` hay `faq_errata` là bằng chứng cho tính chính thức của nhà xuất bản. Corpus cần được bổ sung/đối chiếu với nguồn chính thức trước khi MVP đưa ra câu trả lời với thẩm quyền cao.

Đồ án hiện được giới hạn ở prototype học thuật, thử nghiệm nội bộ và demo lớp học. Corpus được gắn `rights_status: pending_review`, giữ citation nguồn, và không phát hành lại kho tài liệu thô như sản phẩm công khai. Trạng thái này ghi nhận chưa kiểm tra quyền; nó không khẳng định đã có sự cho phép.
