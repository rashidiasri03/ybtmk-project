from django.shortcuts import render, redirect, get_object_or_404
from django.views.generic import TemplateView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages, auth
from django.contrib.auth.forms import AuthenticationForm
from .models import (
    UserProfile, FacilityProfile, MaklumatAsas,
    KlusterInfrastruktur, KlusterAsetPerubatan, KlusterSumberManusia,
    KlusterPerkhidmatan, KlusterKewangan, KlusterDigital,
    SoalanTambahan, JawapanSoalanTambahan, AsetKenderaan, SyarikatServisKenderaan,
    TemplatDokumen
)
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from .models import SoalanTambahan, JawapanSoalanTambahan
from .forms import AsetKenderaanForm
from .models import AsetKenderaan
from django.http import HttpResponse, FileResponse, Http404
from django.conf import settings
from django.urls import reverse
from django.utils.html import escape
from django.db import connection, transaction
import os
import re
import traceback
from .paparan_profil import bina_paparan, medan_fail_sah
from .menu_utama import peranan_pengguna
from .pratonton import HAD_SAIZ as HAD_SAIZ_PRATONTON, bina_pratonton, jenis_pratonton, sebab_tiada_pratonton
from django.views.decorators.clickjacking import xframe_options_sameorigin
import mimetypes
from .medan_profiling import (
    MEDAN_INFRASTRUKTUR, MEDAN_ASET_PERUBATAN, MEDAN_SUMBER_MANUSIA,
    MEDAN_PERKHIDMATAN, MEDAN_KEWANGAN, MEDAN_DIGITAL,
    isi_medan_dari_borang, padam_fail_lama,
)

def custom_login(request):
    if request.user.is_authenticated:
        if request.user.is_superuser:
            return redirect('home:superadmin')
        return redirect('home:peta_fasiliti')
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            auth.login(request, user)
            if user.is_superuser:
                return redirect('home:superadmin')
            return redirect('home:peta_fasiliti')
    else:
        form = AuthenticationForm(request)
    return render(request, 'home/login.html', {'form': form})

# Peta langkah → (atribut pada FacilityProfile, ModelClass)
CLUSTER_ATTR_MAP = [
    (0, 'maklumat_asas',    MaklumatAsas),
    (1, 'k_infrastruktur',  KlusterInfrastruktur),
    (2, 'k_aset_perubatan', KlusterAsetPerubatan),
    (3, 'k_sumber_manusia', KlusterSumberManusia),
    (4, 'k_perkhidmatan',   KlusterPerkhidmatan),
    (5, 'k_kewangan',       KlusterKewangan),
    (6, 'k_digital',        KlusterDigital),
]
import json

# ── Normalisasi nilai dump (teks penuh) → choice key form ──────────
# Dump simpan display text (cth. "Hospital", "Melaka") tapi form guna keys
_JENIS_NORM = {v.lower(): k for k, v in [
    ('hospital','Hospital'),('hospital_pakar','Hospital Pakar'),
    ('klinik_kesihatan','Klinik Kesihatan'),('klinik_desa','Klinik Desa'),
    ('klinik_komuniti','Klinik Komuniti'),
    ('institusi_perubatan_khas','Institusi Perubatan Khas'),
    ('institusi_latihan','Institusi Latihan'),
    ('jabatan_kes_negeri','Jabatan Kesihatan Negeri'),
    ('klinik_pergigian_hosp','Klinik Pergigian di Hospital'),
    ('kk_ibu_anak','Klinik Kesihatan Ibu dan Anak'),
    ('klinik_pergigian_utc','Klinik Pergigian UTC'),
    ('klinik_pergigian_sekolah','Klinik Pergigian di Sekolah'),
    ('kp_kk_utc','Klinik Pergigian di Klinik Kesihatan UTC'),
    ('kp_kk_ibu_anak','Klinik Pergigian di Klinik Kesihatan Ibu dan Anak'),
    ('klinik_pergigian_rtc','Klinik Pergigian RTC'),
    ('klinik_kesihatan_utc','Klinik Kesihatan UTC'),
    ('klinik_pergigian','Klinik Pergigian'),
    ('pkp_bahagian','Pejabat Kesihatan Pergigian Bahagian'),
    ('pkp','Pejabat Kesihatan Pergigian'),
    ('pkp_daerah','Pejabat Kesihatan Pergigian Daerah'),
    ('pkp_kawasan','Pejabat Kesihatan Pergigian Kawasan'),
    ('lain','Lain-lain'),
]}
_NEGERI_NORM = {
    'johor':'johor','kedah':'kedah','kelantan':'kelantan','melaka':'melaka',
    'negeri sembilan':'negeri_sembilan','pahang':'pahang','perak':'perak',
    'perlis':'perlis','pulau pinang':'pulau_pinang','sabah':'sabah',
    'sarawak':'sarawak','selangor':'selangor','terengganu':'terengganu',
    'wp kuala lumpur':'kuala_lumpur','w.p. kuala lumpur':'kuala_lumpur',
    'wp kuala lumpur dan putrajaya':'kuala_lumpur',
    'kuala lumpur':'kuala_lumpur','wp putrajaya':'putrajaya',
    'w.p. putrajaya':'putrajaya','putrajaya':'putrajaya',
    'wp labuan':'labuan','w.p. labuan':'labuan','labuan':'labuan',
}

def _norm_jenis(val):
    return _JENIS_NORM.get(val.strip().lower(), val)

def _norm_negeri(val):
    return _NEGERI_NORM.get(val.strip().lower(), val)

# ──────────────────────────────────────────────
# Master list of all bahagian (single source of truth)
# ──────────────────────────────────────────────
ALL_SECTIONS = [
    {'name': 'JKN – Hospital & Klinik',                'slug': 'jkn',    'icon': 'fas fa-hospital',            'icon_color': '#1d4ed8', 'color': '#eff6ff', 'description': 'Jaringan Kesihatan Negeri – hospital & klinik'},
    {'name': 'Bahagian Kejuruteraan',                  'slug': 'bkej',   'icon': 'fas fa-hard-hat',            'icon_color': '#b45309', 'color': '#fffbeb', 'description': 'Infrastruktur, bangunan & penyenggaraan'},
    {'name': 'Bahagian Pembangunan',                   'slug': 'bpem',   'icon': 'fas fa-city',                'icon_color': '#0369a1', 'color': '#f0f9ff', 'description': 'Pembangunan fasiliti & infrastruktur kesihatan'},
    {'name': 'Bahagian Sumber Manusia',                'slug': 'bsm',    'icon': 'fas fa-users',               'icon_color': '#0891b2', 'color': '#ecfeff', 'description': 'Pengurusan tenaga kerja & perjawatan'},
    {'name': 'Bahagian Perkembangan Perubatan',        'slug': 'bpp',    'icon': 'fas fa-stethoscope',         'icon_color': '#7c3aed', 'color': '#f5f3ff', 'description': 'Perkembangan perkhidmatan & pengisian perubatan'},
    {'name': 'Bahagian Kejururawatan',                 'slug': 'bkjw',   'icon': 'fas fa-user-nurse',          'icon_color': '#db2777', 'color': '#fdf2f8', 'description': 'Pengurusan kakitangan jururawat'},
    {'name': 'Bahagian Sains Kesihatan Bersekutu',     'slug': 'bskb',   'icon': 'fas fa-flask',               'icon_color': '#059669', 'color': '#ecfdf5', 'description': 'Perkhidmatan sains kesihatan & makmal'},
    {'name': 'Bahagian Perancangan',                   'slug': 'bprc',   'icon': 'fas fa-chart-line',          'icon_color': '#1d4ed8', 'color': '#eff6ff', 'description': 'Perancangan strategik & pengembangan perkhidmatan'},
    {'name': 'Bahagian Kawalan Penyakit',              'slug': 'bkp',    'icon': 'fas fa-shield-virus',        'icon_color': '#dc2626', 'color': '#fef2f2', 'description': 'Pemantauan & kawalan wabak penyakit'},
    {'name': 'Bahagian Amalan Perubatan',              'slug': 'bap',    'icon': 'fas fa-heartbeat',           'icon_color': '#e11d48', 'color': '#fff1f2', 'description': 'Aset & peralatan perubatan hospital'},
    {'name': 'Bahagian Kesihatan Awam',                'slug': 'bka',    'icon': 'fas fa-hand-holding-medical','icon_color': '#16a34a', 'color': '#f0fdf4', 'description': 'Bekalan perubatan & kesihatan awam'},
    {'name': 'Bahagian Kesihatan Digital',             'slug': 'bkd',    'icon': 'fas fa-laptop-medical',      'icon_color': '#0284c7', 'color': '#f0f9ff', 'description': 'Sistem EMR & pendigitalan rekod kesihatan'},
    {'name': 'Bahagian Pengurusan Maklumat',           'slug': 'bpm',    'icon': 'fas fa-database',            'icon_color': '#4f46e5', 'color': '#eef2ff', 'description': 'Pengurusan data & maklumat kesihatan'},
    {'name': 'Bahagian Pemakanan',                     'slug': 'bpmk',   'icon': 'fas fa-utensils',            'icon_color': '#ca8a04', 'color': '#fefce8', 'description': 'Kualiti & pembekalan makanan hospital'},
    {'name': 'Bahagian Perolehan',                     'slug': 'bpro',   'icon': 'fas fa-file-contract',       'icon_color': '#475569', 'color': '#f8fafc', 'description': 'Perolehan & kontrak perkhidmatan konsesi'},
    {'name': 'Program Perkhidmatan Farmasi',           'slug': 'ppf',    'icon': 'fas fa-pills',               'icon_color': '#9333ea', 'color': '#faf5ff', 'description': 'Bekalan ubat & perkhidmatan farmasi'},
]
SLUG_TO_NAME = {s['slug']: s['name'] for s in ALL_SECTIONS}

SVC_CHOICES = [
    'OPD (Pesakit Luar)', 'Kecemasan (A&E)', 'Pembedahan', 'Obstetrik & Ginekologi',
    'Pediatrik', 'Perubatan Dalaman', 'Ortopedik', 'Mata', 'ENT (Telinga Hidung Tekak)',
    'Psikiatri', 'Hemodialisis', 'Radiologi', 'Farmasi', 'Pergigian', 'Rehabilitasi', 'ICU / NICU',
]
DIS_CHOICES = [
    'Diabetes Mellitus', 'Hipertensi', 'URTI', 'Dengue', 'Asma', 'Bronkitis',
    'Tuberkulosis (TB)', 'Gastritis', 'Anemia', 'Penyakit Jantung', 'Strok', 'Kanser',
    'Kegagalan Buah Pinggang', 'Penyakit Mental', 'Trauma / Kecederaan', 'COVID-19 / Jangkitan Pernafasan',
]

# ── Bahagian → Kluster tanggungjawab ────────────────────────────
# Step index: 0=Maklumat Asas, 1=Kejuruteraan, 2=Sumber Manusia,
#             3=Perkhidmatan, 4=Aset, 5=Fasiliti, 6=Perancangan, 7=Konsesi+Lain
BAHAGIAN_KLUSTER_MAP = {
    'jkn':  [0, 1, 2, 3, 4, 5, 6, 7],  # JKN – semua kluster
    'bkej': [0, 1, 5],   # Kejuruteraan: K1 + K5
    'bpem': [0, 5, 6],   # Pembangunan: K5 + K6
    'bsm':  [0, 2],       # Sumber Manusia: K2
    'bpp':  [0, 3],       # Perkembangan Perubatan: K3
    'bkjw': [0, 2, 3],   # Kejururawatan: K2 + K3
    'bskb': [0, 3],       # Sains Kesihatan: K3
    'bprc': [0, 6],       # Perancangan: K6
    'bkp':  [0, 3],       # Kawalan Penyakit: K3
    'bap':  [0, 4],       # Amalan Perubatan: K4
    'bka':  [0, 3, 5],   # Kesihatan Awam: K3 + K5
    'bkd':  [0, 3],       # Kesihatan Digital: K3
    'bpm':  [0, 3],       # Pengurusan Maklumat: K3
    'bpmk': [0, 3],       # Pemakanan: K3
    'bpro': [0, 7],       # Perolehan: K7
    'ppf':  [0, 3],       # Farmasi: K3
}

# Fields belonging to each step (for partial save)
KLUSTER_FIELDS = {
    0: ['nama_fasiliti', 'jenis_fasiliti', 'negeri', 'daerah', 'wilayah', 'zon', 'parlimen', 'alamat', 'poskod', 'latitud', 'longitud'],
    1: ['kod_fasiliti', 'tahun_dibina', 'jenis_hospital_klinik', 'siling_okay', 'ukuran_tanah'],
    2: ['kakitangan_tetap', 'kakitangan_kontrak', 'kakitangan_mystep', 'ada_kakitangan_pinjaman',
        'bilangan_shift', 'ada_ot_allowance', 'bilangan_staff_non_medical', 'waktu_beroperasi',
        'cara_minta_cuti', 'isu_penempatan'],
    3: ['jenis_perkhidmatan', 'anggaran_pelawat_harian', 'jenis_penyakit_kerap', 'boleh_selesaikan_kes',
        'rujukan_ke', 'ada_ruang_rehat', 'ada_hemodialisis', 'unit_hemodialisis',
        'bekalan_ubat_mencukupi', 'keperluan_oksigen', 'ada_emr', 'wad_diasingkan',
        'kualiti_makanan', 'siapa_manage', 'masa_tunggu', 'ada_osca'],
    4: ['disposable_mencukupi', 'keadaan_aset', 'ada_ambulans', 'keadaan_ambulans',
        'aset_perlu_diganti', 'aset_tidak_ikut_spec', 'umur_komputer'],
    5: ['keadaan_perabot', 'ada_quarters', 'quarters_mencukupi', 'ada_isu_parking',
        'masalah_aircond', 'ruang_kerja_mencukupi', 'ada_bilik_mayat', 'ada_pantry',
        'ada_kantin', 'ada_security'],
    6: ['perkhidmatan_baru', 'fasiliti_diperlukan'],
    7: ['maintenance_okay', 'masalah_utama', 'wishlist'],
}

KLUSTER_LABEL = {
    0: 'Maklumat Asas',
    1: 'Kejuruteraan',
    2: 'Sumber Manusia',
    3: 'Perkhidmatan Kesihatan',
    4: 'Aset',
    5: 'Fasiliti',
    6: 'Perancangan',
    7: 'Konsesi & Lain-lain',
}

# Primary owner label for locked step notice
KLUSTER_OWNER_LABEL = {
    1: 'Bahagian Kejuruteraan',
    2: 'Bahagian Sumber Manusia',
    3: 'Bahagian Perkembangan Perubatan / Perkhidmatan',
    4: 'Bahagian Amalan Perubatan',
    5: 'Bahagian Kejuruteraan / Pembangunan',
    6: 'Bahagian Perancangan',
    7: 'Bahagian Perolehan / JKN',
}


def get_allowed_steps(user):
    """Return sorted list of step indices the user may fill."""
    return list(range(8))


# ──────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────
def is_admin(user):
    return user.is_staff or user.is_superuser


def is_top_management_user(user):
    """Return True if the user is a Top Management (read-only) account."""
    try:
        return bool(user.profile.is_top_management)
    except Exception:
        return False


def is_jkn_user(user):
    """Return True if the user is a JKN account (sees all, edits own only)."""
    try:
        return bool(user.profile.is_jkn)
    except Exception:
        return False


