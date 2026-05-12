import os
import numpy as np
from flask import Flask, render_template, request, redirect, send_file, flash, url_for
from PIL import Image, UnidentifiedImageError 
from werkzeug.utils import secure_filename 
import math
import skfuzzy as fuzz
from skfuzzy import control as ctrl
import time 

app = Flask(__name__)
app.secret_key = 'secretkey_merged'
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['OUTPUT_FOLDER'] = 'outputs'

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['OUTPUT_FOLDER'], exist_ok=True)


#  ambang batas skor crisp
SUITABILITY_THRESHOLD = 45.0
BLOCK_SIZE = 8
VERY_SUITABLE_THRESHOLD = 70.0


def text_to_bits(msg: str) -> np.ndarray:
    """Mengonversi string ke array bit NumPy, diakhiri dengan null byte."""
    msg_with_terminator = msg + "\x00"
    b = msg_with_terminator.encode('utf-8')
    arr = np.frombuffer(b, dtype=np.uint8)
    return np.unpackbits(arr).astype(np.uint8)


class FuzzyEngine:
    def __init__(self):
        self.intensity = ctrl.Antecedent(np.arange(0, 256, 1), 'intensity')
        self.contrast = ctrl.Antecedent(np.arange(0, 128, 1), 'contrast')
        self.suitability = ctrl.Consequent(np.arange(0, 100, 1), 'suitability')

        self.intensity['low'] = fuzz.trapmf(self.intensity.universe, [0, 0, 75, 95])
        self.intensity['medium'] = fuzz.trapmf(self.intensity.universe, [75, 95, 160, 180])
        self.intensity['high'] = fuzz.trapmf(self.intensity.universe, [160, 180, 255, 255])

        self.contrast['low'] = fuzz.trapmf(self.contrast.universe, [0, 0, 15, 35])
        self.contrast['medium'] = fuzz.trapmf(self.contrast.universe, [25, 40, 60, 75])
        self.contrast['high'] = fuzz.trapmf(self.contrast.universe, [70, 90, 128, 128])

        self.suitability['not_suitable'] = fuzz.trapmf(self.suitability.universe, [0, 0, 20, 40])
        self.suitability['suitable'] = fuzz.trapmf(self.suitability.universe, [35, 45, 60, 75])
        self.suitability['very_suitable'] = fuzz.trapmf(self.suitability.universe, [70, 80, 100, 100])

        rules = [
            ctrl.Rule(self.intensity['low'] & self.contrast['low'], self.suitability['not_suitable']),
            ctrl.Rule(self.intensity['low'] & self.contrast['medium'], self.suitability['not_suitable']),
            ctrl.Rule(self.intensity['low'] & self.contrast['high'], self.suitability['suitable']),
            ctrl.Rule(self.intensity['medium'] & self.contrast['low'], self.suitability['not_suitable']),
            ctrl.Rule(self.intensity['medium'] & self.contrast['medium'], self.suitability['suitable']),
            ctrl.Rule(self.intensity['medium'] & self.contrast['high'], self.suitability['very_suitable']),
            ctrl.Rule(self.intensity['high'] & self.contrast['low'], self.suitability['suitable']),
            ctrl.Rule(self.intensity['high'] & self.contrast['medium'], self.suitability['suitable']),
            ctrl.Rule(self.intensity['high'] & self.contrast['high'], self.suitability['very_suitable']),
        ]

        system = ctrl.ControlSystem(rules)
        self.sim = ctrl.ControlSystemSimulation(system)

    def infer(self, intensity_val, contrast_val):
        self.sim.input['intensity'] = float(np.clip(intensity_val, 0, 255))
        self.sim.input['contrast']  = float(np.clip(contrast_val, 0, 127.99)) 
        self.sim.compute()
        return float(self.sim.output['suitability'])

# Inisialisasi engine 
fuzzy_engine = FuzzyEngine()

def calculate_block_features(block):
    block_tanpa_lsb = block.astype(np.uint8) & 0xFE
    gray_block = (0.299 * block_tanpa_lsb[:, :, 0] +
                  0.587 * block_tanpa_lsb[:, :, 1] +
                  0.114 * block_tanpa_lsb[:, :, 2])
    intensity = np.mean(gray_block)
    contrast = np.std(gray_block)
    return intensity, contrast

