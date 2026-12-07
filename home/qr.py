"""
Penjana Kod QR tulen Python (tiada pakej luar) - Fasa K4.

Mod bait (UTF-8), tahap pembetulan ralat M (~15%), versi 1-10 dipilih automatik (sehingga 213 bait).
Cukup untuk URL Semakan Kesiagaan kenderaan. Mengikut ISO/IEC 18004.

    matriks = qr.jana('https://contoh/aset-kenderaan/1/semakan/')   # senarai baris [True/False]
    svg = qr.svg('https://...', saiz_modul=4)                       # rentetan <svg> (zon senyap 4 modul)
"""

# Versi -> (blok [(bilangan blok, kod kata data setiap blok)], kod kata EC setiap blok)  - tahap M
_JADUAL_M = {
    1: ([(1, 16)], 10), 2: ([(1, 28)], 16), 3: ([(1, 44)], 26), 4: ([(2, 32)], 18), 5: ([(2, 43)], 24),
    6: ([(4, 27)], 16), 7: ([(4, 31)], 18), 8: ([(2, 38), (2, 39)], 22), 9: ([(3, 36), (2, 37)], 22),
    10: ([(4, 43), (1, 44)], 26),
}
_PENJAJARAN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42],
               9: [6, 26, 46], 10: [6, 28, 50]}
_BAKI_BIT = {1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7, 7: 0, 8: 0, 9: 0, 10: 0}

# ── Medan Galois GF(256), polinomial 0x11D ──
_EKSP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EKSP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EKSP[_i] = _EKSP[_i - 255]


def _darab(a, b):
    return 0 if a == 0 or b == 0 else _EKSP[_LOG[a] + _LOG[b]]


def _penjana_rs(n):
    g = [1]
    for i in range(n):
        g2 = [0] * (len(g) + 1)
        for j, c in enumerate(g):
            g2[j] ^= c
            g2[j + 1] ^= _darab(c, _EKSP[i])
        g = g2
    return g


def _kod_ec(data, n):
    """Kod kata pembetulan ralat Reed-Solomon (n bait) bagi blok data."""
    g = _penjana_rs(n)
    baki = list(data) + [0] * n
    for i in range(len(data)):
        c = baki[i]
        if c:
            for j in range(1, len(g)):
                baki[i + j] ^= _darab(g[j], c)
    return baki[len(data):]


def _kapasiti(versi):
    blok, _ = _JADUAL_M[versi]
    return sum(b * d for b, d in blok)


def _pilih_versi(bil_bait):
    for v in range(1, 11):
        bit_kiraan = 8 if v <= 9 else 16
        if 4 + bit_kiraan + 8 * bil_bait <= _kapasiti(v) * 8:
            return v
    raise ValueError('Teks terlalu panjang untuk kod QR (maksimum 213 bait).')


def _aliran_bit(data, versi):
    bit = []

    def tambah(nilai, panjang):
        bit.extend((nilai >> (panjang - 1 - i)) & 1 for i in range(panjang))

    tambah(0b0100, 4)                                   # mod bait
    tambah(len(data), 8 if versi <= 9 else 16)
    for b in data:
        tambah(b, 8)
    jumlah = _kapasiti(versi) * 8
    tambah(0, min(4, jumlah - len(bit)))                # penamat
    while len(bit) % 8:
        bit.append(0)
    bait = [int(''.join(map(str, bit[i:i + 8])), 2) for i in range(0, len(bit), 8)]
    pad = (0xEC, 0x11)
    i = 0
    while len(bait) < _kapasiti(versi):
        bait.append(pad[i % 2])
        i += 1
    return bait


def _jalin(bait, versi):
    """Bahagi kepada blok, kira EC, kemudian jalin (interleave) seperti piawai."""
    blok_spec, n_ec = _JADUAL_M[versi]
    blok_data, i = [], 0
    for bil, panjang in blok_spec:
        for _ in range(bil):
            blok_data.append(bait[i:i + panjang])
            i += panjang
    blok_ec = [_kod_ec(b, n_ec) for b in blok_data]
    hasil = []
    for j in range(max(len(b) for b in blok_data)):
        hasil.extend(b[j] for b in blok_data if j < len(b))
    for j in range(n_ec):
        hasil.extend(b[j] for b in blok_ec)
    return hasil


def _bch(nilai, poli, darjah_poli):
    nilai <<= darjah_poli
    while nilai.bit_length() > darjah_poli:
        nilai ^= poli << (nilai.bit_length() - poli.bit_length())
    return nilai


def _bit_format(topeng):
    data = (0b00 << 3) | topeng                          # tahap M = 00
    return ((data << 10) | _bch(data, 0x537, 10)) ^ 0x5412


def _bit_versi(versi):
    return (versi << 12) | _bch(versi, 0x1F25, 12)


_TOPENG = [
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
]


