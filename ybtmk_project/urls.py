"""
URL configuration for ybtmk_project project.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from home.views import custom_login, custom_logout
from home import views_kata_laluan as kl

urlpatterns = [
    path('', include('home.urls')),
    path('admin/', admin.site.urls),
    path('login/',  custom_login,  name='login'),
    path('logout/', custom_logout, name='logout'),
    # Lupa Kata Laluan (home/views_kata_laluan.py)
    path('lupa-kata-laluan/', kl.lupa_kata_laluan, name='lupa_kata_laluan'),
    path('lupa-kata-laluan/dihantar/', kl.lupa_kata_laluan_dihantar, name='lupa_kata_laluan_dihantar'),
    path('tetap-kata-laluan/<uidb64>/<token>/', kl.tetap_kata_laluan, name='tetap_kata_laluan'),
    path('tetap-kata-laluan/selesai/', kl.tetap_kata_laluan_selesai, name='tetap_kata_laluan_selesai'),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# serve static files during development
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