def encode_message(img, message, block_size=BLOCK_SIZE):
    payload_bits = text_to_bits(message) # Sudah termasuk \x00
    data_index = 0
    pixels = np.array(img)
    height, width, _ = pixels.shape

    block_infos = []
    
    stats_total_not_suitable = 0
    stats_total_suitable = 0
    stats_total_very_suitable = 0

    for y in range(0, height - block_size + 1, block_size):
        for x in range(0, width - block_size + 1, block_size):
            block = pixels[y:y+block_size, x:x+block_size]
            
            intensity, contrast = calculate_block_features(block)
            score = fuzzy_engine.infer(intensity, contrast) # Ambil skor crisp
            block_infos.append(((x, y), score)) # Simpan skor
            
            if score < SUITABILITY_THRESHOLD:
                stats_total_not_suitable += 1
            elif score < VERY_SUITABLE_THRESHOLD:
                stats_total_suitable += 1
            else:
                stats_total_very_suitable += 1
            
    # Mengurutkan dan filter berdasarkan skor 
    block_infos.sort(key=lambda t: t[1], reverse=True)
    selected = [info for info in block_infos if info[1] >= SUITABILITY_THRESHOLD]
    
    suitable_blocks_count = len(selected) #total 'layak' + 'sangat layak'
    available_bits = suitable_blocks_count * block_size * block_size * 3
    
    if len(payload_bits) > available_bits:
        raise ValueError("Kapasitas embedding tidak cukup! (Pesan terlalu besar atau gambar kurang kompleks)")

    used_blocks = 0
    
    # Inisialisasi penghitung statistik YANG DIGUNAKAN 
    stats_used_suitable = 0
    stats_used_very_suitable = 0
    
    # Loop embedding 
    for (x, y), score in selected: # Mengambil 'score' 
        if data_index >= len(payload_bits): break
        
        for i in range(block_size):
            if data_index >= len(payload_bits): break
            for j in range(block_size):
                if data_index >= len(payload_bits): break
                
                r, g, b = pixels[y+i, x+j]
                for channel in [0, 1, 2]: # Loop 3 channel
                    if data_index >= len(payload_bits): break
                    bit = int(payload_bits[data_index])
                    if channel == 0:
                        r = (r & 0xFE) | bit
                    elif channel == 1:
                        g = (g & 0xFE) | bit
                    else:
                        b = (b & 0xFE) | bit
                    data_index += 1
                pixels[y+i, x+j] = (r, g, b)
                used = True
        
        if used:
            used_blocks += 1
            if score < VERY_SUITABLE_THRESHOLD:
                stats_used_suitable += 1
            else:
                stats_used_very_suitable += 1

    payload_percent = (len(payload_bits) / available_bits) * 100 if available_bits > 0 else 0
    
 
    stats = {"total_blocks": len(block_infos),
             "used_blocks": used_blocks,
             "suitable_blocks": suitable_blocks_count, # Total 'layak' + 'sangat layak'
             "available_bits": available_bits,
             "bits_embedded": len(payload_bits),
             
             # Statistik Total Kategori
             "total_not_suitable": stats_total_not_suitable,
             "total_suitable": stats_total_suitable,
             "total_very_suitable": stats_total_very_suitable,
             
             # Statistik Blok Digunakan per Kategori
             "used_suitable": stats_used_suitable,
             "used_very_suitable": stats_used_very_suitable
             }

    return Image.fromarray(pixels), payload_percent, stats

def decode_message(img, block_size=BLOCK_SIZE):
    pixels = np.array(img)
    height, width, _ = pixels.shape

    block_infos = []
    for y in range(0, height - block_size + 1, block_size):
        for x in range(0, width - block_size + 1, block_size):
            block = pixels[y:y+block_size, x:x+block_size]
            
            intensity, contrast = calculate_block_features(block)
            score = fuzzy_engine.infer(intensity, contrast)
            block_infos.append(((x, y), score))

    # Mengurutkan dan filter
    block_infos.sort(key=lambda t: t[1], reverse=True)
    selected = [info for info in block_infos if info[1] >= SUITABILITY_THRESHOLD]

    # Ekstraksi bit
    bits_collected = []
    for (x, y), _ in selected:
        for i in range(block_size):
            for j in range(block_size):
                r, g, b = pixels[y+i, x+j]
                bits_collected.extend([r & 1, g & 1, b & 1])

    bits_arr = np.array(bits_collected, dtype=np.uint8)
    bytes_arr = np.packbits(bits_arr)

    # Mencari terminator \x00 
    null_terminator_pos = np.where(bytes_arr == 0)[0]
    if null_terminator_pos.size > 0:
        bytes_arr = bytes_arr[:null_terminator_pos[0]]
    else:
        return None # Tidak ditemukan terminator

    try:
        message = bytes_arr.tobytes().decode('utf-8', errors='strict')
        return message
    except Exception:
        return None

# Metrics 
def calculate_mse(original_img, stego_img):
    original = np.array(original_img, dtype=np.float64)
    stego = np.array(stego_img, dtype=np.float64)
    return np.mean((original - stego) ** 2)

