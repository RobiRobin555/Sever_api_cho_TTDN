# 📝 PDF Digital Signature API

API dịch vụ ký số PDF (PDF Digital Signature) được xây dựng bằng **FastAPI** và **pyHanko**, hỗ trợ:
- ✍️ Ký số file PDF với certificate (P12/PFX)
- 🖼️ Stamp ảnh chữ ký vào PDF
- ✅ Xác thực chữ ký số trên file PDF
- 🔑 Trích xuất thông tin chi tiết người ký và public key

---

## 🚀 Tính năng chính

### 1. Ký số PDF (`POST /sign-pdf/`)
- **Nhúng chữ ký số** vào file PDF sử dụng certificate (P12/PFX)
- **Stamp ảnh chữ ký** tùy chỉnh (PNG/JPG) vào vị trí xác định
- Hỗ trợ **tùy chỉnh vị trí** (x, y) và **kích thước** (width, height) của chữ ký
- Sử dụng **StaticStampStyle** để hiển thị chỉ ảnh (không có text mặc định)
- Tự động validate file đầu ra để đảm bảo chữ ký được nhúng thành công

**Input:**
- `pdf_file`: File PDF gốc cần ký
- `image_file`: Ảnh chữ ký (PNG/JPG)
- `cert_file`: Certificate file (P12/PFX)
- `password`: Mật khẩu của file P12
- `page_number`: Trang cần ký (mặc định: 1)
- `x_coord`, `y_coord`: Tọa độ vị trí chữ ký
- `width`, `height`: Kích thước vùng chữ ký

**Output:**
- File PDF đã ký (download)

### 2. Xác thực chữ ký PDF (`POST /verify-pdf/`)
- **Xác thực tính toàn vẹn** của file PDF
- **Trích xuất thông tin chi tiết** về người ký từ certificate:
  - 👤 Tên người ký, tổ chức, email
  - 📅 Thời gian ký
  - 📆 Thời hạn hiệu lực certificate
  - 🏛️ Đơn vị cấp certificate
  - 🔢 Serial number
- **Trích xuất Public Key** từ certificate:
  - Public key PEM format
  - Algorithm (RSA/EC/DSA)
  - Key size (bits)
- Hỗ trợ **nhiều chữ ký** trên cùng một file PDF
- Kiểm tra **trạng thái**: VALID / INVALID / TAMPERED / UNSIGNED

**Input:**
- `pdf_file`: File PDF cần xác thực

**Output (JSON):**
```json
{
  "filename": "signed_output.pdf",
  "total_pages": 1,
  "signature_count": 1,
  "status": "VALID",
  "status_message": "✅ Chữ ký số hợp lệ. Tài liệu chưa bị thay đổi.",
  "signatures": [
    {
      "signature_index": 1,
      "signer_name": "Nguyen Van A",
      "organization": "Cong Ty ABC",
      "email": "nguyenvana@example.com",
      "country": "VN",
      "serial_number": "202396382089281292157702657941576608139318713836",
      "issuer": "CA Authority",
      "signing_time": "2026-01-26 06:22:26 UTC",
      "cert_valid_from": "2026-01-12 07:54:00 UTC",
      "cert_valid_to": "2027-01-12 07:54:00 UTC",
      "public_key_pem": "-----BEGIN PUBLIC KEY-----\n...",
      "public_key_algorithm": "RSA",
      "public_key_size": 2048,
      "is_intact": true,
      "is_valid": true,
      "validation_summary": "Deep parse mode"
    }
  ]
}
```

---

## 🛠️ Công nghệ sử dụng

- **FastAPI**: Web framework hiệu năng cao
- **pyHanko**: Thư viện ký số PDF chuẩn công nghiệp
- **asn1crypto**: Parse certificate và PKCS7
- **Pillow**: Xử lý ảnh chữ ký
- **ReportLab**: Chuyển ảnh sang PDF
- **Docker**: Containerization
- **Uvicorn**: ASGI server

---

## 📦 Cài đặt và Chạy

### Yêu cầu
- Docker & Docker Compose
- Python 3.9+ (nếu chạy local)

### Chạy với Docker (Khuyến nghị)

1. **Build và chạy container:**
```bash
docker-compose up -d --build
```

2. **Kiểm tra logs:**
```bash
docker logs odoo_pdf_signer
```

3. **API sẽ chạy tại:** `http://localhost:8000`

4. **Dừng service:**
```bash
docker-compose down
```

### Chạy Local (không dùng Docker)

1. **Cài đặt dependencies:**
```bash
pip install -r requirements.txt
```

2. **Chạy server:**
```bash
python main.py
# hoặc
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

3. **API sẽ chạy tại:** `http://localhost:8000`

---

## 📚 API Documentation

Sau khi chạy server, truy cập:
- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`

---

## 🧪 Testing

### 1. Tạo certificate test
```bash
python create_cert.py
```
Script này sẽ tạo file `user_key.p12` với mật khẩu `123456` để test.

### 2. Chạy test suite
```bash
# Test đầy đủ (ký + verify)
python test_api.py

# Test chỉ verify với public key
python test_pubkey.py
```

### 3. Test thủ công với curl

**Ký PDF:**
```bash
curl -X POST "http://localhost:8000/sign-pdf/" \
  -F "pdf_file=@test_data/hop_dong_mau.pdf" \
  -F "image_file=@test_data/chu_ky.png" \
  -F "cert_file=@test_data/user_key.p12" \
  -F "password=123456" \
  -F "page_number=1" \
  -F "x_coord=100" \
  -F "y_coord=500" \
  -F "width=150" \
  -F "height=60" \
  --output signed_output.pdf
