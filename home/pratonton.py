"""
Pratonton kandungan fail yang dimuat naik dalam profil fasiliti.

PDF dan imej dipaparkan terus oleh pelayar (melalui views.fail_profil).
Excel (.xlsx/.xlsm), CSV dan Word (.docx) dibaca di pelayan dan dipulangkan sebagai
data ringkas (jadual / perenggan) untuk dipaparkan dalam tetingkap pratonton.
Fail .xls dan .doc (format lama) tidak dapat dipratonton - pengguna diminta memuat turun.

Modul ini tidak bergantung pada Django supaya mudah diuji.
"""
import csv
import io
import os
import zipfile
from datetime import date, datetime, time
from xml.etree import ElementTree

HAD_SAIZ = 5 * 1024 * 1024        # fail lebih besar tidak dibaca untuk pratonton
HAD_BARIS = 300                    # baris maksimum setiap helaian
HAD_LAJUR = 30                     # lajur maksimum
HAD_HELAIAN = 10                   # helaian maksimum
HAD_PERENGGAN = 600                # perenggan maksimum (Word)
HAD_AKSARA_SEL = 500               # aksara maksimum setiap sel
HAD_XML_WORD = 30 * 1024 * 1024    # saiz document.xml selepas dinyahmampat (elak 'zip bomb')

JENIS_IKUT_SAMBUNGAN = {
    '.pdf': 'pdf',
    '.png': 'imej', '.jpg': 'imej', '.jpeg': 'imej', '.gif': 'imej', '.webp': 'imej',
    '.xlsx': 'excel', '.xlsm': 'excel',
    '.csv': 'csv',
    '.docx': 'word',
}

SEBAB_TIADA = {
    '.xls': 'Fail Excel format lama (.xls) tidak dapat dipratonton. Sila muat turun untuk membukanya.',
    '.doc': 'Fail Word format lama (.doc) tidak dapat dipratonton. Sila muat turun untuk membukanya.',
}


def jenis_pratonton(nama_fail):
    """'pdf' | 'imej' | 'excel' | 'csv' | 'word' atau None jika tiada pratonton."""
    return JENIS_IKUT_SAMBUNGAN.get(os.path.splitext(nama_fail or '')[1].lower())


def sebab_tiada_pratonton(nama_fail):
    samb = os.path.splitext(nama_fail or '')[1].lower()
    return SEBAB_TIADA.get(samb, 'Pratonton tidak tersedia untuk jenis fail ini. Sila muat turun untuk membukanya.')


def format_sel(nilai):
    """Nilai sel -> teks untuk paparan."""
    if nilai is None:
        return ''
    if isinstance(nilai, bool):
        return 'Ya' if nilai else 'Tidak'
    if isinstance(nilai, datetime):
        return nilai.strftime('%d/%m/%Y') if nilai.time() == time(0) else nilai.strftime('%d/%m/%Y %H:%M')
    if isinstance(nilai, date):
        return nilai.strftime('%d/%m/%Y')
    if isinstance(nilai, time):
        return nilai.strftime('%H:%M')
    if isinstance(nilai, float):
        if nilai.is_integer():
            return str(int(nilai))
        return f'{nilai:.10g}'
    teks = str(nilai).strip()
    return teks if len(teks) <= HAD_AKSARA_SEL else teks[:HAD_AKSARA_SEL] + '…'


def _kemas_baris(senarai_baris):
    """Buang lajur kosong di hujung dan baris kosong di hujung."""
    while senarai_baris and not any(senarai_baris[-1]):
        senarai_baris.pop()
    lebar = max((max((i + 1 for i, c in enumerate(b) if c), default=0) for b in senarai_baris), default=0)
    return [b[:lebar] + [''] * (lebar - len(b[:lebar])) for b in senarai_baris]