def calculate_psnr(original_img, stego_img):
    mse = calculate_mse(original_img, stego_img)
    if mse == 0: 
        return float('inf')
    return 10 * math.log10(255.0 ** 2/ mse)


@app.route('/')
def home():
    return redirect(url_for('embedding'))

@app.route('/embedding', methods=['GET', 'POST'])
def embedding():
    if request.method == 'POST':
        image = request.files.get('cover')    
        message = request.form.get('message')

        if not image or image.filename == '' or not message:
            flash("Semua input wajib diisi!.", 'error')
            return redirect(request.url)
        
        filename = secure_filename(image.filename)
        if not filename:
            flash("Nama file tidak valid.", 'error')
            return redirect(request.url)
        
        # Validasi file 
        if not filename.lower().endswith(('.png', '.bmp', '.webp')):
            flash("Format file tidak didukung. Silahkan unggah file PNG, BMP, atau WEBP (lossless).", 'error')
            return redirect(request.url)

        input_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        image.save(input_path)    

        try:
            # ERROR HANDLING 
            cover_img = Image.open(input_path).convert("RGB")
            stego_img, payload_percent, stats = encode_message(cover_img.copy(), message)
        
        except ValueError as e:
            flash(f"Error: {str(e)}", 'error') # Menangkap "Kapasitas tidak cukup"
            return redirect(request.url)
        except (UnidentifiedImageError, IOError):
            flash("File yang diunggah bukan gambar yang valid.", 'error')
            return redirect(request.url)
        except Exception as e:
            app.logger.error(f"Encode error: {e}")
            flash(f"Terjadi kesalahan tak terduga saat encoding: {e}", 'error')
            return redirect(request.url)

        output_name = "stego_" + filename
        output_path = os.path.join(app.config['OUTPUT_FOLDER'], output_name)
        
        # Menyimpan sebagai lossless 
        stego_img.save(output_path, format='WEBP', lossless=True)

        mse_val = calculate_mse(cover_img, stego_img)
        psnr_val = calculate_psnr(cover_img, stego_img)
        # ssim_val = calculate_ssim(cover_img, stego_img)

        
        return render_template('embedding.html',
                             cover=filename,
                             stego=output_name,
                             mse_val=round(mse_val, 4),
                             psnr_val=round(psnr_val, 3),
                             payload_percent=round(payload_percent, 2),
                             total_blocks=stats["total_blocks"],
                             suitable_blocks=stats["suitable_blocks"],
                             available_bits=stats["available_bits"],
                             used_blocks=stats["used_blocks"],
                             bits_embedded=stats["bits_embedded"],
                             stats=stats,
                             SUITABILITY_THRESHOLD = SUITABILITY_THRESHOLD,
                             VERY_SUITABLE_THRESHOLD = VERY_SUITABLE_THRESHOLD)
    
    return render_template('embedding.html')

@app.route('/download/<filename>')
def download_file(filename):
    safe_filename = secure_filename(filename)
    if safe_filename != filename:
        flash("Nama file download tidak valid.", 'error')
        return redirect(url_for('home'))
    
    file_path = os.path.join(app.config['OUTPUT_FOLDER'], safe_filename)
    if not os.path.isfile(file_path):
        flash("File tidak ditemukan.", 'error')
        return redirect(url_for('home'))
        
    return send_file(file_path, as_attachment=True)

@app.route('/ekstrak', methods=['GET', 'POST'])
def ekstrak():
    message = None
    if request.method == 'POST':
        image = request.files.get('stego')

        if not image or not image.filename:
            flash("File stego wajib diunggah!", 'error')
            return redirect(request.url)

        filename = secure_filename(image.filename)
        if not filename:
            flash("Nama file tidak valid.", 'error')
            return redirect(request.url)

        if not filename.lower().endswith(('.png', '.bmp', '.webp')):
            flash("Format file tidak didukung.", 'error')
            return redirect(request.url)

        input_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        image.save(input_path)

        try:
            # ERROR HANDLING 
            stego_img = Image.open(input_path).convert("RGB")
            message = decode_message(stego_img)
        
        except (UnidentifiedImageError, IOError):
            flash("File yang diunggah bukan gambar yang valid.", 'error')
            return redirect(request.url)
        except Exception as e:
            app.logger.error(f"Decode error: {e}")
            flash(f"Terjadi kesalahan tak terduga saat decoding: {e}", 'error')
            return redirect(request.url)

        if message is None:
            flash("Tidak ditemukan pesan tersembunyi atau file rusak. (Ini mungkin terjadi jika gambar stego dimodifikasi atau metode dekode gagal).", 'error')

    return render_template('ekstrak.html', message=message)

if __name__ == '__main__':
    app.run(debug=True)