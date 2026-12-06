"""
Paparan profil fasiliti (Bahagian 1 hingga 7) - SATU sumber untuk:
  * halaman detail Admin / JKN / Superuser   (detail_fasiliti.html)
  * halaman Top Management                   (tm_detail_fasiliti.html)
  * popup / drawer peta                      (fasiliti_api_detail -> JSON)

Label dan nombor soalan ikut dokumen "Senarai Soalan Profiling" dan borang 7 kluster.
Untuk menukar label atau menambah soalan pada paparan, ubah senarai BAHAGIAN di bawah
sahaja - ketiga-tiga paparan akan berubah serentak.
"""
import datetime

from django.urls import reverse

from .medan_profiling import (
    FAIL, MEDAN_ASET_PERUBATAN, MEDAN_DIGITAL, MEDAN_INFRASTRUKTUR, MEDAN_KEWANGAN,
    MEDAN_PERKHIDMATAN, MEDAN_SUMBER_MANUSIA,
)

# Kluster yang failnya boleh dibuka melalui paparan (pautan -> senarai medan)
MEDAN_IKUT_KLUSTER = {
    'k_infrastruktur': MEDAN_INFRASTRUKTUR,
    'k_aset_perubatan': MEDAN_ASET_PERUBATAN,
    'k_sumber_manusia': MEDAN_SUMBER_MANUSIA,
    'k_perkhidmatan': MEDAN_PERKHIDMATAN,
    'k_kewangan': MEDAN_KEWANGAN,
    'k_digital': MEDAN_DIGITAL,
}


def medan_fail_sah(kluster, medan):
    """True jika 'medan' ialah medan fail yang sah dalam 'kluster'."""
    return (medan, FAIL) in MEDAN_IKUT_KLUSTER.get(kluster, [])


# ══════════════════════════════════════════════════════════════════
# JENIS ITEM PAPARAN
# ══════════════════════════════════════════════════════════════════
def teks(label, medan, papar_pilihan=False, panjang=False):
    return {'jenis': 'teks', 'label': label, 'medan': medan, 'papar_pilihan': papar_pilihan, 'panjang': panjang}


def nombor(label, medan):
    return {'jenis': 'nombor', 'label': label, 'medan': medan}


def tarikh(label, medan):
    return {'jenis': 'tarikh', 'label': label, 'medan': medan}


def ya_tidak(label, medan, nota=None, nota_bila=False, induk=None, induk_bila=True):
    """
    Soalan Ya/Tidak. 'nota' dipaparkan bila jawapan == nota_bila (ikut logik borang).
    Jika 'induk' diberi, soalan ini hanya dipaparkan bila jawapan induk == induk_bila.
    """
    return {'jenis': 'ya_tidak', 'label': label, 'medan': medan, 'nota': nota, 'nota_bila': nota_bila,
            'induk': induk, 'induk_bila': induk_bila}


def jadual(label, medan, lajur, induk=None, induk_bila=True):
    return {'jenis': 'jadual', 'label': label, 'medan': medan, 'lajur': lajur, 'induk': induk, 'induk_bila': induk_bila}


def fail(label, medan):
    return {'jenis': 'fail', 'label': label, 'medan': medan}


def senarai(label, medan):
    """Pilihan berganda yang disimpan dipisah '|||'."""
    return {'jenis': 'senarai', 'label': label, 'medan': medan}


def kenderaan(label):
    """2.5 Aset Kenderaan: dari modul kenderaan (AsetKenderaan)."""
    return {'jenis': 'kenderaan', 'label': label, 'medan': None}


WISHLIST = ('Wishlist', [fail('Dokumen Wishlist Fasiliti', 'fail_wishlist')])


