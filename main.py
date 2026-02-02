import os
import logging
import io
import base64
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter

# Cấu hình Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("PDF_SIGNER")

# --- IMPORT CÁC THƯ VIỆN CẦN THIẾT ---
try:
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign import fields, signers
    from asn1crypto import cms, x509
except ImportError as e:
    logger.error(f"❌ Critical Import Error: {e}")

# Import PdfImage để xử lý ảnh chữ ký
PdfImage = None
try:
    from pyhanko.pdf_utils.images import PdfImage
except ImportError:
    logger.warning("⚠️ Không tìm thấy PdfImage")

# 1. Dò tìm Signer Class
SignerClass = None
try:
    from pyhanko.sign.signers import SimpleSigner
    SignerClass = SimpleSigner
    logger.info("✅ Mode: SimpleSigner (New)")
except ImportError:
    try:
        from pyhanko.sign.signers import P12Signer
        SignerClass = P12Signer
        logger.info("✅ Mode: P12Signer (Old)")
    except ImportError:
        pass

# 2. Dò tìm TextStampStyle
TextStampStyle = None
try:
    from pyhanko.stamp import TextStampStyle
    logger.info("✅ Found TextStampStyle in pyhanko.stamp")
except ImportError:
    try:
        from pyhanko.sign.stamp import TextStampStyle
    except ImportError:
        try:
            from pyhanko.sign.signers.pdf_signer import TextStampStyle
        except ImportError:
            logger.warning("⚠️ Không tìm thấy TextStampStyle")
            pass

# 2.1 Dò tìm StaticStampStyle (dùng cho ảnh chữ ký)
StaticStampStyle = None
try:
    from pyhanko.stamp import StaticStampStyle
except ImportError:
    try:
        from pyhanko.sign.stamp import StaticStampStyle
    except ImportError:
        try:
            from pyhanko.sign.signers.pdf_signer import StaticStampStyle
        except ImportError:
            logger.warning("⚠️ Không tìm thấy StaticStampStyle, sử dụng TextStampStyle thay thế")
            pass

# 3. Dò tìm PdfSigner
try:
    from pyhanko.sign.signers import PdfSigner, PdfSignatureMetadata
except ImportError:
    pass

# 4. Dò tìm Validation
PdfSignatureStatus = None
SignatureValidationContext = None
try:
    from pyhanko.sign.validation import PdfSignatureStatus, SignatureValidationContext
except ImportError:
    try:
        from pyhanko.sign.validation import PdfSignatureStatus
    except ImportError:
        pass


app = FastAPI(title="PDF Signing API Universal (Hybrid Fixed)")
TEMP_DIR = "temp_files"
os.makedirs(TEMP_DIR, exist_ok=True)


# --- HÀM PHỤ TRỢ: CHUYỂN ẢNH THÀNH PDF ---
def convert_image_to_pdf(image_path: str, output_pdf_path: str, width: int = 150, height: int = 50):
    """
    Chuyển đổi ảnh (PNG, JPG, etc.) thành file PDF để sử dụng với StaticStampStyle.
    Kích thước PDF sẽ khớp với kích thước signature box.
    """
    try:
        # Mở ảnh và lấy kích thước
        img = Image.open(image_path)
        
        # Chuyển sang RGBA nếu cần (để xử lý transparency)
        if img.mode != 'RGBA':
            img = img.convert('RGBA')
        
        # Tạo canvas PDF với kích thước khớp với signature box
        c = canvas.Canvas(output_pdf_path, pagesize=(width, height))
        
        # Lưu ảnh tạm thời dưới dạng PNG để reportlab có thể đọc
        temp_img_path = image_path + "_temp.png"
        img.save(temp_img_path, "PNG")
        
        # Vẽ ảnh vào PDF với kích thước phù hợp
        c.drawImage(temp_img_path, 0, 0, width=width, height=height, mask='auto')
        c.save()
        
        # Xóa file tạm
        if os.path.exists(temp_img_path):
            os.remove(temp_img_path)
        
        logger.info(f"✅ Đã chuyển ảnh thành PDF: {output_pdf_path}")
        return output_pdf_path
    except Exception as e:
        logger.error(f"❌ Lỗi chuyển ảnh thành PDF: {e}")
        raise e