# ──────────────────────────────────────────────
# Landing page (public)
# ──────────────────────────────────────────────
class LandingPageView(TemplateView):
    template_name = 'home/landing.html'


# ──────────────────────────────────────────────
# Dashboard (login required + bahagian access check)
# ──────────────────────────────────────────────
class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'home/dashboard.html'

    def dispatch(self, request, *args, **kwargs):
        response = super().dispatch(request, *args, **kwargs)
        if not request.user.is_authenticated:
            return response
        # Superadmin / staff / top management / JKN have access to all bahagian
        if request.user.is_superuser or request.user.is_staff or is_top_management_user(request.user) or is_jkn_user(request.user):
            return response
        # Regular users: check if they have access to the requested section
        slug = request.GET.get('section', '')
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        if slug and slug not in profile.bahagian_slugs:
            messages.error(request, 'Anda tidak mempunyai akses ke bahagian ini.')
            return redirect('home:bahagian')
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        slug = self.request.GET.get('section', '')
        context['section_name'] = SLUG_TO_NAME.get(slug, slug)
        context['section_slug'] = slug
        section_obj = next((s for s in ALL_SECTIONS if s['slug'] == slug), None)
        context['section'] = section_obj
        # Real KPI data
        from django.db.models import Q
        import datetime
        _year = int(self.request.GET.get('tahun', datetime.date.today().year))
        user = self.request.user
        _is_tm = is_top_management_user(user)
        _is_jkn = is_jkn_user(user)
        if user.is_superuser or _is_tm or _is_jkn:
            qs_kpi = FacilityProfile.objects.filter(tahun=_year)
        else:
            qs_kpi = FacilityProfile.objects.filter(Q(submitted_by=user) | Q(submitted_by__isnull=True), tahun=_year)
        context['kpi_total']   = qs_kpi.count()
        from django.utils import timezone as _tz
        _threshold = _tz.now() - datetime.timedelta(days=365)
        context['kpi_aktif']   = qs_kpi.filter(status='aktif').count()
        context['kpi_tutup']   = qs_kpi.filter(status='tutup').count()
        context['kpi_pending'] = qs_kpi.filter(status='aktif', updated_at__lt=_threshold).count()
        context['kpi_tahun']   = _year
        context['is_tm']       = _is_tm
        context['is_jkn']      = _is_jkn
        all_tahun_main = FacilityProfile.objects.values_list('tahun', flat=True).distinct().order_by('-tahun')
        context['all_tahun_main'] = all_tahun_main
        # ── Pending update detection (for notification banner) ───
        _cy = datetime.date.today().year
        _py = _cy - 1
        if user.is_superuser or _is_tm or _is_jkn:
            base = FacilityProfile.objects.select_related('maklumat_asas')
        else:
            base = FacilityProfile.objects.filter(
                Q(submitted_by=user) | Q(submitted_by__isnull=True)
            ).select_related('maklumat_asas')
        prev_names = set(base.filter(tahun=_py).values_list('maklumat_asas__nama_fasiliti', flat=True))
        curr_names  = set(base.filter(tahun=_cy).values_list('maklumat_asas__nama_fasiliti', flat=True))
        pending_names = prev_names - curr_names
        context['pending_count'] = len(pending_names)
        context['current_year']  = _cy
        context['prev_year']     = _py
        return context


# ──────────────────────────────────────────────
# Section selection / facility list
# ──────────────────────────────────────────────
@login_required
def bahagian_view(request):
    """Halaman utama — senarai semua fasiliti. Klik Edit untuk pilih modul."""
    if is_top_management_user(request.user):
        return redirect('home:tm_portal')
    import re
    from django.core.paginator import Paginator
    qs = FacilityProfile.objects.select_related('maklumat_asas').order_by('-updated_at')
    carian = request.GET.get('carian', '').strip()
    if carian:
        qs = qs.filter(maklumat_asas__nama_fasiliti__icontains=carian)
    paginator = Paginator(qs, 50)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    return render(request, 'home/bahagian.html', {
        'fasiliti': page_obj,
        'page_obj': page_obj,
        'carian': carian,
        'is_tm': False,
    })


@login_required
def tm_portal(request):
    """Portal khas untuk Top Management — akses baca sahaja."""
    if not is_top_management_user(request.user):
        return redirect('home:bahagian')
    import datetime
    from django.core.paginator import Paginator
    from django.utils import timezone as _tz_tm
    
    _threshold_tm = _tz_tm.now() - datetime.timedelta(days=365)
    total   = FacilityProfile.objects.count()
    aktif   = FacilityProfile.objects.filter(status='aktif').count()
    tutup   = FacilityProfile.objects.filter(status='tutup').count()
    pending = FacilityProfile.objects.filter(status='aktif', updated_at__lt=_threshold_tm).count()
    tahun   = datetime.date.today().year
    jumlah_tahun = FacilityProfile.objects.filter(tahun=tahun).count()
    
    # HANYA panggil 'maklumat_asas', jangan masukkan kluster lain
    qs = FacilityProfile.objects.select_related('maklumat_asas').order_by('-updated_at')
    carian = request.GET.get('carian', '').strip()
    if carian:
        qs = qs.filter(maklumat_asas__nama_fasiliti__icontains=carian)
        
    paginator = Paginator(qs, 25)
    page_obj  = paginator.get_page(request.GET.get('page', 1))
    
    return render(request, 'home/tm_portal.html', {
        'total': total, 'aktif': aktif, 'tutup': tutup, 'pending': pending,
        'tahun': tahun, 'jumlah_tahun': jumlah_tahun,
        'fasiliti': page_obj, 'page_obj': page_obj,
        'carian': carian,
    })


@login_required
def pilih_modul(request, pk):
    """Pilih modul untuk dikemaskini bagi fasiliti tertentu."""
    if is_top_management_user(request.user):
        messages.error(request, 'Top Management hanya mempunyai akses baca sahaja.')
        return redirect('home:bahagian')
        
    fp = get_object_or_404(FacilityProfile, pk=pk)
    
    # --- PENGESAHAN AKSES JKN ---
    if not request.user.is_superuser and not request.user.is_staff:
        # Semak jika nama fasiliti tiada dalam senarai staf
        if fp.nama_fasiliti not in request.user.profile.assigned_facility_names:
            messages.error(request, 'Akses Ditolak: Anda tidak ditugaskan untuk mengedit fasiliti ini.')
            return redirect('home:bahagian')
    # -----------------------------
            
    return render(request, 'home/pilih_modul.html', {'fp': fp})


@login_required
def peta_fasiliti(request):
    """Peta Malaysia dengan pin lokasi semua fasiliti mengikut daerah."""
    
    # 1. Jika pengguna ialah Top Management (TM), terus hantar ke peta TM
    if is_top_management_user(request.user):
        return redirect('home:peta_tm')
        
    # 2. Jika bukan Superadmin dan bukan Staff (Admin Biasa), maka akses ditolak
    if not request.user.is_superuser and not request.user.is_staff:
        from django.contrib import messages
        messages.error(request, "Akses ditolak. Halaman ini untuk Admin sahaja.")
        return redirect('home:bahagian')
        
    import json
    # PADAMKAN k_kejuruteraan, k_aset dll, biarkan maklumat_asas sahaja
    fps = FacilityProfile.objects.select_related('maklumat_asas').all()
    data = []
    for fp in fps:
        if fp.maklumat_asas:
            ma = fp.maklumat_asas
            data.append({
                'pk':     fp.pk,
                'nama':   ma.nama_fasiliti,
                'jenis':  ma.get_jenis_fasiliti_display() if hasattr(ma, 'get_jenis_fasiliti_display') else '',
                'negeri': ma.get_negeri_display() if hasattr(ma, 'get_negeri_display') else '',
                'daerah': ma.daerah,
                'alamat': ma.alamat or '',
                'poskod': ma.poskod or '',
                'status': fp.status,
                'tahun':  fp.tahun or '',
                'lat':    ma.latitud,
                'lng':    ma.longitud,
                'status_lawatan': fp.status_lawatan,
            })
    return render(request, 'home/peta_fasiliti.html', {
        'fasiliti_json': json.dumps(data, ensure_ascii=False),
        'jumlah': len(data),
    })


@login_required
def peta_tm(request):
    """Peta baca-sahaja untuk Top Management."""
    if not is_top_management_user(request.user):
        return redirect('home:bahagian')
    import json
    fps = FacilityProfile.objects.select_related('maklumat_asas').all()
    data = []
    for fp in fps:
        if fp.maklumat_asas:
            ma = fp.maklumat_asas
            data.append({
                'pk':     fp.pk,
                'nama':   ma.nama_fasiliti,
                'jenis':  ma.get_jenis_fasiliti_display() if hasattr(ma, 'get_jenis_fasiliti_display') else '',
                'negeri': ma.get_negeri_display() if hasattr(ma, 'get_negeri_display') else '',
                'daerah': ma.daerah,
                'alamat': ma.alamat or '',
                'poskod': ma.poskod or '',
                'status': fp.status,
                'tahun':  fp.tahun or '',
                'lat':    ma.latitud,
                'lng':    ma.longitud,
                'status_lawatan': fp.status_lawatan,
            })
    return render(request, 'home/peta_tm.html', {
        'fasiliti_json': json.dumps(data, ensure_ascii=False),
        'jumlah': len(data),
    })


@login_required
def bahagian_fasiliti(request):
    """Landing page untuk sub-modul Fasiliti — pilih Tambah, Senarai atau Dashboard."""
    return render(request, 'home/bahagian_fasiliti.html')


@login_required
@user_passes_test(lambda u: u.is_superuser)
def tukar_status_fasiliti(request, pk):
    """Superadmin sahaja boleh tukar status fasiliti (aktif/tutup)."""
    if request.method != 'POST':
        return redirect('home:senarai_fasiliti')
    fp = get_object_or_404(FacilityProfile, pk=pk)
    new_status = request.POST.get('status', '').strip()
    if new_status in ('aktif', 'tutup'):
        fp.status = new_status
        fp.save(update_fields=['status'])
        messages.success(request, f'Status "{fp.nama_fasiliti}" ditukar kepada {new_status.upper()}.')
    else:
        messages.error(request, 'Status tidak sah.')
    next_url = request.POST.get('next', request.META.get('HTTP_REFERER', ''))
    return redirect(next_url or 'home:senarai_fasiliti')

@login_required
@user_passes_test(lambda u: u.is_superuser)
def superadmin(request):
    from django.utils import timezone
    from datetime import timedelta
    total_users   = User.objects.count()
    super_users   = User.objects.filter(is_superuser=True).count()
    staff_users   = User.objects.filter(is_staff=True, is_superuser=False).count()
    biasa_users   = total_users - super_users - staff_users
    recent_logins = User.objects.filter(last_login__isnull=False).order_by('-last_login')[:8]
    for u in recent_logins:
        profile, _ = UserProfile.objects.get_or_create(user=u)
        u.is_top_management = profile.is_top_management
        u.is_jkn = profile.is_jkn
    new_this_week = User.objects.filter(date_joined__gte=timezone.now()-timedelta(days=7)).count()
    return render(request, 'home/superadmin.html', {
        'total_users':   total_users,
        'staff_users':   staff_users,
        'super_users':   super_users,
        'biasa_users':   biasa_users,
        'recent_logins': recent_logins,
        'new_this_week': new_this_week,
    })

@login_required
@user_passes_test(is_admin)
def urus_pengguna(request):
    users = User.objects.all().order_by('username')
    for u in users:
        profile, _ = UserProfile.objects.get_or_create(user=u)
        u.bahagian_names = [SLUG_TO_NAME[s] for s in profile.bahagian_slugs if s in SLUG_TO_NAME]
        u.is_top_management = profile.is_top_management
        u.is_jkn = profile.is_jkn
    return render(request, 'home/urus_pengguna.html', {'users': users, 'active_page': 'urus_pengguna'})

@login_required
@user_passes_test(is_admin)
def tambah_pengguna(request):
    if request.method == 'POST':
        username       = request.POST.get('username', '').strip()
        password       = request.POST.get('password', '').strip()
        full_name      = request.POST.get('full_name', '').strip()
        email          = request.POST.get('email', '').strip()
        is_staff       = request.POST.get('is_staff') == 'on'
        selected_slugs = request.POST.getlist('bahagian')  # multi-checkbox

        if not username or not password:
            messages.error(request, 'Nama pengguna dan kata laluan wajib diisi.')
        elif User.objects.filter(username=username).exists():
            messages.error(request, f'Nama pengguna "{username}" sudah wujud.')
        else:
            names = full_name.split(' ', 1)
            user = User.objects.create_user(
                username=username,
                password=password,
                email=email,
                first_name=names[0],
                last_name=names[1] if len(names) > 1 else '',
                is_staff=is_staff,
            )
            profile, _ = UserProfile.objects.get_or_create(user=user)
            profile.bahagian_slugs = selected_slugs
            
            # --- Tiga Baris Kod Baru Untuk Pendaftaran Role ---
            profile.is_top_management = request.POST.get('is_top_management') == 'on'
            profile.is_jkn = request.POST.get('is_jkn') == 'on'
            profile.assigned_facility_names = request.POST.getlist('assigned_facilities')
            
            profile.save()
            messages.success(request, f'Pengguna "{username}" berjaya ditambah.')
            return redirect('home:urus_pengguna')
            
    # Ambil senarai semua fasiliti untuk diletakkan dalam ruangan 'Tandakan Fasiliti'
    all_facilities = list(MaklumatAsas.objects.filter(facilityprofile__isnull=False).values_list('nama_fasiliti', flat=True).distinct().order_by('nama_fasiliti'))
    
    return render(request, 'home/tambah_pengguna.html', {
        'all_facilities': all_facilities
    })

@login_required
@user_passes_test(is_admin)
def edit_pengguna(request, user_id):
    target = get_object_or_404(User, pk=user_id)
    profile, _ = UserProfile.objects.get_or_create(user=target)

    if request.method == 'POST':
        full_name = request.POST.get('full_name', '')
        parts = full_name.split(' ', 1)
        target.first_name = parts[0]
        target.last_name  = parts[1] if len(parts) > 1 else ''
        target.email      = request.POST.get('email', '').strip()
        if not target.is_superuser:
            target.is_staff = request.POST.get('is_staff') == 'on'
        new_pass = request.POST.get('password', '').strip()
        if new_pass:
            target.set_password(new_pass)
        target.save()
        profile.bahagian_slugs = request.POST.getlist('bahagian')
        profile.is_top_management = request.POST.get('is_top_management') == 'on'
        profile.is_jkn = request.POST.get('is_jkn') == 'on'
        profile.assigned_facility_names = request.POST.getlist('assigned_facilities')
        profile.save()
        messages.success(request, f'Pengguna "{target.username}" berjaya dikemaskini.')
        return redirect('home:urus_pengguna')
    # All unique facility names for the picker
    all_facilities = list(MaklumatAsas.objects.filter(facilityprofile__isnull=False).values_list('nama_fasiliti', flat=True).distinct().order_by('nama_fasiliti'))
    
    return render(request, 'home/edit_pengguna.html', {
        'target':                  target,
        'all_sections':            ALL_SECTIONS,
        'user_slugs':              profile.bahagian_slugs,
        'is_target_tm':            profile.is_top_management,
        'is_target_jkn':           profile.is_jkn,
        'assigned_facility_names': profile.assigned_facility_names,
        'all_facilities':          all_facilities,
    })