def _asas(versi):
    """Matriks dengan corak fungsi; 'tetap' menandakan modul yang bukan data."""
    n = 17 + 4 * versi
    m = [[False] * n for _ in range(n)]
    tetap = [[False] * n for _ in range(n)]

    def letak(r, c, v):
        m[r][c] = v
        tetap[r][c] = True

    for (r0, c0) in ((0, 0), (0, n - 7), (n - 7, 0)):       # corak pencari + pemisah
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if 0 <= r < n and 0 <= c < n:
                    dalam = 0 <= dr <= 6 and 0 <= dc <= 6
                    v = dalam and (dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4))
                    letak(r, c, v)
    for i in range(8, n - 8):                               # corak pemasaan
        letak(6, i, i % 2 == 0)
        letak(i, 6, i % 2 == 0)
    pos = _PENJAJARAN[versi]                                # corak penjajaran (kecuali 3 bucu pencari)
    akhir = len(pos) - 1
    for i, r in enumerate(pos):
        for j, c in enumerate(pos):
            if (i, j) in ((0, 0), (0, akhir), (akhir, 0)):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    letak(r + dr, c + dc, max(abs(dr), abs(dc)) != 1)
    for i in range(9):                                      # rizab maklumat format
        if not tetap[8][i]:
            letak(8, i, False)
        if not tetap[i][8]:
            letak(i, 8, False)
    for i in range(8):
        letak(8, n - 1 - i, False)
        letak(n - 1 - i, 8, False)
    letak(n - 8, 8, True)                                   # modul gelap (selepas rizab format)
    if versi >= 7:                                          # rizab maklumat versi
        for i in range(18):
            letak(n - 11 + i % 3, i // 3, False)
            letak(i // 3, n - 11 + i % 3, False)
    return m, tetap


def _letak_data(m, tetap, kod_kata, versi):
    n = len(m)
    bit = []
    for b in kod_kata:
        bit.extend((b >> (7 - i)) & 1 for i in range(8))
    bit.extend([0] * _BAKI_BIT[versi])
    i, ke_atas, c = 0, True, n - 1
    while c > 0:
        if c == 6:
            c -= 1
        baris = range(n - 1, -1, -1) if ke_atas else range(n)
        for r in baris:
            for cc in (c, c - 1):
                if not tetap[r][cc]:
                    m[r][cc] = bool(bit[i]) if i < len(bit) else False
                    i += 1
        ke_atas = not ke_atas
        c -= 2


def _tulis_format(m, topeng, versi):
    n = len(m)
    f = _bit_format(topeng)
    b = [(f >> i) & 1 for i in range(15)]                  # b[0] = bit paling kecil
    # Salinan 1 (sekitar pencari kiri-atas)
    tempat1 = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8), (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
    for i, (r, c) in enumerate(tempat1):
        m[r][c] = bool(b[14 - i])
    # Salinan 2: kanan-atas (bit 0-7) & kiri-bawah (bit 8-14); modul gelap di (n-8, 8) tidak disentuh
    for i in range(8):
        m[8][n - 1 - i] = bool(b[i])
    for i in range(7):
        m[n - 1 - i][8] = bool(b[14 - i])
    if versi >= 7:
        v = _bit_versi(versi)
        for i in range(18):
            bit = bool((v >> i) & 1)
            m[n - 11 + i % 3][i // 3] = bit
            m[i // 3][n - 11 + i % 3] = bit


def _penalti(m):
    n = len(m)
    skor = 0
    for grid in (m, [list(x) for x in zip(*m)]):           # peraturan 1: larian >= 5 sama warna
        for baris in grid:
            larian, sebelum = 1, baris[0]
            for v in baris[1:]:
                if v == sebelum:
                    larian += 1
                else:
                    if larian >= 5:
                        skor += larian - 2
                    larian, sebelum = 1, v
            if larian >= 5:
                skor += larian - 2
    for r in range(n - 1):                                  # peraturan 2: blok 2x2
        for c in range(n - 1):
            if m[r][c] == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1]:
                skor += 3
    corak = ([True, False, True, True, True, False, True, False, False, False, False],
             [False, False, False, False, True, False, True, True, True, False, True])
    for grid in (m, [list(x) for x in zip(*m)]):           # peraturan 3: corak seperti pencari
        for baris in grid:
            for c in range(n - 10):
                if baris[c:c + 11] in corak:
                    skor += 40
    gelap = sum(sum(1 for v in baris if v) for baris in m)  # peraturan 4: nisbah gelap
    skor += abs(gelap * 20 - n * n * 10) // (n * n) * 10
    return skor


def jana(teks):
    """Matriks QR (senarai baris boolean, True = gelap) bagi teks."""
    data = teks.encode('utf-8')
    versi = _pilih_versi(len(data))
    kod_kata = _jalin(_aliran_bit(data, versi), versi)
    terbaik = None
    for t in range(8):
        m, tetap = _asas(versi)
        _letak_data(m, tetap, kod_kata, versi)
        uji = _TOPENG[t]
        for r in range(len(m)):
            for c in range(len(m)):
                if not tetap[r][c] and uji(r, c):
                    m[r][c] = not m[r][c]
        _tulis_format(m, t, versi)
        skor = _penalti(m)
        if terbaik is None or skor < terbaik[0]:
            terbaik = (skor, m)
    return terbaik[1]


def svg(teks, saiz_modul=4, zon_senyap=4, warna='#000000'):
    """Rentetan SVG (satu <path>) - tajam pada sebarang saiz cetakan."""
    m = jana(teks)
    n = len(m)
    sisi = (n + 2 * zon_senyap) * saiz_modul
    laluan = []
    for r, baris in enumerate(m):
        c = 0
        while c < n:
            if baris[c]:
                mula = c
                while c < n and baris[c]:
                    c += 1
                laluan.append(f'M{(mula + zon_senyap) * saiz_modul},{(r + zon_senyap) * saiz_modul}'
                              f'h{(c - mula) * saiz_modul}v{saiz_modul}h-{(c - mula) * saiz_modul}z')
            else:
                c += 1
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {sisi} {sisi}" shape-rendering="crispEdges" '
            f'role="img" aria-label="Kod QR"><rect width="100%" height="100%" fill="#ffffff"/>'
            f'<path fill="{warna}" d="{"".join(laluan)}"/></svg>')
