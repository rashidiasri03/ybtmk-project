"""
Modul Aset Kenderaan - SATU sumber untuk peraturan akses dan kiraan KPI.

Peranan (lihat menu_utama.peranan_pengguna):
  superuser : semua kenderaan, boleh tambah/ubah/padam, urus syarikat servis
  admin     : semua kenderaan, boleh tambah/ubah, urus syarikat servis (tidak boleh padam)
  jkn       : kenderaan fasiliti seliaan sahaja, boleh tambah/ubah (lupus = tukar status)
  tm        : semua kenderaan, baca sahaja
  pengguna  : seperti JKN (fasiliti yang diperuntukkan sahaja)

Kesiagaan (Fasa K2) - dikira automatik, tiada input manual (lihat kira_kesiagaan):
  siaga       : Beroperasi, servis tidak tertunggak dan (ambulans) semakan <= N hari dengan semua item wajib OK
  tindakan    : Beroperasi tetapi servis hampir jatuh tempoh, semakan lapuk/tiada, jadual servis belum diisi,
                item tidak wajib gagal, atau kontrak servis tamat / hampir tamat
  tidak_siaga : Rosak, dalam penyelenggaraan, servis tertunggak, atau item wajib gagal pada semakan terakhir
  lupus       : dikecualikan daripada KPI
"""
import datetime
import math
import re
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Count, OuterRef, Q, Subquery, Value
from django.db.models.functions import Replace, Upper

from .menu_utama import peranan_pengguna
from .models import AsetKenderaan, FacilityProfile, ItemSemakanKesiagaan, SemakanKesiagaan, TetapanKesiagaan

HARI_AMARAN_KONTRAK = 60          # kontrak "hampir tamat" jika tamat dalam tempoh ini
TAHUN_MINIMUM = 1970              # had bawah tahun diterima


def _hari_ini():
    """Tarikh hari ini di Malaysia (pelayan Render menggunakan UTC - 8 jam di belakang)."""
    from zoneinfo import ZoneInfo
    return datetime.datetime.now(ZoneInfo('Asia/Kuala_Lumpur')).date()


hari_ini_malaysia = _hari_ini


def fasiliti_seliaan(user):
    """Nama fasiliti yang diperuntukkan kepada pengguna (JKN / pengguna biasa)."""
    return list(getattr(getattr(user, 'profile', None), 'assigned_facility_names', None) or [])


def lihat_semua(user):
    return peranan_pengguna(user) in ('superuser', 'admin', 'tm')


def skop_kenderaan(user):
    """Kenderaan yang boleh DILIHAT oleh pengguna."""
    qs = AsetKenderaan.objects.select_related('profil_fasiliti__maklumat_asas', 'syarikat_servis', 'dikemaskini_oleh')
    if lihat_semua(user):
        return qs
    return qs.filter(profil_fasiliti__maklumat_asas__nama_fasiliti__in=fasiliti_seliaan(user))


def skop_fasiliti_daftar(user):
    """Fasiliti yang boleh dipilih semasa mendaftar / mengemas kini kenderaan."""
    peranan = peranan_pengguna(user)
    qs = FacilityProfile.objects.select_related('maklumat_asas').order_by('maklumat_asas__nama_fasiliti')
    if peranan in ('superuser', 'admin'):
        return qs
    if peranan == 'tm':
        return qs.none()
    return qs.filter(maklumat_asas__nama_fasiliti__in=fasiliti_seliaan(user))


def boleh_tambah(user):
    peranan = peranan_pengguna(user)
    return peranan in ('superuser', 'admin') or (peranan != 'tm' and bool(fasiliti_seliaan(user)))


def boleh_ubah(user, kenderaan):
    peranan = peranan_pengguna(user)
    if peranan in ('superuser', 'admin'):
        return True
    if peranan == 'tm':
        return False
    asas = getattr(kenderaan.profil_fasiliti, 'maklumat_asas', None)
    return bool(asas) and asas.nama_fasiliti in fasiliti_seliaan(user)


def boleh_padam(user):
    """Padam rekod hanya untuk Superuser. Kenderaan yang tidak lagi digunakan: tukar status ke Lupus."""
    return peranan_pengguna(user) == 'superuser'


def boleh_urus_syarikat(user):
    return peranan_pengguna(user) in ('superuser', 'admin')


def normal_plat(no):
    """Bentuk perbandingan no. pendaftaran: huruf besar, tanpa ruang/sengkang (WAA 1234 == waa1234)."""
    return re.sub(r'[\s\-]+', '', (no or '')).upper()


def kemas_plat(no):
    """Bentuk simpanan: huruf besar, satu ruang antara bahagian."""
    return re.sub(r'\s+', ' ', (no or '').strip()).upper()


def dengan_plat_normal(qs):
    """Tambah anotasi plat_normal (huruf besar, tanpa ruang/sengkang) - dikira oleh pangkalan data."""
    return qs.annotate(plat_normal=Replace(Replace(Upper('no_pendaftaran'), Value(' '), Value('')), Value('-'), Value('')))


def status_kontrak(syarikat, hari_ini=None):
    """'tiada' | 'tamat' | 'hampir_tamat' | 'aktif'"""
    if not syarikat:
        return 'tiada'
    hari_ini = hari_ini or _hari_ini()
    baki = (syarikat.tarikh_tamat - hari_ini).days
    if baki < 0:
        return 'tamat'
    if baki <= HARI_AMARAN_KONTRAK:
        return 'hampir_tamat'
    return 'aktif'


