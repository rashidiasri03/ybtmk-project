"""
Senarai medan bagi modul profiling (Bahagian 2 hingga 7) dan fungsi pembantu
untuk menyimpan data borang dengan selamat.

Peraturan simpan:
  * Medan yang TIDAK dihantar oleh borang tidak disentuh (nilai lama kekal).
    Ini menghalang data import / data lama daripada terpadam secara tidak sengaja.
  * Nama input borang = nama medan model, kecuali medan jadual "Tambah Row"
    yang dihantar sebagai "<nama_medan>_data" (teks JSON).
  * Jika teks JSON jadual kosong atau rosak, data jadual lama dikekalkan.
  * Fail lama hanya dipadam SELEPAS rekod baharu berjaya disimpan.
"""
import datetime
import json

# ── Jenis medan ──────────────────────────────────────────────────
YA_TIDAK = 'ya_tidak'   # BooleanField(null=True): '1' = Ya, '0' = Tidak
TEKS = 'teks'           # CharField / TextField
NOMBOR = 'nombor'       # IntegerField
TARIKH = 'tarikh'       # DateField (format YYYY-MM-DD)
JADUAL = 'jadual'       # JSONField "Tambah Row": [["sel1", "sel2", ...], ...]
FAIL = 'fail'           # FileField

# Had nilai IntegerField dalam MySQL
_NOMBOR_MAKS = 2147483647


# ══════════════════════════════════════════════════════════════════
# SENARAI MEDAN MENGIKUT KLUSTER (ikut susunan dokumen soalan)
# ══════════════════════════════════════════════════════════════════

# BAHAGIAN 2: INFRASTRUKTUR FASILITI
MEDAN_INFRASTRUKTUR = [
    # 2.1 Bangunan & Ruang Tapak
    ('keluasan_tapak', TEKS),
    ('tahun_dibina', NOMBOR),
    ('tanah_mencukupi', YA_TIDAK),
    ('struktur_baik', YA_TIDAK),
    ('struktur_nota', TEKS),
    ('lif_berfungsi', YA_TIDAK),
    ('lif_nota', TEKS),
    ('ada_ups', YA_TIDAK),
    # 2.2 Kemudahan Fasiliti
    ('ruang_rawatan_mencukupi', YA_TIDAK),
    ('ada_ruang_rehat_pelawat', YA_TIDAK),
    ('ada_kantin', YA_TIDAK),
    ('ada_pantry', YA_TIDAK),
    ('ada_surau', YA_TIDAK),
    ('tandas_baik', YA_TIDAK),
    # 2.3 Kemudahan Tambahan & Utiliti
    ('pengudaraan_baik', YA_TIDAK),
    ('ada_aircond', YA_TIDAK),
    ('aircond_nota', TEKS),
    ('ada_kipas', YA_TIDAK),
    ('kipas_nota', TEKS),
    ('ada_parking', YA_TIDAK),
    ('parking_mencukupi', YA_TIDAK),
    ('parking_nota', TEKS),
    ('ada_kuarters', YA_TIDAK),
    ('kuarters_baik', YA_TIDAK),
    ('kuarters_nota', TEKS),
    # 2.4 Aset & Peralatan
    ('fail_aset_alih', FAIL),
    ('fail_aset_tak_alih', FAIL),
    # 2.6 Keselamatan
    ('ada_security', YA_TIDAK),
    ('ada_cctv', YA_TIDAK),
    ('json_pekerja_security', JADUAL),
    ('fail_pekerja_security', FAIL),
    # 2.7 Tindak Balas Kecemasan
    ('ada_sistem_kebakaran', YA_TIDAK),
    ('json_kebakaran_aktif', JADUAL),
    ('json_kebakaran_pasif', JADUAL),
    ('tarikh_fire_drill', TARIKH),
    ('pernah_kecemasan', YA_TIDAK),
    ('json_sejarah_kecemasan', JADUAL),
    # Wishlist
    ('fail_wishlist', FAIL),
]

# BAHAGIAN 3: ASET PERUBATAN
MEDAN_ASET_PERUBATAN = [
    # 3.1 Peralatan Perubatan & Sokongan
    ('json_peralatan', JADUAL),
    ('fail_peralatan', FAIL),
    ('json_aset_tidak_spec', JADUAL),
    ('fail_aset_tidak_spec', FAIL),
    ('consumables_mencukupi', YA_TIDAK),
    ('ubat_mencukupi', YA_TIDAK),
    ('ada_blood_bank', YA_TIDAK),
    ('ada_hemodialisis', YA_TIDAK),
    ('ada_radiologi', YA_TIDAK),
    ('ada_makmal', YA_TIDAK),
    # Wishlist
    ('fail_wishlist', FAIL),
]

