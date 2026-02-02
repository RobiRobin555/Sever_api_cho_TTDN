import os
import datetime
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12 # <--- Import module này riêng
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes

# Cấu hình
TEST_FILES_DIR = "test_data"
P12_FILENAME = "user_key.p12"
PASSWORD = b"123456"  # Lưu ý: Pass phải là dạng bytes

def generate_p12():
    os.makedirs(TEST_FILES_DIR, exist_ok=True)
    p12_path = os.path.join(TEST_FILES_DIR, P12_FILENAME)

    if os.path.exists(p12_path):
        print(f"✅ File {p12_path} đã tồn tại. Không cần tạo lại.")
        return

    print("⏳ Đang tạo Private Key và Certificate bằng Python...")

    # 1. Tạo Private Key
    key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    # 2. Tạo Certificate (Tự ký)
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, u"VN"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, u"Cong Ty Odoo Test"),
        x509.NameAttribute(NameOID.COMMON_NAME, u"Nguyen Van A"),
    ])
    
    # Thiết lập thời gian (dùng datetime.timezone.utc cho chuẩn mới)
    now = datetime.datetime.now(datetime.timezone.utc)

    cert = x509.CertificateBuilder().subject_name(
        subject
    ).issuer_name(
        issuer
    ).public_key(
        key.public_key()
    ).serial_number(
        x509.random_serial_number()
    ).not_valid_before(
        now
    ).not_valid_after(
        # Hết hạn sau 1 năm
        now + datetime.timedelta(days=365)
    ).add_extension(
        x509.BasicConstraints(ca=False, path_length=None), critical=True,
    ).sign(key, hashes.SHA256())

    # 3. Đóng gói thành PKCS12 (.p12)
    # SỬ DỤNG pkcs12 ĐÃ IMPORT RIÊNG
    p12_data = pkcs12.serialize_key_and_certificates(
        name=b"mykey",
        key=key,
        cert=cert,
        cas=None,
        encryption_algorithm=serialization.BestAvailableEncryption(PASSWORD)
    )

    with open(p12_path, "wb") as f:
        f.write(p12_data)
    
    print(f"✅ Đã tạo file thành công: {p12_path}")
    print(f"🔑 Mật khẩu file: {PASSWORD.decode()}")

if __name__ == "__main__":
    generate_p12()