def baca_excel(kandungan):
    """Senarai helaian: [{'nama', 'baris', 'dipotong_baris', 'dipotong_lajur'}]."""
    from openpyxl import load_workbook

    buku = load_workbook(io.BytesIO(kandungan), read_only=True, data_only=True)
    try:
        helaian = []
        semua = buku.worksheets
        for ws in semua[:HAD_HELAIAN]:
            if getattr(ws, 'sheet_state', 'visible') != 'visible':
                continue
            baris, dipotong_baris, dipotong_lajur = [], False, False
            for i, r in enumerate(ws.iter_rows(values_only=True)):
                if i >= HAD_BARIS:
                    dipotong_baris = True
                    break
                r = list(r or ())
                if len(r) > HAD_LAJUR and any(v is not None for v in r[HAD_LAJUR:]):
                    dipotong_lajur = True
                baris.append([format_sel(v) for v in r[:HAD_LAJUR]])
            helaian.append({'nama': ws.title, 'baris': _kemas_baris(baris),
                            'dipotong_baris': dipotong_baris, 'dipotong_lajur': dipotong_lajur})
        return {'jenis': 'jadual', 'helaian': helaian, 'helaian_lebih': len(semua) > HAD_HELAIAN}
    finally:
        buku.close()


def baca_csv(kandungan):
    for pengekod in ('utf-8-sig', 'cp1252', 'latin-1'):
        try:
            teks = kandungan.decode(pengekod)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialek = csv.Sniffer().sniff(teks[:4096], delimiters=',;\t|')
    except csv.Error:
        dialek = csv.excel
    baris, dipotong_baris, dipotong_lajur = [], False, False
    for i, r in enumerate(csv.reader(io.StringIO(teks), dialek)):
        if i >= HAD_BARIS:
            dipotong_baris = True
            break
        if len(r) > HAD_LAJUR:
            dipotong_lajur = True
        baris.append([format_sel(c) for c in r[:HAD_LAJUR]])
    return {'jenis': 'jadual', 'helaian_lebih': False, 'helaian': [
        {'nama': 'CSV', 'baris': _kemas_baris(baris), 'dipotong_baris': dipotong_baris, 'dipotong_lajur': dipotong_lajur}]}


_W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def baca_word(kandungan):
    """Teks perenggan dan jadual dari word/document.xml (.docx)."""
    with zipfile.ZipFile(io.BytesIO(kandungan)) as z:
        maklumat = z.getinfo('word/document.xml')
        if maklumat.file_size > HAD_XML_WORD:
            raise ValueError('document.xml terlalu besar')
        akar = ElementTree.fromstring(z.read(maklumat))

    def teks_perenggan(p):
        bahagian = []
        for el in p.iter():
            if el.tag == _W + 't' and el.text:
                bahagian.append(el.text)
            elif el.tag == _W + 'tab':
                bahagian.append('\t')
            elif el.tag in (_W + 'br', _W + 'cr'):
                bahagian.append('\n')
        return ''.join(bahagian).strip()

    blok, dipotong = [], False
    badan = akar.find(_W + 'body')
    for el in (list(badan) if badan is not None else []):
        if len(blok) >= HAD_PERENGGAN:
            dipotong = True
            break
        if el.tag == _W + 'p':
            t = teks_perenggan(el)
            if t:
                blok.append({'jenis': 'perenggan', 'teks': t[:5000]})
        elif el.tag == _W + 'tbl':
            baris = []
            for tr in el.iter(_W + 'tr'):
                if len(baris) >= HAD_BARIS:
                    break
                sel = [format_sel(' '.join(filter(None, (teks_perenggan(p) for p in tc.iter(_W + 'p')))))
                       for tc in tr.findall(_W + 'tc')][:HAD_LAJUR]
                baris.append(sel)
            baris = _kemas_baris(baris)
            if baris:
                blok.append({'jenis': 'jadual', 'baris': baris})
    return {'jenis': 'dokumen', 'blok': blok, 'dipotong': dipotong}


def bina_pratonton(jenis, kandungan):
    """Data pratonton untuk 'excel' / 'csv' / 'word'."""
    if jenis == 'excel':
        return baca_excel(kandungan)
    if jenis == 'csv':
        return baca_csv(kandungan)
    if jenis == 'word':
        return baca_word(kandungan)
    raise ValueError(jenis)