def ringkasan_kpi(qs, hari_ini=None):
    """
    Angka kad KPI - semuanya dikira dari pangkalan data (tiada nombor tetap).
    Kenderaan berstatus Lupus dikecualikan daripada semua KPI operasi.
    """
    hari_ini = hari_ini or _hari_ini()
    had = hari_ini + datetime.timedelta(days=HARI_AMARAN_KONTRAK)
    operasi = qs.exclude(status='lupus')
    k = operasi.aggregate(
        jumlah=Count('pk'),
        beroperasi=Count('pk', filter=Q(status='aktif')),
        servis=Count('pk', filter=Q(status='servis')),
        rosak=Count('pk', filter=Q(status='rosak')),
        ambulan=Count('pk', filter=Q(jenis_kenderaan='ambulan')),
        ambulan_beroperasi=Count('pk', filter=Q(jenis_kenderaan='ambulan', status='aktif')),
        kontrak_tamat=Count('pk', filter=Q(syarikat_servis__tarikh_tamat__lt=hari_ini)),
        kontrak_hampir=Count('pk', filter=Q(syarikat_servis__tarikh_tamat__gte=hari_ini, syarikat_servis__tarikh_tamat__lte=had)),
        tanpa_kontrak=Count('pk', filter=Q(syarikat_servis__isnull=True)),
    )
    k['lupus'] = qs.filter(status='lupus').count()
    k['perlu_penyelenggaraan'] = k['servis'] + k['rosak']
    k['kadar_ambulan'] = round(k['ambulan_beroperasi'] * 100 / k['ambulan']) if k['ambulan'] else None
    k['kadar_operasi'] = round(k['beroperasi'] * 100 / k['jumlah']) if k['jumlah'] else None
    return k


def tapis_kenderaan(qs, params):
    """Penapis dari parameter GET (jenis, status, negeri, kontrak, q). Pulangkan (qs, nilai_semasa)."""
    hari_ini = _hari_ini()
    nilai = {k: (params.get(k) or '').strip() for k in ('jenis', 'status', 'negeri', 'kontrak', 'q', 'fasiliti')}
    if nilai['jenis'] in dict(AsetKenderaan.JENIS):
        qs = qs.filter(jenis_kenderaan=nilai['jenis'])
    else:
        nilai['jenis'] = ''
    if nilai['status'] in dict(AsetKenderaan.STATUS):
        qs = qs.filter(status=nilai['status'])
    else:
        nilai['status'] = ''
    if nilai['negeri']:
        qs = qs.filter(profil_fasiliti__maklumat_asas__negeri=nilai['negeri'])
    if nilai['fasiliti']:
        qs = qs.filter(profil_fasiliti__maklumat_asas__nama_fasiliti=nilai['fasiliti'])
    if nilai['kontrak'] == 'tamat':
        qs = qs.filter(syarikat_servis__tarikh_tamat__lt=hari_ini)
    elif nilai['kontrak'] == 'hampir_tamat':
        qs = qs.filter(syarikat_servis__tarikh_tamat__gte=hari_ini,
                       syarikat_servis__tarikh_tamat__lte=hari_ini + datetime.timedelta(days=HARI_AMARAN_KONTRAK))
    elif nilai['kontrak'] == 'tiada':
        qs = qs.filter(syarikat_servis__isnull=True)
    else:
        nilai['kontrak'] = ''
    if nilai['q']:
        q = nilai['q'][:100]
        syarat = (Q(no_pendaftaran__icontains=q) | Q(model_kenderaan__icontains=q) | Q(no_chasis__icontains=q)
                  | Q(profil_fasiliti__maklumat_asas__nama_fasiliti__icontains=q)
                  | Q(syarikat_servis__nama_syarikat__icontains=q))
        plat = normal_plat(q)
        if plat:  # "WAA1234" juga menjumpai "WAA 1234"
            qs = dengan_plat_normal(qs)
            syarat |= Q(plat_normal__contains=plat)
        qs = qs.filter(syarat)
    return qs, nilai


def tanda_kebenaran(senarai, user):
    """Lekatkan atribut boleh_ubah pada setiap kenderaan (untuk butang dalam templat)."""
    for k in senarai:
        k.boleh_ubah = boleh_ubah(user, k)
        k.kontrak = status_kontrak(k.syarikat_servis)
    return senarai


# ── Kesiagaan (Fasa K2) ───────────────────────────────────────────

TAHAP_KESIAGAAN = [('siaga', 'Siaga'), ('tindakan', 'Perlu Tindakan'), ('tidak_siaga', 'Tidak Siaga'), ('lupus', 'Lupus')]
_KEUTAMAAN = {'tidak_siaga': 0, 'tindakan': 1, 'siaga': 2, 'lupus': 3}


def _tarikh(d):
    return d.strftime('%d/%m/%Y')


