import requests
import os
import subprocess
from reportlab.pdfgen import canvas
from PIL import Image, ImageDraw

# Cấu hình
API_URL = "http://localhost:8000"
TEST_FILES_DIR = "test_data"
PASSWORD = "123456"  # Mật khẩu cho file .p12 giả lập

os.makedirs(TEST_FILES_DIR, exist_ok=True)

def create_dummy_files():
    print("⏳ Đang tạo file giả lập (PDF, Ảnh)...")
    
    # 1. Tạo file PDF mẫu
    pdf_path = os.path.join(TEST_FILES_DIR, "hop_dong_mau.pdf")
    c = canvas.Canvas(pdf_path)
    c.drawString(100, 750, "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM")
    c.drawString(100, 730, "Đây là hợp đồng thử nghiệm API ký số.")
    c.save()

    # 2. Tạo file ảnh chữ ký mẫu
    img_path = os.path.join(TEST_FILES_DIR, "chu_ky.png")
    img = Image.new('RGBA', (200, 100), (255, 255, 255, 0))
    d = ImageDraw.Draw(img)
    d.text((10, 40), "Nguyen Van A", fill=(0, 0, 255))
    d.rectangle([0, 0, 199, 99], outline="red")
    img.save(img_path)

    # 3. Kiểm tra hoặc tạo file chứng thư số .p12 (Cần OpenSSL)
    p12_path = os.path.join(TEST_FILES_DIR, "user_key.p12")
    if not os.path.exists(p12_path):
        print("⚠️  Chưa thấy file user_key.p12. Đang thử tạo bằng OpenSSL...")
        try:
            # Tạo private key và cert
            subprocess.run(f"openssl req -x509 -newkey rsa:2048 -keyout {TEST_FILES_DIR}/key.pem -out {TEST_FILES_DIR}/cert.pem -days 365 -nodes -subj '/CN=Test User/O=MyCompany'", shell=True, check=True)
            # Gom thành file p12
            subprocess.run(f"openssl pkcs12 -export -out {p12_path} -inkey {TEST_FILES_DIR}/key.pem -in {TEST_FILES_DIR}/cert.pem -passout pass:{PASSWORD}", shell=True, check=True)
            print("✅ Đã tạo file .p12 thành công!")
        except Exception:
            print(f"❌ LỖI: Không thể tự tạo file .p12 (có thể máy bạn thiếu OpenSSL).")
            print(f"Vui lòng chép một file .p12 bất kỳ vào thư mục '{TEST_FILES_DIR}' và đặt tên là 'user_key.p12'.")
            return False
            
    return pdf_path, img_path, p12_path

def test_sign_pdf(pdf_path, img_path, p12_path):
    url = f"{API_URL}/sign-pdf/"
    print(f"\n🚀 Đang gọi API Ký số: {url}")

    files = {
        'pdf_file': open(pdf_path, 'rb'),
        'image_file': open(img_path, 'rb'),
        'cert_file': open(p12_path, 'rb'),
    }
    data = {
        'password': PASSWORD,
        'page_number': 1,
        'x_coord': 100,
        'y_coord': 500,
        'width': 150,
        'height': 60
    }

    try:
        response = requests.post(url, files=files, data=data)
        if response.status_code == 200:
            output_path = os.path.join(TEST_FILES_DIR, "signed_output.pdf")
            with open(output_path, 'wb') as f:
                f.write(response.content)
            print(f"✅ Ký thành công! File lưu tại: {output_path}")
            return output_path
        else:
            print(f"❌ Ký thất bại: {response.status_code} - {response.text}")
            return None
    finally:
        # Đóng file handle
        for f in files.values(): f.close()

def test_verify_pdf(signed_pdf_path):
    if not signed_pdf_path: return
    url = f"{API_URL}/verify-pdf/"
    print(f"\n🔍 Đang gọi API Xác thực: {url}")

    files = {'pdf_file': open(signed_pdf_path, 'rb')}
    
    response = requests.post(url, files=files)
    result = response.json()
    
    print(f"\n{'='*60}")
    print(f"📄 File: {result.get('filename', 'N/A')}")
    print(f"📑 Số trang: {result.get('total_pages', 'N/A')}")
    print(f"✍️  Số chữ ký: {result.get('signature_count', 0)}")
    print(f"📊 Trạng thái: {result.get('status', 'N/A')}")
    print(f"💬 Thông báo: {result.get('status_message', 'N/A')}")
    print(f"{'='*60}")
    
    for sig in result.get('signatures', []):
        print(f"\n--- Chữ ký #{sig.get('signature_index', '?')} ---")
        print(f"  👤 Người ký: {sig.get('signer_name', 'N/A')}")
        print(f"  🏢 Tổ chức: {sig.get('organization', 'N/A')}")
        print(f"  📧 Email: {sig.get('email', 'N/A')}")
        print(f"  🌍 Quốc gia: {sig.get('country', 'N/A')}")
        print(f"  🔑 Serial: {sig.get('serial_number', 'N/A')[:20] + '...' if sig.get('serial_number') and len(sig.get('serial_number', '')) > 20 else sig.get('serial_number', 'N/A')}")
        print(f"  📅 Thời gian ký: {sig.get('signing_time', 'N/A')}")
        print(f"  📆 Hiệu lực: {sig.get('cert_valid_from', 'N/A')} → {sig.get('cert_valid_to', 'N/A')}")
        print(f"  🏛️  Cấp bởi: {sig.get('issuer', 'N/A')}")
        print(f"  🔐 Public Key Algorithm: {sig.get('public_key_algorithm', 'N/A')}")
        print(f"  🔢 Public Key Size: {sig.get('public_key_size', 'N/A')} bits")
        
        # Hiển thị preview public key PEM (3 dòng đầu + 3 dòng cuối)
        pem = sig.get('public_key_pem', None)
        if pem:
            pem_lines = pem.split('\n')
            if len(pem_lines) > 6:
                preview = '\n       '.join(pem_lines[:3] + ['...'] + pem_lines[-3:])
            else:
                preview = '\n       '.join(pem_lines)
            print(f"  📄 Public Key PEM:\n       {preview}")
        
        print(f"  ✅ Toàn vẹn: {'Có' if sig.get('is_intact') else 'Không'}")
        print(f"  ✅ Hợp lệ: {'Có' if sig.get('is_valid') else 'Không'}")
    
    print(f"\n{'='*60}")
    files['pdf_file'].close()
    return result

if __name__ == "__main__":
    files_ready = create_dummy_files()
    if files_ready:
        pdf, img, key = files_ready
        # Test Ký
        signed_pdf = test_sign_pdf(pdf, img, key)
        # Test Verify
        test_verify_pdf(signed_pdf)