"""
Penghantaran e-mel melalui Brevo HTTP API.

Render (pelan percuma) menyekat port SMTP keluar (25, 465, 587), jadi e-mel dihantar
melalui HTTPS (port 443) ke API Brevo. Ini ialah "email backend" Django biasa: semua
send_mail() / EmailMultiAlternatives dalam sistem menggunakannya secara automatik.

Diaktifkan dalam settings.py apabila environment variable BREVO_API_KEY diset di Render.
Kunci API TIDAK ditulis dalam kod.
"""
import json
import logging
import urllib.error
import urllib.request
from email.utils import getaddresses, parseaddr

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

log = logging.getLogger(__name__)

URL_API = 'https://api.brevo.com/v3/smtp/email'
TAMAT_MASA = 10  # saat


def _alamat(senarai):
    """['Nama <a@b.com>', 'c@d.com'] -> [{'email': 'a@b.com', 'name': 'Nama'}, {'email': 'c@d.com'}]"""
    hasil = []
    for nama, emel in getaddresses(list(senarai or [])):
        if emel:
            hasil.append({'email': emel, 'name': nama} if nama else {'email': emel})
    return hasil


def bina_muatan(mesej):
    """EmailMessage Django -> JSON untuk POST /v3/smtp/email (Brevo)."""
    nama, emel = parseaddr(mesej.from_email or settings.DEFAULT_FROM_EMAIL)
    muatan = {
        'sender': {'email': emel, 'name': nama} if nama else {'email': emel},
        'to': _alamat(mesej.to),
        'subject': mesej.subject,
    }
    if mesej.cc:
        muatan['cc'] = _alamat(mesej.cc)
    if mesej.bcc:
        muatan['bcc'] = _alamat(mesej.bcc)
    if mesej.reply_to:
        muatan['replyTo'] = _alamat(mesej.reply_to)[0]
    html = None
    for kandungan, jenis in getattr(mesej, 'alternatives', None) or []:
        if jenis == 'text/html':
            html = kandungan
    if getattr(mesej, 'content_subtype', 'plain') == 'html':
        html = mesej.body
    else:
        muatan['textContent'] = mesej.body
    if html:
        muatan['htmlContent'] = html
    return muatan


class BrevoEmailBackend(BaseEmailBackend):
    """Hantar e-mel melalui Brevo. Lampiran tidak disokong (tidak diperlukan oleh sistem ini)."""

    def __init__(self, fail_silently=False, api_key=None, **kwargs):
        super().__init__(fail_silently=fail_silently, **kwargs)
        self.api_key = api_key or getattr(settings, 'BREVO_API_KEY', '')

    def _hantar(self, mesej):
        muatan = json.dumps(bina_muatan(mesej)).encode('utf-8')
        permintaan = urllib.request.Request(URL_API, data=muatan, method='POST', headers={
            'api-key': self.api_key,
            'accept': 'application/json',
            'content-type': 'application/json',
        })
        try:
            with urllib.request.urlopen(permintaan, timeout=TAMAT_MASA) as jawapan:
                return 200 <= jawapan.status < 300
        except urllib.error.HTTPError as ralat:
            # Jangan log kandungan e-mel (mengandungi pautan tetapan semula)
            butiran = ralat.read(500).decode('utf-8', 'replace')
            log.error('Brevo menolak e-mel (HTTP %s): %s', ralat.code, butiran)
            raise

    def send_messages(self, email_messages):
        if not email_messages:
            return 0
        if not self.api_key:
            if self.fail_silently:
                return 0
            raise RuntimeError('BREVO_API_KEY belum diset - e-mel tidak dapat dihantar.')
        dihantar = 0
        for mesej in email_messages:
            if not mesej.recipients():
                continue
            try:
                if self._hantar(mesej):
                    dihantar += 1
            except Exception:
                log.exception('Gagal menghantar e-mel melalui Brevo')
                if not self.fail_silently:
                    raise
        return dihantar