def kira_kesiagaan(k, semakan, tetapan, hari_ini=None):
    """
    Status kesiagaan satu kenderaan. FUNGSI TULEN (tiada pertanyaan pangkalan data) supaya mudah diuji.
      k        : AsetKenderaan
      semakan  : SemakanKesiagaan terkini untuk k (atau None)
      tetapan  : TetapanKesiagaan (hari_sah_semakan, hari_amaran_servis, km_amaran_servis)
    Pulangkan {'tahap': ..., 'label': ..., 'merah': [sebab], 'kuning': [sebab]}
    """
    hari_ini = hari_ini or _hari_ini()
    label = dict(TAHAP_KESIAGAAN)
    if k.status == 'lupus':
        return {'tahap': 'lupus', 'label': label['lupus'], 'merah': [], 'kuning': []}

    merah, kuning = [], []
    if k.status == 'rosak':
        merah.append('Status operasi: Rosak')
    elif k.status == 'servis':
        merah.append('Sedang dalam penyelenggaraan')

    # Servis ikut tarikh
    tarikh_servis = getattr(k, 'tarikh_servis_seterusnya', None)
    if tarikh_servis:
        baki = (tarikh_servis - hari_ini).days
        if baki < 0:
            merah.append(f'Servis tertunggak sejak {_tarikh(tarikh_servis)} ({-baki} hari)')
        elif baki <= tetapan.hari_amaran_servis:
            kuning.append(f'Servis jatuh tempoh {_tarikh(tarikh_servis)} ({baki} hari lagi)' if baki else 'Servis jatuh tempoh hari ini')

    # Servis ikut kilometer
    km_servis, odo = getattr(k, 'km_servis_seterusnya', None), getattr(k, 'odometer_km', None)
    if km_servis and odo is not None:
        baki_km = km_servis - odo
        if baki_km <= 0:
            merah.append(f'Servis tertunggak: odometer {odo:,} km melebihi {km_servis:,} km')
        elif baki_km <= tetapan.km_amaran_servis:
            kuning.append(f'Servis dalam {baki_km:,} km lagi (pada {km_servis:,} km)')
    if not tarikh_servis and not km_servis:
        kuning.append('Jadual servis seterusnya belum diisi')

    # Semakan kesiagaan
    if semakan:
        umur = (hari_ini - timezone_tarikh(semakan.tarikh)).days
        gagal_wajib = semakan.item_gagal(wajib=True)
        gagal_lain = semakan.item_gagal(wajib=False)
        if gagal_wajib:
            nama = ', '.join(i.get('nama', '') for i in gagal_wajib[:3]) + (' …' if len(gagal_wajib) > 3 else '')
            merah.append(f'Semakan {_tarikh(timezone_tarikh(semakan.tarikh))}: {len(gagal_wajib)} item wajib gagal ({nama})')
        if gagal_lain:
            kuning.append(f'Semakan {_tarikh(timezone_tarikh(semakan.tarikh))}: {len(gagal_lain)} item tidak wajib perlu perhatian')
        if k.jenis_kenderaan == 'ambulan' and umur > tetapan.hari_sah_semakan:
            kuning.append(f'Semakan terakhir {umur} hari lalu (melebihi {tetapan.hari_sah_semakan} hari)')
    elif k.jenis_kenderaan == 'ambulan':
        kuning.append('Belum ada semakan kesiagaan')

    # Kontrak servis
    kontrak = status_kontrak(getattr(k, 'syarikat_servis', None), hari_ini)
    if kontrak == 'tamat':
        kuning.append(f'Kontrak servis telah tamat pada {_tarikh(k.syarikat_servis.tarikh_tamat)}')
    elif kontrak == 'hampir_tamat':
        baki = (k.syarikat_servis.tarikh_tamat - hari_ini).days
        kuning.append(f'Kontrak servis akan tamat {_tarikh(k.syarikat_servis.tarikh_tamat)} ({baki} hari lagi)')

    tahap = 'tidak_siaga' if merah else ('tindakan' if kuning else 'siaga')
    return {'tahap': tahap, 'label': label[tahap], 'merah': merah, 'kuning': kuning}


def timezone_tarikh(nilai):
    """DateTime (sedar zon) -> tarikh tempatan; date dipulangkan terus."""
    if isinstance(nilai, datetime.datetime):
        try:
            from django.utils import timezone
            if timezone.is_aware(nilai):
                return timezone.localtime(nilai, _zon_malaysia()).date()
        except Exception:
            pass
        return nilai.date()
    return nilai


def _zon_malaysia():
    from zoneinfo import ZoneInfo
    return ZoneInfo('Asia/Kuala_Lumpur')


def semakan_terkini(kenderaan_ids):
    """{kenderaan_id: SemakanKesiagaan terkini} - dua pertanyaan, tidak memuatkan semua sejarah semakan."""
    ids = list(kenderaan_ids)
    if not ids:
        return {}
    terkini = SemakanKesiagaan.objects.filter(kenderaan=OuterRef('pk')).order_by('-tarikh', '-pk').values('pk')[:1]
    pasangan = dict(AsetKenderaan.objects.filter(pk__in=ids).annotate(st=Subquery(terkini)).values_list('pk', 'st'))
    semakan = SemakanKesiagaan.objects.select_related('disemak_oleh').in_bulk([v for v in pasangan.values() if v])
    return {kid: semakan.get(sid) for kid, sid in pasangan.items() if sid}


def lampir_kesiagaan(senarai, hari_ini=None, tetapan=None):
    """Lekatkan k.kesiagaan dan k.semakan_terkini pada setiap kenderaan dalam senarai (list)."""
    tetapan = tetapan or TetapanKesiagaan.semasa()
    terkini = semakan_terkini(k.pk for k in senarai)
    for k in senarai:
        k.semakan_terkini = terkini.get(k.pk)
        k.kesiagaan = kira_kesiagaan(k, k.semakan_terkini, tetapan, hari_ini)
    return senarai


def ringkasan_kesiagaan(senarai):
    """Bilangan setiap tahap (kenderaan lupus tidak dikira dalam peratus)."""
    r = {'siaga': 0, 'tindakan': 0, 'tidak_siaga': 0, 'lupus': 0,
         'ambulan': 0, 'ambulan_siaga': 0}
    for k in senarai:
        t = k.kesiagaan['tahap']
        r[t] += 1
        if k.jenis_kenderaan == 'ambulan' and t != 'lupus':
            r['ambulan'] += 1
            r['ambulan_siaga'] += t == 'siaga'
    r['operasi'] = r['siaga'] + r['tindakan'] + r['tidak_siaga']
    r['kadar'] = round(r['siaga'] * 100 / r['operasi']) if r['operasi'] else None
    r['kadar_ambulan'] = round(r['ambulan_siaga'] * 100 / r['ambulan']) if r['ambulan'] else None
    r['perlu_tindakan'] = r['tindakan'] + r['tidak_siaga']
    return r


def susun_ikut_keutamaan(senarai):
    """Tidak Siaga dahulu, kemudian Perlu Tindakan, Siaga, Lupus."""
    return sorted(senarai, key=lambda k: (_KEUTAMAAN[k.kesiagaan['tahap']], k.no_pendaftaran))