@login_required
@user_passes_test(is_admin)
def padam_pengguna(request, user_id):
    target = get_object_or_404(User, pk=user_id)
    # Block deleting any superuser account (protects against self-lockout)
    if target.is_superuser:
        messages.error(request, 'Akaun Superadmin tidak boleh dipadam.')
        return redirect('home:urus_pengguna')
    if request.method == 'POST':
        if target == request.user:
            messages.error(request, 'Anda tidak boleh memadam akaun anda sendiri.')
        else:
            uname = target.username
            target.delete()
            messages.success(request, f'Pengguna "{uname}" berjaya dipadam.')
        return redirect('home:urus_pengguna')
    return render(request, 'home/padam_pengguna.html', {'target': target})


# ──────────────────────────────────────────────
# User self-profile (all logged-in users)
# ──────────────────────────────────────────────
@login_required
def profil_saya(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    bahagian_names = [SLUG_TO_NAME.get(s, s) for s in profile.bahagian_slugs]
    return render(request, 'home/profil_saya.html', {
        'profile': profile,
        'bahagian_names': bahagian_names,
    })


@login_required
def edit_profil(request):
    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        parts = full_name.split(' ', 1)
        request.user.first_name = parts[0]
        request.user.last_name  = parts[1] if len(parts) > 1 else ''
        request.user.email      = request.POST.get('email', '').strip()
        new_pass = request.POST.get('password', '').strip()
        if new_pass:
            request.user.set_password(new_pass)
        request.user.save()
        messages.success(request, 'Profil anda berjaya dikemaskini.')
        if new_pass:
            from django.contrib.auth import update_session_auth_hash
            update_session_auth_hash(request, request.user)
        return redirect('home:profil_saya')
    return render(request, 'home/edit_profil.html')


# ══════════════════════════════════════════════
# PROFILING HOSPITAL & KLINIK
# ══════════════════════════════════════════════

@login_required
def detail_fasiliti(request, pk):
    fp = get_object_or_404(FacilityProfile, pk=pk)
    # Paparan Bahagian 1-7 yang SAMA untuk semua peranan (lihat home/paparan_profil.py)
    konteks = {
        'fp': fp,
        'paparan': bina_paparan(fp),
        'ada_ambulans': fp.senarai_kenderaan.filter(jenis_kenderaan='ambulan').exists(),
    }
    if is_top_management_user(request.user):
        konteks['boleh_edit'] = False
        return render(request, 'home/tm_detail_fasiliti.html', konteks)
    konteks['boleh_edit'] = True
    return render(request, 'home/detail_fasiliti.html', konteks)


@login_required
def fasiliti_api_detail(request, pk):
    """JSON API untuk drawer peta: maklumat header (k0) + Bahagian 1-7 dari paparan dikongsi."""
    from django.http import JsonResponse
    fp = get_object_or_404(FacilityProfile.objects.select_related(
        'maklumat_asas', 'k_infrastruktur', 'k_aset_perubatan',
        'k_sumber_manusia', 'k_perkhidmatan', 'k_kewangan', 'k_digital'
    ), pk=pk)

    ma = fp.maklumat_asas
    def txt(val): return val if val else '—'

    data = {
        'pk': fp.pk, 'status': fp.status, 'tahun': fp.tahun,
        'edit_url': reverse('home:pilih_modul', args=[fp.pk]),
        'detail_url': reverse('home:detail_fasiliti', args=[fp.pk]),
        'k0': {
            'nama': txt(ma.nama_fasiliti) if ma else '—',
            'jenis': ma.get_jenis_fasiliti_display() if ma else '—',
            'negeri': ma.get_negeri_display() if ma else '—',
            'daerah': txt(ma.daerah) if ma else '—',
            'lat': ma.latitud if ma else None,
            'lng': ma.longitud if ma else None,
            'status_lawatan': fp.status_lawatan,
            'nama_program': fp.nama_program_lawatan or '',
            'tarikh_lawatan': str(fp.tarikh_lawatan) if fp.tarikh_lawatan else '',
            'catatan': fp.catatan_lawatan or '',
        },
        # Bahagian 1 - 7: struktur yang SAMA seperti halaman detail Admin & Top Management
        'bahagian': bina_paparan(fp),
    }
    return JsonResponse(data)


@login_required
def senarai_fasiliti(request):
    import datetime
    _cy = datetime.date.today().year
    _py = _cy - 1

    # TUKAR KEPADA 7 KLUSTER BAHARU
    base_qs = FacilityProfile.objects.select_related(
        'maklumat_asas', 'k_infrastruktur', 'k_sumber_manusia',
        'k_perkhidmatan', 'k_aset_perubatan', 'k_kewangan', 'k_digital'
    )
    _is_tm = is_top_management_user(request.user)
    _is_jkn = is_jkn_user(request.user)

    prev_year_fps = base_qs.filter(tahun=_py)
    prev_names = set(prev_year_fps.values_list('maklumat_asas__nama_fasiliti', flat=True))
    curr_names  = set(base_qs.filter(tahun=_cy).values_list('maklumat_asas__nama_fasiliti', flat=True))
    pending_names = prev_names - curr_names
    pending_fps = list(prev_year_fps.filter(
        maklumat_asas__nama_fasiliti__in=pending_names
    ).select_related('maklumat_asas').order_by('maklumat_asas__nama_fasiliti')) if pending_names else []

    qs = base_qs.order_by('-updated_at')
    carian = request.GET.get('carian', '').strip()
    if carian:
        qs = qs.filter(maklumat_asas__nama_fasiliti__icontains=carian)

    negeri_filter = request.GET.get('negeri', '').strip()
    if negeri_filter:
        qs = qs.filter(maklumat_asas__negeri__iexact=negeri_filter)

    status_filter = request.GET.get('status', '').strip()
    if status_filter == 'pending':
        from django.utils import timezone as _tz_senarai
        _thr_senarai = _tz_senarai.now() - __import__('datetime').timedelta(days=365)
        qs = qs.filter(status='aktif', updated_at__lt=_thr_senarai)
    elif status_filter:
        qs = qs.filter(status=status_filter)

    tahun_filter = request.GET.get('tahun', '').strip()
    if tahun_filter:
        qs = qs.filter(tahun=tahun_filter)

    all_negeri = MaklumatAsas.objects.filter(facilityprofile__isnull=False).values_list('negeri', flat=True).distinct().order_by('negeri')
    all_tahun = FacilityProfile.objects.values_list('tahun', flat=True).distinct().order_by('-tahun')

    from django.core.paginator import Paginator
    paginator = Paginator(qs, 50)
    fasiliti_page = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'home/senarai_fasiliti.html', {
        'fasiliti': fasiliti_page,
        'jumlah_total': qs.count(),
        'carian': carian,
        'negeri_filter': negeri_filter,
        'status_filter': status_filter,
        'tahun_filter': tahun_filter,
        'all_negeri': all_negeri,
        'all_tahun': all_tahun,
        'current_year': _cy,
        'prev_year': _py,
        'pending_fps': pending_fps,
        'is_tm': _is_tm,
        'is_jkn': _is_jkn,
        'user_assigned_names': set(request.user.profile.assigned_facility_names) if not request.user.is_superuser and not request.user.is_staff else None,
    })


@login_required
def tambah_fasiliti(request):
    """
    Tambah fasiliti baharu menggunakan borang Bahagian 1 (Latar Belakang).
    Selepas disimpan, pengguna terus ke halaman Pilih Modul untuk mengisi Bahagian 2 - 7.
    """
    if is_top_management_user(request.user):
        messages.error(request, 'Top Management hanya mempunyai akses baca sahaja.')
        return redirect('home:senarai_fasiliti')
    if not request.user.is_superuser and not request.user.is_staff and not is_jkn_user(request.user):
        messages.error(request, 'Anda tidak mempunyai akses untuk menambah profil fasiliti.')
        return redirect('home:senarai_fasiliti')

    if request.method == 'POST':
        ma = MaklumatAsas()
        _isi_maklumat_asas(ma, request.POST)
        if not ma.nama_fasiliti:
            messages.error(request, 'Nama fasiliti wajib diisi.')
            return redirect('home:tambah_fasiliti')
        with transaction.atomic():
            ma.save()
            fp = FacilityProfile.objects.create(maklumat_asas=ma, submitted_by=request.user)
        messages.success(request, f'Fasiliti "{ma.nama_fasiliti}" berjaya ditambah. Sila lengkapkan Bahagian 2 hingga 7.')
        # JKN hanya boleh mengedit fasiliti yang diperuntukkan kepadanya
        if request.user.is_superuser or request.user.is_staff or \
                ma.nama_fasiliti in getattr(getattr(request.user, 'profile', None), 'assigned_facility_names', []):
            return redirect('home:pilih_modul', pk=fp.pk)
        return redirect('home:senarai_fasiliti')

    return render(request, 'home/form_latar_belakang.html', {'mode': 'tambah', 'fp': None})

@login_required
def edit_fasiliti(request, pk):
    """Borang lama telah digantikan: edit fasiliti kini melalui halaman Pilih Modul (7 kluster)."""
    if is_top_management_user(request.user):
        messages.error(request, 'Top Management hanya mempunyai akses baca sahaja.')
        return redirect('home:senarai_fasiliti')
    get_object_or_404(FacilityProfile, pk=pk)
    return redirect('home:pilih_modul', pk=pk)

@login_required
def padam_fasiliti(request, pk):
    # Top Management is read-only
    if is_top_management_user(request.user):
        messages.error(request, 'Top Management hanya mempunyai akses baca sahaja.')
        return redirect('home:senarai_fasiliti')
    fp = get_object_or_404(FacilityProfile, pk=pk)
    # Non-superuser and non-admin: must have the facility explicitly assigned
    if not request.user.is_superuser and not request.user.is_staff:
        _assigned = set(request.user.profile.assigned_facility_names)
        if fp.nama_fasiliti not in _assigned:
            messages.error(request, 'Anda tidak dibenarkan memadam fasiliti ini. Hubungi admin untuk mendapatkan akses.')
            return redirect('home:senarai_fasiliti')
    if request.method == 'POST':
        nama = fp.nama_fasiliti
        fp.delete()
        messages.success(request, f'Profil "{nama}" berjaya dipadam.')
    return redirect('home:senarai_fasiliti')


@login_required
def dashboard_fasiliti(request):
    from django.db.models import Q
    import datetime
    _this_year = datetime.date.today().year

    # TUKAR KEPADA 7 KLUSTER BAHARU
    if request.user.is_superuser or is_top_management_user(request.user) or is_jkn_user(request.user):
        qs = FacilityProfile.objects.all().select_related(
            'maklumat_asas', 'k_infrastruktur', 'k_sumber_manusia',
            'k_perkhidmatan', 'k_aset_perubatan', 'k_kewangan', 'k_digital'
        )
    else:
        qs = FacilityProfile.objects.filter(
            Q(submitted_by=request.user) | Q(submitted_by__isnull=True)
        ).select_related(
            'maklumat_asas', 'k_infrastruktur', 'k_sumber_manusia',
            'k_perkhidmatan', 'k_aset_perubatan', 'k_kewangan', 'k_digital'
        )

    f_negeri = request.GET.get('f_negeri', '').strip()
    f_jenis  = request.GET.get('f_jenis',  '').strip()
    f_status = request.GET.get('f_status', '').strip()
    f_tahun  = request.GET.get('f_tahun',  str(_this_year)).strip()

    if f_negeri: qs = qs.filter(maklumat_asas__negeri=f_negeri)
    if f_jenis: qs = qs.filter(maklumat_asas__jenis_fasiliti=f_jenis)
    if f_status == 'pending':
        from django.utils import timezone as _tz_dash
        qs = qs.filter(status='aktif', updated_at__lt=_tz_dash.now() - datetime.timedelta(days=365))
    elif f_status:
        qs = qs.filter(status=f_status)
    if f_tahun:
        qs = qs.filter(tahun=f_tahun)

    fp_list = list(qs)
    
    jenis_labels = [c[1] for c in MaklumatAsas.FACILITY_TYPE_CHOICES]
    jenis_slugs  = [c[0] for c in MaklumatAsas.FACILITY_TYPE_CHOICES]
    jenis_counts = [sum(1 for fp in fp_list if fp.maklumat_asas and fp.maklumat_asas.jenis_fasiliti == s) for s in jenis_slugs]
    jenis_data   = [(l, c) for l, c in zip(jenis_labels, jenis_counts) if c > 0]
    
    negeri_labels = [c[1] for c in MaklumatAsas.NEGERI_CHOICES]
    negeri_slugs  = [c[0] for c in MaklumatAsas.NEGERI_CHOICES]
    negeri_counts = [sum(1 for fp in fp_list if fp.maklumat_asas and fp.maklumat_asas.negeri == s) for s in negeri_slugs]
    negeri_data   = [(l, c) for l, c in zip(negeri_labels, negeri_counts) if c > 0]

    import json
    context = {
        'total': qs.count(),
        'aktif': qs.filter(status='aktif').count(),
        'tutup': qs.filter(status='tutup').count(),
        'pending': 0,
        'skor_purata': 0,
        'f_negeri': f_negeri, 'f_jenis': f_jenis, 'f_status': f_status, 'f_tahun': f_tahun,
        'is_filtered': bool(f_negeri or f_jenis or f_status or f_tahun != str(_this_year)),
        'negeri_choices': MaklumatAsas.NEGERI_CHOICES, 'jenis_choices': MaklumatAsas.FACILITY_TYPE_CHOICES,
        'all_tahun_dashboard': FacilityProfile.objects.values_list('tahun', flat=True).distinct().order_by('-tahun'), 
        'current_year': _this_year,
        'jenis_labels': json.dumps([d[0] for d in jenis_data]), 'jenis_counts': json.dumps([d[1] for d in jenis_data]),
        'negeri_labels': json.dumps([d[0] for d in negeri_data]), 'negeri_counts': json.dumps([d[1] for d in negeri_data]),
        'fasiliti_list': fp_list[:5],
        'is_jkn': is_jkn_user(request.user), 'is_tm': is_top_management_user(request.user),
        
        # Kosongkan pembolehubah data lama buat sementara waktu bagi mengelakkan ralat 500
        'issues_labels': "[]", 'issues_ya': "[]", 'issues_tidak': "[]",
        'fasiliti_names': "[]", 'fasiliti_scores': "[]", 'masa_labels': "[]", 'masa_counts': "[]",
        'pelawat_labels': "[]", 'pelawat_counts': "[]", 'perk_bool_labels': "[]", 
        'perk_bool_ya': "[]", 'perk_bool_tidak': "[]",
        'perk_with_data': 0, 'perk_emr': 0, 'perk_hemodial': 0, 'perk_ubat': 0,
        'perk_selesai_kes': 0, 'perk_ruang_rehat': 0, 'perk_osca': 0, 'perk_wad': 0,
    }
    return render(request, 'home/dashboard_fasiliti.html', context)


def _build_clusters_new():
    """Cipta instance kosong untuk semua 8 kluster."""
    return {step: Model() for step, _, Model in CLUSTER_ATTR_MAP}


def _build_clusters_from_fp(fp):
    """Ambil atau cipta cluster objects dari FacilityProfile sedia ada."""
    clusters = {}
    for step, attr, Model in CLUSTER_ATTR_MAP:
        obj = getattr(fp, attr, None)
        clusters[step] = obj if obj is not None else Model()
    return clusters


