import qrcode

def generate_qr_from_conf(conf_path, output_path="client.png"):
    try:
        # Baca isi file konfigurasi
        with open(conf_path, "r") as f:
            conf_text = f.read()

        # Buat QR code dari isi file
        qr = qrcode.QRCode(
            version=None,  # otomatis pilih ukuran sesuai isi
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(conf_text)
        qr.make(fit=True)

        # Simpan sebagai PNG
        img = qr.make_image(fill_color="black", back_color="white")
        img.save(output_path)

        print(f"✅ QR code berhasil dibuat: {output_path}")

    except Exception as e:
        print(f"❌ Gagal membuat QR code: {e}")


if __name__ == "__main__":
    # Ganti path sesuai lokasi file client.conf
    conf_file = r"C:\Users\acer\Desktop\wg\client1\client.conf"
    output_file = r"C:\Users\acer\Desktop\wg\client1\client.png"

    generate_qr_from_conf(conf_file, output_file)