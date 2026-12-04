"""Context processor: sediakan menu utama (home/menu_utama.py) kepada semua templat."""
from .menu_utama import LABEL_PERANAN, bina_menu, peranan_pengguna


def menu_utama(request):
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {}
    padanan = getattr(request, 'resolver_match', None)
    peranan = peranan_pengguna(user)
    return {
        'menu_utama': bina_menu(user, padanan.url_name if padanan else ''),
        'label_peranan': LABEL_PERANAN.get(peranan, ''),
    }
