"""Context processor: sediakan menu utama (home/menu_utama.py) dan notifikasi kenderaan kepada semua templat."""
import time

from django.urls import reverse
from django.utils.functional import SimpleLazyObject

from .menu_utama import LABEL_PERANAN, bina_menu, peranan_pengguna

TTL_NOTIS = 120          # saat: angka notifikasi disimpan dalam sesi supaya tidak dikira semula setiap halaman
_KUNCI_NOTIS = 'notis_kenderaan'
_KUNCI_TOAST = 'notis_kenderaan_toast'


def _kira_notis(request, peranan):
    """Notifikasi kenderaan ikut skop pengguna. Tidak pernah menggagalkan halaman (ralat -> tiada notifikasi)."""
    simpanan = request.session.get(_KUNCI_NOTIS)
    if simpanan and time.time() - simpanan.get('masa', 0) < TTL_NOTIS:
        return simpanan['data']
    try:
        from . import kenderaan as kd
        from .models import TetapanKesiagaan
        senarai = kd.lampir_kesiagaan(list(kd.skop_kenderaan(request.user)), tetapan=TetapanKesiagaan.semasa())
        data = kd.notis_kenderaan(senarai, peranan)
        data['url'] = reverse(f"home:{data.pop('url_name')}")
    except Exception:
        return {}
    request.session[_KUNCI_NOTIS] = {'masa': time.time(), 'data': data}
    return data


# Halaman kerja di telefon: banner ditangguhkan ke halaman seterusnya supaya tidak menutup butang Hantar
_TANPA_TOAST = {'semakan_kesiagaan'}


def _toast_sekali(request, peranan):
    """Banner notifikasi dipaparkan SEKALI selepas log masuk (bendera sesi; dibuang semasa log keluar)."""
    padanan = getattr(request, 'resolver_match', None)
    if request.session.get(_KUNCI_TOAST) or (padanan and padanan.url_name in _TANPA_TOAST):
        return {}
    request.session[_KUNCI_TOAST] = True
    data = _kira_notis(request, peranan)
    return data if data.get('item') else {}


def menu_utama(request):
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {}
    padanan = getattr(request, 'resolver_match', None)
    peranan = peranan_pengguna(user)
    return {
        'menu_utama': bina_menu(user, padanan.url_name if padanan else ''),
        'label_peranan': LABEL_PERANAN.get(peranan, ''),
        # Malas: hanya dikira jika templat benar-benar menggunakannya
        'notis_kenderaan': SimpleLazyObject(lambda: _kira_notis(request, peranan)),
        'notis_toast': SimpleLazyObject(lambda: _toast_sekali(request, peranan)),
    }