```

**Xác thực PDF:**
```bash
curl -X POST "http://localhost:8000/verify-pdf/" \
  -F "pdf_file=@signed_output.pdf"
```

---

## 📁 Cấu trúc Project

```
TTDN/
├── main.py                      # API chính (FastAPI)
├── create_cert.py               # Script tạo certificate test
├── test_api.py                  # Test suite đầy đủ
├── test_pubkey.py               # Test riêng public key extraction
├── requirements.txt             # Python dependencies
├── Dockerfile                   # Docker image config
├── docker-compose.yaml          # Docker Compose config
├── temp_files/                  # Thư mục temp (trong container)
├── temp_files_host/             # Thư mục temp (host machine)
└── test_data/                   # Dữ liệu test
    ├── hop_dong_mau.pdf
    ├── chu_ky.png
    └── user_key.p12
```

---

## 🔧 Cấu hình

### Environment Variables
Có thể cấu hình các biến môi trường trong `docker-compose.yaml`:

```yaml
environment:
  - LOG_LEVEL=INFO
  - MAX_FILE_SIZE=10485760  # 10MB
```

### Volumes
- `./temp_files_host:/app/temp_files`: Lưu trữ file tạm thời
- `.:/app`: Mount code vào container (development mode)

---

## 🔒 Bảo mật

### Lưu ý quan trọng:
1. **Private Key**: Không lưu private key vào code repository
2. **Password**: Sử dụng environment variables hoặc secret management
3. **HTTPS**: Nên chạy API qua HTTPS trong production
4. **CORS**: Cấu hình CORS phù hợp với domain của bạn
5. **Rate Limiting**: Cân nhắc thêm rate limiting để tránh abuse
6. **File Upload**: Giới hạn kích thước file upload
7. **Validation**: Luôn validate input từ client

### Certificate Security:
- Certificate P12/PFX **phải được bảo vệ** bằng mật khẩu mạnh
- Không chia sẻ file P12 qua email hoặc public channels
- Rotate certificate định kỳ

---

## 🐛 Troubleshooting

### 1. Lỗi "mac verify failure" hoặc "password"
- Kiểm tra mật khẩu file P12 có đúng không
- Đảm bảo file P12 không bị corrupt

### 2. Lỗi "Hybrid XREF"
- API đã xử lý tự động với `strict=False`
- Nếu vẫn lỗi, kiểm tra xem file PDF có hợp lệ không

### 3. Không thấy ảnh chữ ký
- Kiểm tra `StaticStampStyle` có được import đúng không
- Xem logs: `docker logs odoo_pdf_signer`
- Đảm bảo ảnh chữ ký là PNG/JPG hợp lệ

### 4. Public key size = null
- Chỉ hỗ trợ RSA và EC algorithms
- Kiểm tra certificate có đúng format không

### 5. Container không start
```bash
# Xem logs chi tiết
docker logs odoo_pdf_signer

# Rebuild lại image
docker-compose down
docker-compose up -d --build
```

---

## 📈 Performance

- **Thời gian ký**: ~1-3 giây / file (tùy kích thước)
- **Thời gian verify**: ~0.5-1 giây / file
- **Memory usage**: ~100-200MB (idle)
- **Concurrent requests**: FastAPI hỗ trợ async, có thể xử lý song song

### Optimization Tips:
- Sử dụng reverse proxy (Nginx, Traefik) để cache
- Tăng số workers cho Uvicorn trong production
- Sử dụng load balancer cho high traffic

---

## 🔄 Workflow sử dụng

### Quy trình ký số:
1. Client upload file PDF + ảnh chữ ký + certificate
2. API chuyển ảnh thành PDF using ReportLab
3. API tạo signature field tại vị trí chỉ định
4. API stamp ảnh chữ ký using StaticStampStyle
5. API ký số file PDF using pyHanko
6. API validate chữ ký đã nhúng thành công
7. Trả về file PDF đã ký

### Quy trình xác thực:
1. Client upload file PDF cần verify
2. API đọc embedded signatures trong PDF
3. API parse PKCS7 content để lấy certificate
4. API trích xuất thông tin người ký từ certificate
5. API trích xuất public key từ certificate
6. API validate signature integrity
7. Trả về JSON với thông tin chi tiết

---

## 🤝 Contributing

Contributions are welcome! Please follow these steps:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

---

## 📝 License

This project is licensed under the MIT License.

---

## 👨‍💻 Author

**Nam_Data**

---

## 📞 Support

Nếu gặp vấn đề, vui lòng:
1. Kiểm tra [Troubleshooting](#-troubleshooting)
2. Xem logs: `docker logs odoo_pdf_signer`
3. Tạo issue trên GitHub (nếu có)

---

## 🔮 Roadmap

- [ ] Hỗ trợ batch signing (ký nhiều file cùng lúc)
- [ ] Webhook notification khi ký xong
- [ ] UI web đơn giản cho demo
- [ ] Hỗ trợ thêm formats: .docx, .xlsx
- [ ] Long-term archive (LTA) signatures
- [ ] HSM (Hardware Security Module) integration
- [ ] Audit trail và logging nâng cao

---

## ⚖️ Legal & Compliance

- Tuân thủ **eIDAS** (EU) regulations
- Tương thích với **Digital Signature Law** of Vietnam
- Hỗ trợ **PAdES** (PDF Advanced Electronic Signatures) standard

---

**Happy Signing! 🎉**