def item_untuk(kenderaan):
    """Item semakan aktif yang berkaitan dengan jenis kenderaan ini."""
    return [i for i in ItemSemakanKesiagaan.objects.filter(aktif=True)
            if not i.jenis_kenderaan or i.jenis_kenderaan == kenderaan.jenis_kenderaan]


# ── Visual 3D & Pemuka Kesiagaan Armada (Fasa K3) ──────────────────
# Model 3D: Kenney Car Kit (lesen CC0) dalam home/static/home/model3d/. Bas guna model "delivery" (van kotak besar).
MODEL_3D = {'ambulan': 'ambulance.glb', 'van': 'van.glb', 'kereta': 'sedan.glb', 'lori': 'truck.glb', 'bas': 'delivery.glb'}
HAD_GARAJ = 12                    # bilangan maksimum kenderaan dalam paparan Garaj 3D
_BULAN = ['Jan', 'Feb', 'Mac', 'Apr', 'Mei', 'Jun', 'Jul', 'Ogo', 'Sep', 'Okt', 'Nov', 'Dis']
_BULAN_PENUH = ['Januari', 'Februari', 'Mac', 'April', 'Mei', 'Jun', 'Julai', 'Ogos', 'September', 'Oktober', 'November', 'Disember']
_BERAT_LABEL = {'kosong': 0, 'ok': 1, 'amaran': 2, 'bahaya': 3}
_TAHAP_OPERASI = ('siaga', 'tindakan', 'tidak_siaga')


def _label(kedudukan, teks, nilai, tahap):
    return {'kedudukan': kedudukan, 'teks': teks, 'nilai': nilai, 'tahap': tahap}


def _ringkas(teks, n):
    teks = (teks or '').strip()
    return teks if len(teks) <= n else teks[:n - 1].rstrip() + '…'


def label_3d(k, semakan, tetapan, hari_ini=None):
    """
    Empat label terapung pada model 3D. FUNGSI TULEN: setiap nilai datang dari rekod kenderaan itu sendiri
    (tiada nilai contoh). Peraturan amaran SAMA seperti kira_kesiagaan.
    tahap: 'ok' | 'amaran' | 'bahaya' | 'kosong' (belum diisi / tidak berkaitan)
    """
    hari_ini = hari_ini or _hari_ini()
    label = []

    # Hadapan: odometer
    odo = getattr(k, 'odometer_km', None)
    if odo is not None:
        bila = getattr(k, 'odometer_dikemaskini', None)
        label.append(_label('hadapan', 'Odometer', f'{odo:,} km' + (f' · {_tarikh(bila)}' if bila else ''), 'ok'))
    else:
        label.append(_label('hadapan', 'Odometer', 'Belum diisi', 'kosong'))

    # Atas: servis seterusnya (tarikh dan/atau kilometer - yang paling teruk menentukan warna)
    bahagian, tahap = [], []
    tarikh_servis = getattr(k, 'tarikh_servis_seterusnya', None)
    if tarikh_servis:
        baki = (tarikh_servis - hari_ini).days
        if baki < 0:
            bahagian.append(f'Tertunggak {-baki} hari')
            tahap.append('bahaya')
        elif baki <= tetapan.hari_amaran_servis:
            bahagian.append(f'{_tarikh(tarikh_servis)} ({baki} hari lagi)' if baki else 'Jatuh tempoh hari ini')
            tahap.append('amaran')
        else:
            bahagian.append(_tarikh(tarikh_servis))
            tahap.append('ok')
    km_servis = getattr(k, 'km_servis_seterusnya', None)
    if km_servis:
        if odo is None:
            bahagian.append(f'pada {km_servis:,} km')
            tahap.append('kosong')            # odometer tidak diketahui - tidak boleh dinilai
        elif km_servis - odo <= 0:
            bahagian.append(f'Tertunggak (had {km_servis:,} km)')
            tahap.append('bahaya')
        elif km_servis - odo <= tetapan.km_amaran_servis:
            bahagian.append(f'{km_servis - odo:,} km lagi')
            tahap.append('amaran')
        else:
            bahagian.append(f'pada {km_servis:,} km')
            tahap.append('ok')
    if bahagian:
        label.append(_label('atas', 'Servis seterusnya', ' · '.join(bahagian), max(tahap, key=_BERAT_LABEL.get)))
    else:
        label.append(_label('atas', 'Servis seterusnya', 'Belum dijadualkan', 'amaran'))

    # Belakang: semakan kesiagaan terakhir
    if semakan:
        tarikh = timezone_tarikh(semakan.tarikh)
        umur = (hari_ini - tarikh).days
        bila = 'hari ini' if umur <= 0 else f'{umur} hari lalu'
        gagal_wajib, gagal_lain = semakan.item_gagal(wajib=True), semakan.item_gagal(wajib=False)
        if gagal_wajib:
            label.append(_label('belakang', 'Semakan terakhir', f'{len(gagal_wajib)} item wajib gagal · {bila}', 'bahaya'))
        elif gagal_lain:
            label.append(_label('belakang', 'Semakan terakhir', f'{len(gagal_lain)} item perlu perhatian · {bila}', 'amaran'))
        elif k.jenis_kenderaan == 'ambulan' and umur > tetapan.hari_sah_semakan:
            label.append(_label('belakang', 'Semakan terakhir', f'Lapuk · {bila}', 'amaran'))
        else:
            label.append(_label('belakang', 'Semakan terakhir', f'Semua OK · {bila}', 'ok'))
    else:
        label.append(_label('belakang', 'Semakan terakhir', 'Belum pernah', 'amaran' if k.jenis_kenderaan == 'ambulan' else 'kosong'))

    # Sisi: kontrak syarikat penyelenggaraan
    syarikat = getattr(k, 'syarikat_servis', None)
    kontrak = status_kontrak(syarikat, hari_ini)
    if kontrak == 'tiada':
        label.append(_label('sisi', 'Kontrak servis', 'Tiada syarikat', 'kosong'))
    else:
        nama = _ringkas(syarikat.nama_syarikat, 26)
        if kontrak == 'tamat':
            label.append(_label('sisi', 'Kontrak servis', f'{nama} · tamat {_tarikh(syarikat.tarikh_tamat)}', 'amaran'))
        elif kontrak == 'hampir_tamat':
            label.append(_label('sisi', 'Kontrak servis', f'{nama} · {(syarikat.tarikh_tamat - hari_ini).days} hari lagi', 'amaran'))
        else:
            label.append(_label('sisi', 'Kontrak servis', f'{nama} · hingga {_tarikh(syarikat.tarikh_tamat)}', 'ok'))

    if k.status == 'lupus':   # kenderaan lupus tidak dinilai: kekalkan nilai, buang amaran
        for lb in label:
            lb['tahap'] = 'kosong'
    return label