def _save_clusters_to_fp(clusters, fp):
    """Save semua cluster objects dan link ke fp."""
    update_attrs = []
    for step, attr, _ in CLUSTER_ATTR_MAP:
        obj = clusters.get(step)
        if obj is None:
            continue
        obj.save()
        if getattr(fp, attr + '_id', None) is None:
            setattr(fp, attr, obj)
            update_attrs.append(attr)
    return update_attrs


def _save_facility_form(request, clusters, allowed_steps=None):
    post = request.POST
    files = request.FILES
    
    def in_scope(step): return (allowed_steps is None or step in allowed_steps) and step in clusters
    def yesno(key):
        v = post.get(key)
        return True if v == '1' else (False if v == '0' else None)
    def intval(key):
        try: return int(post.get(key, ''))
        except: return None

    if in_scope(0):
        ma = clusters[0]
        ma.nama_responden = post.get('nama_responden', '').strip()
        ma.jawatan_responden = post.get('jawatan_responden', '').strip()
        ma.no_telefon_responden = post.get('no_telefon_responden', '').strip()
        ma.emel_responden = post.get('emel_responden', '').strip()
        ma.nama_fasiliti  = post.get('nama_fasiliti', '').strip()
        ma.jenis_fasiliti = post.get('jenis_fasiliti', '')
        ma.negeri         = post.get('negeri', '')
        ma.daerah         = post.get('daerah', '').strip()
        ma.alamat         = post.get('alamat', '').strip()
        ma.poskod         = post.get('poskod', '').strip()
        ma.kod_fasiliti   = post.get('kod_fasiliti', '').strip()
        ma.ketua_fasiliti = post.get('siapa_manage', '').strip()
        try: ma.latitud  = float(post.get('latitud', ''))
        except ValueError: ma.latitud = None
        try: ma.longitud = float(post.get('longitud', ''))
        except ValueError: ma.longitud = None

    if in_scope(1):
        k1 = clusters[1]
        k1.keluasan_tapak = post.get('ukuran_tanah', '').strip()
        k1.tanah_mencukupi = yesno('tanah_mencukupi')
        k1.struktur_baik = yesno('siling_okay')
        k1.struktur_nota = post.get('siling_nota', '').strip()
        k1.ruang_rawatan_mencukupi = yesno('ruang_kerja_mencukupi')
        k1.ada_ruang_rehat_pelawat = yesno('ada_ruang_rehat')
        k1.ada_pantry = yesno('ada_pantry')
        k1.ada_kantin = yesno('ada_kantin')
        k1.ada_parking = yesno('ada_parking')
        k1.parking_mencukupi = yesno('parking_mencukupi')
        k1.ada_kuarters = yesno('ada_quarters')
        k1.kuarters_baik = yesno('quarters_mencukupi')
        k1.ada_aircond = yesno('masalah_aircond')
        k1.aircond_nota = post.get('aircond_nota', '').strip()
        k1.ada_kipas = yesno('masalah_kipas')
        k1.kipas_nota = post.get('kipas_nota', '').strip()

    if in_scope(2):
        k2 = clusters[2]
        k2.consumables_mencukupi = yesno('disposable_mencukupi')
        k2.ubat_mencukupi = yesno('bekalan_ubat_mencukupi')
        k2.ada_hemodialisis = yesno('ada_hemodialisis')
        
    if in_scope(3):
        k3 = clusters[3]
        k3.jumlah_perjawatan = intval('jumlah_perjawatan')
        k3.jumlah_pengisian  = intval('jumlah_pengisian')
        k3.jumlah_kekosongan = intval('jumlah_kekosongan')
        k3.ada_kakitangan_pinjaman = yesno('ada_kakitangan_pinjaman')
        k3.isu_petugas_nota = post.get('nota_kakitangan_pinjaman', '').strip()
        k3.ada_isu_petugas = yesno('ada_isu_kakitangan')
        k3.bilangan_shift = post.get('jenis_shift', '').strip()
        k3.corak_penugasan = post.get('corak_penugasan', '').strip()
        k3.pengurusan_jadual = post.get('pengurusan_jadual', '').strip()
        k3.proses_cuti = post.get('cara_minta_cuti', '').strip()
        k3.isu_penjadualan = post.get('isu_penempatan', '').strip()
        k3.status_pertukaran = post.get('status_pertukaran_staf', '').strip()

    if in_scope(4):
        k4 = clusters[4]
        k4.anggaran_pelawat = intval('anggaran_pelawat_harian')
        k4.wad_asing_jantina = yesno('wad_diasingkan')
        k4.ruang_menunggu_selesa = yesno('ruang_tunggu_selesa')
        k4.ruang_menunggu_nota = post.get('ruang_tunggu_nota', '').strip()
        k4.boleh_selesai_kes = yesno('boleh_selesaikan_kes')
        k4.boleh_selesai_kes_nota = post.get('kekangan_rawatan', '').strip()
        k4.anggaran_masa_tunggu = post.get('masa_tunggu', '').strip()

    if in_scope(5):
        k5 = clusters[5]
        k5.belanja_mengurus = post.get('belanja_mengurus', '').strip()
        k5.belanja_pembangunan = post.get('belanja_pembangunan', '').strip()
        k5.konsesi_lancar = yesno('maintenance_okay')
        k5.isu_utama = post.get('masalah_utama', '').strip()
        
    if in_scope(6):
        k6 = clusters[6]
        k6.peranti_mencukupi = yesno('peranti_mencukupi')
        k6.internet_pantas = yesno('internet_pantas')
        k6.peranti_baik = yesno('peranti_baik')
        k6.peranti_baik_nota = post.get('peranti_baik_nota', '').strip()
        k6.perlu_tambah_peranti = yesno('perlu_tambah_peranti')
        k6.perlu_tambah_nota = post.get('perlu_tambah_nota', '').strip()

        if post.get('delete_wishlist_fail') == '1':
            if k6.wishlist_fail:
                k6.wishlist_fail.delete(save=False)
        if 'wishlist_fail' in files:
            if k6.wishlist_fail:
                k6.wishlist_fail.delete(save=False)
            k6.wishlist_fail = files['wishlist_fail']


# ─────────────────────────────────────────────────────────────────
# FORM RINGKAS – Soalan terpilih Q1,2,8,13,14,19,22,23,24,25,26,27,29,29a,32,34,40,44,45
# ─────────────────────────────────────────────────────────────────
@login_required
def tambah_fasiliti_ringkas(request):
    """Borang ringkas lama telah digantikan dengan borang Latar Belakang."""
    return redirect('home:tambah_fasiliti')

@login_required
def edit_fasiliti_ringkas(request, pk):
    """Borang ringkas lama telah digantikan: edit melalui halaman Pilih Modul."""
    return redirect('home:edit_fasiliti', pk=pk)

def _save_fasiliti_ringkas(request, fp):
    """Internal: save borang ringkas POST data."""
    post = request.POST

    def yesno(key):
        val = post.get(key)
        if val == '1': return True
        if val == '0': return False
        return None

    def intval(key):
        try: return int(post.get(key, ''))
        except (ValueError, TypeError): return None

    # ── Cluster 0: Maklumat Asas ──
    if fp and fp.maklumat_asas:
        ma = fp.maklumat_asas
    else:
        ma = MaklumatAsas()
    ma.nama_fasiliti  = post.get('nama_fasiliti', '').strip()
    ma.jenis_fasiliti = post.get('jenis_fasiliti', '')
    ma.negeri         = post.get('negeri', '')
    ma.daerah         = post.get('daerah', '').strip()
    # ma.wilayah ditetapkan automatik daripada negeri dalam MaklumatAsas.save()
    ma.zon            = post.get('zon', '').strip()
    ma.parlimen       = post.get('parlimen', '').strip()
    ma.alamat         = post.get('alamat', '').strip()
    ma.poskod         = post.get('poskod', '').strip()
    _koord = post.get('koordinat', '').strip()
    if _koord and ',' in _koord:
        _parts = _koord.split(',', 1)
        try: ma.latitud  = float(_parts[0].strip())
        except ValueError: pass
        try: ma.longitud = float(_parts[1].strip())
        except ValueError: pass
    elif not _koord:
        ma.latitud  = None
        ma.longitud = None
    if not ma.nama_fasiliti:
        messages.error(request, 'Nama fasiliti tidak boleh kosong.')
        return redirect(request.path)
    ma.save()

    # ── Cluster 1: Kejuruteraan ──
    k1 = (fp.k_kejuruteraan if fp and fp.k_kejuruteraan else None) or KlusterKejuruteraan()
    k1.kod_fasiliti          = post.get('kod_fasiliti', '').strip()
    k1.parlimen              = post.get('parlimen', '').strip()
    k1.tahun_dibina          = intval('tahun_dibina')
    k1.jenis_hospital_klinik = post.get('jenis_hospital_klinik', '').strip()
    k1.ukuran_tanah          = post.get('ukuran_tanah', '').strip()
    k1.siling_okay           = yesno('siling_okay')
    k1.save()

    # ── Cluster 3: Perkhidmatan ──
    k3 = (fp.k_perkhidmatan if fp and fp.k_perkhidmatan else None) or KlusterPerkhidmatan()
    k3.ada_ruang_rehat  = yesno('ada_ruang_rehat')
    k3.keperluan_oksigen = post.get('keperluan_oksigen', '').strip()
    k3.wad_diasingkan   = yesno('wad_diasingkan')
    k3.save()

    # ── Cluster 4: Aset ──
    k4 = (fp.k_aset if fp and fp.k_aset else None) or KlusterAset()
    k4.aset_perlu_diganti   = post.get('aset_perlu_diganti', '').strip()
    k4.aset_tidak_ikut_spec = post.get('aset_tidak_ikut_spec', '').strip()
    k4.save()

    # ── Cluster 5: Fasiliti ──
    k5 = (fp.k_fasiliti if fp and fp.k_fasiliti else None) or KlusterFasiliti()
    k5.keadaan_perabot       = post.get('keadaan_perabot', '').strip()
    k5.ada_quarters          = yesno('ada_quarters')
    k5.quarters_mencukupi    = yesno('quarters_mencukupi')
    k5.ada_isu_parking       = yesno('ada_isu_parking')
    k5.masalah_aircond       = yesno('masalah_aircond')
    k5.ruang_kerja_mencukupi = yesno('ruang_kerja_mencukupi')
    k5.ada_pantry            = yesno('ada_pantry')
    k5.ada_kantin            = yesno('ada_kantin')
    k5.ada_security          = yesno('ada_security')
    k5.save()

    # ── Cluster 6: Perancangan ──
    k6 = (fp.k_perancangan if fp and fp.k_perancangan else None) or KlusterPerancangan()
    k6.fasiliti_diperlukan = post.get('fasiliti_diperlukan', '').strip()
    k6.save()

    # ── Save / update FacilityProfile ──
    if fp is None:
        fp = FacilityProfile(submitted_by=request.user, status='draf')
    fp.maklumat_asas    = ma
    fp.k_kejuruteraan   = k1
    fp.k_perkhidmatan   = k3
    fp.k_aset           = k4
    fp.k_fasiliti       = k5
    fp.k_perancangan    = k6
    fp.save()

    messages.success(request, f'Profil "{ma.nama_fasiliti}" berjaya disimpan.')
    return redirect('home:senarai_fasiliti')


# ══════════════════════════════════════════════════════════════════
# SUMBER MANUSIA (borang ringkas SM)
# ══════════════════════════════════════════════════════════════════

@login_required
def tambah_sumber_manusia(request):
    """Borang Sumber Manusia: soalan 3,16,21,36,37,38,39,42,47."""
    if request.method == 'POST':
        return _save_sumber_manusia(request, fp=None)
    return render(request, 'home/form_sumber_manusia.html', {'mode': 'tambah'})


@login_required
def edit_sumber_manusia(request, pk):
    """Edit borang Sumber Manusia untuk FacilityProfile sedia ada."""
    fp = get_object_or_404(FacilityProfile, pk=pk)
    if request.method == 'POST':
        return _save_sumber_manusia(request, fp=fp)

    ctx = {'mode': 'edit', 'fp': fp}
    if fp.maklumat_asas:
        ctx.update({
            'nama_fasiliti':  fp.maklumat_asas.nama_fasiliti,
            'jenis_fasiliti': fp.maklumat_asas.jenis_fasiliti,
            'negeri':         fp.maklumat_asas.negeri,
            'daerah':         fp.maklumat_asas.daerah,
        })
    if fp.k_sumber_manusia:
        sm = fp.k_sumber_manusia
        ctx.update({
            'kakitangan_tetap':           sm.kakitangan_tetap,
            'kakitangan_kontrak':         sm.kakitangan_kontrak,
            'kakitangan_mystep':          sm.kakitangan_mystep,
            'ada_kakitangan_pinjaman':    sm.ada_kakitangan_pinjaman,
            'bilangan_shift':             sm.bilangan_shift,
            'ada_ot_allowance':           sm.ada_ot_allowance,
            'cara_minta_cuti':            sm.cara_minta_cuti,
            'isu_penempatan':             sm.isu_penempatan,
            'bilangan_staff_non_medical': sm.bilangan_staff_non_medical,
        })
    if fp.k_perkhidmatan:
        ctx['siapa_manage'] = fp.k_perkhidmatan.siapa_manage
    return render(request, 'home/form_sumber_manusia.html', ctx)


def _save_sumber_manusia(request, fp):
    """Internal: save borang Sumber Manusia POST data."""
    post = request.POST

    def yesno(key):
        val = post.get(key)
        if val == '1': return True
        if val == '0': return False
        return None

    def intval(key):
        try: return int(post.get(key, ''))
        except (ValueError, TypeError): return None

    # ── Cluster 0: Maklumat Asas ──
    if fp and fp.maklumat_asas:
        ma = fp.maklumat_asas
    else:
        ma = MaklumatAsas()
    ma.nama_fasiliti  = post.get('nama_fasiliti', '').strip()
    ma.jenis_fasiliti = post.get('jenis_fasiliti', '')
    ma.negeri         = post.get('negeri', '')
    ma.daerah         = post.get('daerah', '').strip()
    if not ma.nama_fasiliti:
        messages.error(request, 'Nama fasiliti tidak boleh kosong.')
        return redirect(request.path)
    ma.save()

    # ── Cluster 2: Sumber Manusia ──
    sm = (fp.k_sumber_manusia if fp and fp.k_sumber_manusia else None) or KlusterSumberManusia()
    sm.kakitangan_tetap           = intval('kakitangan_tetap')
    sm.kakitangan_kontrak         = intval('kakitangan_kontrak')
    sm.kakitangan_mystep          = intval('kakitangan_mystep')
    sm.ada_kakitangan_pinjaman    = yesno('ada_kakitangan_pinjaman')
    sm.bilangan_shift             = intval('bilangan_shift')
    sm.ada_ot_allowance           = yesno('ada_ot_allowance')
    sm.cara_minta_cuti            = post.get('cara_minta_cuti', '').strip()
    sm.isu_penempatan             = post.get('isu_penempatan', '').strip()
    sm.bilangan_staff_non_medical = intval('bilangan_staff_non_medical')
    sm.save()

    # ── Cluster 3: Perkhidmatan (Q37 – siapa_manage) ──
    k3 = (fp.k_perkhidmatan if fp and fp.k_perkhidmatan else None) or KlusterPerkhidmatan()
    k3.siapa_manage = post.get('siapa_manage', '').strip()
    k3.save()

    # ── Save / update FacilityProfile ──
    if fp is None:
        fp = FacilityProfile(submitted_by=request.user, status='draf')
    fp.maklumat_asas   = ma
    fp.k_sumber_manusia = sm
    fp.k_perkhidmatan  = k3
    fp.save()

    messages.success(request, f'Data Sumber Manusia "{ma.nama_fasiliti}" berjaya disimpan.')
    return redirect('home:senarai_fasiliti')


