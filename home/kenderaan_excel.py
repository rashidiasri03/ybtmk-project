"""
Eksport & Import Excel Aset Kenderaan (Fasa K4).

Semua fungsi di sini TULEN (tiada pertanyaan pangkalan data) supaya mudah diuji: view menyediakan data
(senarai kenderaan, fasiliti yang dibenarkan, plat sedia ada, syarikat servis) dan menyimpan hasilnya.

Import: setiap baris disemak dahulu dan dipaparkan sebagai pratonton. Tiada apa-apa disimpan sehingga
pengguna menekan "Sahkan". Plat yang sudah wujud dalam sistem DILANGKAU (rekod sedia ada tidak disentuh).
"""
import datetime
import io
import re

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .kenderaan import TAHUN_MINIMUM, kemas_plat, normal_plat, status_kontrak, timezone_tarikh
from .models import AsetKenderaan

MAKS_BARIS_IMPORT = 1000
MAKS_SAIZ_IMPORT = 5 * 1024 * 1024
_FON_TAJUK = Font(bold=True, color='FFFFFF')
_ISI_TAJUK = PatternFill('solid', fgColor='1E3A8A')
_ISI_WAJIB = PatternFill('solid', fgColor='B91C1C')

# Lajur templat import: (kunci, tajuk, wajib, lebar)
LAJUR_IMPORT = [
    ('no_pendaftaran', 'No. Pendaftaran', True, 18),
    ('jenis_kenderaan', 'Jenis', True, 12),
    ('model_kenderaan', 'Model', True, 24),
    ('tahun_diterima', 'Tahun Diterima', True, 15),
    ('fasiliti', 'Fasiliti', True, 40),
    ('no_chasis', 'No. Enjin / Chasis', False, 22),
    ('status', 'Status Operasi', False, 22),
    ('odometer_km', 'Odometer (km)', False, 15),
    ('tarikh_servis_terakhir', 'Servis Terakhir', False, 16),
    ('tarikh_servis_seterusnya', 'Servis Seterusnya', False, 18),
    ('km_servis_seterusnya', 'Servis Seterusnya (km)', False, 20),
    ('syarikat_servis', 'Syarikat Servis', False, 32),
]


def _normal_teks(t):
    """Perbandingan nama: huruf kecil, ruang tunggal."""
    return re.sub(r'\s+', ' ', str(t or '').strip()).casefold()


def _tulis(ws, baris, lajur, nilai):
    """Tulis sel. Teks yang bermula dengan '=' disimpan sebagai TEKS (bukan formula) - elak suntikan formula."""
    sel = ws.cell(row=baris, column=lajur, value=nilai)
    if isinstance(nilai, str) and nilai.startswith('='):
        sel.data_type = 's'
    return sel