def data_3d(k, skop, tetapan, url_butiran, aset, hari_ini=None):
    """
    Data JSON untuk pemapar 3D (home/static/home/js/pemapar3d.js). FUNGSI TULEN.
      k           : kenderaan dipilih, dengan k.kesiagaan & k.semakan_terkini (lihat lampir_kesiagaan)
      skop        : semua kenderaan yang boleh dilihat pengguna (dengan k.kesiagaan) - sumber mod Garaj
      url_butiran : fungsi pk -> URL halaman butiran kenderaan
      aset        : {'tekstur': url, 'model': {jenis: url}} (URL fail statik)
    Garaj: kenderaan lain di fasiliti yang sama (kecuali lupus), maksimum HAD_GARAJ; kenderaan semasa sentiasa ada.
    """
    def ringkas(x):
        return {'id': x.pk, 'plat': x.no_pendaftaran,
                'jenis': x.jenis_kenderaan if x.jenis_kenderaan in MODEL_3D else 'kereta',
                'jenis_label': x.get_jenis_kenderaan_display(),
                'tahap': x.kesiagaan['tahap'], 'label_tahap': x.kesiagaan['label'],
                'utama': x.pk == k.pk, 'url': url_butiran(x.pk)}

    utama = ringkas(k)
    utama['label'] = label_3d(k, getattr(k, 'semakan_terkini', None), tetapan, hari_ini)
    sama = [x for x in skop if x.profil_fasiliti_id == k.profil_fasiliti_id and x.pk != k.pk and x.status != 'lupus']
    # Jika melebihi had: utamakan yang paling kritikal, kemudian susun ikut jenis & no. plat supaya kedudukan tetap
    sama.sort(key=lambda x: (_KEUTAMAAN[x.kesiagaan['tahap']], x.no_pendaftaran))
    garaj = sorted([k] + sama[:HAD_GARAJ - 1], key=lambda x: (x.jenis_kenderaan, x.no_pendaftaran))
    asas = getattr(k.profil_fasiliti, 'maklumat_asas', None)
    return {
        'tekstur': aset['tekstur'],
        'model': aset['model'],
        'fasiliti': asas.nama_fasiliti if asas else '',
        'utama': utama,
        'garaj': [ringkas(x) for x in garaj] if len(garaj) > 1 else [],
        'bil_sefasiliti': len(sama) + 1,
    }


# ── Pemuka Kesiagaan Armada ──

def mula_tempoh_kos(hari_ini):
    """Hari pertama bulan ke-11 sebelum bulan semasa (12 bulan termasuk bulan ini)."""
    idx = hari_ini.year * 12 + hari_ini.month - 1 - 11
    return datetime.date(idx // 12, idx % 12 + 1, 1)


def mula_tempoh_semakan(hari_ini):
    """Isnin minggu ke-11 sebelum minggu semasa (12 minggu termasuk minggu ini)."""
    return hari_ini - datetime.timedelta(days=hari_ini.weekday() + 7 * 11)


def _skala_atas(maks, integer=False):
    """
    Nilai atas paksi yang 'kemas', sekurang-kurangnya maks. Paksi ada 3 tik (0, separuh, atas).
    Wang: 1 / 2 / 2.5 / 5 x 10^n.  Kiraan (integer): 2 / 4 / 6 / 10 x 10^n supaya tik tengah juga nombor bulat.
    """
    if not maks or maks <= 0:
        return 2 if integer else 1
    langkah = (2, 4, 6, 10) if integer else (1, 2, 2.5, 5, 10)
    asas = 10 ** math.floor(math.log10(float(maks)))
    if integer and asas < 1:
        asas = 1
    for f in langkah:
        if f * asas >= maks:
            return f * asas
    return 10 * asas


def _paksi(nilai, padat):
    """Label tik paksi: penuh di bawah 10,000 (1,000 / 2,500); padat jika paksi mencecah 10,000 (10K / 2.5M)."""
    if not padat:
        return f'{nilai:,.0f}' if float(nilai).is_integer() else f'{nilai:,.1f}'
    for had, akhiran in ((1_000_000, 'M'), (1_000, 'K')):
        if nilai >= had:
            n = nilai / had
            return (f'{n:.0f}' if float(n).is_integer() else f'{n:.1f}') + akhiran
    return f'{nilai:,.0f}'


def _rm(n):
    """RM 1,234.50"""
    return f'RM {n:,.2f}'


def _rm_ringkas(n):
    """Nilai wang ringkas untuk kad & label terus: RM 9,876 / RM 12.3K / RM 1.2M (nilai penuh dalam jadual).
    Dibundarkan separuh-ke-atas (RM 450.50 -> RM 451), bukan pembundaran bank."""
    n = Decimal(str(n or 0))
    if n < 10_000:
        return f'RM {n.quantize(Decimal("1"), rounding=ROUND_HALF_UP):,}'
    r, akhiran = (n / 1_000).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP), 'K'
    if r >= 1_000:                       # cth. 999,960 -> "RM 1M", bukan "RM 1000K"
        r, akhiran = (n / 1_000_000).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP), 'M'
    teks = f'{r:f}'
    return f'RM {teks[:-2] if teks.endswith(".0") else teks}{akhiran}'