# ══════════════════════════════════════════════════════════════════
#  BORANG ASET  (KlusterAset – Q11, Q12, Q15, Q24, Q25, Q31)
# ══════════════════════════════════════════════════════════════════

@login_required
def edit_aset(request, pk):
    fp = get_object_or_404(FacilityProfile, pk=pk)
    if request.method == 'POST':
        return _save_aset(request, fp=fp)
    ctx = {'mode': 'edit', 'fp': fp}
    if fp.maklumat_asas:
        ctx.update({'nama_fasiliti': fp.maklumat_asas.nama_fasiliti,
                    'jenis_fasiliti': fp.maklumat_asas.jenis_fasiliti,
                    'negeri': fp.maklumat_asas.negeri,
                    'daerah': fp.maklumat_asas.daerah})
    if fp.k_aset:
        a = fp.k_aset
        ctx.update({'disposable_mencukupi': a.disposable_mencukupi,
                    'keadaan_aset': a.keadaan_aset,
                    'ada_ambulans': a.ada_ambulans,
                    'keadaan_ambulans': a.keadaan_ambulans,
                    'aset_perlu_diganti': a.aset_perlu_diganti,
                    'aset_tidak_ikut_spec': a.aset_tidak_ikut_spec,
                    'umur_komputer': a.umur_komputer})
    if fp.k_perkhidmatan:
        ctx.update({'ada_hemodialisis': fp.k_perkhidmatan.ada_hemodialisis,
                    'unit_hemodialisis': fp.k_perkhidmatan.unit_hemodialisis,
                    'ada_emr': fp.k_perkhidmatan.ada_emr})
    return render(request, 'home/form_aset.html', ctx)


def _save_aset(request, fp):
    post = request.POST
    def yesno(k):
        v = post.get(k)
        return True if v == '1' else (False if v == '0' else None)
    def intval(k):
        try: return int(post.get(k, ''))
        except: return None

    # Maklumat Asas
    ma = (fp.maklumat_asas if fp and fp.maklumat_asas else None) or MaklumatAsas()
    ma.nama_fasiliti  = post.get('nama_fasiliti', '').strip()
    ma.jenis_fasiliti = post.get('jenis_fasiliti', '')
    ma.negeri         = post.get('negeri', '')
    ma.daerah         = post.get('daerah', '').strip()
    if not ma.nama_fasiliti:
        messages.error(request, 'Nama fasiliti tidak boleh kosong.')
        return redirect(request.path)
    ma.save()

    # KlusterAset
    a = (fp.k_aset if fp and fp.k_aset else None) or KlusterAset()
    a.disposable_mencukupi = yesno('disposable_mencukupi')
    a.keadaan_aset         = post.get('keadaan_aset', '').strip()
    a.ada_ambulans         = yesno('ada_ambulans')
    a.keadaan_ambulans     = post.get('keadaan_ambulans', '').strip()
    a.aset_perlu_diganti   = post.get('aset_perlu_diganti', '').strip()
    a.aset_tidak_ikut_spec = post.get('aset_tidak_ikut_spec', '').strip()
    a.umur_komputer        = post.get('umur_komputer', '').strip()
    a.save()

    # KlusterPerkhidmatan (hemodialisis + EMR)
    k3 = (fp.k_perkhidmatan if fp and fp.k_perkhidmatan else None) or KlusterPerkhidmatan()
    k3.ada_hemodialisis  = yesno('ada_hemodialisis')
    k3.unit_hemodialisis = intval('unit_hemodialisis')
    k3.ada_emr           = yesno('ada_emr')
    k3.save()

    if fp is None:
        fp = FacilityProfile(submitted_by=request.user, status='draf')
    fp.maklumat_asas = ma
    fp.k_aset        = a
    fp.k_perkhidmatan = k3
    fp.save()
    messages.success(request, f'Data Aset "{ma.nama_fasiliti}" berjaya disimpan.')
    return redirect('home:senarai_fasiliti')


# ══════════════════════════════════════════════════════════════════
#  BORANG SERVIS  (KlusterPerkhidmatan Servis – Q4,6,7,15,18,33,35,43,46)
# ══════════════════════════════════════════════════════════════════

@login_required
def edit_servis(request, pk):
    fp = get_object_or_404(FacilityProfile, pk=pk)
    if request.method == 'POST':
        return _save_servis(request, fp=fp)
    ctx = {'mode': 'edit', 'fp': fp, 'svc_choices': SVC_CHOICES, 'dis_choices': DIS_CHOICES}
    if fp.maklumat_asas:
        ctx.update({'nama_fasiliti': fp.maklumat_asas.nama_fasiliti,
                    'jenis_fasiliti': fp.maklumat_asas.jenis_fasiliti,
                    'negeri': fp.maklumat_asas.negeri,
                    'daerah': fp.maklumat_asas.daerah})
    if fp.k_perkhidmatan:
        p = fp.k_perkhidmatan
        ctx.update({'jenis_perkhidmatan': p.jenis_perkhidmatan,
                    'jenis_penyakit_kerap': p.jenis_penyakit_kerap,
                    'boleh_selesaikan_kes': p.boleh_selesaikan_kes,
                    'rujukan_ke': p.rujukan_ke,
                    'kualiti_makanan': p.kualiti_makanan,
                    'masa_tunggu': p.masa_tunggu})
    if fp.k_aset:
        ctx.update({'ada_ambulans': fp.k_aset.ada_ambulans,
                    'keadaan_ambulans': fp.k_aset.keadaan_ambulans})
    if fp.k_fasiliti:
        ctx['ada_bilik_mayat'] = fp.k_fasiliti.ada_bilik_mayat
    if fp.k_perancangan:
        ctx['perkhidmatan_baru'] = fp.k_perancangan.perkhidmatan_baru
    if fp.k_sumber_manusia:
        ctx['waktu_beroperasi'] = fp.k_sumber_manusia.waktu_beroperasi
    return render(request, 'home/form_servis.html', ctx)


def _save_servis(request, fp):
    post = request.POST
    def yesno(k):
        v = post.get(k)
        return True if v == '1' else (False if v == '0' else None)

    ma = (fp.maklumat_asas if fp and fp.maklumat_asas else None) or MaklumatAsas()
    ma.nama_fasiliti  = post.get('nama_fasiliti', '').strip()
    ma.jenis_fasiliti = post.get('jenis_fasiliti', '')
    ma.negeri         = post.get('negeri', '')
    ma.daerah         = post.get('daerah', '').strip()
    if not ma.nama_fasiliti:
        messages.error(request, 'Nama fasiliti tidak boleh kosong.')
        return redirect(request.path)
    ma.save()

    k3 = (fp.k_perkhidmatan if fp and fp.k_perkhidmatan else None) or KlusterPerkhidmatan()
    k3.jenis_perkhidmatan   = post.get('jenis_perkhidmatan', '').strip()
    k3.jenis_penyakit_kerap = post.get('jenis_penyakit_kerap', '').strip()
    k3.boleh_selesaikan_kes = yesno('boleh_selesaikan_kes')
    k3.rujukan_ke           = post.get('rujukan_ke', '').strip()
    k3.kualiti_makanan      = post.get('kualiti_makanan', '').strip()
    k3.masa_tunggu          = post.get('masa_tunggu', '').strip()
    k3.save()

    a = (fp.k_aset if fp and fp.k_aset else None) or KlusterAset()
    a.ada_ambulans     = yesno('ada_ambulans')
    a.keadaan_ambulans = post.get('keadaan_ambulans', '').strip()
    a.save()

    kf = (fp.k_fasiliti if fp and fp.k_fasiliti else None) or KlusterFasiliti()
    kf.ada_bilik_mayat = yesno('ada_bilik_mayat')
    kf.save()

    kp = (fp.k_perancangan if fp and fp.k_perancangan else None) or KlusterPerancangan()
    kp.perkhidmatan_baru = post.get('perkhidmatan_baru', '').strip()
    kp.save()

    sm = (fp.k_sumber_manusia if fp and fp.k_sumber_manusia else None) or KlusterSumberManusia()
    sm.waktu_beroperasi = post.get('waktu_beroperasi', '').strip()
    sm.save()

    if fp is None:
        fp = FacilityProfile(submitted_by=request.user, status='draf')
    fp.maklumat_asas  = ma
    fp.k_perkhidmatan = k3
    fp.k_aset         = a
    fp.k_fasiliti     = kf
    fp.k_perancangan  = kp
    fp.k_sumber_manusia = sm
    fp.save()
    messages.success(request, f'Data Servis "{ma.nama_fasiliti}" berjaya disimpan.')
    return redirect('home:senarai_fasiliti')


# ══════════════════════════════════════════════════════════════════
#  BORANG UBAT  (Q10, Q11, Q20)
# ══════════════════════════════════════════════════════════════════

@login_required
def edit_ubat(request, pk):
    fp = get_object_or_404(FacilityProfile, pk=pk)
    if request.method == 'POST':
        return _save_ubat(request, fp=fp)
    ctx = {'mode': 'edit', 'fp': fp}
    if fp.maklumat_asas:
        ctx.update({'nama_fasiliti': fp.maklumat_asas.nama_fasiliti,
                    'jenis_fasiliti': fp.maklumat_asas.jenis_fasiliti,
                    'negeri': fp.maklumat_asas.negeri,
                    'daerah': fp.maklumat_asas.daerah})
    if fp.k_perkhidmatan:
        ctx['bekalan_ubat_mencukupi'] = fp.k_perkhidmatan.bekalan_ubat_mencukupi
    if fp.k_aset:
        ctx['disposable_mencukupi'] = fp.k_aset.disposable_mencukupi
    return render(request, 'home/form_ubat.html', ctx)


def _save_ubat(request, fp):
    post = request.POST
    def yesno(k):
        v = post.get(k)
        return True if v == '1' else (False if v == '0' else None)

    ma = (fp.maklumat_asas if fp and fp.maklumat_asas else None) or MaklumatAsas()
    ma.nama_fasiliti  = post.get('nama_fasiliti', '').strip()
    ma.jenis_fasiliti = post.get('jenis_fasiliti', '')
    ma.negeri         = post.get('negeri', '')
    ma.daerah         = post.get('daerah', '').strip()
    if not ma.nama_fasiliti:
        messages.error(request, 'Nama fasiliti tidak boleh kosong.')
        return redirect(request.path)
    ma.save()

    k3 = (fp.k_perkhidmatan if fp and fp.k_perkhidmatan else None) or KlusterPerkhidmatan()
    k3.bekalan_ubat_mencukupi = yesno('bekalan_ubat_mencukupi')
    k3.save()

    a = (fp.k_aset if fp and fp.k_aset else None) or KlusterAset()
    a.disposable_mencukupi = yesno('disposable_mencukupi')
    a.save()

    if fp is None:
        fp = FacilityProfile(submitted_by=request.user, status='draf')
    fp.maklumat_asas  = ma
    fp.k_perkhidmatan = k3
    fp.k_aset         = a
    fp.save()
    messages.success(request, f'Data Ubat "{ma.nama_fasiliti}" berjaya disimpan.')
    return redirect('home:senarai_fasiliti')


# ══════════════════════════════════════════════════════════════════
#  BORANG PESAKIT  (Q48, Q48a)
# ══════════════════════════════════════════════════════════════════

@login_required
def edit_pesakit(request, pk):
    fp = get_object_or_404(FacilityProfile, pk=pk)
    if request.method == 'POST':
        return _save_pesakit(request, fp=fp)
    ctx = {'mode': 'edit', 'fp': fp}
    if fp.maklumat_asas:
        ctx.update({'nama_fasiliti': fp.maklumat_asas.nama_fasiliti,
                    'jenis_fasiliti': fp.maklumat_asas.jenis_fasiliti,
                    'negeri': fp.maklumat_asas.negeri,
                    'daerah': fp.maklumat_asas.daerah})
    if fp.k_perkhidmatan:
        ctx.update({'ada_osca': fp.k_perkhidmatan.ada_osca,
                    'bilangan_osca': fp.k_perkhidmatan.bilangan_osca})
    return render(request, 'home/form_pesakit.html', ctx)


def _save_pesakit(request, fp):
    post = request.POST
    def yesno(k):
        v = post.get(k)
        return True if v == '1' else (False if v == '0' else None)
    def intval(k):
        try: return int(post.get(k, ''))
        except: return None

    ma = (fp.maklumat_asas if fp and fp.maklumat_asas else None) or MaklumatAsas()
    ma.nama_fasiliti  = post.get('nama_fasiliti', '').strip()
    ma.jenis_fasiliti = post.get('jenis_fasiliti', '')
    ma.negeri         = post.get('negeri', '')
    ma.daerah         = post.get('daerah', '').strip()
    if not ma.nama_fasiliti:
        messages.error(request, 'Nama fasiliti tidak boleh kosong.')
        return redirect(request.path)
    ma.save()

    k3 = (fp.k_perkhidmatan if fp and fp.k_perkhidmatan else None) or KlusterPerkhidmatan()
    k3.ada_osca      = yesno('ada_osca')
    k3.bilangan_osca = intval('bilangan_osca')
    k3.save()

    if fp is None:
        fp = FacilityProfile(submitted_by=request.user, status='draf')
    fp.maklumat_asas  = ma
    fp.k_perkhidmatan = k3
    fp.save()
    messages.success(request, f'Data Pesakit "{ma.nama_fasiliti}" berjaya disimpan.')
    return redirect('home:senarai_fasiliti')

@login_required
@csrf_exempt
def kemaskini_status_lawatan(request, pk):
    """API khas untuk Admin menyimpan status lawatan dari pop-up peta"""
    if not is_admin(request.user):
        return JsonResponse({'status': 'error', 'message': 'Tiada kebenaran'}, status=403)
        
    if request.method == 'POST':
        fp = get_object_or_404(FacilityProfile, pk=pk)
        
        fp.status_lawatan = request.POST.get('status_lawatan', 'merah')
        fp.nama_program_lawatan = request.POST.get('nama_program', '').strip()
        fp.catatan_lawatan = request.POST.get('catatan', '').strip()
        
        tarikh_raw = request.POST.get('tarikh_lawatan', '').strip()
        fp.tarikh_lawatan = tarikh_raw if tarikh_raw else None
        
        fp.save(update_fields=['status_lawatan', 'nama_program_lawatan', 'tarikh_lawatan', 'catatan_lawatan'])
        return JsonResponse({'status': 'success'})
    return JsonResponse({'status': 'error'}, status=400)

