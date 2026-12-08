"""
Lupa Kata Laluan (tetapan semula kendiri) dan semakan kata laluan.

Aliran: Log Masuk -> "Lupa kata laluan?" -> masukkan e-mel @moh.gov.my
        -> pautan dihantar (sah 1 jam, sekali guna) -> tetapkan kata laluan baharu
        -> e-mel makluman "kata laluan telah ditukar".

Keselamatan:
  * Hanya e-mel berakhir @moh.gov.my (disemak pada borang DAN pada carian akaun).
  * Mesej selepas hantar SENTIASA sama, sama ada akaun wujud atau tidak (tiada pendedahan akaun).
  * Had cubaan setiap IP dan setiap e-mel (cache).
  * Token Django: luput (PASSWORD_RESET_TIMEOUT), batal sendiri selepas kata laluan ditukar,
    dibuang dari URL selepas diklik.
  * Kata laluan baharu mesti lulus AUTH_PASSWORD_VALIDATORS (mesej dalam Bahasa Melayu).
"""
import hashlib
import logging
import threading
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

log = logging.getLogger(__name__)

DOMAIN_DIBENARKAN = '@' + getattr(settings, 'DOMAIN_EMEL_RESET', 'moh.gov.my').lower().lstrip('@')
HAD_IP = 5            # permintaan setiap IP dalam TEMPOH_HAD
HAD_EMEL = 3          # permintaan setiap e-mel dalam TEMPOH_HAD
TEMPOH_HAD = 15 * 60  # saat


# ─────────────────────────── Mesej ralat kata laluan (Bahasa Melayu) ───────────────────────────

def terjemah_ralat(ralat):
    """ValidationError tunggal (validator Django) -> mesej Bahasa Melayu."""
    p = ralat.params or {}
    kod = ralat.code
    if kod == 'password_too_short':
        return f"Kata laluan terlalu pendek. Sekurang-kurangnya {p.get('min_length', 8)} aksara."
    if kod == 'password_too_common':
        return 'Kata laluan ini terlalu biasa digunakan dan mudah diteka.'
    if kod == 'password_entirely_numeric':
        return 'Kata laluan tidak boleh mengandungi nombor sahaja.'
    if kod == 'password_too_similar':
        return 'Kata laluan terlalu menyerupai maklumat akaun anda (nama pengguna, nama atau e-mel).'
    if kod == 'password_mismatch':
        return 'Kedua-dua kata laluan tidak sepadan.'
    if kod == 'required':
        return 'Ruangan ini wajib diisi.'
    mesej = ralat.message
    return str(mesej % p) if p else str(mesej)


def semak_kata_laluan(kata_laluan, user=None):
    """Senarai mesej ralat (kosong = lulus) mengikut AUTH_PASSWORD_VALIDATORS dalam settings.py."""
    try:
        password_validation.validate_password(kata_laluan, user=user)
    except ValidationError as e:
        return [terjemah_ralat(r) for r in e.error_list]
    return []


def syarat_kata_laluan():
    """Penerangan syarat untuk dipaparkan pada borang."""
    syarat = []
    for v in password_validation.get_default_password_validators():
        nama = type(v).__name__
        if nama == 'MinimumLengthValidator':
            syarat.append(f'Sekurang-kurangnya {v.min_length} aksara')
        elif nama == 'NumericPasswordValidator':
            syarat.append('Bukan nombor sahaja')
        elif nama == 'CommonPasswordValidator':
            syarat.append('Bukan kata laluan yang biasa digunakan')
        elif nama == 'UserAttributeSimilarityValidator':
            syarat.append('Tidak menyerupai nama pengguna, nama atau e-mel')
    return syarat


class BorangKataLaluanBaharu(SetPasswordForm):
    """SetPasswordForm Django dengan mesej ralat Bahasa Melayu."""

    def add_error(self, field, error):
        if isinstance(error, ValidationError) and not hasattr(error, 'error_dict'):
            error = ValidationError([ValidationError(terjemah_ralat(r), code=r.code) for r in error.error_list])
        super().add_error(field, error)


# ─────────────────────────── Penghantaran e-mel ───────────────────────────

def emel_aktif():
    return bool(getattr(settings, 'EMAIL_AKTIF', False))


def _hantar(subjek, templat, konteks, kepada):
    teks = render_to_string(f'home/emel/{templat}.txt', konteks)
    html = render_to_string(f'home/emel/{templat}.html', konteks)
    mesej = EmailMultiAlternatives(subjek, teks, settings.DEFAULT_FROM_EMAIL, [kepada])
    mesej.attach_alternative(html, 'text/html')
    mesej.send(fail_silently=False)


def hantar_latar(subjek, templat, konteks, kepada):
    """
    Hantar e-mel tanpa menahan respons (masa respons sama sama ada akaun wujud atau tidak).
    Kegagalan hanya dilog - pengguna tidak didedahkan kepada butiran.
    """
    def kerja():
        try:
            _hantar(subjek, templat, konteks, kepada)
        except Exception:
            log.exception('E-mel "%s" gagal dihantar', subjek)
    if getattr(settings, 'EMAIL_LATAR', True):
        threading.Thread(target=kerja, daemon=True).start()
    else:
        kerja()


def _url_mutlak(request, laluan):
    hos = request.get_host()
    skema = 'https' if request.is_secure() or hos.split(':')[0] not in ('localhost', '127.0.0.1') else 'http'
    return f'{skema}://{hos}{laluan}'