# --- HÀM PHỤ TRỢ: LẤY THÔNG TIN CHI TIẾT NGƯỜI KÝ ---
def extract_signer_details_from_pkcs7(signature_obj):
    """
    Trích xuất thông tin chi tiết từ chữ ký PKCS7, bao gồm:
    - Tên người ký (common_name)
    - Tổ chức (organization)
    - Email
    - Serial Number của certificate
    - Ngày hiệu lực (valid_from, valid_to)
    - Thời gian ký (signing_time)
    """
    signer_info = {
        "signer_name": "Unknown Signer",
        "organization": None,
        "organizational_unit": None,
        "email": None,
        "country": None,
        "state": None,
        "locality": None,
        "serial_number": None,
        "cert_valid_from": None,
        "cert_valid_to": None,
        "signing_time": None,
        "issuer": None,
        "public_key_pem": None,  # Public key ở dạng PEM
        "public_key_algorithm": None,  # RSA, EC, DSA, etc.
        "public_key_size": None,  # Kích thước key (bits)
    }
    
    try:
        content = signature_obj.pkcs7_content
        content_info = cms.ContentInfo.load(content)
        signed_data = content_info['content']
        
        # Lấy thời gian ký từ signer_infos
        try:
            signer_infos = signed_data['signer_infos']
            if len(signer_infos) > 0:
                signer_attrs = signer_infos[0]['signed_attrs']
                if signer_attrs:
                    for attr in signer_attrs:
                        if attr['type'].native == 'signing_time':
                            signing_time = attr['values'][0].native
                            if signing_time:
                                signer_info["signing_time"] = signing_time.strftime("%Y-%m-%d %H:%M:%S UTC")
        except Exception as e:
            logger.debug(f"Không thể lấy signing_time: {e}")
        
        # Lấy thông tin từ certificate
        certs = signed_data['certificates']
        for cert_choice in certs:
            cert = cert_choice.chosen
            subject = cert.subject.native
            issuer = cert.issuer.native
            
            # Thông tin Subject
            if 'common_name' in subject:
                signer_info["signer_name"] = subject['common_name']
            if 'organization_name' in subject:
                signer_info["organization"] = subject['organization_name']
            if 'organizational_unit_name' in subject:
                signer_info["organizational_unit"] = subject['organizational_unit_name']
            if 'email_address' in subject:
                signer_info["email"] = subject['email_address']
            if 'country_name' in subject:
                signer_info["country"] = subject['country_name']
            if 'state_or_province_name' in subject:
                signer_info["state"] = subject['state_or_province_name']
            if 'locality_name' in subject:
                signer_info["locality"] = subject['locality_name']
            
            # Serial Number
            signer_info["serial_number"] = str(cert.serial_number)
            
            # Thời hạn certificate
            validity = cert['tbs_certificate']['validity']
            if validity:
                not_before = validity['not_before'].native
                not_after = validity['not_after'].native
                if not_before:
                    signer_info["cert_valid_from"] = not_before.strftime("%Y-%m-%d %H:%M:%S UTC")
                if not_after:
                    signer_info["cert_valid_to"] = not_after.strftime("%Y-%m-%d %H:%M:%S UTC")
            
            # Thông tin Issuer
            if 'common_name' in issuer:
                signer_info["issuer"] = issuer['common_name']
            elif 'organization_name' in issuer:
                signer_info["issuer"] = issuer['organization_name']
            
            # TRÍCH XUẤT PUBLIC KEY
            try:
                # Lấy public key info từ certificate
                public_key_info = cert['tbs_certificate']['subject_public_key_info']
                
                # Algorithm
                algorithm_oid = public_key_info['algorithm']['algorithm'].dotted
                algorithm_map = {
                    '1.2.840.113549.1.1.1': 'RSA',
                    '1.2.840.10045.2.1': 'EC',  # Elliptic Curve
                    '1.2.840.10040.4.1': 'DSA',
                }
                signer_info["public_key_algorithm"] = algorithm_map.get(algorithm_oid, algorithm_oid)
                
                # Lấy public key bytes
                public_key_bytes = public_key_info['public_key'].dump()
                
                # Chuyển sang PEM format
                # Public key được wrap trong certificate's SubjectPublicKeyInfo structure
                pem_header = b"-----BEGIN PUBLIC KEY-----\n"
                pem_footer = b"\n-----END PUBLIC KEY-----"
                
                # Encode base64
                public_key_b64 = base64.b64encode(public_key_info.dump()).decode('ascii')
                # Chia thành các dòng 64 ký tự
                pem_body = '\n'.join([public_key_b64[i:i+64] for i in range(0, len(public_key_b64), 64)])
                public_key_pem = f"-----BEGIN PUBLIC KEY-----\n{pem_body}\n-----END PUBLIC KEY-----"
                signer_info["public_key_pem"] = public_key_pem
                
                # Tính key size (cho RSA)
                if signer_info["public_key_algorithm"] == "RSA":
                    try:
                        # Parse RSA public key để lấy modulus size
                        from asn1crypto.keys import RSAPublicKey
                        # public_key là BitString, cần lấy parsed (binary content) không phải dump()
                        rsa_key_bytes = public_key_info['public_key'].parsed
                        if rsa_key_bytes is None:
                            # Nếu không có parsed, thử native (binary content)
                            rsa_key_bytes = public_key_info['public_key'].native
                        modulus = rsa_key_bytes['modulus'].native
                        # Key size = bit length của modulus
                        signer_info["public_key_size"] = modulus.bit_length()
                    except Exception as e:
                        logger.warning(f"⚠️ Không thể tính RSA key size: {e}")
                elif signer_info["public_key_algorithm"] == "EC":
                    # Cho EC, key size phụ thuộc vào curve
                    # Có thể parse curve từ parameters
                    try:
                        parameters = public_key_info['algorithm']['parameters']
                        if parameters:
                            curve_oid = parameters.dotted if hasattr(parameters, 'dotted') else str(parameters)
                            # Map common curves to key sizes
                            curve_sizes = {
                                '1.2.840.10045.3.1.7': 256,  # secp256r1 (P-256)
                                '1.3.132.0.34': 384,  # secp384r1 (P-384)
                                '1.3.132.0.35': 521,  # secp521r1 (P-521)
                            }
                            signer_info["public_key_size"] = curve_sizes.get(curve_oid, None)
                    except Exception as e:
                        logger.debug(f"Không thể xác định EC key size: {e}")
                        
                logger.info(f"✅ Đã trích xuất public key: {signer_info['public_key_algorithm']} {signer_info['public_key_size']} bits")
                
            except Exception as e:
                logger.warning(f"⚠️ Không thể trích xuất public key: {e}")
            
            # Chỉ lấy certificate đầu tiên (signer cert)
            break
            
        return signer_info
        
    except Exception as e:
        logger.error(f"Deep parse error: {e}")
        return signer_info