# ══════════════════════════════════════════════════════════════════
# MODUL 1: LATAR BELAKANG
# ══════════════════════════════════════════════════════════════════
def _isi_maklumat_asas(ma, post):
    """Salin medan Bahagian 1 (Latar Belakang) dari borang ke MaklumatAsas (belum disimpan)."""
    # 1.1 Maklumat Responden
    ma.nama_responden = post.get('nama_responden', '').strip()
    ma.jawatan_responden = post.get('jawatan_responden', '').strip()
    ma.no_telefon_responden = post.get('no_telefon_responden', '').strip()
    ma.emel_responden = post.get('emel_responden', '').strip()
    # 1.2 Maklumat Fasiliti & Lokasi
    ma.nama_fasiliti = post.get('nama_fasiliti', '').strip()
    ma.kod_fasiliti = post.get('kod_fasiliti', '').strip()
    ma.kategori_fasiliti = post.get('kategori_fasiliti', '').strip()
    ma.jenis_fasiliti = post.get('jenis_fasiliti', '')
    ma.alamat = post.get('alamat', '').strip()
    ma.poskod = post.get('poskod', '').strip()
    ma.daerah = post.get('daerah', '').strip()
    ma.negeri = post.get('negeri', '')          # wilayah ditetapkan automatik dalam MaklumatAsas.save()
    ma.ketua_fasiliti = post.get('ketua_fasiliti', '').strip()
    try: ma.latitud = float(post.get('latitud', ''))
    except ValueError: pass
    try: ma.longitud = float(post.get('longitud', ''))
    except ValueError: pass


@login_required
def edit_latar_belakang(request, pk):
    fp = get_object_or_404(FacilityProfile, pk=pk)
    
    if request.method == 'POST':
        ma = fp.maklumat_asas or MaklumatAsas()
        _isi_maklumat_asas(ma, request.POST)

        if not ma.nama_fasiliti:
            messages.error(request, 'Nama fasiliti wajib diisi.')
            return redirect(request.path)
            
        ma.save()
        fp.maklumat_asas = ma
        fp.save()
        
        messages.success(request, 'Modul 1: Latar Belakang berjaya dikemaskini.')
        return redirect('home:pilih_modul', pk=fp.pk)

    return render(request, 'home/form_latar_belakang.html', {'mode': 'edit', 'fp': fp})


# ══════════════════════════════════════════════════════════════════
# TEMPLAT DOKUMEN (butang "Muat Turun Templat")
# ══════════════════════════════════════════════════════════════════
def _fail_wujud(fail):
    """True jika FileField ada nilai DAN fail itu benar-benar wujud dalam storan."""
    if not fail or not fail.name:
        return False
    try:
        return fail.storage.exists(fail.name)
    except Exception:
        return False


def _cari_templat(tajuk):
    """
    Templat terkini bagi sesuatu jenis, hanya jika failnya wujud dalam storan.
    Pulangkan None jika tiada, supaya borang papar "Templat belum dimuat naik"
    dan bukan butang yang membawa kepada ralat 404.
    """
    templat = TemplatDokumen.objects.filter(tajuk=tajuk).order_by('-dikemaskini_pada', '-pk').first()
    return templat if templat and _fail_wujud(templat.fail_templat) else None


@login_required
def muat_turun_templat(request, pk):
    """Muat turun fail templat dengan nama fail yang kemas (contoh: Templat - Senarai Aset Alih.xlsx)."""
    templat = get_object_or_404(TemplatDokumen, pk=pk)
    if not _fail_wujud(templat.fail_templat):
        return HttpResponse(
            '<div style="font-family:sans-serif;max-width:520px;margin:60px auto;text-align:center">'
            '<h2>Templat tidak dijumpai</h2>'
            '<p>Fail templat ini tiada dalam storan. Sila minta pentadbir memuat naik semula templat.</p>'
            '<p><a href="javascript:history.back()">&larr; Kembali</a></p></div>',
            status=404,
        )
    sambungan = os.path.splitext(templat.fail_templat.name)[1]
    nama = re.sub(r'[\\/:*?"<>|]+', ' ', f'Templat - {templat}').strip()
    return FileResponse(templat.fail_templat.open('rb'), as_attachment=True, filename=f'{nama}{sambungan}')


# Di mana setiap jenis templat dipaparkan sebagai butang "Muat Turun Templat"
KEGUNAAN_TEMPLAT = {
    'Aset Alih': 'Bahagian 2 · Infrastruktur — 2.4 (i)',
    'Aset Tak Alih': 'Bahagian 2 · Infrastruktur — 2.4 (ii)',
    'Pekerja Keselamatan': 'Bahagian 2 · Infrastruktur — 2.6 (iii)',
    'Peralatan Perubatan': 'Bahagian 3 · Aset Perubatan — 3.1 (i)',
    'Aset Tidak Spec': 'Bahagian 3 · Aset Perubatan — 3.1 (ii)',
    'Kakitangan': 'Bahagian 4 · Sumber Manusia — 4.1 (iv)',
    'Program': 'Bahagian 5 · Perkhidmatan — 5.1 (iii)',
    'Penyakit': 'Bahagian 5 · Perkhidmatan — 5.1 (iv)',
    'Fasiliti Terdekat': 'Bahagian 5 · Perkhidmatan — 5.2 (viii)',
    'Peranti Digital': 'Bahagian 7 · Sistem Digital — 7.1 (v)',
}
SAMBUNGAN_TEMPLAT = ('.xlsx', '.xls', '.csv', '.pdf', '.docx', '.doc')
SAIZ_MAKS_TEMPLAT = 10 * 1024 * 1024  # 10 MB


def _semak_fail_templat(fail):
    """Mesej ralat jika fail templat tidak sah, atau None jika sah."""
    if not fail:
        return 'Sila pilih fail templat untuk dimuat naik.'
    sambungan = os.path.splitext(fail.name)[1].lower()
    if sambungan not in SAMBUNGAN_TEMPLAT:
        return (f'Jenis fail "{sambungan or "tiada sambungan"}" tidak dibenarkan. '
                'Hanya Excel (.xlsx, .xls), CSV, PDF atau Word (.docx, .doc).')
    if fail.size > SAIZ_MAKS_TEMPLAT:
        return 'Saiz fail melebihi had 10 MB.'
    return None


def _fail_lama_templat(templat):
    """Fail lama yang boleh dipadam dari storan: hanya jika tiada rekod templat lain yang berkongsi fail yang sama."""
    nama = templat.fail_templat.name if templat.pk and templat.fail_templat else ''
    if not nama or TemplatDokumen.objects.filter(fail_templat=nama).exclude(pk=templat.pk).exists():
        return []
    return [(templat.fail_templat.storage, nama)]


@login_required
def urus_templat(request):
    """
    Halaman Urus Templat (Admin & Superadmin sahaja): muat naik, ganti, muat turun dan padam
    templat yang dipaparkan sebagai butang "Muat Turun Templat" dalam borang modul.
    Borang sentiasa mengambil rekod TERKINI bagi setiap jenis (lihat _cari_templat), jadi
    "Ganti" mengemas kini rekod terkini itu dan fail lamanya dipadam dari storan.
    """
    peranan = peranan_pengguna(request.user)
    if peranan not in ('superuser', 'admin'):
        if peranan == 'tm':
            return redirect('home:peta_tm')
        messages.error(request, 'Akses ditolak. Halaman Urus Templat untuk Admin dan Superadmin sahaja.')
        return redirect('home:bahagian')

    if request.method == 'POST':
        tindakan = request.POST.get('tindakan')

        pk = request.POST.get('pk') or ''
        if pk and not (pk.isascii() and pk.isdigit()):
            messages.error(request, 'Rekod templat tidak sah.')
            return redirect('home:urus_templat')

        if tindakan == 'padam':
            templat = get_object_or_404(TemplatDokumen, pk=pk or 0)
            label = str(templat)
            fail_lama = _fail_lama_templat(templat)
            templat.delete()
            padam_fail_lama(fail_lama)
            messages.success(request, f'Templat "{label}" telah dipadam.')
            return redirect('home:urus_templat')

        if tindakan == 'muat_naik':
            fail = request.FILES.get('fail_templat')
            nama_custom = (request.POST.get('nama_custom') or '').strip()[:100]
            if pk:
                # Ganti fail bagi rekod yang dipilih
                templat = get_object_or_404(TemplatDokumen, pk=pk)
            else:
                tajuk = request.POST.get('tajuk', '')
                if tajuk not in dict(TemplatDokumen.TAJUK_PILIHAN):
                    messages.error(request, 'Jenis templat tidak sah.')
                    return redirect('home:urus_templat')
                if tajuk == 'Lain-lain':
                    if not nama_custom:
                        messages.error(request, 'Sila isi nama templat untuk jenis Lain-lain.')
                        return redirect('home:urus_templat')
                    templat = TemplatDokumen(tajuk=tajuk)
                else:
                    # Jenis tetap: satu templat aktif sahaja - kemas kini rekod terkini jika ada
                    templat = (TemplatDokumen.objects.filter(tajuk=tajuk)
                               .order_by('-dikemaskini_pada', '-pk').first()) or TemplatDokumen(tajuk=tajuk)

            ralat = _semak_fail_templat(fail)
            if ralat:
                messages.error(request, ralat)
                return redirect('home:urus_templat')

            fail_lama = _fail_lama_templat(templat)
            if templat.tajuk == 'Lain-lain' and nama_custom:
                templat.nama_custom = nama_custom
            templat.fail_templat = fail
            templat.dimuatnaik_oleh = request.user
            try:
                templat.save()
            except Exception as e:
                traceback.print_exc()
                messages.error(request, f'Gagal memuat naik templat ({type(e).__name__}). Sila cuba lagi.')
                return redirect('home:urus_templat')
            padam_fail_lama(fail_lama)
            messages.success(request, f'Templat "{templat}" berjaya dimuat naik.')
            return redirect('home:urus_templat')

        messages.error(request, 'Tindakan tidak sah.')
        return redirect('home:urus_templat')

    def butiran(t):
        return {
            'templat': t,
            'ada_fail': _fail_wujud(t.fail_templat),
            'nama_fail': os.path.basename(t.fail_templat.name) if t.fail_templat else '',
        }

    # Susunan sama seperti _cari_templat: rekod terkini dahulu
    semua = list(TemplatDokumen.objects.select_related('dimuatnaik_oleh').order_by('-dikemaskini_pada', '-pk'))
    baris_tetap, pendua = [], []
    for kod, label in TemplatDokumen.TAJUK_PILIHAN:
        if kod == 'Lain-lain':
            continue
        rekod = [t for t in semua if t.tajuk == kod]
        baris = butiran(rekod[0]) if rekod else {'templat': None, 'ada_fail': False, 'nama_fail': ''}
        baris.update({'kod': kod, 'label': label, 'kegunaan': KEGUNAAN_TEMPLAT.get(kod, '')})
        baris_tetap.append(baris)
        pendua.extend(butiran(t) for t in rekod[1:])
    lain_lain = [butiran(t) for t in semua if t.tajuk == 'Lain-lain']

    return render(request, 'home/urus_templat.html', {
        'baris_tetap': baris_tetap,
        'lain_lain': lain_lain,
        'pendua': pendua,
        'jumlah_sedia': sum(1 for b in baris_tetap if b['ada_fail']),
        'jumlah_jenis': len(baris_tetap),
        'sambungan_dibenarkan': ','.join(SAMBUNGAN_TEMPLAT),
        'saiz_maks_mb': SAIZ_MAKS_TEMPLAT // (1024 * 1024),
        'guna_r2': getattr(settings, 'GUNA_R2', False),
    })


@login_required
@xframe_options_sameorigin  # boleh dipaparkan dalam tetingkap pratonton (iframe) laman ini sendiri
def fail_profil(request, pk, kluster, medan):
    """
    Buka fail yang dimuat naik dalam profil fasiliti (semua peranan yang log masuk, termasuk Top Management).
    Tanpa parameter: fail dibuka dalam pelayar (PDF/imej). Dengan ?muat_turun=1: fail dimuat turun.
    """
    fp = get_object_or_404(FacilityProfile, pk=pk)
    if not medan_fail_sah(kluster, medan):
        raise Http404('Medan fail tidak sah')
    kluster_obj = getattr(fp, kluster, None)
    f = getattr(kluster_obj, medan, None) if kluster_obj else None
    if not _fail_wujud(f):
        return HttpResponse(
            '<div style="font-family:sans-serif;max-width:520px;margin:60px auto;text-align:center">'
            '<h2>Fail tidak dijumpai</h2>'
            '<p>Fail ini tiada lagi dalam storan (mungkin dimuat naik sebelum storan kekal diaktifkan). '
            'Sila muat naik semula fail tersebut melalui borang modul.</p>'
            '<p><a href="javascript:history.back()">&larr; Kembali</a></p></div>',
            status=404,
        )
    nama = re.sub(r'[^\w.\- ]+', '_', os.path.basename(f.name))
    muat_turun = request.GET.get('muat_turun') == '1'
    if getattr(settings, 'GUNA_R2', False):
        # Pautan R2 bertandatangan (sah 1 jam) - fail dihantar terus dari R2, bukan melalui Render
        if muat_turun:
            parameter = {'ResponseContentDisposition': f'attachment; filename="{nama}"'}
        else:
            # 'inline' + jenis kandungan betul supaya PDF/imej dipaparkan (bukan dimuat turun) dalam pratonton
            parameter = {'ResponseContentDisposition': f'inline; filename="{nama}"'}
            jenis_mime = mimetypes.guess_type(nama)[0]
            if jenis_mime:
                parameter['ResponseContentType'] = jenis_mime
        return redirect(f.storage.url(f.name, parameters=parameter))
    return FileResponse(f.open('rb'), as_attachment=muat_turun, filename=nama)


@login_required
def pratonton_fail_profil(request, pk, kluster, medan):
    """
    JSON untuk tetingkap pratonton fail (semua peranan yang log masuk, termasuk Top Management).
    PDF/imej: pelayar paparkan terus dari 'url'. Excel/CSV/Word: kandungan dibaca di sini (lihat pratonton.py).
    """
    fp = get_object_or_404(FacilityProfile, pk=pk)
    if not medan_fail_sah(kluster, medan):
        raise Http404('Medan fail tidak sah')
    kluster_obj = getattr(fp, kluster, None)
    f = getattr(kluster_obj, medan, None) if kluster_obj else None
    if not _fail_wujud(f):
        return JsonResponse({'ralat': 'Fail tidak dijumpai dalam storan. Sila muat naik semula fail tersebut melalui borang modul.'}, status=404)

    url = reverse('home:fail_profil', args=[fp.pk, kluster, medan])
    nama = os.path.basename(f.name)
    data = {'nama': nama, 'url': url, 'url_muat_turun': f'{url}?muat_turun=1', 'jenis': jenis_pratonton(nama) or 'tiada'}

    if data['jenis'] == 'tiada':
        data['sebab'] = sebab_tiada_pratonton(nama)
    elif data['jenis'] in ('excel', 'csv', 'word'):
        try:
            if f.size > HAD_SAIZ_PRATONTON:
                data.update(jenis='tiada', sebab='Fail melebihi 5 MB dan terlalu besar untuk pratonton. Sila muat turun untuk membukanya.')
            else:
                with f.open('rb') as fh:
                    kandungan = fh.read(HAD_SAIZ_PRATONTON + 1)
                data.update(bina_pratonton(data['jenis'], kandungan))
        except Exception:
            traceback.print_exc()
            data.update(jenis='tiada', sebab='Kandungan fail tidak dapat dibaca untuk pratonton (mungkin rosak atau dilindungi kata laluan). Sila muat turun untuk membukanya.')
    return JsonResponse(data)