def _lajur(baldi, kunci_nilai, wang=False):
    """Tambah 'tinggi' (% skala) & label paksi; tandakan nilai maksimum dan terkini untuk label terus."""
    maks = max((b[kunci_nilai] for b in baldi), default=0)
    atas = _skala_atas(maks, integer=not wang)
    padat = atas >= 10_000
    for i, b in enumerate(baldi):
        b['tinggi'] = round(float(b[kunci_nilai]) * 100 / float(atas), 2) if b[kunci_nilai] else 0
        b['label_terus'] = bool(b[kunci_nilai]) and (i == len(baldi) - 1 or b[kunci_nilai] == maks)
    awalan = 'RM ' if wang else ''
    return {'baldi': baldi, 'maks': maks, 'paksi': [awalan + _paksi(atas * f, padat) for f in (1, 0.5, 0)]}


def data_pemuka(semua, kos_rekod, tarikh_semakan, label_negeri, tetapan, hari_ini=None):
    """
    Semua angka Pemuka Kesiagaan Armada. FUNGSI TULEN (tiada pertanyaan pangkalan data) supaya mudah diuji.
      semua          : kenderaan dalam skop pengguna (dengan k.kesiagaan & k.semakan_terkini)
      kos_rekod      : [(tarikh, kos)] rekod penyelenggaraan sejak mula_tempoh_kos(hari_ini)
      tarikh_semakan : [datetime] tarikh semakan kesiagaan sejak mula_tempoh_semakan(hari_ini)
      label_negeri   : {kod negeri: nama}
    Kenderaan Lupus dikecualikan daripada semua peratus kesiagaan.
    """
    hari_ini = hari_ini or _hari_ini()
    label_tahap = dict(TAHAP_KESIAGAAN)
    rk = ringkasan_kesiagaan(semua)
    operasi = [k for k in semua if k.kesiagaan['tahap'] != 'lupus']

    def segmen(kiraan, nama=''):
        # Peratus dibundar dengan round() - SAMA seperti kadar di seluruh sistem (ringkasan_kesiagaan),
        # supaya label "Siaga 33%" pada bar sentiasa sepadan dengan kadar yang dipaparkan di tempat lain.
        jumlah = sum(kiraan[t] for t in _TAHAP_OPERASI)
        hasil = []
        for t in _TAHAP_OPERASI:
            if kiraan[t]:
                pct = round(kiraan[t] * 100 / jumlah)
                hasil.append({'kod': t, 'label': label_tahap[t], 'bil': kiraan[t], 'peratus': pct,
                              'lebar': round(kiraan[t] * 100 / jumlah, 3),
                              'tip': (f'{nama} · ' if nama else '') + f'{label_tahap[t]}: {kiraan[t]} kenderaan ({pct}%)'})
        return hasil

    # 1. Pecahan keseluruhan (bar tersegmen tinggi)
    pecahan = segmen(rk) if rk['operasi'] else []

    # 2. Ikut negeri: paling teruk dahulu (kadar siaga terendah, kemudian paling banyak Tidak Siaga)
    kumpulan = {}
    for k in operasi:
        asas = getattr(k.profil_fasiliti, 'maklumat_asas', None)
        kod = (getattr(asas, 'negeri', '') or '') if asas else ''
        g = kumpulan.setdefault(kod, {'kod': kod, 'nama': label_negeri.get(kod, kod) if kod else 'Negeri tidak dinyatakan',
                                      'siaga': 0, 'tindakan': 0, 'tidak_siaga': 0})
        g[k.kesiagaan['tahap']] += 1
    for g in kumpulan.values():
        g['jumlah'] = g['siaga'] + g['tindakan'] + g['tidak_siaga']
        g['kadar'] = round(g['siaga'] * 100 / g['jumlah'])
        g['segmen'] = segmen(g, g['nama'])
    negeri = sorted(kumpulan.values(), key=lambda g: (g['kadar'], -g['tidak_siaga'], g['nama']))

    # 3. Kenderaan kritikal (Tidak Siaga) - paling banyak sebab merah dahulu
    kritikal = sorted((k for k in operasi if k.kesiagaan['tahap'] == 'tidak_siaga'),
                      key=lambda k: (-len(k.kesiagaan['merah']), k.no_pendaftaran))

    # 4. Kos penyelenggaraan 12 bulan (bulan Malaysia)
    mula = mula_tempoh_kos(hari_ini)
    bulan = []
    for n in range(12):
        idx = mula.year * 12 + mula.month - 1 + n
        t, b = idx // 12, idx % 12 + 1
        bulan.append({'kunci': (t, b), 'label': f'{_BULAN[b - 1]} {str(t)[2:]}', 'label_penuh': f'{_BULAN_PENUH[b - 1]} {t}',
                      'jumlah': 0, 'bil': 0})
    ikut_bulan = {b['kunci']: b for b in bulan}
    kos_jumlah, kos_bil = 0, 0
    for tarikh, kos in kos_rekod:
        b = ikut_bulan.get((tarikh.year, tarikh.month))
        if b is None or tarikh > hari_ini:
            continue
        b['bil'] += 1
        kos_bil += 1
        if kos is not None:
            b['jumlah'] += kos
            kos_jumlah += kos

    for b in bulan:
        b['nilai_teks'] = _rm(b['jumlah'])
        b['label_nilai'] = _rm_ringkas(b['jumlah'])
        b['tip'] = f"{b['label_penuh']} · {_rm(b['jumlah'])} · {b['bil']} rekod"

    # 5. Semakan kesiagaan 12 minggu (Isnin-Ahad, waktu Malaysia)
    isnin = mula_tempoh_semakan(hari_ini)
    minggu = [{'mula': isnin + datetime.timedelta(weeks=n), 'bil': 0} for n in range(12)]
    for m in minggu:
        m['label'] = m['mula'].strftime('%d/%m')
        m['label_penuh'] = f"Minggu {_tarikh(m['mula'])} – {_tarikh(m['mula'] + datetime.timedelta(days=6))}"
    for nilai in tarikh_semakan:
        hari = timezone_tarikh(nilai)
        n = (hari - isnin).days // 7
        if 0 <= n < 12 and hari <= hari_ini:
            minggu[n]['bil'] += 1
    for m in minggu:
        m['nilai_teks'] = m['label_nilai'] = str(m['bil'])
        m['tip'] = f"{m['label_penuh']} · {m['bil']} semakan"

    # 6. Umur armada (tahun Malaysia)
    jalur_umur = [('0–5 tahun', 0, 5), ('6–10 tahun', 6, 10), ('11–15 tahun', 11, 15), ('Lebih 15 tahun', 16, None)]
    umur = [{'label': l, 'bil': 0} for l, _, _ in jalur_umur]
    jumlah_umur = 0
    for k in operasi:
        u = max(hari_ini.year - k.tahun_diterima, 0)
        jumlah_umur += u
        for i, (_, bawah, atas) in enumerate(jalur_umur):
            if u >= bawah and (atas is None or u <= atas):
                umur[i]['bil'] += 1
                break
    maks_umur = max((u['bil'] for u in umur), default=0)
    for u in umur:
        u['lebar'] = round(u['bil'] * 100 / maks_umur, 2) if maks_umur else 0
        u['tip'] = f"{u['label']}: {u['bil']} kenderaan"

    # 7. Ikut jenis kenderaan
    jenis = []
    for kod, nama in AsetKenderaan.JENIS:
        kiraan = {t: 0 for t in _TAHAP_OPERASI}
        for k in operasi:
            if k.jenis_kenderaan == kod:
                kiraan[k.kesiagaan['tahap']] += 1
        bil = sum(kiraan.values())
        if bil:
            jenis.append(dict(kiraan, kod=kod, nama=nama, jumlah=bil, kadar=round(kiraan['siaga'] * 100 / bil),
                              segmen=segmen(kiraan, nama)))

    # 8. Kualiti data (rekod yang belum lengkap menjejaskan ketepatan status)
    ambulans = [k for k in operasi if k.jenis_kenderaan == 'ambulan']

    def tanpa_gps(k):
        asas = getattr(k.profil_fasiliti, 'maklumat_asas', None)
        return not (asas and asas.latitud and asas.longitud)

    kualiti = [
        {'kod': 'odometer', 'label': 'Bacaan odometer belum diisi', 'bil': sum(1 for k in operasi if k.odometer_km is None)},
        {'kod': 'jadual', 'label': 'Jadual servis seterusnya belum diisi',
         'bil': sum(1 for k in operasi if not k.tarikh_servis_seterusnya and not k.km_servis_seterusnya)},
        {'kod': 'syarikat', 'label': 'Tiada syarikat penyelenggaraan', 'bil': sum(1 for k in operasi if not k.syarikat_servis_id)},
        {'kod': 'semakan', 'label': 'Ambulans belum pernah disemak', 'bil': sum(1 for k in ambulans if not k.semakan_terkini)},
        {'kod': 'lapuk', 'label': f'Ambulans: semakan melebihi {tetapan.hari_sah_semakan} hari',
         'bil': sum(1 for k in ambulans if k.semakan_terkini
                    and (hari_ini - timezone_tarikh(k.semakan_terkini.tarikh)).days > tetapan.hari_sah_semakan)},
        {'kod': 'gps', 'label': 'Fasiliti pangkalan tanpa koordinat GPS', 'bil': sum(1 for k in operasi if tanpa_gps(k))},
    ]

    return {
        'rk': rk,
        'pecahan': pecahan,
        'negeri': negeri,
        'kritikal': kritikal[:10],
        'bil_kritikal': len(kritikal),
        'kos': _lajur(bulan, 'jumlah', wang=True),
        'kos_jumlah': kos_jumlah,
        'kos_jumlah_teks': _rm(kos_jumlah),
        'kos_jumlah_ringkas': _rm_ringkas(kos_jumlah),
        'kos_bil': kos_bil,
        'kos_purata_teks': _rm(kos_jumlah / len(operasi)) if operasi and kos_jumlah else None,
        'semakan': _lajur(minggu, 'bil'),
        'semakan_jumlah': sum(m['bil'] for m in minggu),
        'umur': umur,
        'umur_purata': round(jumlah_umur / len(operasi), 1) if operasi else None,
        'jenis': jenis,
        'kualiti': kualiti,
        'kualiti_isu': sum(1 for q in kualiti if q['bil']),
        'jumlah_operasi': len(operasi),
        'hari_ini': hari_ini,
        'mula_kos': mula,
        'mula_semakan': isnin,
    }