# ══════════════════════════════════════════════════════════════════
# SENARAI BAHAGIAN (ikut dokumen soalan)
# ══════════════════════════════════════════════════════════════════
BAHAGIAN = [
    {
        'no': 1, 'tajuk': 'Latar Belakang', 'sub': 'Maklumat responden dan fasiliti',
        'ikon': 'fa-id-card', 'warna': 'indigo', 'pautan': 'maklumat_asas', 'url_edit': 'home:edit_latar_belakang',
        'seksyen': [
            ('1.1 Maklumat Responden', [
                teks('i. Nama Penuh', 'nama_responden'),
                teks('ii. Jawatan', 'jawatan_responden'),
                teks('iii. No. Telefon', 'no_telefon_responden'),
                teks('iv. E-mel Rasmi', 'emel_responden'),
            ]),
            ('1.2 Maklumat Fasiliti & Lokasi', [
                teks('i. Nama Fasiliti Kesihatan', 'nama_fasiliti'),
                teks('ii. Kod Fasiliti', 'kod_fasiliti'),
                teks('iii. Kategori Fasiliti', 'kategori_fasiliti'),
                teks('iv. Jenis Fasiliti', 'jenis_fasiliti', papar_pilihan=True),
                teks('v. Alamat Penuh', 'alamat', panjang=True),
                teks('vi. Poskod', 'poskod'),
                teks('vii. Daerah / Bandar', 'daerah'),
                teks('viii. Negeri', 'negeri', papar_pilihan=True),
                teks('ix. Latitud', 'latitud'),
                teks('x. Longitud', 'longitud'),
                teks('xi. Ketua Fasiliti', 'ketua_fasiliti'),
            ]),
        ],
    },
    {
        'no': 2, 'tajuk': 'Infrastruktur Fasiliti', 'sub': 'Bangunan, kemudahan, utiliti, keselamatan dan kecemasan',
        'ikon': 'fa-building', 'warna': 'blue', 'pautan': 'k_infrastruktur', 'url_edit': 'home:edit_infrastruktur',
        'seksyen': [
            ('2.1 Bangunan & Ruang Tapak', [
                teks('i. Keluasan Tapak Fasiliti (Hektar/Ekar)', 'keluasan_tapak'),
                nombor('ii. Tahun Fasiliti Dibina', 'tahun_dibina'),
                ya_tidak('iii. Adakah keluasan mencukupi untuk menambah fasiliti?', 'tanah_mencukupi'),
                ya_tidak('iv. Adakah struktur bangunan (dinding, siling, lantai, atap) masih dalam keadaan baik?',
                         'struktur_baik', nota='struktur_nota', nota_bila=False),
                ya_tidak('v. Sekiranya fasiliti ini mempunyai lif, adakah lif berfungsi dengan baik?',
                         'lif_berfungsi', nota='lif_nota', nota_bila=False),
                ya_tidak('vi. Adakah fasiliti ini mempunyai Uninterruptible Power Supply (UPS)?', 'ada_ups'),
            ]),
            ('2.2 Kemudahan Fasiliti', [
                ya_tidak('i. Adakah ruang perkhidmatan / bilik rawatan mencukupi?', 'ruang_rawatan_mencukupi'),
                ya_tidak('ii. Adakah terdapat ruang rehat untuk pelawat?', 'ada_ruang_rehat_pelawat'),
                ya_tidak('iii. Adakah terdapat kantin / kedai (mini mart) disediakan?', 'ada_kantin'),
                ya_tidak('iv. Adakah terdapat ruangan rehat staf (pantry) disediakan?', 'ada_pantry'),
                ya_tidak('v. Adakah terdapat ruangan solat (surau/musala) disediakan?', 'ada_surau'),
                ya_tidak('vi. Adakah tandas berada dalam keadaan baik dan bersih?', 'tandas_baik'),
            ]),
            ('2.3 Kemudahan Tambahan & Utiliti', [
                ya_tidak('i. Adakah sistem pengudaraan berada dalam keadaan baik?', 'pengudaraan_baik'),
                ya_tidak('ii. Adakah terdapat penghawa dingin yang berfungsi dengan baik?',
                         'ada_aircond', nota='aircond_nota', nota_bila=False),
                ya_tidak('iii. Adakah terdapat kipas yang berfungsi dengan baik?',
                         'ada_kipas', nota='kipas_nota', nota_bila=False),
                ya_tidak('iv. Adakah terdapat kemudahan tempat letak kenderaan kepada pengunjung/pelawat?', 'ada_parking'),
                ya_tidak('v. Adakah tempat letak kenderaan mencukupi?', 'parking_mencukupi',
                         nota='parking_nota', nota_bila=False, induk='ada_parking'),
                ya_tidak('vi. Adakah fasiliti ini menyediakan kuarters/tempat tinggal kepada staf?', 'ada_kuarters'),
                ya_tidak('vii. Adakah kuarters berada dalam keadaan yang baik?', 'kuarters_baik',
                         nota='kuarters_nota', nota_bila=False, induk='ada_kuarters'),
            ]),
            ('2.4 Aset & Peralatan', [
                fail('i. Senarai Aset Alih (Unit & Keadaan)', 'fail_aset_alih'),
                fail('ii. Senarai Aset Tak Alih (Unit & Keadaan)', 'fail_aset_tak_alih'),
            ]),
            ('2.5 Aset Kenderaan', [
                kenderaan('i. Senarai Kenderaan (Unit & Keadaan)'),
            ]),
            ('2.6 Keselamatan', [
                ya_tidak('i. Adakah fasiliti ini mempunyai perkhidmatan keselamatan (security)?', 'ada_security'),
                ya_tidak('ii. Adakah fasiliti ini dilengkapi dengan CCTV?', 'ada_cctv'),
                jadual('iii. Senarai Pekerja Perkhidmatan Keselamatan', 'json_pekerja_security',
                       ['Nama Pekerja', 'Syarikat / Agensi', 'Syif (Pagi/Malam)']),
                fail('Dokumen Pekerja Keselamatan', 'fail_pekerja_security'),
            ]),
            ('2.7 Tindak Balas Kecemasan', [
                ya_tidak('i. Adakah fasiliti ini dilengkapi dengan sistem perlindungan kebakaran?', 'ada_sistem_kebakaran'),
                jadual('ii. Senarai Sistem Perlindungan Kebakaran Aktif (Unit & Keadaan)', 'json_kebakaran_aktif',
                       ['Jenis', 'Unit', 'Keadaan']),
                jadual('iii. Senarai Sistem Perlindungan Kebakaran Pasif (Unit & Keadaan)', 'json_kebakaran_pasif',
                       ['Jenis', 'Unit', 'Keadaan']),
                tarikh('iv. Tarikh terakhir latihan kebakaran (fire drill)', 'tarikh_fire_drill'),
                ya_tidak('v. Adakah fasiliti ini pernah berhadapan dengan situasi kecemasan (kebakaran, banjir, dll)?',
                         'pernah_kecemasan'),
                jadual('Butiran Situasi Kecemasan', 'json_sejarah_kecemasan',
                       ['Jenis Kecemasan', 'Tahun/Tarikh Kejadian', 'Impak / Kemusnahan'], induk='pernah_kecemasan'),
            ]),
            WISHLIST,
        ],
    },
    {
        'no': 3, 'tajuk': 'Aset Perubatan', 'sub': 'Peralatan, bekalan dan kemudahan rawatan',
        'ikon': 'fa-stethoscope', 'warna': 'teal', 'pautan': 'k_aset_perubatan', 'url_edit': 'home:edit_aset_perubatan',
        'seksyen': [
            ('3.1 Peralatan Perubatan & Sokongan', [
                jadual('i. Senarai peralatan perubatan (unit, kekerapan penggunaan & keadaan)', 'json_peralatan',
                       ['Peralatan', 'Unit', 'Kekerapan Penggunaan', 'Keadaan']),
                fail('Dokumen Senarai Peralatan', 'fail_peralatan'),
                jadual('ii. Aset/Peralatan Tidak Mengikut Spesifikasi KKM', 'json_aset_tidak_spec',
                       ['Nama Aset/Peralatan', 'Justifikasi / Catatan']),
                fail('Dokumen Senarai Aset Tidak Spec', 'fail_aset_tidak_spec'),
            ]),
            ('3.2 Bekalan & Kemudahan Rawatan', [
                ya_tidak('iii. Adakah bekalan bahan habis perubatan (medical consumable) mencukupi?', 'consumables_mencukupi'),
                ya_tidak('iv. Adakah bekalan ubat-ubatan di fasiliti ini mencukupi?', 'ubat_mencukupi'),
                ya_tidak('v. Adakah fasiliti ini mempunyai ruang penyimpanan bekalan darah?', 'ada_blood_bank'),
                ya_tidak('vi. Adakah fasiliti ini menyediakan rawatan hemodialisis?', 'ada_hemodialisis'),
                ya_tidak('vii. Adakah fasiliti ini menyediakan perkhidmatan radiologi?', 'ada_radiologi'),
                ya_tidak('viii. Adakah fasiliti ini mempunyai makmal?', 'ada_makmal'),
            ]),
            WISHLIST,
        ],
    },
    {
        'no': 4, 'tajuk': 'Pengurusan Sumber Manusia', 'sub': 'Kekuatan staf, penjadualan dan syif',
        'ikon': 'fa-users', 'warna': 'violet', 'pautan': 'k_sumber_manusia', 'url_edit': 'home:edit_pengurusan_sumber_manusia',
        'seksyen': [
            ('4.1 Bilangan & Penempatan Staf', [
                nombor('i. Jumlah Warta Perjawatan', 'jumlah_perjawatan'),
                nombor('ii. Jumlah Pengisian', 'jumlah_pengisian'),
                nombor('iii. Jumlah Kekosongan', 'jumlah_kekosongan'),
                fail('iv. Senarai Kakitangan Bernama', 'fail_kakitangan'),
                ya_tidak('v. Terdapat kakitangan pinjaman fasiliti lain?', 'ada_kakitangan_pinjaman',
                         nota='nota_kakitangan_pinjaman', nota_bila=True),
                ya_tidak('vi. Terdapat isu / krisis kepada petugas?', 'ada_isu_petugas',
                         nota='isu_petugas_nota', nota_bila=True),
                teks('vii. Status pertukaran perjawatan petugas dalam setahun', 'status_pertukaran'),
            ]),
            ('4.2 Penjadualan & Syif', [
                senarai('i. Bilangan Shift Kerja', 'bilangan_shift'),
                senarai('ii. Corak Penugasan / Penjadualan Syif', 'corak_penugasan'),
                senarai('iii. Pengurusan Jadual (Duty Roster)', 'pengurusan_jadual'),
                senarai('iv. Proses Merekod Masa Cuti', 'proses_cuti'),
                senarai('v. Isu Penjadualan & Syif', 'isu_penjadualan'),
            ]),
            WISHLIST,
        ],
    },
    {
        'no': 5, 'tajuk': 'Penyampaian Perkhidmatan', 'sub': 'Operasi, kapasiti rawatan dan keselesaan pesakit',
        'ikon': 'fa-briefcase-medical', 'warna': 'rose', 'pautan': 'k_perkhidmatan', 'url_edit': 'home:edit_penyampaian_perkhidmatan',
        'seksyen': [
            ('5.1 Operasi & Pesakit', [
                jadual('i. Waktu Operasi', 'json_waktu_operasi', ['Hari', 'Waktu Mula', 'Waktu Tamat']),
                nombor('ii. Anggaran Pelawat Sehari', 'anggaran_pelawat'),
                fail('iii. Program / Perkhidmatan Disediakan', 'fail_program'),
                fail('iv. Jenis Penyakit Kerap Dilaporkan', 'fail_penyakit'),
            ]),
            ('5.2 Kapasiti Rawatan & Keselesaan', [
                ya_tidak('i. Adakah ruang menunggu mencukupi dan selesa?', 'ruang_menunggu_selesa',
                         nota='ruang_menunggu_nota', nota_bila=False),
                ya_tidak('ii. Adakah fasiliti ini menyediakan wad untuk pesakit?', 'ada_wad'),
                ya_tidak('iii. Adakah wad lelaki dan perempuan diasingkan?', 'wad_asing_jantina'),
                ya_tidak('iv. Adakah katil wad mencukupi untuk pesakit?', 'katil_mencukupi'),
                ya_tidak('v. Adakah fasiliti ini menyediakan perkhidmatan kaunseling?', 'ada_kaunseling'),
                ya_tidak('vi. Adakah fasiliti ini menyediakan perkhidmatan rehabilitasi?', 'ada_rehabilitasi'),
                ya_tidak('vii. Adakah rawatan bagi setiap penyakit dapat diselesaikan sepenuhnya?', 'boleh_selesai_kes',
                         nota='boleh_selesai_kes_nota', nota_bila=False),
                fail('viii. Senarai Fasiliti Terdekat (Nama, Jenis, Jarak)', 'fail_fasiliti_terdekat'),
                teks('ix. Anggaran Masa Menunggu Rawatan', 'anggaran_masa_tunggu'),
            ]),
            ('5.3 Maklumat Tambahan', [
                ya_tidak('i. Adakah fasiliti ini mempunyai unit forensik (bilik jenazah)?', 'ada_forensik'),
                ya_tidak('ii. Adakah fasiliti ini menyediakan perkhidmatan makanan?', 'sedia_makanan'),
                ya_tidak('iii. Adakah kualiti perkhidmatan makanan memuaskan?', 'makanan_memuaskan',
                         nota='makanan_nota', nota_bila=False, induk='sedia_makanan'),
            ]),
            WISHLIST,
        ],
    },
    {
        'no': 6, 'tajuk': 'Kewangan, Konsesi & Perancangan', 'sub': 'Peruntukan, konsesi dan perancangan masa depan',
        'ikon': 'fa-chart-line', 'warna': 'amber', 'pautan': 'k_kewangan', 'url_edit': 'home:edit_kewangan_perancangan',
        'seksyen': [
            ('6.1 Peruntukan Kewangan', [
                teks('i. Belanja Mengurus (Operational Expenditure)', 'belanja_mengurus'),
                teks('ii. Belanja Pembangunan (Development Expenditure)', 'belanja_pembangunan'),
            ]),
            ('6.2 Perkhidmatan Konsesi & Isu Utama', [
                ya_tidak('i. Adakah perkhidmatan penyelenggaraan konsesi berjalan lancar?', 'konsesi_lancar'),
                teks('ii. Isu/masalah utama berkaitan penyampaian fasiliti ini', 'isu_utama', panjang=True),
                ya_tidak('iii. Adakah fasiliti ini memerlukan penambahan infrastruktur/peralatan baharu?',
                         'perlu_tambah_infrastruktur'),
                jadual('Senarai Infrastruktur/Peralatan Baharu', 'json_infrastruktur_baru',
                       ['Infrastruktur / Peralatan', 'Justifikasi'], induk='perlu_tambah_infrastruktur'),
            ]),
            WISHLIST,
        ],
    },
    {
        'no': 7, 'tajuk': 'Sistem Rangkaian & Peralatan Digital', 'sub': 'Peranti, internet dan sistem pendigitalan',
        'ikon': 'fa-laptop', 'warna': 'slate', 'pautan': 'k_digital', 'url_edit': 'home:edit_sistem_digital',
        'seksyen': [
            ('7.1 Peranti Digital', [
                ya_tidak('i. Adakah peranti/peralatan komputer mencukupi untuk kegunaan staf?', 'peranti_mencukupi'),
                ya_tidak('ii. Adakah peranti/peralatan komputer dalam keadaan baik dan dikemas kini?', 'peranti_baik',
                         nota='peranti_baik_nota', nota_bila=False),
                ya_tidak('iii. Adakah terdapat keperluan penambahan atau penggantian peranti/gajet?', 'perlu_tambah_peranti',
                         nota='perlu_tambah_nota', nota_bila=True),
                ya_tidak('iv. Adakah rangkaian telekomunikasi/internet mudah dicapai di fasiliti ini?', 'internet_pantas'),
                fail('v. Senarai Peranti Digital', 'fail_peranti'),
            ]),
            ('7.2 Sistem Pendigitalan', [
                jadual('i. Senarai Sistem yang digunakan di Fasiliti', 'json_sistem',
                       ['Nama Sistem', 'Kegunaan / Modul Utama', 'Status']),
            ]),
            WISHLIST,
        ],
    },
]