@login_required
@user_passes_test(lambda u: u.is_superuser)
def semak_storan(request):
    """
    Halaman semakan Superuser: uji tulis / baca / padam satu fail kecil dalam storan
    semasa (R2 atau folder tempatan) dan senaraikan templat yang failnya hilang.
    """
    from django.conf import settings as tetapan
    from django.core.files.base import ContentFile
    from django.core.files.storage import default_storage
    from django.utils import timezone

    keputusan = []

    def pastikan(syarat, mesej_gagal):
        if not syarat:
            raise Exception(mesej_gagal)
        return 'OK'

    def langkah(nama, fungsi):
        try:
            hasil = fungsi()
            keputusan.append((True, nama, hasil or 'OK'))
            return True
        except Exception as e:
            keputusan.append((False, nama, f'{type(e).__name__}: {e}'))
            return False

    jenis = default_storage.__class__.__name__  # LazyObject memulangkan kelas storan sebenar
    keputusan.append((True, 'Jenis storan', f'{jenis} ({"Cloudflare R2" if getattr(tetapan, "GUNA_R2", False) else "folder tempatan - fail AKAN HILANG bila redeploy"})'))

    nama_ujian = f'semakan_storan/ujian_{timezone.now():%Y%m%d_%H%M%S}.txt'
    disimpan = {}
    if langkah('Tulis fail ujian', lambda: disimpan.setdefault('nama', default_storage.save(nama_ujian, ContentFile(b'ujian ybtmk')))):
        nama = disimpan['nama']
        langkah('Fail wujud selepas ditulis', lambda: pastikan(default_storage.exists(nama), 'Fail tidak dijumpai'))
        def baca_semula():
            with default_storage.open(nama, 'rb') as f:
                return pastikan(f.read() == b'ujian ybtmk', 'Kandungan tidak sama')
        langkah('Baca semula kandungan', baca_semula)
        langkah('Jana pautan fail', lambda: default_storage.url(nama)[:80] + '...')
        langkah('Padam fail ujian', lambda: default_storage.delete(nama))

    hilang = [str(t) for t in TemplatDokumen.objects.all() if not _fail_wujud(t.fail_templat)]
    keputusan.append((not hilang, 'Templat yang failnya hilang (muat naik semula di halaman Urus Templat)',
                      ', '.join(hilang) if hilang else 'Tiada - semua templat ada'))

    baris = ''.join(
        f'<tr><td style="padding:8px">{"✅" if ok else "❌"}</td><td style="padding:8px"><b>{nama}</b></td>'
        f'<td style="padding:8px;word-break:break-all">{escape(str(hasil))}</td></tr>'
        for ok, nama, hasil in keputusan
    )
    return HttpResponse(
        '<div style="font-family:sans-serif;max-width:900px;margin:40px auto">'
        '<h2>Semakan Storan Fail</h2><table border="1" style="border-collapse:collapse;width:100%">'
        f'{baris}</table><p><a href="/superadmin/">&larr; Kembali ke panel Superadmin</a></p></div>'
    )


# ══════════════════════════════════════════════════════════════════
# PEMBANTU SIMPAN KLUSTER (digunakan oleh Modul 2 hingga 7)
# ══════════════════════════════════════════════════════════════════
def _simpan_kluster(request, fp, nama_pautan, KelasKluster, senarai_medan):
    """
    Simpan data borang ke dalam kluster fasiliti (contoh: fp.k_infrastruktur).
    Senarai medan bagi setiap kluster ada dalam home/medan_profiling.py.
    Medan yang tiada dalam borang tidak disentuh, jadi data lama tidak terpadam.
    """
    kluster = getattr(fp, nama_pautan) or KelasKluster()
    amaran, fail_lama = isi_medan_dari_borang(kluster, request, senarai_medan)

    with transaction.atomic():
        kluster.save()
        setattr(fp, nama_pautan, kluster)
        fp.save()

    # Fail lama hanya dipadam selepas rekod baharu berjaya disimpan
    padam_fail_lama(fail_lama)
    for mesej in amaran:
        messages.warning(request, mesej)
    return kluster


# ══════════════════════════════════════════════════════════════════
# MODUL 2: INFRASTRUKTUR FASILITI (Termasuk Logik JSON & Fail)
# ══════════════════════════════════════════════════════════════════
@login_required
def edit_infrastruktur(request, pk):
    fp = get_object_or_404(FacilityProfile, pk=pk)

    if request.method == 'POST':
        # Semua soalan 2.1 - 2.7, jadual "Tambah Row" dan fail (lihat MEDAN_INFRASTRUKTUR)
        _simpan_kluster(request, fp, 'k_infrastruktur', KlusterInfrastruktur, MEDAN_INFRASTRUKTUR)
        messages.success(request, 'Modul 2: Infrastruktur Fasiliti berjaya dikemaskini.')
        return redirect('home:pilih_modul', pk=fp.pk)

    templat_aset_alih = _cari_templat('Aset Alih')
    templat_aset_tak_alih = _cari_templat('Aset Tak Alih')
    templat_pekerja_keselamatan = _cari_templat('Pekerja Keselamatan')
    
    return render(request, 'home/form_infrastruktur.html', {
        'mode': 'edit', 
        'fp': fp,
        'templat_aset_alih': templat_aset_alih,
        'templat_aset_tak_alih': templat_aset_tak_alih,
        'templat_pekerja_keselamatan': templat_pekerja_keselamatan,
    })

# ══════════════════════════════════════════════════════════════════
# MODUL 3: ASET PERUBATAN
# ══════════════════════════════════════════════════════════════════
@login_required
def edit_aset_perubatan(request, pk):
    fp = get_object_or_404(FacilityProfile, pk=pk)
    
    if request.method == 'POST':
        # Soalan 3.1, jadual "Tambah Row" dan fail (lihat MEDAN_ASET_PERUBATAN)
        _simpan_kluster(request, fp, 'k_aset_perubatan', KlusterAsetPerubatan, MEDAN_ASET_PERUBATAN)
        messages.success(request, 'Modul 3: Aset Perubatan berjaya dikemaskini.')
        return redirect('home:pilih_modul', pk=fp.pk)

    return render(request, 'home/form_aset_perubatan.html', {
        'mode': 'edit',
        'fp': fp,
        'templat_peralatan': _cari_templat('Peralatan Perubatan'),
        'templat_aset_tidak_spec': _cari_templat('Aset Tidak Spec'),
    })


# ══════════════════════════════════════════════════════════════════
# MODUL 4: PENGURUSAN SUMBER MANUSIA
# ══════════════════════════════════════════════════════════════════
@login_required
def edit_pengurusan_sumber_manusia(request, pk):
    fp = get_object_or_404(FacilityProfile, pk=pk)
    
    if request.method == 'POST':
        # Soalan 4.1 - 4.2 dan fail (lihat MEDAN_SUMBER_MANUSIA)
        _simpan_kluster(request, fp, 'k_sumber_manusia', KlusterSumberManusia, MEDAN_SUMBER_MANUSIA)

        # ── SIMPAN SOALAN DINAMIK (hanya jika soalan itu ada dalam borang) ──
        soalan_aktif = SoalanTambahan.objects.filter(modul='sumber_manusia', is_aktif=True)
        for s in soalan_aktif:
            field_name = f"soalan_dyn_{s.id}"
            if s.jenis_input == 'fail':
                if field_name in request.FILES:
                    jawapan_obj, _ = JawapanSoalanTambahan.objects.get_or_create(profil_fasiliti=fp, soalan=s)
                    fail_lama = []
                    if jawapan_obj.jawapan_fail and jawapan_obj.jawapan_fail.name:
                        fail_lama.append((jawapan_obj.jawapan_fail.storage, jawapan_obj.jawapan_fail.name))
                    jawapan_obj.jawapan_fail = request.FILES[field_name]
                    jawapan_obj.save()
                    padam_fail_lama(fail_lama)
            elif field_name in request.POST:
                jawapan_obj, _ = JawapanSoalanTambahan.objects.get_or_create(profil_fasiliti=fp, soalan=s)
                jawapan_obj.jawapan_teks = request.POST.get(field_name, '').strip()
                jawapan_obj.save()

        messages.success(request, 'Modul 4: Pengurusan Sumber Manusia berjaya dikemaskini.')
        return redirect('home:pilih_modul', pk=fp.pk)

    # ── PAPARAN GET (Fetch Soalan Dinamik untuk UI) ──
    soalan_dinamik = []
    soalan_aktif = SoalanTambahan.objects.filter(modul='sumber_manusia', is_aktif=True)
    
    for s in soalan_aktif:
        j_teks, j_fail = '', None
        if fp:
            jawapan_obj = JawapanSoalanTambahan.objects.filter(profil_fasiliti=fp, soalan=s).first()
            if jawapan_obj:
                j_teks, j_fail = jawapan_obj.jawapan_teks, jawapan_obj.jawapan_fail

        soalan_dinamik.append({
            'id': s.id, 'teks_soalan': s.teks_soalan, 'jenis_input': s.jenis_input,
            'is_wajib': s.is_wajib, 'jawapan_teks': j_teks, 'jawapan_fail': j_fail,
        })

    templat_kakitangan = _cari_templat('Kakitangan')
    
    return render(request, 'home/form_pengurusan_sumber_manusia.html', {
        'mode': 'edit', 
        'fp': fp,
        'soalan_dinamik': soalan_dinamik,
        'templat_kakitangan': templat_kakitangan
    })

# ══════════════════════════════════════════════════════════════════
# MODUL 5: PENYAMPAIAN PERKHIDMATAN
# ══════════════════════════════════════════════════════════════════
@login_required
def edit_penyampaian_perkhidmatan(request, pk):
    fp = get_object_or_404(FacilityProfile, pk=pk)
    
    if request.method == 'POST':
        # Soalan 5.1 - 5.3, jadual "Tambah Row" dan fail (lihat MEDAN_PERKHIDMATAN)
        _simpan_kluster(request, fp, 'k_perkhidmatan', KlusterPerkhidmatan, MEDAN_PERKHIDMATAN)
        messages.success(request, 'Modul 5: Penyampaian Perkhidmatan berjaya dikemaskini.')
        return redirect('home:pilih_modul', pk=fp.pk)

    templat_program = _cari_templat('Program')
    templat_penyakit = _cari_templat('Penyakit')
    templat_fasiliti = _cari_templat('Fasiliti Terdekat')
    
    return render(request, 'home/form_penyampaian_perkhidmatan.html', {
        'mode': 'edit', 
        'fp': fp,
        'templat_program': templat_program,
        'templat_penyakit': templat_penyakit,
        'templat_fasiliti': templat_fasiliti
    })


# ══════════════════════════════════════════════════════════════════
# MODUL 6: KEWANGAN, KONSESI & PERANCANGAN
# ══════════════════════════════════════════════════════════════════
@login_required
def edit_kewangan_perancangan(request, pk):
    fp = get_object_or_404(FacilityProfile, pk=pk)
    
    if request.method == 'POST':
        # Soalan 6.1 - 6.3, jadual "Tambah Row" dan fail (lihat MEDAN_KEWANGAN)
        _simpan_kluster(request, fp, 'k_kewangan', KlusterKewangan, MEDAN_KEWANGAN)
        messages.success(request, 'Modul 6: Kewangan & Perancangan berjaya dikemaskini.')
        return redirect('home:pilih_modul', pk=fp.pk)

    return render(request, 'home/form_kewangan_perancangan.html', {'mode': 'edit', 'fp': fp})


# ══════════════════════════════════════════════════════════════════
# MODUL 7: SISTEM RANGKAIAN & PERALATAN DIGITAL
# ══════════════════════════════════════════════════════════════════
@login_required
def edit_sistem_digital(request, pk):
    fp = get_object_or_404(FacilityProfile, pk=pk)
    
    if request.method == 'POST':
        # Soalan 7.1 - 7.2, jadual "Tambah Row" dan fail (lihat MEDAN_DIGITAL)
        _simpan_kluster(request, fp, 'k_digital', KlusterDigital, MEDAN_DIGITAL)
        messages.success(request, 'Modul 7: Sistem Rangkaian & Digital berjaya dikemaskini.')
        return redirect('home:pilih_modul', pk=fp.pk)

    templat_peranti = _cari_templat('Peranti Digital')
    
    return render(request, 'home/form_sistem_digital.html', {
        'mode': 'edit', 
        'fp': fp,
        'templat_peranti': templat_peranti
    })

from django.contrib.auth import logout
from django.shortcuts import redirect

def custom_logout(request):
    logout(request)
    return redirect('login')  # Mengarahkan semula pengguna ke halaman login

@login_required
@user_passes_test(is_admin)
def urus_soalan_tambahan(request):
    """Halaman khas Admin untuk melihat, menambah, dan menukar status soalan dinamik."""
    if request.method == 'POST':
        modul = request.POST.get('modul', '').strip()
        teks_soalan = request.POST.get('teks_soalan', '').strip()
        jenis_input = request.POST.get('jenis_input', 'teks').strip()
        pilihan_dropdown = request.POST.get('pilihan_dropdown', '').strip()
        is_wajib = request.POST.get('is_wajib') == 'on'

        if modul and teks_soalan:
            SoalanTambahan.objects.create(
                modul=modul,
                teks_soalan=teks_soalan,
                jenis_input=jenis_input,
                pilihan_dropdown=pilihan_dropdown,
                is_wajib=is_wajib,
                created_by=request.user
            )
            messages.success(request, 'Soalan tambahan baharu berjaya ditambah!')
        else:
            messages.error(request, 'Sila isi modul dan teks soalan.')
        return redirect('home:urus_soalan_tambahan')

    soalan_list = SoalanTambahan.objects.all().order_by('modul', '-id')
    return render(request, 'home/urus_soalan_tambahan.html', {
        'soalan_list': soalan_list,
        'modul_choices': SoalanTambahan.MODUL_CHOICES,
        'jenis_choices': SoalanTambahan.JENIS_INPUT_CHOICES,
    })

@login_required
@user_passes_test(is_admin)
def padam_soalan_tambahan(request, pk):
    """Padam soalan dinamik."""
    soalan = get_object_or_404(SoalanTambahan, pk=pk)
    teks = soalan.teks_soalan
    soalan.delete()
    messages.success(request, f'Soalan "{teks}" berjaya dipadam.')
    return redirect('home:urus_soalan_tambahan')

