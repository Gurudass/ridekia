import qrcode
import os
from flask import current_app

def generate_qr(unique_code):
    # Read base URL from app config — set QR_BASE_URL env var for your local IP
    base_url = current_app.config.get("QR_BASE_URL", "http://localhost:5000")
    qr_data = f"{base_url}/notify/{unique_code}"

    qr = qrcode.make(qr_data)

    qr_folder = os.path.join(current_app.root_path, "static/qr")
    if not os.path.exists(qr_folder):
        os.makedirs(qr_folder)

    qr_path = os.path.join(qr_folder, f"{unique_code}.png")
    qr.save(qr_path)

    return f"qr/{unique_code}.png"