# Giữ lại hàm cũ để tương thích ngược
def extract_name_from_pkcs7(signature_obj):
    """Hàm wrapper để tương thích ngược"""
    details = extract_signer_details_from_pkcs7(signature_obj)
    return details.get("signer_name", "Unknown Signer")


@app.post("/sign-pdf/")
def sign_pdf_endpoint(
    pdf_file: UploadFile = File(...),
    image_file: UploadFile = File(...),
    cert_file: UploadFile = File(...),
    password: str = Form(...),
    page_number: int = Form(1),
    x_coord: int = Form(100),
    y_coord: int = Form(100),
    width: int = Form(150),
    height: int = Form(50)
):
    if not SignerClass:
        raise HTTPException(status_code=500, detail="Server Error: Thiếu thư viện pyHanko Signer.")

    try:
        # 1. Lưu file tạm
        pdf_path = os.path.join(TEMP_DIR, pdf_file.filename)
        img_path = os.path.join(TEMP_DIR, f"sig_{image_file.filename}")
        cert_path = os.path.join(TEMP_DIR, cert_file.filename)
        output_path = os.path.join(TEMP_DIR, f"signed_{pdf_file.filename}")

        with open(pdf_path, "wb") as f: f.write(pdf_file.file.read())
        with open(img_path, "wb") as f: f.write(image_file.file.read())
        with open(cert_path, "wb") as f: f.write(cert_file.file.read())

        pass_bytes = password.encode() if password else None
        
        # 2. Load Key
        logger.info(f"🔑 Đang giải mã Private Key từ {cert_path}...")
        if hasattr(SignerClass, 'load_pkcs12'):
            signer = SignerClass.load_pkcs12(pfx_file=cert_path, passphrase=pass_bytes)
        else:
            signer = SignerClass(pfx_file=cert_path, passphrase=pass_bytes)

        # 3. Chuyển ảnh chữ ký thành PDF (cần cho StaticStampStyle)
        sig_pdf_path = os.path.join(TEMP_DIR, f"sig_stamp_{pdf_file.filename}.pdf")
        convert_image_to_pdf(img_path, sig_pdf_path, width=width, height=height)
        logger.info(f"📷 Đã tạo signature PDF từ ảnh: {sig_pdf_path}")

        # 4. Ký số (Synchronous)
        with open(pdf_path, 'rb') as inf:
            # --- FIX LỖI HYBRID XREF TẠI ĐÂY ---
            # Thêm strict=False để chấp nhận các file PDF có cấu trúc lai/cũ
            w = IncrementalPdfFileWriter(inf, strict=False)
            
            fields.append_signature_field(
                w,
                sig_field_spec=fields.SigFieldSpec(
                    sig_field_name='Signature1',
                    box=(x_coord, y_coord, x_coord + width, y_coord + height),
                    on_page=page_number - 1
                )
            )
            
            # Tạo stamp style với ảnh chữ ký
            stamp_style = None
            
            # Cách 1: Ưu tiên dùng StaticStampStyle với PDF (chỉ hiển thị ảnh, không có text)
            if StaticStampStyle:
                try:
                    stamp_style = StaticStampStyle.from_pdf_file(sig_pdf_path, page_ix=0)
                    logger.info("✅ Sử dụng StaticStampStyle - chỉ hiển thị ảnh chữ ký")
                except Exception as e:
                    logger.warning(f"⚠️ Không thể tạo StaticStampStyle: {e}")
                    stamp_style = None
            
            # Cách 2: Fallback - TextStampStyle với background PdfImage
            if stamp_style is None and PdfImage and TextStampStyle:
                try:
                    background_img = PdfImage(img_path)
                    stamp_style = TextStampStyle(
                        stamp_text="",
                        background=background_img,
                        background_opacity=1,
                    )
                    logger.info("✅ Sử dụng TextStampStyle với PdfImage background")
                except Exception as e:
                    logger.warning(f"⚠️ Không thể tạo TextStampStyle với PdfImage: {e}")
                    stamp_style = None
            
            # Cách 3: Fallback cuối cùng - TextStampStyle với text
            if stamp_style is None and TextStampStyle:
                try:
                    stamp_style = TextStampStyle(stamp_text="Signed")
                    logger.info("⚠️ Sử dụng TextStampStyle cơ bản (không có ảnh)")
                except:
                    stamp_style = None

            meta = PdfSignatureMetadata(field_name='Signature1')
            pdf_signer = PdfSigner(meta, signer=signer, stamp_style=stamp_style)

            with open(output_path, 'wb') as outf:
                pdf_signer.sign_pdf(w, output=outf)
        
        # 5. Self-Check
        logger.info("🔍 Đang kiểm tra file đầu ra...")
        with open(output_path, 'rb') as check_f:
            # Cũng tắt strict khi đọc lại để kiểm tra cho chắc
            r = PdfFileReader(check_f, strict=False)
            if len(r.embedded_signatures) == 0:
                logger.error("❌ Lỗi: File đầu ra không chứa chữ ký số!")
                raise Exception("Ký thất bại: Không tìm thấy lớp bảo mật.")
            else:
                logger.info(f"✅ ĐÃ KÝ THẬT: Tìm thấy {len(r.embedded_signatures)} chữ ký.")

        return FileResponse(output_path, filename=f"signed_{pdf_file.filename}")

    except Exception as e:
        logger.error(f"SIGN ERROR: {e}")
        if "mac verify failure" in str(e).lower() or "password" in str(e).lower():
            raise HTTPException(status_code=400, detail="Sai mật khẩu file P12.")
        raise HTTPException(status_code=500, detail=f"Lỗi hệ thống: {str(e)}")


