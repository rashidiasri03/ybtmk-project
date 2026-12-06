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
import re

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