# ══════════════════════════════════════════════════════════════════
# BINA PAPARAN
# ══════════════════════════════════════════════════════════════════
def _teks_nilai(obj, item):
    nilai = getattr(obj, item['medan'], None) if obj else None
    if item.get('papar_pilihan') and obj is not None and nilai:
        papar = getattr(obj, f"get_{item['medan']}_display", None)
        if papar:
            nilai = papar()
    if nilai is None:
        return ''
    if isinstance(nilai, float):
        return f'{nilai:.6f}'.rstrip('0').rstrip('.')
    return str(nilai).strip()


def _baris_jadual(nilai, bil_lajur):
    if not isinstance(nilai, list):
        return []
    hasil = []
    for baris in nilai:
        if isinstance(baris, dict):
            baris = list(baris.values())
        elif not isinstance(baris, (list, tuple)):
            baris = [baris]
        sel = ['' if v is None else str(v) for v in baris]
        if any(s.strip() for s in sel):
            sel += [''] * (bil_lajur - len(sel))
            hasil.append(sel)
    return hasil


def _bina_item(fp, obj, item, nama_pautan):
    """Pulangkan dict item paparan, atau None jika item tidak berkaitan (soalan susulan)."""
    jenis = item['jenis']
    hasil = {'jenis': jenis, 'label': item['label'], 'ada': False}

    # Soalan susulan: hanya dipaparkan bila jawapan induk sepadan
    if item.get('induk'):
        induk = getattr(obj, item['induk'], None) if obj else None
        if induk is not item['induk_bila']:
            return None

    if jenis == 'ya_tidak':
        nilai = getattr(obj, item['medan'], None) if obj else None
        hasil['ya'] = nilai if isinstance(nilai, bool) else None
        hasil['nilai'] = {True: 'Ya', False: 'Tidak'}.get(hasil['ya'], '')
        hasil['ada'] = hasil['ya'] is not None
        nota = ''
        if item.get('nota') and hasil['ya'] is item['nota_bila']:
            nota = (getattr(obj, item['nota'], '') or '').strip()
        hasil['nota'] = nota

    elif jenis in ('teks', 'nombor'):
        hasil['nilai'] = _teks_nilai(obj, item)
        hasil['panjang'] = item.get('panjang', False)
        hasil['ada'] = hasil['nilai'] != ''

    elif jenis == 'tarikh':
        nilai = getattr(obj, item['medan'], None) if obj else None
        hasil['nilai'] = nilai.strftime('%d/%m/%Y') if isinstance(nilai, datetime.date) else ''
        hasil['ada'] = hasil['nilai'] != ''

    elif jenis == 'senarai':
        mentah = (getattr(obj, item['medan'], '') or '') if obj else ''
        hasil['senarai'] = [s.strip() for s in mentah.split('|||') if s.strip()]
        hasil['ada'] = bool(hasil['senarai'])

    elif jenis == 'jadual':
        lajur = item['lajur']
        hasil['lajur'] = lajur
        hasil['baris'] = _baris_jadual(getattr(obj, item['medan'], None) if obj else None, len(lajur))
        hasil['ada'] = bool(hasil['baris'])

    elif jenis == 'fail':
        f = getattr(obj, item['medan'], None) if obj else None
        nama = f.name if f else ''
        hasil['nama_fail'] = nama.rsplit('/', 1)[-1] if nama else ''
        hasil['url'] = reverse('home:fail_profil', args=[fp.pk, nama_pautan, item['medan']]) if nama else ''
        hasil['url_pratonton'] = reverse('home:pratonton_fail_profil', args=[fp.pk, nama_pautan, item['medan']]) if nama else ''
        hasil['ada'] = bool(nama)

    elif jenis == 'kenderaan':
        from .kenderaan import lampir_kesiagaan  # import lewat: elak import berpusing
        hasil['lajur'] = ['Jenis', 'Model', 'No. Pendaftaran', 'Tahun Diterima', 'Status', 'Kesiagaan']
        senarai = lampir_kesiagaan(list(fp.senarai_kenderaan.select_related('syarikat_servis')
                                        .order_by('jenis_kenderaan', 'no_pendaftaran'))) if fp.pk else []
        hasil['baris'] = [
            [k.get_jenis_kenderaan_display(), k.model_kenderaan, k.no_pendaftaran, str(k.tahun_diterima), k.get_status_display(),
             k.kesiagaan['label']]
            for k in senarai
        ]
        hasil['ada'] = bool(hasil['baris'])

    return hasil


def bina_paparan(fp):
    """
    Bina struktur paparan bagi satu FacilityProfile. Hasilnya boleh terus digunakan
    oleh templat (_paparan_profil.html) atau dihantar sebagai JSON (popup peta).
    """
    keputusan = []
    for b in BAHAGIAN:
        obj = getattr(fp, b['pautan'], None)
        seksyen = []
        dijawab = jumlah = 0
        for tajuk_seksyen, items in b['seksyen']:
            senarai_item = []
            for item in items:
                hasil = _bina_item(fp, obj, item, b['pautan'])
                if hasil is None:
                    continue
                senarai_item.append(hasil)
                jumlah += 1
                dijawab += 1 if hasil['ada'] else 0
            seksyen.append({'tajuk': tajuk_seksyen, 'item': senarai_item})
        keputusan.append({
            'no': b['no'], 'tajuk': b['tajuk'], 'sub': b['sub'], 'ikon': b['ikon'], 'warna': b['warna'],
            'url_edit': reverse(b['url_edit'], args=[fp.pk]) if fp.pk else '',
            'ada_data': obj is not None, 'dijawab': dijawab, 'jumlah': jumlah,
            'seksyen': seksyen,
        })
    return keputusan