@login_required
def aset_kenderaan_list(request):
    """
    Pemuka Aset Kenderaan (Fleet Readiness Dashboard)
    """
    from .models import AsetKenderaan
    import traceback 
    
    try:
        user = request.user
        is_tm = getattr(user.profile, 'is_top_management', False) if hasattr(user, 'profile') else False
        is_jkn = getattr(user.profile, 'is_jkn', False) if hasattr(user, 'profile') else False
        is_admin = user.is_superuser or user.is_staff
        assigned_names = user.profile.assigned_facility_names if hasattr(user.profile, 'assigned_facility_names') else []

        # 1. SUPERADMIN & ADMIN: Halakan ke paparan Jadual (List)
        if is_admin:
            kenderaan = AsetKenderaan.objects.select_related('profil_fasiliti__maklumat_asas', 'syarikat_servis').all()
            jumlah_ambulan = kenderaan.filter(jenis_kenderaan='ambulan').count()
            ambulan_aktif = kenderaan.filter(jenis_kenderaan='ambulan', status='aktif').count()
            kadar_kesiagaan = int((ambulan_aktif / jumlah_ambulan * 100)) if jumlah_ambulan > 0 else 0
            
            context = {
                'kenderaan': kenderaan,
                'jumlah_ambulan': jumlah_ambulan,
                'ambulan_aktif': ambulan_aktif,
                'kadar_kesiagaan': kadar_kesiagaan,
                'active_page': 'aset_kenderaan',
                'is_tm': is_tm, 
                'is_jkn': is_jkn,
                'is_admin': is_admin,
            }
            return render(request, 'home/aset_kenderaan_list.html', context)

        # 2. TOP MANAGEMENT & JKN: Halakan ke paparan Visual Master-Detail
        if is_tm:
            base_qs = AsetKenderaan.objects.select_related('profil_fasiliti__maklumat_asas', 'syarikat_servis').all()
        else:
            # JKN Hanya Nampak Fasiliti Seliaan Mereka Sahaja
            base_qs = AsetKenderaan.objects.filter(profil_fasiliti__maklumat_asas__nama_fasiliti__in=assigned_names).select_related('profil_fasiliti__maklumat_asas', 'syarikat_servis')
            
        k_id = request.GET.get('id')
        carian_plat = request.GET.get('q', '').strip()
        filter_fasiliti = request.GET.get('fasiliti', '').strip()
        
        kenderaan = base_qs
        if carian_plat:
            kenderaan = kenderaan.filter(no_pendaftaran__icontains=carian_plat)
        if filter_fasiliti:
            kenderaan = kenderaan.filter(profil_fasiliti__maklumat_asas__nama_fasiliti=filter_fasiliti)
        
        selected_k = kenderaan.filter(pk=k_id).first() if k_id else kenderaan.first()
        fasiliti_list = base_qs.values_list('profil_fasiliti__maklumat_asas__nama_fasiliti', flat=True).distinct().order_by('profil_fasiliti__maklumat_asas__nama_fasiliti')
            
        lat = selected_k.profil_fasiliti.maklumat_asas.latitud if selected_k and selected_k.profil_fasiliti.maklumat_asas.latitud else 3.1390
        lng = selected_k.profil_fasiliti.maklumat_asas.longitud if selected_k and selected_k.profil_fasiliti.maklumat_asas.longitud else 101.6869
        
        context = {
            'kenderaan': kenderaan,
            'selected_k': selected_k,
            'lat': lat,
            'lng': lng,
            'active_page': 'aset_kenderaan',
            'is_tm': is_tm, 
            'is_jkn': is_jkn,
            'is_admin': is_admin,
            'fasiliti_list': fasiliti_list,
            'carian_semasa': carian_plat,
            'fasiliti_semasa': filter_fasiliti,
            'assigned_names': assigned_names,
        }
        return render(request, 'home/aset_kenderaan_visual.html', context)
        
    except Exception as e:
        from django.http import HttpResponse
        error_msg = f"Ralat Eksekusi: {str(e)}<br><pre>{traceback.format_exc()}</pre>"
        return HttpResponse(error_msg, status=500)

#--------------------------------------------------#
#                form aset kenderaan               #
#--------------------------------------------------#

@login_required
def tambah_kenderaan(request):
    import traceback
    try:
        if hasattr(request.user, 'profile') and request.user.profile.is_top_management:
            messages.error(request, 'Top Management hanya mempunyai akses baca sahaja.')
            return redirect('home:aset_kenderaan_list')
            
        if request.method == 'POST':
            form = AsetKenderaanForm(request.POST, user=request.user)
            if form.is_valid():
                form.save()
                messages.success(request, 'Rekod kenderaan baharu berjaya didaftarkan.')
                return redirect('home:aset_kenderaan_list')
        else:
            form = AsetKenderaanForm(user=request.user)
            
        return render(request, 'home/form_kenderaan.html', {'form': form, 'mode': 'tambah'})
        
    except Exception as e:
        from django.http import HttpResponse
        # Paparkan ralat secara terus pada skrin
        error_msg = f"Ralat Eksekusi (Tambah Kenderaan): {str(e)}<br><pre>{traceback.format_exc()}</pre>"

        return HttpResponse(error_msg, status=500)

@login_required
def edit_kenderaan(request, pk):
    from .models import AsetKenderaan
    from .forms import AsetKenderaanForm
    from django.contrib import messages
    
    is_tm = getattr(request.user.profile, 'is_top_management', False) if hasattr(request.user, 'profile') else False
    is_jkn = getattr(request.user.profile, 'is_jkn', False) if hasattr(request.user, 'profile') else False
    is_admin = request.user.is_superuser or request.user.is_staff
    
    if is_tm:
        messages.error(request, 'Top Management hanya mempunyai akses baca sahaja.')
        return redirect('home:aset_kenderaan_list')
        
    kenderaan = get_object_or_404(AsetKenderaan, pk=pk)
    
    # BACKEND SECURITY JKN: Halang mereka "teka" URL ID dari fasiliti lain
    if is_jkn and not is_admin:
        assigned = request.user.profile.assigned_facility_names if hasattr(request.user.profile, 'assigned_facility_names') else []
        if kenderaan.profil_fasiliti.maklumat_asas.nama_fasiliti not in assigned:
            messages.error(request, 'Akses Ditolak: Anda hanya dibenarkan mengemaskini aset bagi fasiliti seliaan anda sahaja.')
            return redirect('home:aset_kenderaan_list')
            
    if request.method == 'POST':
        form = AsetKenderaanForm(request.POST, instance=kenderaan, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Rekod kenderaan berjaya dikemaskini.')
            return redirect('home:aset_kenderaan_list')
    else:
        form = AsetKenderaanForm(instance=kenderaan, user=request.user)
        
    return render(request, 'home/form_kenderaan.html', {'form': form, 'mode': 'edit', 'kenderaan': kenderaan})


@login_required
def padam_kenderaan(request, pk):
    from .models import AsetKenderaan
    from django.contrib import messages
    
    is_tm = getattr(request.user.profile, 'is_top_management', False) if hasattr(request.user, 'profile') else False
    is_jkn = getattr(request.user.profile, 'is_jkn', False) if hasattr(request.user, 'profile') else False
    is_admin = request.user.is_superuser or request.user.is_staff
    
    if is_tm:
        messages.error(request, 'Top Management tidak dibenarkan memadam rekod.')
        return redirect('home:aset_kenderaan_list')
        
    kenderaan = get_object_or_404(AsetKenderaan, pk=pk)
    
    # BACKEND SECURITY JKN: Halang mereka "teka" URL ID dari fasiliti lain
    if is_jkn and not is_admin:
        assigned = request.user.profile.assigned_facility_names if hasattr(request.user.profile, 'assigned_facility_names') else []
        if kenderaan.profil_fasiliti.maklumat_asas.nama_fasiliti not in assigned:
            messages.error(request, 'Akses Ditolak: Anda hanya dibenarkan memadam aset bagi fasiliti seliaan anda sahaja.')
            return redirect('home:aset_kenderaan_list')
            
    if request.method == 'POST':
        kenderaan.delete()
        messages.success(request, 'Rekod kenderaan berjaya dipadam.')
    return redirect('home:aset_kenderaan_list')

@login_required
def detail_kenderaan(request, pk):
    """
    Paparan terperinci ala "Logistics Dashboard".
    Ini digunakan apabila Superadmin / Admin klik nombor plat dari jadual.
    """
    from .models import AsetKenderaan
    user = request.user
    is_tm = getattr(user.profile, 'is_top_management', False) if hasattr(user, 'profile') else False
    is_jkn = getattr(user.profile, 'is_jkn', False) if hasattr(user, 'profile') else False
    is_admin = user.is_superuser or user.is_staff
    assigned_names = user.profile.assigned_facility_names if hasattr(user.profile, 'assigned_facility_names') else []

    selected_k = get_object_or_404(AsetKenderaan.objects.select_related('profil_fasiliti__maklumat_asas', 'syarikat_servis'), pk=pk)

    # Sekatan URL JKN (Jika mereka cuba curi-curi masuk URL plat fasiliti lain)
    if is_jkn and not is_admin:
        if selected_k.profil_fasiliti.maklumat_asas.nama_fasiliti not in assigned_names:
            from django.contrib import messages
            messages.error(request, 'Akses Ditolak: Anda hanya dibenarkan melihat kenderaan fasiliti seliaan anda sahaja.')
            return redirect('home:aset_kenderaan_list')

    # Senarai penuh untuk jadual kecil di bawah
    if is_admin or is_tm:
        base_qs = AsetKenderaan.objects.select_related('profil_fasiliti__maklumat_asas', 'syarikat_servis').all()
    else:
        base_qs = AsetKenderaan.objects.filter(profil_fasiliti__maklumat_asas__nama_fasiliti__in=assigned_names).select_related('profil_fasiliti__maklumat_asas', 'syarikat_servis')

    fasiliti_list = base_qs.values_list('profil_fasiliti__maklumat_asas__nama_fasiliti', flat=True).distinct().order_by('profil_fasiliti__maklumat_asas__nama_fasiliti')
    lat = selected_k.profil_fasiliti.maklumat_asas.latitud if selected_k.profil_fasiliti.maklumat_asas.latitud else 3.1390
    lng = selected_k.profil_fasiliti.maklumat_asas.longitud if selected_k.profil_fasiliti.maklumat_asas.longitud else 101.6869

    context = {
        'kenderaan': base_qs,
        'selected_k': selected_k,
        'lat': lat, 'lng': lng,
        'active_page': 'aset_kenderaan',
        'is_tm': is_tm, 'is_jkn': is_jkn, 'is_admin': is_admin,
        'fasiliti_list': fasiliti_list,
        'carian_semasa': '', 'fasiliti_semasa': '',
        'assigned_names': assigned_names,
    }
    
    # Guna template visual yang sama!
    return render(request, 'home/aset_kenderaan_visual.html', context)

def auto_fix_db(request):
    """Suntik lajur-lajur baharu ke dalam jadual sedia ada secara paksa"""
    try:
        lajur_ditambah = []
        with connection.cursor() as c:
            
            # 1. Suntik lajur ke dalam home_klustersumbermanusia
            c.execute("SHOW COLUMNS FROM home_klustersumbermanusia")
            sumbermanusia_lajur_wujud = [row[0] for row in c.fetchall()]
            
            sumbermanusia_lajur_baru = {
                'fail_perjawatan': 'varchar(100) NULL',
                'fail_pengisian': 'varchar(100) NULL',
                'fail_kekosongan': 'varchar(100) NULL',
                'json_kakitangan': 'json NULL',
                'fail_kakitangan': 'varchar(100) NULL',
                'ada_isu_petugas': 'tinyint(1) NULL',
                'isu_petugas_nota': 'longtext NOT NULL DEFAULT ""',
                'status_pertukaran': 'varchar(255) NOT NULL DEFAULT ""',
                'proses_cuti': 'varchar(255) NOT NULL DEFAULT ""',
                'isu_penjadualan': 'varchar(255) NOT NULL DEFAULT ""',
                'fail_wishlist': 'varchar(100) NULL',
                'ada_ot_allowance': 'tinyint(1) NULL',
                'bilangan_staff_non_medical': 'int NULL',
                'waktu_beroperasi': 'varchar(255) NOT NULL DEFAULT ""',
                'cara_minta_cuti': 'varchar(255) NOT NULL DEFAULT ""',
                'isu_penempatan': 'varchar(255) NOT NULL DEFAULT ""'
            }
            
            for nama, jenis in sumbermanusia_lajur_baru.items():
                if nama not in sumbermanusia_lajur_wujud:
                    c.execute(f"ALTER TABLE home_klustersumbermanusia ADD COLUMN {nama} {jenis}")
                    lajur_ditambah.append(f"home_klustersumbermanusia.{nama}")
                    
            # 2. Suntik lajur ke dalam home_klusterperkhidmatan
            c.execute("SHOW COLUMNS FROM home_klusterperkhidmatan")
            perkhidmatan_lajur_wujud = [row[0] for row in c.fetchall()]
            
            perkhidmatan_lajur_baru = {
                'json_waktu_operasi': 'json NULL',
                'json_program': 'json NULL',
                'fail_program': 'varchar(100) NULL',
                'json_penyakit': 'json NULL',
                'fail_penyakit': 'varchar(100) NULL',
                'ruang_menunggu_selesa': 'tinyint(1) NULL',
                'ruang_menunggu_nota': 'longtext NOT NULL DEFAULT ""',
                'ada_wad': 'tinyint(1) NULL',
                'wad_asing_jantina': 'tinyint(1) NULL',
                'katil_mencukupi': 'tinyint(1) NULL',
                'ada_kaunseling': 'tinyint(1) NULL',
                'ada_rehabilitasi': 'tinyint(1) NULL',
                'boleh_selesai_kes_nota': 'longtext NOT NULL DEFAULT ""',
                'json_fasiliti_terdekat': 'json NULL',
                'fail_fasiliti_terdekat': 'varchar(100) NULL',
                'anggaran_masa_tunggu': 'varchar(150) NOT NULL DEFAULT ""',
                'ada_forensik': 'tinyint(1) NULL',
                'sedia_makanan': 'tinyint(1) NULL',
                'makanan_memuaskan': 'tinyint(1) NULL',
                'makanan_nota': 'longtext NOT NULL DEFAULT ""',
                'fail_wishlist': 'varchar(100) NULL',
                'jenis_perkhidmatan': 'varchar(255) NOT NULL DEFAULT ""',
                'jenis_penyakit_kerap': 'varchar(255) NOT NULL DEFAULT ""',
                'rujukan_ke': 'varchar(255) NOT NULL DEFAULT ""',
                'ada_ruang_rehat': 'tinyint(1) NULL',
                'ada_hemodialisis': 'tinyint(1) NULL',
                'unit_hemodialisis': 'int NULL',
                'bekalan_ubat_mencukupi': 'tinyint(1) NULL',
                'keperluan_oksigen': 'varchar(255) NOT NULL DEFAULT ""',
                'ada_emr': 'tinyint(1) NULL',
                'wad_diasingkan': 'tinyint(1) NULL',
                'kualiti_makanan': 'varchar(255) NOT NULL DEFAULT ""',
                'siapa_manage': 'varchar(255) NOT NULL DEFAULT ""',
                'masa_tunggu': 'varchar(255) NOT NULL DEFAULT ""',
                'ada_osca': 'tinyint(1) NULL'
            }

            for nama, jenis in perkhidmatan_lajur_baru.items():
                if nama not in perkhidmatan_lajur_wujud:
                    c.execute(f"ALTER TABLE home_klusterperkhidmatan ADD COLUMN {nama} {jenis}")
                    lajur_ditambah.append(f"home_klusterperkhidmatan.{nama}")

        pesanan = "<br>".join(lajur_ditambah) if lajur_ditambah else "Tiada (Semua jadual sudah lengkap)"
        return HttpResponse(f"<h1>BERJAYA SUNTIK LAJUR KLUSTER!</h1><p>Lajur baharu yang disuntik:<br>{pesanan}</p><p>Sila semak Senarai Fasiliti sekarang.</p>")
    except Exception as e:
        return HttpResponse(f"<h1>GAGAL</h1><p>Ralat: {str(e)}</p><pre>{traceback.format_exc()}</pre>")