def hantar_makluman_tukar(request, user, cara):
    """E-mel makluman selepas kata laluan ditukar (ke e-mel berdaftar, jika ada)."""
    if not emel_aktif() or not (user.email or '').strip():
        return
    konteks = {
        'nama': user.get_full_name() or user.username,
        'username': user.username,
        'cara': cara,
        'masa': timezone.localtime(timezone.now(), ZoneInfo('Asia/Kuala_Lumpur')).strftime('%d/%m/%Y, %I:%M %p'),
        'url_log_masuk': _url_mutlak(request, reverse('login')),
        'url_lupa': _url_mutlak(request, reverse('lupa_kata_laluan')),
    }
    hantar_latar('YBTMK Dashboard: Kata laluan anda telah ditukar', 'makluman_tukar', konteks, user.email)


# ─────────────────────────── Had cubaan ───────────────────────────

def ip_pelanggan(request):
    """IP sebenar di belakang Cloudflare / Render."""
    for kepala in ('HTTP_CF_CONNECTING_IP', 'HTTP_X_FORWARDED_FOR'):
        nilai = request.META.get(kepala, '')
        if nilai:
            return nilai.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '')


def _melebihi_had(kunci, had):
    """Tambah kiraan; True jika had sudah dilepasi."""
    if cache.add(kunci, 1, TEMPOH_HAD):
        return False
    try:
        kiraan = cache.incr(kunci)
    except ValueError:            # kunci luput antara add() dan incr()
        cache.set(kunci, 1, TEMPOH_HAD)
        return False
    return kiraan > had


def had_dilepasi(request, emel):
    cincang = hashlib.sha256(emel.encode('utf-8')).hexdigest()[:32]
    lebih_ip = _melebihi_had(f'lupa_kl:ip:{ip_pelanggan(request)}', HAD_IP)
    lebih_emel = _melebihi_had(f'lupa_kl:emel:{cincang}', HAD_EMEL)
    return lebih_ip or lebih_emel


# ─────────────────────────── Akaun & domain ───────────────────────────

def domain_dibenarkan(emel):
    emel = (emel or '').strip().lower()
    return emel.endswith(DOMAIN_DIBENARKAN) and len(emel) > len(DOMAIN_DIBENARKAN) and emel.count('@') == 1


def pengguna_layak(emel):
    """Akaun aktif dengan e-mel rasmi yang sepadan (lapisan kedua sekatan domain)."""
    if not domain_dibenarkan(emel):
        return []
    User = get_user_model()
    return [u for u in User._default_manager.filter(email__iexact=emel.strip(), is_active=True)
            if u.has_usable_password() and domain_dibenarkan(u.email)]


def hantar_pautan_tetapan(request, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    jam = max(1, round(settings.PASSWORD_RESET_TIMEOUT / 3600))
    konteks = {
        'nama': user.get_full_name() or user.username,
        'username': user.username,
        'url': _url_mutlak(request, reverse('tetap_kata_laluan', kwargs={'uidb64': uid, 'token': token})),
        'tempoh': f'{jam} jam',
    }
    hantar_latar('YBTMK Dashboard: Tetapan semula kata laluan', 'tetap_semula', konteks, user.email)


# ─────────────────────────── Paparan ───────────────────────────

@never_cache
@require_http_methods(['GET', 'POST'])
def lupa_kata_laluan(request):
    """Langkah 1: masukkan e-mel."""
    konteks = {'domain': DOMAIN_DIBENARKAN, 'emel_aktif': emel_aktif(), 'emel': '', 'keadaan': None, 'ralat': ''}
    if request.method == 'POST':
        emel = request.POST.get('email', '').strip()[:254]
        konteks['emel'] = emel
        if not emel_aktif():
            konteks['keadaan'] = 'tidak_aktif'
        elif not emel or '@' not in emel:
            konteks['ralat'] = 'Sila masukkan alamat e-mel yang sah.'
        elif not domain_dibenarkan(emel):
            konteks['keadaan'] = 'bukan_rasmi'      # tiada semakan akaun - tiada maklumat didedahkan
        elif had_dilepasi(request, emel.lower()):
            konteks['keadaan'] = 'had'
        else:
            for user in pengguna_layak(emel):
                hantar_pautan_tetapan(request, user)
            request.session['lupa_kl_emel'] = emel
            return redirect('lupa_kata_laluan_dihantar')
    return render(request, 'home/lupa_kata_laluan.html', konteks)


@never_cache
def lupa_kata_laluan_dihantar(request):
    """Langkah 2: mesej SAMA sama ada akaun wujud atau tidak."""
    jam = max(1, round(settings.PASSWORD_RESET_TIMEOUT / 3600))
    return render(request, 'home/lupa_kata_laluan_dihantar.html', {
        'emel': request.session.pop('lupa_kl_emel', ''), 'tempoh': f'{jam} jam',
    })


class TetapKataLaluan(auth_views.PasswordResetConfirmView):
    """Langkah 3: pautan dari e-mel -> kata laluan baharu (token disemak & dibuang dari URL oleh Django)."""
    template_name = 'home/tetap_kata_laluan.html'
    form_class = BorangKataLaluanBaharu
    success_url = reverse_lazy('tetap_kata_laluan_selesai')
    post_reset_login = False

    def get_context_data(self, **kwargs):
        konteks = super().get_context_data(**kwargs)
        konteks['syarat'] = syarat_kata_laluan()
        konteks['nama_pengguna'] = getattr(self, 'user', None) and self.user.username
        return konteks

    def form_valid(self, form):
        respons = super().form_valid(form)
        hantar_makluman_tukar(self.request, form.user, 'Tetapan semula melalui pautan e-mel')
        return respons


tetap_kata_laluan = TetapKataLaluan.as_view()   # dispatch Django sudah sensitive_post_parameters + never_cache


@never_cache
def tetap_kata_laluan_selesai(request):
    """Langkah 4: berjaya."""
    return render(request, 'home/tetap_kata_laluan_selesai.html')