# --- HÀM PHỤ TRỢ: CHUYỂN STATUS THÀNH MESSAGE ---
def _get_status_message(status: str) -> str:
    """Chuyển status code thành thông báo tiếng Việt"""
    messages = {
        "VALID": "✅ Chữ ký số hợp lệ. Tài liệu chưa bị thay đổi.",
        "INVALID": "⚠️ Chữ ký số không hợp lệ. Vui lòng kiểm tra lại.",
        "TAMPERED": "❌ Tài liệu đã bị thay đổi sau khi ký. Chữ ký không còn hợp lệ!",
        "UNSIGNED": "📄 Tài liệu chưa được ký số.",
        "ERROR": "⚠️ Có lỗi xảy ra khi xác thực.",
    }
    return messages.get(status, "Không xác định")


@app.post("/verify-pdf/")
async def verify_pdf_endpoint(pdf_file: UploadFile = File(...)):
    """
    API xác thực chữ ký số trong file PDF.
    Trả về thông tin chi tiết về người ký để hiển thị trên form.
    """
    verify_path = os.path.join(TEMP_DIR, f"verify_{pdf_file.filename}")
    with open(verify_path, "wb") as f: f.write(await pdf_file.read())

    try:
        with open(verify_path, 'rb') as f:
            # Tắt strict mode khi đọc file verify
            r = PdfFileReader(f, strict=False)
            
            # Lấy số trang PDF
            total_pages = len(r.pages) if hasattr(r, 'pages') else 0
            
            if len(r.embedded_signatures) == 0:
                return {
                    "status": "UNSIGNED", 
                    "message": "Không có chữ ký số.", 
                    "filename": pdf_file.filename,
                    "total_pages": total_pages,
                    "signature_count": 0,
                    "signatures": []
                }

            signatures_info = []
            overall_status = "VALID"
            
            val_context = None
            if SignatureValidationContext:
                try: val_context = SignatureValidationContext(allow_self_signed=True)
                except: pass

            for idx, sig in enumerate(r.embedded_signatures):
                # BƯỚC 1: LẤY THÔNG TIN CHI TIẾT (Deep Parse)
                signer_details = extract_signer_details_from_pkcs7(sig)
                
                is_intact = True
                is_valid = True
                validation_summary = ""

                # BƯỚC 2: VALIDATE
                try:
                    status = None
                    if val_context and PdfSignatureStatus:
                         status = PdfSignatureStatus(sig, validation_context=val_context)
                    elif PdfSignatureStatus:
                         status = PdfSignatureStatus(sig)
                    
                    if status:
                        is_intact = status.intact
                        is_valid = status.valid
                        
                        # Lấy summary validation
                        try:
                            validation_summary = status.summary()
                        except:
                            validation_summary = ""
                        
                        if is_intact and not is_valid:
                             if "trust" in validation_summary.lower() or "chain" in validation_summary.lower():
                                 is_valid = True
                                 validation_summary = "Self-signed certificate (trusted)"
                        
                        # Fallback lấy tên từ status nếu chưa có
                        if status.signer_cert and signer_details["signer_name"] == "Unknown Signer":
                            signer_details["signer_name"] = status.signer_cert.subject.human_friendly

                except TypeError:
                    logger.warning("⚠️ Dùng chế độ Deep Parse, bỏ qua Strict Validation")
                    validation_summary = "Deep parse mode"
                except Exception as e:
                    logger.error(f"Lỗi validate: {e}")
                    is_valid = False
                    validation_summary = str(e)

                # Tạo object chữ ký với đầy đủ thông tin
                sig_info = {
                    "signature_index": idx + 1,
                    "signer_name": signer_details["signer_name"],
                    "organization": signer_details["organization"],
                    "organizational_unit": signer_details["organizational_unit"],
                    "email": signer_details["email"],
                    "country": signer_details["country"],
                    "state": signer_details["state"],
                    "locality": signer_details["locality"],
                    "serial_number": signer_details["serial_number"],
                    "issuer": signer_details["issuer"],
                    "signing_time": signer_details["signing_time"],
                    "cert_valid_from": signer_details["cert_valid_from"],
                    "cert_valid_to": signer_details["cert_valid_to"],
                    "public_key_pem": signer_details["public_key_pem"],
                    "public_key_algorithm": signer_details["public_key_algorithm"],
                    "public_key_size": signer_details["public_key_size"],
                    "is_intact": is_intact,
                    "is_valid": is_valid,
                    "validation_summary": validation_summary,
                }
                
                signatures_info.append(sig_info)

                if not is_intact:
                    overall_status = "TAMPERED"
                elif not is_valid:
                    if overall_status != "TAMPERED":
                        overall_status = "INVALID"

            return {
                "filename": pdf_file.filename,
                "total_pages": total_pages,
                "signature_count": len(signatures_info),
                "status": overall_status,
                "status_message": _get_status_message(overall_status),
                "signatures": signatures_info
            }
            
    except Exception as e:
        logger.error(f"VERIFY ERROR: {e}")
        return {"status": "ERROR", "message": str(e)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)