# ── Peta Liputan Ambulans & Notifikasi (Fasa K4) ───────────────────
KATEGORI_LIPUTAN = [
    ('penuh', 'Semua ambulans siaga'),
    ('sebahagian', 'Sebahagian ambulans siaga'),
    ('tiada_siaga', 'Tiada ambulans siaga'),
    ('tiada_ambulan', 'Tiada ambulans'),
]


def kategori_liputan(ambulan, siaga):
    if not ambulan:
        return 'tiada_ambulan'
    if siaga == ambulan:
        return 'penuh'
    return 'sebahagian' if siaga else 'tiada_siaga'


def data_liputan(fasiliti, kenderaan, label_negeri, label_jenis, url_fasiliti):
    """
    Peta Liputan Ambulans. FUNGSI TULEN.
      fasiliti     : [{'nama', 'jenis', 'negeri', 'daerah', 'lat', 'lng'}] - satu rekod setiap nama fasiliti (dalam skop)
      kenderaan    : kenderaan dalam skop dengan k.kesiagaan (lihat lampir_kesiagaan)
      url_fasiliti : fungsi nama -> URL senarai kenderaan fasiliti itu
    Kenderaan Lupus tidak dikira. Kategori ikut AMBULANS operasi di fasiliti itu.
    """
    ikut_nama = {}
    for k in kenderaan:
        t = k.kesiagaan['tahap']
        if t == 'lupus':
            continue
        asas = getattr(k.profil_fasiliti, 'maklumat_asas', None)
        if not asas:
            continue
        g = ikut_nama.setdefault(asas.nama_fasiliti, {'amb': 0, 'siaga': 0, 'tindakan': 0, 'tidak_siaga': 0, 'lain': 0})
        if k.jenis_kenderaan == 'ambulan':
            g['amb'] += 1
            g[t] += 1
        else:
            g['lain'] += 1

    titik, tanpa_gps, daerah = [], [], {}
    kiraan = {kod: 0 for kod, _ in KATEGORI_LIPUTAN}
    for f in fasiliti:
        g = ikut_nama.get(f['nama'], {'amb': 0, 'siaga': 0, 'tindakan': 0, 'tidak_siaga': 0, 'lain': 0})
        kat = kategori_liputan(g['amb'], g['siaga'])
        kiraan[kat] += 1
        negeri = label_negeri.get(f['negeri'], f['negeri'] or 'Tidak dinyatakan')
        kunci = (negeri, (f['daerah'] or '').strip() or 'Tidak dinyatakan')
        d = daerah.setdefault(kunci, {'negeri': kunci[0], 'daerah': kunci[1], 'fasiliti': 0, 'tanpa_ambulan': 0, 'amb': 0, 'siaga': 0})
        d['fasiliti'] += 1
        d['tanpa_ambulan'] += not g['amb']
        d['amb'] += g['amb']
        d['siaga'] += g['siaga']
        ada_gps = f['lat'] is not None and f['lng'] is not None
        rekod = {'n': f['nama'], 'j': label_jenis.get(f['jenis'], f['jenis'] or ''), 's': negeri, 'd': kunci[1], 'k': kat,
                 'a': g['amb'], 'sg': g['siaga'], 't': g['tindakan'], 'ts': g['tidak_siaga'], 'l': g['lain'],
                 'u': url_fasiliti(f['nama']) if (g['amb'] or g['lain']) else ''}
        if ada_gps:
            rekod['y'], rekod['x'] = round(float(f['lat']), 5), round(float(f['lng']), 5)
            titik.append(rekod)
        else:
            tanpa_gps.append(rekod)
    for d in daerah.values():
        d['kadar'] = round(d['siaga'] * 100 / d['amb']) if d['amb'] else None
    # Daerah paling memerlukan perhatian dahulu: tiada ambulans siaga, kemudian kadar terendah
    senarai_daerah = sorted(daerah.values(), key=lambda d: (d['kadar'] if d['kadar'] is not None else -1, -d['tanpa_ambulan'],
                                                               d['negeri'], d['daerah']))
    amb = sum(g['amb'] for g in ikut_nama.values() if g)
    siaga = sum(g['siaga'] for g in ikut_nama.values())
    return {
        'titik': titik, 'tanpa_gps': tanpa_gps, 'daerah': senarai_daerah, 'kiraan': kiraan,
        'kategori': [{'kod': kod, 'label': label, 'bil': kiraan[kod]} for kod, label in KATEGORI_LIPUTAN],
        'jumlah_fasiliti': len(fasiliti), 'dengan_ambulan': len(fasiliti) - kiraan['tiada_ambulan'],
        'amb': amb, 'amb_siaga': siaga, 'kadar_amb': round(siaga * 100 / amb) if amb else None,
        'jenis_fasiliti': sorted({r['j'] for r in titik + tanpa_gps if r['j']}),
        'negeri': sorted({r['s'] for r in titik}),
    }