# BAHAGIAN 4: PENGURUSAN SUMBER MANUSIA
MEDAN_SUMBER_MANUSIA = [
    # 4.1 Bilangan & Penempatan Staf
    ('jumlah_perjawatan', NOMBOR),
    ('fail_perjawatan', FAIL),
    ('jumlah_pengisian', NOMBOR),
    ('fail_pengisian', FAIL),
    ('jumlah_kekosongan', NOMBOR),
    ('fail_kekosongan', FAIL),
    ('json_kakitangan', JADUAL),
    ('fail_kakitangan', FAIL),
    ('ada_kakitangan_pinjaman', YA_TIDAK),
    ('nota_kakitangan_pinjaman', TEKS),
    ('ada_isu_petugas', YA_TIDAK),
    ('isu_petugas_nota', TEKS),
    ('status_pertukaran', TEKS),
    # 4.2 Penjadualan & Syif
    ('bilangan_shift', TEKS),
    ('corak_penugasan', TEKS),
    ('pengurusan_jadual', TEKS),
    ('proses_cuti', TEKS),
    ('isu_penjadualan', TEKS),
    # Wishlist
    ('fail_wishlist', FAIL),
]

# BAHAGIAN 5: PENYAMPAIAN PERKHIDMATAN
MEDAN_PERKHIDMATAN = [
    # 5.1 Operasi & Pesakit
    ('json_waktu_operasi', JADUAL),
    ('anggaran_pelawat', NOMBOR),
    ('json_program', JADUAL),
    ('fail_program', FAIL),
    ('json_penyakit', JADUAL),
    ('fail_penyakit', FAIL),
    # 5.2 Kapasiti Rawatan & Keselesaan
    ('ruang_menunggu_selesa', YA_TIDAK),
    ('ruang_menunggu_nota', TEKS),
    ('ada_wad', YA_TIDAK),
    ('wad_asing_jantina', YA_TIDAK),
    ('katil_mencukupi', YA_TIDAK),
    ('ada_kaunseling', YA_TIDAK),
    ('ada_rehabilitasi', YA_TIDAK),
    ('boleh_selesai_kes', YA_TIDAK),
    ('boleh_selesai_kes_nota', TEKS),
    ('json_fasiliti_terdekat', JADUAL),
    ('fail_fasiliti_terdekat', FAIL),
    ('anggaran_masa_tunggu', TEKS),
    # 5.3 Maklumat Tambahan
    ('ada_forensik', YA_TIDAK),
    ('sedia_makanan', YA_TIDAK),
    ('makanan_memuaskan', YA_TIDAK),
    ('makanan_nota', TEKS),
    # Wishlist
    ('fail_wishlist', FAIL),
]

# BAHAGIAN 6: KEWANGAN, KONSESI & PERANCANGAN
MEDAN_KEWANGAN = [
    # 6.1 Peruntukan Kewangan
    ('belanja_mengurus', TEKS),
    ('belanja_pembangunan', TEKS),
    # 6.2 Perkhidmatan Konsesi & Isu Utama
    ('konsesi_lancar', YA_TIDAK),
    ('isu_utama', TEKS),
    # 6.3 Perancangan Masa Depan
    ('perlu_tambah_infrastruktur', YA_TIDAK),
    ('json_infrastruktur_baru', JADUAL),
    # Wishlist
    ('fail_wishlist', FAIL),
]

# BAHAGIAN 7: SISTEM RANGKAIAN & PERALATAN DIGITAL
MEDAN_DIGITAL = [
    # 7.1 Peranti Digital
    ('peranti_mencukupi', YA_TIDAK),
    ('peranti_baik', YA_TIDAK),
    ('peranti_baik_nota', TEKS),
    ('perlu_tambah_peranti', YA_TIDAK),
    ('perlu_tambah_nota', TEKS),
    ('internet_pantas', YA_TIDAK),
    ('json_peranti', JADUAL),
    ('fail_peranti', FAIL),
    # 7.2 Sistem Pendigitalan
    ('json_sistem', JADUAL),
    # Wishlist
    ('fail_wishlist', FAIL),
]