def _tajuk(ws, tajuk_lajur, wajib=()):
    for i, (tajuk, lebar) in enumerate(tajuk_lajur, start=1):
        c = ws.cell(row=1, column=i, value=tajuk)
        c.font = _FON_TAJUK
        c.fill = _ISI_WAJIB if tajuk in wajib else _ISI_TAJUK
        c.alignment = Alignment(vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = lebar
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = 'A2'


def _bait(wb):
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ── Eksport ───────────────────────────────────────────────────────────

LAJUR_EKSPORT = [
    ('No. Pendaftaran', 16), ('Jenis', 10), ('Model', 22), ('No. Enjin / Chasis', 20), ('Tahun Diterima', 10),
    ('Fasiliti', 36), ('Daerah', 16), ('Negeri', 16), ('Status Operasi', 20), ('Kesiagaan', 16), ('Sebab / Isu', 60),
    ('Odometer (km)', 14), ('Odometer Dikemas Kini', 14), ('Servis Terakhir', 14), ('Servis Seterusnya', 14),
    ('Servis Seterusnya (km)', 16), ('Semakan Terakhir', 14), ('Syarikat Servis', 30), ('Kontrak Tamat', 14), ('Status Kontrak', 14),
]
_LABEL_KONTRAK = {'tiada': 'Tiada', 'tamat': 'Tamat', 'hampir_tamat': 'Hampir tamat', 'aktif': 'Aktif'}


def eksport_xlsx(senarai, maklumat, hari_ini):
    """
    Fail .xlsx senarai kenderaan (dengan k.kesiagaan & k.semakan_terkini - lihat lampir_kesiagaan).
    maklumat: [(label, nilai)] untuk helaian "Maklumat" (skop, penapis, masa dijana).
    """
    wb = Workbook()
    ws = wb.active
    ws.title = 'Kenderaan'
    _tajuk(ws, LAJUR_EKSPORT)
    for r, k in enumerate(senarai, start=2):
        asas = getattr(k.profil_fasiliti, 'maklumat_asas', None)
        sy = k.syarikat_servis
        s = k.kesiagaan
        semakan = getattr(k, 'semakan_terkini', None)
        nilai = [
            k.no_pendaftaran, k.get_jenis_kenderaan_display(), k.model_kenderaan, k.no_chasis or None, k.tahun_diterima,
            asas.nama_fasiliti if asas else None, (asas.daerah or None) if asas else None,
            asas.get_negeri_display() if asas and asas.negeri else None,
            k.get_status_display(), s['label'], '; '.join(s['merah'] + s['kuning']) or None,
            k.odometer_km, k.odometer_dikemaskini, k.tarikh_servis_terakhir, k.tarikh_servis_seterusnya, k.km_servis_seterusnya,
            timezone_tarikh(semakan.tarikh) if semakan else None,
            sy.nama_syarikat if sy else None, sy.tarikh_tamat if sy else None, _LABEL_KONTRAK[status_kontrak(sy, hari_ini)],
        ]
        for c, v in enumerate(nilai, start=1):
            sel = _tulis(ws, r, c, v)
            if isinstance(v, datetime.date):
                sel.number_format = 'DD/MM/YYYY'
            elif isinstance(v, int) and c in (12, 16):
                sel.number_format = '#,##0'
    if senarai:
        ws.auto_filter.ref = f'A1:{get_column_letter(len(LAJUR_EKSPORT))}{len(senarai) + 1}'
    info = wb.create_sheet('Maklumat')
    info.column_dimensions['A'].width = 26
    info.column_dimensions['B'].width = 70
    for r, (label, v) in enumerate(maklumat, start=1):
        info.cell(row=r, column=1, value=label).font = Font(bold=True)
        _tulis(info, r, 2, v)
    return _bait(wb)


# ── Templat import ────────────────────────────────────────────────────

def templat_xlsx(nama_fasiliti, nama_syarikat):
    """Templat import kosong dengan senarai pilihan (Jenis, Status, Fasiliti dibenarkan, Syarikat) & arahan."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Kenderaan'
    wajib = [t for _, t, w, _ in LAJUR_IMPORT if w]
    _tajuk(ws, [(t + (' *' if w else ''), lebar) for _, t, w, lebar in LAJUR_IMPORT], [t + ' *' for t in wajib])

    senarai = wb.create_sheet('Senarai')
    kumpulan = [('Jenis', [l for _, l in AsetKenderaan.JENIS]), ('Status Operasi', [l for _, l in AsetKenderaan.STATUS]),
                ('Fasiliti', list(nama_fasiliti)), ('Syarikat Servis', list(nama_syarikat))]
    for c, (tajuk, isi) in enumerate(kumpulan, start=1):
        senarai.cell(row=1, column=c, value=tajuk).font = Font(bold=True)
        senarai.column_dimensions[get_column_letter(c)].width = 40 if c >= 3 else 22
        for r, v in enumerate(isi, start=2):
            _tulis(senarai, r, c, v)

    def pilihan(lajur_senarai, bil, lajur_templat):
        if not bil:
            return
        dv = DataValidation(type='list', formula1=f"=Senarai!${lajur_senarai}$2:${lajur_senarai}${bil + 1}", allow_blank=True,
                            showErrorMessage=True, errorTitle='Nilai tidak sah', error='Sila pilih daripada senarai.')
        ws.add_data_validation(dv)
        dv.add(f'{lajur_templat}2:{lajur_templat}{MAKS_BARIS_IMPORT + 1}')

    pilihan('A', len(AsetKenderaan.JENIS), 'B')
    pilihan('B', len(AsetKenderaan.STATUS), 'G')
    pilihan('C', len(nama_fasiliti), 'E')
    pilihan('D', len(nama_syarikat), 'L')
    for lajur in ('I', 'J'):
        for r in range(2, 202):
            ws[f'{lajur}{r}'].number_format = 'DD/MM/YYYY'

    arahan = wb.create_sheet('Arahan')
    arahan.column_dimensions['A'].width = 110
    baris = [
        'CARA MENGISI TEMPLAT IMPORT KENDERAAN',
        '',
        '1. Isi satu kenderaan setiap baris dalam helaian "Kenderaan", bermula baris 2. Jangan ubah baris tajuk.',
        '2. Lajur bertanda * (merah) WAJIB diisi: No. Pendaftaran, Jenis, Model, Tahun Diterima, Fasiliti.',
        '3. Jenis, Status Operasi, Fasiliti dan Syarikat Servis: pilih daripada senarai lungsur (helaian "Senarai").',
        '   Fasiliti dalam senarai hanya fasiliti yang anda dibenarkan mendaftar kenderaan.',
        '4. Tarikh: format DD/MM/YYYY (cth: 15/01/2027). Servis Terakhir tidak boleh pada masa hadapan.',
        f'5. Tahun Diterima: antara {TAHUN_MINIMUM} hingga tahun semasa. Odometer & km: nombor bulat sahaja.',
        '6. Status Operasi kosong = Beroperasi.',
        '7. No. pendaftaran yang SUDAH ADA dalam sistem akan DILANGKAU - rekod sedia ada tidak diubah.',
        '   Untuk mengemas kini kenderaan sedia ada, gunakan butang Edit pada halaman kenderaan.',
        f'8. Maksimum {MAKS_BARIS_IMPORT} baris setiap fail. Sistem akan memaparkan pratonton dan semakan setiap baris',
        '   sebelum apa-apa disimpan. Hanya baris yang lulus semakan disimpan selepas anda menekan "Sahkan".',
    ]
    for r, t in enumerate(baris, start=1):
        c = arahan.cell(row=r, column=1, value=t)
        if r == 1:
            c.font = Font(bold=True, size=13)
    return _bait(wb)


# ── Import: baca & semak ──────────────────────────────────────────────

def _tarikh(v):
    if v is None or v == '':
        return None, None
    if isinstance(v, datetime.datetime):
        return v.date(), None
    if isinstance(v, datetime.date):
        return v, None
    t = str(v).strip()
    for corak in ('%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d', '%d.%m.%Y'):
        try:
            return datetime.datetime.strptime(t, corak).date(), None
        except ValueError:
            pass
    return None, f'tarikh "{t}" tidak sah (guna DD/MM/YYYY)'


def _nombor(v, nama, minimum=0):
    if v is None or v == '':
        return None, None
    if isinstance(v, bool):
        return None, f'{nama} mesti nombor'
    if isinstance(v, float):
        if not v.is_integer():
            return None, f'{nama} mesti nombor bulat'
        v = int(v)
    if isinstance(v, str):
        t = v.replace(',', '').replace(' ', '').strip()
        if not re.fullmatch(r'-?\d+', t):
            return None, f'{nama} "{v}" bukan nombor'
        v = int(t)
    if not isinstance(v, int):
        return None, f'{nama} mesti nombor'
    if v < minimum:
        return None, f'{nama} tidak boleh kurang daripada {minimum}'
    return v, None


def _pilihan(v, pilihan, alias=None):
    """Padan kod atau label (tidak peka huruf besar/kecil)."""
    t = _normal_teks(v)
    if not t:
        return None
    for kod, label in pilihan:
        if t in (kod, _normal_teks(label)):
            return kod
    return (alias or {}).get(t)


_ALIAS_JENIS = {'ambulans': 'ambulan', 'ambulance': 'ambulan', 'kereta pegawai': 'kereta', 'bus': 'bas', 'trak': 'lori', 'truck': 'lori'}
_ALIAS_STATUS = {'beroperasi': 'aktif', 'aktif': 'aktif', 'penyelenggaraan': 'servis', 'servis': 'servis', 'rosak': 'rosak', 'lupus': 'lupus'}


def baca_import(kandungan, fasiliti_dibenarkan, fasiliti_semua, plat_sedia_ada, syarikat, hari_ini):
    """
    Baca & semak fail import. Pulangkan (baris, ralat_fail).
      kandungan           : bait fail .xlsx
      fasiliti_dibenarkan : {nama fasiliti: pk} yang pengguna boleh daftar kenderaan
      fasiliti_semua      : set nama semua fasiliti (untuk mesej "bukan seliaan anda")
      plat_sedia_ada      : {plat dinormalkan: nama fasiliti}
      syarikat            : {nama syarikat: pk}
    Setiap baris: {'baris', 'status' ('ok'|'langkau'|'ralat'), 'mesej': [...], 'data': {...} (boleh disiri JSON),
                   'paparan': {...} untuk jadual pratonton}
    """
    try:
        wb = load_workbook(io.BytesIO(kandungan), read_only=True, data_only=True)
    except Exception:
        return [], 'Fail tidak dapat dibaca. Pastikan fail ialah Excel (.xlsx) daripada templat sistem.'
    ws = wb['Kenderaan'] if 'Kenderaan' in wb.sheetnames else wb.worksheets[0]
    baris_semua = ws.iter_rows(values_only=True)
    try:
        tajuk = next(baris_semua)
    except StopIteration:
        return [], 'Fail kosong.'
    peta_tajuk = {_normal_teks(t).replace('*', '').strip(): i for i, t in enumerate(tajuk or ()) if t is not None}
    indeks = {}
    hilang = []
    for kunci, nama, wajib, _ in LAJUR_IMPORT:
        i = peta_tajuk.get(_normal_teks(nama))
        if i is None and wajib:
            hilang.append(nama)
        indeks[kunci] = i
    if hilang:
        return [], 'Lajur wajib tiada dalam fail: ' + ', '.join(hilang) + '. Sila guna templat yang dimuat turun dari sistem.'

    dibenarkan = {_normal_teks(n): (pk, n) for n, pk in fasiliti_dibenarkan.items()}
    semua = {_normal_teks(n) for n in fasiliti_semua}
    peta_syarikat = {_normal_teks(n): (pk, n) for n, pk in syarikat.items()}
    dalam_fail = {}
    hasil = []
    for nombor, rekod in enumerate(baris_semua, start=2):
        rekod = list(rekod or ())
        ambil = lambda k: rekod[indeks[k]] if indeks[k] is not None and indeks[k] < len(rekod) else None  # noqa: E731
        mentah = {k: ambil(k) for k, *_ in LAJUR_IMPORT}
        if all(v is None or str(v).strip() == '' for v in mentah.values()):
            continue
        if len(hasil) >= MAKS_BARIS_IMPORT:
            return hasil, f'Fail melebihi {MAKS_BARIS_IMPORT} baris. Sila bahagikan kepada beberapa fail.'
        ralat, data = [], {}

        plat = kemas_plat(str(mentah['no_pendaftaran'] or ''))
        if not normal_plat(plat):
            ralat.append('No. pendaftaran wajib diisi')
        elif len(plat) > 20:
            ralat.append('No. pendaftaran melebihi 20 aksara')
        data['no_pendaftaran'] = plat

        jenis = _pilihan(mentah['jenis_kenderaan'], AsetKenderaan.JENIS, _ALIAS_JENIS)
        if not jenis:
            ralat.append('Jenis wajib diisi (Kereta / Van / Ambulan / Bas / Lori)' if not _normal_teks(mentah['jenis_kenderaan'])
                         else f'Jenis "{mentah["jenis_kenderaan"]}" tidak dikenali')
        data['jenis_kenderaan'] = jenis

        model = str(mentah['model_kenderaan'] or '').strip()
        if not model:
            ralat.append('Model wajib diisi')
        elif len(model) > 150:
            ralat.append('Model melebihi 150 aksara')
        data['model_kenderaan'] = model

        tahun, r = _nombor(mentah['tahun_diterima'], 'Tahun diterima')
        if r:
            ralat.append(r)
        elif tahun is None:
            ralat.append('Tahun diterima wajib diisi')
        elif not (TAHUN_MINIMUM <= tahun <= hari_ini.year):
            ralat.append(f'Tahun diterima mesti antara {TAHUN_MINIMUM} dan {hari_ini.year}')
        data['tahun_diterima'] = tahun

        nf = _normal_teks(mentah['fasiliti'])
        data['fasiliti'], data['profil_fasiliti_id'] = (str(mentah['fasiliti'] or '').strip(), None)
        if not nf:
            ralat.append('Fasiliti wajib diisi')
        elif nf in dibenarkan:
            data['profil_fasiliti_id'], data['fasiliti'] = dibenarkan[nf]
        elif nf in semua:
            ralat.append(f'Fasiliti "{data["fasiliti"]}" bukan fasiliti seliaan anda')
        else:
            ralat.append(f'Fasiliti "{data["fasiliti"]}" tidak dijumpai dalam sistem')

        chasis = str(mentah['no_chasis'] or '').strip()
        if len(chasis) > 100:
            ralat.append('No. enjin / chasis melebihi 100 aksara')
        data['no_chasis'] = chasis

        if _normal_teks(mentah['status']):
            status = _pilihan(mentah['status'], AsetKenderaan.STATUS, _ALIAS_STATUS)
            if not status:
                ralat.append(f'Status "{mentah["status"]}" tidak dikenali')
        else:
            status = 'aktif'
        data['status'] = status

        for kunci, nama in (('odometer_km', 'Odometer'), ('km_servis_seterusnya', 'Servis seterusnya (km)')):
            v, r = _nombor(mentah[kunci], nama)
            if r:
                ralat.append(r)
            data[kunci] = v
        for kunci, nama in (('tarikh_servis_terakhir', 'Servis terakhir'), ('tarikh_servis_seterusnya', 'Servis seterusnya')):
            t, r = _tarikh(mentah[kunci])
            if r:
                ralat.append(f'{nama}: {r}')
            data[kunci] = t.isoformat() if t else None
        if data['tarikh_servis_terakhir'] and data['tarikh_servis_terakhir'] > hari_ini.isoformat():
            ralat.append('Servis terakhir tidak boleh pada masa hadapan')

        ns = _normal_teks(mentah['syarikat_servis'])
        data['syarikat_servis_id'], data['syarikat'] = None, ''
        if ns:
            if ns in peta_syarikat:
                data['syarikat_servis_id'], data['syarikat'] = peta_syarikat[ns]
            else:
                ralat.append(f'Syarikat servis "{mentah["syarikat_servis"]}" tidak dijumpai (daftar dahulu di Syarikat Servis)')

        status_baris, mesej = 'ok', ralat
        np_ = normal_plat(plat)
        if not ralat and np_ in plat_sedia_ada:
            status_baris = 'langkau'
            mesej = [f'Sudah didaftarkan di {plat_sedia_ada[np_] or "fasiliti lain"} - dilangkau, rekod sedia ada tidak diubah']
        elif np_ and np_ in dalam_fail:
            ralat.append(f'No. pendaftaran berganda dalam fail (sama seperti baris {dalam_fail[np_]})')
        if ralat:
            status_baris, mesej = 'ralat', ralat
        if np_ and np_ not in dalam_fail:
            dalam_fail[np_] = nombor
        hasil.append({
            'baris': nombor, 'status': status_baris, 'mesej': mesej, 'data': data,
            'paparan': {
                'plat': plat or '—', 'jenis': dict(AsetKenderaan.JENIS).get(jenis, str(mentah['jenis_kenderaan'] or '—')),
                'model': model or '—', 'tahun': tahun if tahun is not None else (mentah['tahun_diterima'] or '—'),
                'fasiliti': data['fasiliti'] or '—', 'status': dict(AsetKenderaan.STATUS).get(status, '—'),
            },
        })
    if not hasil:
        return [], 'Tiada baris data dalam fail (baris 2 dan seterusnya kosong).'
    return hasil, None


def ringkasan_import(baris):
    return {
        'ok': sum(1 for b in baris if b['status'] == 'ok'),
        'langkau': sum(1 for b in baris if b['status'] == 'langkau'),
        'ralat': sum(1 for b in baris if b['status'] == 'ralat'),
        'jumlah': len(baris),
    }