def notis_kenderaan(senarai, peranan, hari_ini=None):
    """Notifikasi dalam sistem (loceng / banner selepas log masuk). FUNGSI TULEN, ikut skop pengguna."""
    hari_ini = hari_ini or _hari_ini()
    rk = ringkasan_kesiagaan(senarai)
    operasi = [k for k in senarai if k.kesiagaan['tahap'] != 'lupus']
    kontrak = [status_kontrak(k.syarikat_servis, hari_ini) for k in operasi]
    item = []
    if rk['tidak_siaga']:
        item.append({'tahap': 'bahaya', 'teks': f"{rk['tidak_siaga']} kenderaan Tidak Siaga"})
    if rk['tindakan']:
        item.append({'tahap': 'amaran', 'teks': f"{rk['tindakan']} kenderaan Perlu Tindakan"})
    if kontrak.count('tamat'):
        item.append({'tahap': 'amaran', 'teks': f"{kontrak.count('tamat')} kenderaan dengan kontrak servis tamat"})
    if kontrak.count('hampir_tamat'):
        item.append({'tahap': 'amaran', 'teks': f"{kontrak.count('hampir_tamat')} kontrak servis tamat dalam {HARI_AMARAN_KONTRAK} hari"})
    return {
        'jumlah': rk['perlu_tindakan'], 'item': item, 'operasi': len(operasi),
        'url_name': 'pemuka_kenderaan' if peranan == 'tm' else 'tugasan_kenderaan',
    }