# ══════════════════════════════════════════════════════════════════
# FUNGSI PEMBANTU
# ══════════════════════════════════════════════════════════════════

def nama_input(nama_medan, jenis):
    """Nama input borang bagi sesuatu medan."""
    return f'{nama_medan}_data' if jenis == JADUAL else nama_medan


def baca_jadual(teks_json):
    """
    Tukar teks JSON jadual "Tambah Row" kepada senarai baris.

    Pulangkan None jika teks kosong atau rosak (bermaksud: kekalkan data lama).
    Baris yang semua selnya kosong dibuang.
    """
    teks = (teks_json or '').strip()
    if not teks:
        return None
    try:
        data = json.loads(teks)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, list):
        return None

    hasil = []
    for baris in data:
        if isinstance(baris, (list, tuple)):
            sel = baris
        elif isinstance(baris, dict):
            sel = list(baris.values())
        else:
            sel = [baris]
        sel = ['' if v is None else str(v).strip() for v in sel]
        if any(sel):
            hasil.append(sel)
    return hasil


def _label(obj, nama_medan):
    try:
        return str(obj._meta.get_field(nama_medan).verbose_name).capitalize()
    except Exception:
        return nama_medan


def isi_medan_dari_borang(obj, request, senarai_medan):
    """
    Salin nilai dari request.POST / request.FILES ke dalam obj (belum disimpan).

    Pulangkan (amaran, fail_lama):
      amaran    -> senarai mesej amaran untuk dipaparkan kepada pengguna
      fail_lama -> fail lama yang perlu dipadam SELEPAS obj.save() berjaya
    """
    amaran = []
    fail_lama = []

    for nama, jenis in senarai_medan:
        # ── Fail: hanya diganti jika pengguna memuat naik fail baharu ──
        if jenis == FAIL:
            fail_baru = request.FILES.get(nama)
            if fail_baru:
                lama = getattr(obj, nama)
                if lama and lama.name:
                    fail_lama.append((lama.storage, lama.name))
                setattr(obj, nama, fail_baru)
            continue

        kunci = nama_input(nama, jenis)
        if kunci not in request.POST:
            # Medan tiada dalam borang (atau radio tidak dipilih): kekalkan nilai lama
            continue
        mentah = request.POST.get(kunci, '')

        if jenis == YA_TIDAK:
            setattr(obj, nama, True if mentah == '1' else (False if mentah == '0' else None))

        elif jenis == TEKS:
            nilai = mentah.strip()
            had = getattr(obj._meta.get_field(nama), 'max_length', None)
            if had and len(nilai) > had:
                nilai = nilai[:had]
                amaran.append(f'"{_label(obj, nama)}" terlalu panjang dan telah dipendekkan kepada {had} aksara.')
            setattr(obj, nama, nilai)

        elif jenis == NOMBOR:
            nilai = mentah.strip().replace(',', '')
            if nilai == '':
                setattr(obj, nama, None)
                continue
            try:
                nombor = int(float(nilai))
            except (ValueError, OverflowError):
                amaran.append(f'"{_label(obj, nama)}": nilai "{mentah}" bukan nombor. Nilai lama dikekalkan.')
                continue
            if abs(nombor) > _NOMBOR_MAKS:
                amaran.append(f'"{_label(obj, nama)}": nombor terlalu besar. Nilai lama dikekalkan.')
                continue
            setattr(obj, nama, nombor)

        elif jenis == TARIKH:
            nilai = mentah.strip()
            if nilai == '':
                setattr(obj, nama, None)
                continue
            try:
                setattr(obj, nama, datetime.date.fromisoformat(nilai))
            except ValueError:
                amaran.append(f'"{_label(obj, nama)}": tarikh "{nilai}" tidak sah. Nilai lama dikekalkan.')

        elif jenis == JADUAL:
            baris = baca_jadual(mentah)
            if baris is None:
                if mentah.strip():
                    amaran.append(f'Data jadual "{_label(obj, nama)}" tidak dapat dibaca. Data lama dikekalkan.')
                continue
            setattr(obj, nama, baris)

    return amaran, fail_lama


def padam_fail_lama(fail_lama):
    """Padam fail lama yang telah diganti. Ralat padam tidak menggagalkan proses."""
    for storage, nama in fail_lama:
        try:
            storage.delete(nama)
        except Exception:
            pass
