/*!
 * Pemapar 3D Kenderaan - YBTMK Dashboard (Fasa K3)
 *
 * Pemapar WebGL ringan buatan sendiri: tiada pustaka luar dan tiada CDN. Ia hanya membaca
 * model glTF binari (.glb) daripada Kenney Car Kit (lesen CC0 - lihat model3d/LICENSE-Kenney.txt).
 *
 *  - Model ikut jenis kenderaan; pad di bawah kenderaan berwarna ikut status kesiagaan
 *  - Lampu siren ambulans berkelip apabila status SIAGA
 *  - Label terapung dari rekod sebenar (odometer, servis, semakan, kontrak) - dihantar oleh Django
 *  - Pusing (seret / leret), zum (Ctrl + skrol atau butang), klik dua kali untuk set semula
 *  - Mod Garaj: kenderaan lain di fasiliti yang sama; klik kenderaan untuk membuka butirannya
 *  - Gambar 2D sebagai sandaran jika WebGL atau model gagal; hormati tetapan "kurangkan animasi"
 *
 * Data dibaca dari <script type="application/json"> (penapis json_script Django).
 * Semua teks dimasukkan dengan textContent sahaja - tiada innerHTML daripada data.
 */
(function () {
    'use strict';

    // ── Matematik matriks 4x4 (lajur-utama, seperti WebGL) ─────────────────
    var M4 = {
        identiti: function () { var m = new Float32Array(16); m[0] = m[5] = m[10] = m[15] = 1; return m; },
        darab: function (a, b) {
            var o = new Float32Array(16);
            for (var c = 0; c < 4; c++) {
                for (var r = 0; r < 4; r++) {
                    var s = 0;
                    for (var k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k];
                    o[c * 4 + r] = s;
                }
            }
            return o;
        },
        perspektif: function (fovy, aspek, dekat, jauh) {
            var f = 1 / Math.tan(fovy / 2), nf = 1 / (dekat - jauh), m = new Float32Array(16);
            m[0] = f / aspek; m[5] = f; m[10] = (jauh + dekat) * nf; m[11] = -1; m[14] = 2 * jauh * dekat * nf;
            return m;
        },
        lihat: function (mata, sasaran, atas) {
            var zx = mata[0] - sasaran[0], zy = mata[1] - sasaran[1], zz = mata[2] - sasaran[2];
            var l = Math.hypot(zx, zy, zz) || 1; zx /= l; zy /= l; zz /= l;
            var xx = atas[1] * zz - atas[2] * zy, xy = atas[2] * zx - atas[0] * zz, xz = atas[0] * zy - atas[1] * zx;
            l = Math.hypot(xx, xy, xz) || 1; xx /= l; xy /= l; xz /= l;
            var yx = zy * xz - zz * xy, yy = zz * xx - zx * xz, yz = zx * xy - zy * xx;
            var m = new Float32Array(16);
            m[0] = xx; m[1] = yx; m[2] = zx; m[4] = xy; m[5] = yy; m[6] = zy; m[8] = xz; m[9] = yz; m[10] = zz;
            m[12] = -(xx * mata[0] + xy * mata[1] + xz * mata[2]);
            m[13] = -(yx * mata[0] + yy * mata[1] + yz * mata[2]);
            m[14] = -(zx * mata[0] + zy * mata[1] + zz * mata[2]);
            m[15] = 1;
            return m;
        },
        gubah: function (t, q, s) {   // translasi * putaran (kuaternion) * skala
            t = t || [0, 0, 0]; q = q || [0, 0, 0, 1]; s = s || [1, 1, 1];
            var x = q[0], y = q[1], z = q[2], w = q[3];
            var x2 = x + x, y2 = y + y, z2 = z + z, xx = x * x2, xy = x * y2, xz = x * z2;
            var yy = y * y2, yz = y * z2, zz = z * z2, wx = w * x2, wy = w * y2, wz = w * z2;
            var m = new Float32Array(16);
            m[0] = (1 - (yy + zz)) * s[0]; m[1] = (xy + wz) * s[0]; m[2] = (xz - wy) * s[0];
            m[4] = (xy - wz) * s[1]; m[5] = (1 - (xx + zz)) * s[1]; m[6] = (yz + wx) * s[1];
            m[8] = (xz + wy) * s[2]; m[9] = (yz - wx) * s[2]; m[10] = (1 - (xx + yy)) * s[2];
            m[12] = t[0]; m[13] = t[1]; m[14] = t[2]; m[15] = 1;
            return m;
        },
        alih: function (x, y, z) { var m = M4.identiti(); m[12] = x; m[13] = y; m[14] = z; return m; },
        titik: function (m, p) {
            var x = p[0], y = p[1], z = p[2];
            return [m[0] * x + m[4] * y + m[8] * z + m[12], m[1] * x + m[5] * y + m[9] * z + m[13],
                    m[2] * x + m[6] * y + m[10] * z + m[14], m[3] * x + m[7] * y + m[11] * z + m[15]];
        },
        normal: function (m) {   // 3x3 kiri-atas (cukup untuk translasi / putaran / skala seragam)
            return new Float32Array([m[0], m[1], m[2], m[4], m[5], m[6], m[8], m[9], m[10]]);
        }
    };

    function hexKeRgb(hex) {
        var n = parseInt(hex.slice(1), 16);
        return [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255];
    }

    // Palet status tetap (sama seperti Pemuka Kenderaan): baik / amaran / kritikal, kelabu untuk lupus.
    // Warna tidak pernah berdiri sendiri: setiap status juga ditulis sebagai teks.
    var WARNA_TAHAP = { siaga: '#0aac23', tindakan: '#fbb315', tidak_siaga: '#dc3c3d', lupus: '#64748b' };
    var RGB_TAHAP = {};
    Object.keys(WARNA_TAHAP).forEach(function (k) { RGB_TAHAP[k] = hexKeRgb(WARNA_TAHAP[k]); });
    var TEKS_TAHAP = { siaga: 'Siaga', tindakan: 'Perlu Tindakan', tidak_siaga: 'Tidak Siaga', lupus: 'Lupus' };
    var IKON_LABEL = { ok: 'fa-check-circle', amaran: 'fa-exclamation-triangle', bahaya: 'fa-times-circle', kosong: 'fa-minus-circle' };
    var WARNA_SIREN = [[99, 141, 215], [58, 78, 195]];   // warna lampu biru ambulans dalam colormap Kenney
    var LATAR = [0.953, 0.961, 0.973];
    var KUNCI_2D = 'ybtmk_pemapar_2d';

    // ── Pembayang (GLSL ES 1.0 / WebGL 1 untuk sokongan pelayar paling luas) ──
    var VS_MODEL = [
        'attribute vec3 aPos; attribute vec3 aNorm; attribute vec2 aUv;',
        'uniform mat4 uModel; uniform mat4 uVP; uniform mat3 uNormal;',
        'varying vec3 vNorm; varying vec2 vUv; varying vec3 vPos;',
        'void main() {',
        '  vec4 p = uModel * vec4(aPos, 1.0);',
        '  vPos = p.xyz; vNorm = uNormal * aNorm; vUv = aUv;',
        '  gl_Position = uVP * p;',
        '}'].join('\n');
    var FS_MODEL = [
        'precision mediump float;',
        'varying vec3 vNorm; varying vec2 vUv; varying vec3 vPos;',
        'uniform sampler2D uTex; uniform float uGunaTex; uniform vec4 uWarna; uniform vec3 uCahaya;',
        'uniform float uSiren; uniform float uKiri; uniform float uKanan; uniform float uTengahX;',
        'uniform vec3 uSirenA; uniform vec3 uSirenB; uniform float uSorot;',
        'void main() {',
        '  vec4 t = uGunaTex > 0.5 ? texture2D(uTex, vUv) : vec4(1.0);',
        '  vec3 asas = t.rgb * uWarna.rgb;',
        '  vec3 n = normalize(vNorm);',
        '  if (!gl_FrontFacing) n = -n;',
        '  float langit = 0.5 + 0.5 * n.y;',
        '  vec3 ambien = mix(vec3(0.46, 0.44, 0.50), vec3(0.88, 0.90, 0.95), langit);',
        '  float terus = max(dot(n, normalize(uCahaya)), 0.0);',
        '  vec3 warna = asas * (ambien * 0.82 + vec3(1.0, 0.97, 0.92) * terus * 0.55);',
        '  if (uSiren > 0.5) {',
        '    float d = min(distance(t.rgb, uSirenA), distance(t.rgb, uSirenB));',
        '    if (d < 0.07) {',
        '      float nyala = vPos.x < uTengahX ? uKiri : uKanan;',
        '      warna = mix(warna, vec3(0.62, 0.86, 1.0), nyala) + vec3(0.15, 0.30, 0.55) * nyala;',
        '    }',
        '  }',
        '  warna = mix(warna, vec3(1.0), uSorot * 0.16);',
        '  gl_FragColor = vec4(warna, uWarna.a * t.a);',
        '}'].join('\n');
    var VS_RATA = [
        'attribute vec3 aPos; attribute vec4 aWarna;',
        'uniform mat4 uModel; uniform mat4 uVP;',
        'varying vec4 vWarna;',
        'void main() { vWarna = aWarna; gl_Position = uVP * uModel * vec4(aPos, 1.0); }'].join('\n');
    var FS_RATA = [
        'precision mediump float;',
        'varying vec4 vWarna; uniform vec4 uDarab;',
        'void main() { gl_FragColor = vWarna * uDarab; }'].join('\n');

    // ── Pembaca GLB (subset glTF 2.0 yang digunakan oleh model Kenney) ──────
    var KOMPONEN = { 5120: Int8Array, 5121: Uint8Array, 5122: Int16Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array };
    var BIL_KOMPONEN = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };
    var NORMALISASI = { 5120: 127, 5121: 255, 5122: 32767, 5123: 65535 };

    function huraiGlb(buf) {
        var dv = new DataView(buf);
        if (buf.byteLength < 20 || dv.getUint32(0, true) !== 0x46546C67) throw new Error('Bukan fail GLB');
        if (dv.getUint32(4, true) !== 2) throw new Error('Versi glTF tidak disokong');
        var off = 12, json = null, bin = null;
        while (off + 8 <= buf.byteLength) {
            var panjang = dv.getUint32(off, true), jenis = dv.getUint32(off + 4, true);
            var isi = buf.slice(off + 8, off + 8 + panjang);
            if (jenis === 0x4E4F534A) json = JSON.parse(new TextDecoder().decode(isi));
            else if (jenis === 0x004E4942) bin = isi;
            off += 8 + panjang;
        }
        if (!json || !bin) throw new Error('Kandungan GLB tidak lengkap');
        return { json: json, bin: bin };
    }

    function bacaAkses(gltf, i) {
        var a = gltf.json.accessors[i], bv = gltf.json.bufferViews[a.bufferView];
        var Jenis = KOMPONEN[a.componentType], n = BIL_KOMPONEN[a.type];
        if (!Jenis || !n || !bv) throw new Error('Jenis data model tidak disokong');
        var saiz = Jenis.BYTES_PER_ELEMENT, mula = (bv.byteOffset || 0) + (a.byteOffset || 0);
        var langkah = bv.byteStride || n * saiz;
        if (langkah === n * saiz) return new Jenis(gltf.bin, mula, a.count * n);
        var keluar = new Jenis(a.count * n);
        for (var k = 0; k < a.count; k++) keluar.set(new Jenis(gltf.bin, mula + k * langkah, n), k * n);
        return keluar;
    }

    function bacaAtribut(gltf, i) {   // atribut bucu sentiasa Float32 untuk vertexAttribPointer
        var arr = bacaAkses(gltf, i), a = gltf.json.accessors[i];
        if (arr instanceof Float32Array) return arr;
        var bahagi = a.normalized ? (NORMALISASI[a.componentType] || 1) : 1, f = new Float32Array(arr.length);
        for (var k = 0; k < arr.length; k++) f[k] = arr[k] / bahagi;
        return f;
    }

    function muatImej(url) {
        return new Promise(function (ok, gagal) {
            var im = new Image();
            im.onload = function () { ok(im); };
            im.onerror = function () { gagal(new Error('Tekstur gagal dimuatkan')); };
            im.src = url;
        });
    }

    function ambilGlb(url) {
        return fetch(url, { credentials: 'same-origin' }).then(function (res) {
            if (!res.ok) throw new Error('Model 3D gagal dimuatkan (' + res.status + ')');
            return res.arrayBuffer();
        }).then(huraiGlb);
    }

    // ── Geometri prosedur: lantai, bayang, pad status, cahaya siren ─────────
    function cakera(segmen, tengah, tepi) {
        var p = [], w = [];
        for (var i = 0; i < segmen; i++) {
            var a0 = i / segmen * Math.PI * 2, a1 = (i + 1) / segmen * Math.PI * 2;
            p.push(0, 0, 0, Math.cos(a0), 0, Math.sin(a0), Math.cos(a1), 0, Math.sin(a1));
            w.push.apply(w, tengah.concat(tepi, tepi));
        }
        return { pos: new Float32Array(p), warna: new Float32Array(w) };
    }
    function cincin(dalam, luar, segmen, wDalam, wLuar) {
        var p = [], w = [];
        for (var i = 0; i < segmen; i++) {
            var a0 = i / segmen * Math.PI * 2, a1 = (i + 1) / segmen * Math.PI * 2;
            var c0 = Math.cos(a0), s0 = Math.sin(a0), c1 = Math.cos(a1), s1 = Math.sin(a1);
            p.push(c0 * dalam, 0, s0 * dalam, c0 * luar, 0, s0 * luar, c1 * luar, 0, s1 * luar,
                   c0 * dalam, 0, s0 * dalam, c1 * luar, 0, s1 * luar, c1 * dalam, 0, s1 * dalam);
            w.push.apply(w, wDalam.concat(wLuar, wLuar, wDalam, wLuar, wDalam));
        }
        return { pos: new Float32Array(p), warna: new Float32Array(w) };
    }
    // Jalur di antara dua superelips (petak bersudut bulat) - bentuk "petak parkir" di bawah kenderaan
    function jalurSuper(a, b, d0, d1, w0, w1, segmen) {
        var p = [], w = [];
        var titik = function (t, d) {
            var c = Math.cos(t), s = Math.sin(t);
            return [(a + d) * (c < 0 ? -1 : 1) * Math.sqrt(Math.abs(c)), (b + d) * (s < 0 ? -1 : 1) * Math.sqrt(Math.abs(s))];
        };
        for (var i = 0; i < segmen; i++) {
            var t0 = i / segmen * Math.PI * 2, t1 = (i + 1) / segmen * Math.PI * 2;
            var p0 = titik(t0, d0), q0 = titik(t0, d1), p1 = titik(t1, d0), q1 = titik(t1, d1);
            p.push(p0[0], 0, p0[1], q0[0], 0, q0[1], q1[0], 0, q1[1], p0[0], 0, p0[1], q1[0], 0, q1[1], p1[0], 0, p1[1]);
            w.push.apply(w, w0.concat(w1, w1, w0, w1, w0));
        }
        return { pos: new Float32Array(p), warna: new Float32Array(w) };
    }
    function kipasXY(segmen, tengah, tepi) {   // cakera menghadap kamera (cahaya siren)
        var p = [], w = [];
        for (var i = 0; i < segmen; i++) {
            var a0 = i / segmen * Math.PI * 2, a1 = (i + 1) / segmen * Math.PI * 2;
            p.push(0, 0, 0, Math.cos(a0), Math.sin(a0), 0, Math.cos(a1), Math.sin(a1), 0);
            w.push.apply(w, tengah.concat(tepi, tepi));
        }
        return { pos: new Float32Array(p), warna: new Float32Array(w) };
    }

    function gaya() {
        if (document.getElementById('pemapar3d-gaya')) return;
        var s = document.createElement('style');
        s.id = 'pemapar3d-gaya';
        s.textContent = [
            '[data-pemapar3d] [hidden]{display:none!important}',
            '.p3d-kanvas{position:absolute;inset:0;width:100%;height:100%;display:block;outline:none;touch-action:pan-y;cursor:grab}',
            '.p3d-kanvas:active{cursor:grabbing}.p3d-kanvas.p3d-boleh-klik{cursor:pointer}',
            '.p3d-kanvas:focus-visible{box-shadow:inset 0 0 0 3px rgba(37,99,235,.55)}',
            '.p3d-lapisan{position:absolute;inset:0;pointer-events:none;overflow:hidden}',
            '.p3d-garis{position:absolute;inset:0;width:100%;height:100%;overflow:visible}',
            '.p3d-garis line{stroke:#94a3b8;stroke-width:1.25}.p3d-garis circle{fill:#475569;stroke:#fff;stroke-width:1.5}',
            '.p3d-label{position:absolute;left:0;top:0;transform:translate(-50%,-100%);white-space:nowrap;font-size:11px;line-height:1.3;',
            'background:rgba(255,255,255,.95);border:1px solid #e2e8f0;border-left:3px solid #94a3b8;border-radius:10px;padding:5px 9px;',
            'box-shadow:0 4px 14px rgba(15,23,42,.12);color:#334155;transition:opacity .15s}',
            '.p3d-label b{display:flex;align-items:center;gap:5px;font-size:9px;letter-spacing:.06em;text-transform:uppercase;color:#64748b;font-weight:800}',
            '.p3d-label b i{font-size:10px;color:#94a3b8}',
            '.p3d-label span{display:block;font-weight:700;color:#1e293b}',
            '.p3d-label[data-tahap=ok]{border-left-color:#0aac23}.p3d-label[data-tahap=ok] b i{color:#0aac23}',
            '.p3d-label[data-tahap=amaran]{border-left-color:#fbb315}.p3d-label[data-tahap=amaran] b i{color:#d97706}',
            '.p3d-label[data-tahap=bahaya]{border-left-color:#dc3c3d}.p3d-label[data-tahap=bahaya] b i{color:#dc3c3d}',
            '.p3d-label[data-tahap=bahaya] span{color:#b91c1c}',
            '.p3d-label[data-tahap=kosong] span{color:#64748b;font-style:italic;font-weight:600}',
            '.p3d-label.p3d-garaj{border-left-width:1px;padding:4px 8px;text-align:left}',
            '.p3d-label.p3d-garaj b{font-size:11px;letter-spacing:0;text-transform:none;color:#0f172a}',
            '.p3d-label.p3d-utama{border:2px solid #1d4ed8}',
            '.p3d-label.p3d-tersembunyi{opacity:0}',
            '.p3d-label.p3d-terlindung{opacity:.4}',
            '.p3d-tahap{display:inline-flex!important;align-items:center;gap:5px;font-size:10px;font-weight:800;letter-spacing:.03em;',
            'text-transform:uppercase;color:#334155!important;font-style:normal!important}',
            '.p3d-titik{width:9px;height:9px;border-radius:50%;display:inline-block;flex:none}',
            '.p3d-alat{position:absolute;right:10px;bottom:10px;display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end;z-index:5;max-width:calc(100% - 20px)}',
            '.p3d-btn{pointer-events:auto;height:32px;min-width:32px;padding:0 9px;border-radius:9px;border:1px solid #e2e8f0;background:rgba(255,255,255,.94);',
            'color:#334155;font-size:12px;font-weight:700;display:inline-flex;align-items:center;justify-content:center;gap:6px;cursor:pointer;',
            'box-shadow:0 2px 8px rgba(15,23,42,.08)}',
            '.p3d-btn:hover{background:#fff;color:#1d4ed8}.p3d-btn:focus-visible{outline:2px solid #1d4ed8;outline-offset:2px}',
            '.p3d-btn[aria-pressed=true]{background:#eff6ff;color:#1d4ed8;border-color:#bfdbfe}',
            '.p3d-btn:disabled{opacity:.55;cursor:wait}',
            '.p3d-cip{position:absolute;left:10px;top:10px;z-index:5;display:flex;align-items:center;gap:8px;background:rgba(255,255,255,.94);',
            'border:1px solid #e2e8f0;border-radius:12px;padding:6px 10px;font-size:12px;font-weight:800;color:#0f172a;',
            'box-shadow:0 2px 8px rgba(15,23,42,.08);max-width:calc(100% - 20px)}',
            '.p3d-cip small{font-size:10px;font-weight:600;color:#64748b}',
            '.p3d-petunjuk{position:absolute;left:50%;bottom:54px;transform:translateX(-50%);z-index:4;background:rgba(15,23,42,.78);color:#fff;',
            'font-size:11px;font-weight:600;padding:5px 10px;border-radius:999px;transition:opacity .4s;pointer-events:none;white-space:nowrap}',
            '.p3d-muat{position:absolute;inset:0;z-index:6;display:flex;align-items:center;justify-content:center;gap:10px;font-size:12px;',
            'font-weight:700;color:#475569;background:rgba(241,245,249,.55)}',
            '.p3d-muat::before{content:"";width:18px;height:18px;border-radius:50%;border:3px solid #cbd5e1;border-top-color:#1d4ed8;',
            'animation:p3dputar .8s linear infinite}',
            '@keyframes p3dputar{to{transform:rotate(360deg)}}',
            '@media (prefers-reduced-motion:reduce){.p3d-muat::before{animation:none}}',
            '.p3d-nota{position:absolute;left:10px;bottom:10px;z-index:5;font-size:11px;color:#475569;background:rgba(255,255,255,.92);',
            'border:1px solid #e2e8f0;border-radius:8px;padding:4px 8px;max-width:calc(100% - 90px)}',
            '@media (max-width:640px){.p3d-petunjuk{white-space:normal;text-align:center;width:max-content;max-width:calc(100% - 24px)}}',
            '@media (max-width:420px){.p3d-zum{display:none!important}}'   /* telefon: satu baris butang; klik dua kali = set semula */
        ].join('');
        document.head.appendChild(s);
    }

    function el(tag, kelas, teks) {
        var e = document.createElement(tag);
        if (kelas) e.className = kelas;
        if (teks !== undefined && teks !== null) e.textContent = teks;
        return e;
    }

    function pilStatus(tahap, label) {   // titik berwarna + teks status (warna tidak pernah bersendirian)
        var s = el('span', 'p3d-tahap');
        var t = el('i', 'p3d-titik');
        t.style.background = WARNA_TAHAP[tahap] || WARNA_TAHAP.lupus;
        t.setAttribute('aria-hidden', 'true');
        s.appendChild(t);
        s.appendChild(document.createTextNode(TEKS_TAHAP[tahap] || label || ''));
        return s;
    }

    function bacaSuka2D() { try { return localStorage.getItem(KUNCI_2D) === '1'; } catch (e) { return false; } }
    function simpanSuka2D(v) {
        try { if (v) localStorage.setItem(KUNCI_2D, '1'); else localStorage.removeItem(KUNCI_2D); } catch (e) { /* abai */ }
    }
    function urlDalaman(u) { return typeof u === 'string' && u.charAt(0) === '/' && u.charAt(1) !== '/' && u.charAt(1) !== '\\'; }

    // ══════════════════════════════════════════════════════════════════════
    function Pemapar(bekas, data) {
        this.bekas = bekas;
        this.data = data;
        this.sandaran = bekas.querySelector('[data-p3d-2d]');
        this.kurangGerak = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
        this.sentuh = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
        this.modGaraj = false;
        this.tunjukLabel = true;
        this.labelDipaksa = false;
        this.putarAuto = !this.kurangGerak;
        this.kelihatan = true;
        this.raf = null;
        this.terakhirLukis = 0;
        this.terakhirSentuh = 0;
        this.seret = false;
        this.halaju = { az: 0, el: 0 };
        this.model = {};           // cache: url model -> Promise(model GPU)
        this.cacheGelang = {};     // cache: saiz pad -> geometri GPU
        this.instans = [];
        this.label = [];
        this.sorot = -1;
        this.saiz = { w: 1, h: 1 };
        this.tamat = false;
    }

    Pemapar.prototype.mula = function () {
        gaya();
        this.alat = el('div', 'p3d-alat');
        var self = this;
        this.btn3D = this.butang('fa-cube', '3D', 'Tukar ke paparan 3D', function () { simpanSuka2D(false); self.mula3D(); });
        this.btn3D.hidden = true;
        this.alat.appendChild(this.btn3D);
        this.bekas.appendChild(this.alat);
        if (bacaSuka2D()) { this.paparan2D(false); return Promise.resolve(); }
        return this.mula3D();
    };

    Pemapar.prototype.bolehWebGL = function () {
        if (this.gl) return !this.gl.isContextLost();
        if (this._tiadaWebGL) return false;          // percubaan getContext sebelum ini gagal
        return !!window.WebGLRenderingContext;       // semakan murah, tanpa mencipta konteks tambahan
    };

    Pemapar.prototype.butang = function (ikon, teks, tajuk, tindakan) {
        var b = el('button', 'p3d-btn');
        b.type = 'button';
        b.title = tajuk;
        b.setAttribute('aria-label', tajuk);
        if (ikon) { var i = el('i', 'fas ' + ikon); i.setAttribute('aria-hidden', 'true'); b.appendChild(i); }
        if (teks) b.appendChild(el('span', '', teks));
        b.addEventListener('click', function (e) { e.stopPropagation(); tindakan(); });
        return b;
    };

    Pemapar.prototype.tunjukAlat = function (tunjuk) {
        (this.alatButang || []).forEach(function (b) { b.hidden = !tunjuk; });
    };

    Pemapar.prototype.paparan2D = function (simpan, nota) {
        this.tamat = true;
        if (this.raf) { cancelAnimationFrame(this.raf); this.raf = null; }
        this.terakhirLukis = 0;
        [this.kanvas, this.lapisan, this.cip, this.petunjuk].forEach(function (e) { if (e) e.hidden = true; });
        if (this.muat) { this.muat.remove(); this.muat = null; }
        this.tunjukAlat(false);
        this.btn3D.hidden = !this.bolehWebGL();
        if (this.sandaran) this.sandaran.hidden = false;
        if (this.nota) { this.nota.remove(); this.nota = null; }
        if (nota) {
            this.nota = el('div', 'p3d-nota', nota);
            this.nota.setAttribute('role', 'status');
            this.bekas.appendChild(this.nota);
        }
        if (simpan) simpanSuka2D(true);
        this.bekas.setAttribute('data-p3d-keadaan', '2d');
    };

    Pemapar.prototype.sediakanGL = function () {
        var self = this, kanvas = el('canvas', 'p3d-kanvas');
        var u = this.data.utama || {};
        kanvas.tabIndex = 0;
        kanvas.setAttribute('role', 'img');
        kanvas.setAttribute('aria-label', 'Model 3D ' + (u.jenis_label || 'kenderaan') + ' ' + (u.plat || '') +
            ', status kesiagaan ' + (TEKS_TAHAP[u.tahap] || '') + '. Gunakan kekunci anak panah untuk memusing, + dan - untuk zum.');
        var opsyen = { antialias: true, alpha: false, preserveDrawingBuffer: false, powerPreference: 'low-power' };
        var gl = null;
        try { gl = kanvas.getContext('webgl', opsyen) || kanvas.getContext('experimental-webgl', opsyen); } catch (e) { gl = null; }
        if (!gl) {
            this._tiadaWebGL = true;
            this.paparan2D(false, 'Pelayar ini tidak menyokong paparan 3D - memaparkan gambar 2D.');
            return false;
        }
        this.gl = gl;
        try {
            this.extUint = gl.getExtension('OES_element_index_uint');
            this.progModel = this.kompil(VS_MODEL, FS_MODEL, ['aPos', 'aNorm', 'aUv']);
            this.progRata = this.kompil(VS_RATA, FS_RATA, ['aPos', 'aWarna']);
            this.binaGeometri();
        } catch (e) {
            if (window.console) console.warn('Pemapar 3D:', e);
            this.gl = null;
            this._tiadaWebGL = true;
            this.paparan2D(false, 'Paparan 3D tidak dapat dimulakan - memaparkan gambar 2D.');
            return false;
        }
        this.kanvas = kanvas;
        this.lapisan = el('div', 'p3d-lapisan');
        this.bekas.insertBefore(kanvas, this.alat);
        this.bekas.insertBefore(this.lapisan, this.alat);
        kanvas.addEventListener('webglcontextlost', function (e) {
            e.preventDefault();
            self.paparan2D(false, 'Paparan 3D terhenti - memaparkan gambar 2D. Muat semula halaman untuk mencuba lagi.');
        });
        this.binaKawalan();
        this.binaAlat();
        return true;
    };

    Pemapar.prototype.mula3D = function () {
        var self = this;
        this.tamat = false;
        this.btn3D.hidden = true;
        if (this.nota) { this.nota.remove(); this.nota = null; }
        if (!this.gl && !this.sediakanGL()) return Promise.resolve();
        this.kanvas.hidden = false;
        this.lapisan.hidden = false;
        if (!this.muat) {
            this.muat = el('div', 'p3d-muat', 'Memuatkan model 3D…');
            this.muat.setAttribute('role', 'status');
            this.bekas.appendChild(this.muat);
        }
        this.bekas.setAttribute('data-p3d-keadaan', 'memuat');
        return this.sediakanAdegan(false).then(function () {
            if (self.tamat) return;
            if (self.sandaran) self.sandaran.hidden = true;
            if (self.muat) { self.muat.remove(); self.muat = null; }
            self.tunjukAlat(true);
            self.bekas.setAttribute('data-p3d-keadaan', '3d');
            self.saizSemula();
            self.tetapKamera(false);
            self.tunjukPetunjuk();
            self.mintaLukis();
        }).catch(function (ralat) {
            if (window.console) console.warn('Pemapar 3D:', ralat);
            self.paparan2D(false, 'Model 3D tidak dapat dimuatkan - memaparkan gambar 2D.');
        });
    };

    // ── Program & geometri ────────────────────────────────────────────────
    Pemapar.prototype.kompil = function (vs, fs, atribut) {
        var gl = this.gl;
        var bayang = function (jenis, sumber) {
            var s = gl.createShader(jenis);
            gl.shaderSource(s, sumber);
            gl.compileShader(s);
            if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error('Pembayang: ' + gl.getShaderInfoLog(s));
            return s;
        };
        var p = gl.createProgram();
        gl.attachShader(p, bayang(gl.VERTEX_SHADER, vs));
        gl.attachShader(p, bayang(gl.FRAGMENT_SHADER, fs));
        atribut.forEach(function (nama, i) { gl.bindAttribLocation(p, i, nama); });
        gl.linkProgram(p);
        if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error('Program: ' + gl.getProgramInfoLog(p));
        var u = {}, bil = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
        for (var i = 0; i < bil; i++) { var info = gl.getActiveUniform(p, i); u[info.name] = gl.getUniformLocation(p, info.name); }
        return { p: p, u: u };
    };

    Pemapar.prototype.penimbal = function (data, sasaran) {
        var gl = this.gl, b = gl.createBuffer();
        gl.bindBuffer(sasaran || gl.ARRAY_BUFFER, b);
        gl.bufferData(sasaran || gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
        return b;
    };

    Pemapar.prototype.geoRata = function (g) {
        return { pos: this.penimbal(g.pos), warna: this.penimbal(g.warna), bil: g.pos.length / 3 };
    };

    Pemapar.prototype.binaGeometri = function () {
        var l = LATAR;
        this.geoLantai = this.geoRata(cakera(72, [0.82, 0.86, 0.91, 0.9], [l[0], l[1], l[2], 0]));
        this.geoGaris = this.geoRata(cincin(0.996, 1.0, 120, [0.58, 0.64, 0.72, 0.3], [0.58, 0.64, 0.72, 0.3]));
        this.geoBayang = this.geoRata(cakera(48, [0.06, 0.08, 0.12, 0.38], [0.06, 0.08, 0.12, 0]));
        this.geoCahaya = this.geoRata(kipasXY(20, [0.70, 0.88, 1.0, 0.95], [0.40, 0.65, 1.0, 0]));
    };

    Pemapar.prototype.gelangUntuk = function (a, b) {   // pad status ikut saiz kenderaan (cache)
        var kunci = a.toFixed(2) + 'x' + b.toFixed(2);
        if (!this.cacheGelang[kunci]) {
            var putih = function (al) { return [1, 1, 1, al]; };
            this.cacheGelang[kunci] = {
                dalam: this.geoRata(jalurSuper(a, b, -0.24, 0, putih(0), putih(0.30), 128)),
                garis: this.geoRata(jalurSuper(a, b, 0, 0.06, putih(1), putih(1), 128)),
                luar: this.geoRata(jalurSuper(a, b, 0.06, 0.42, putih(0.42), putih(0), 128))
            };
        }
        return this.cacheGelang[kunci];
    };

    Pemapar.prototype.tekstur = function () {
        var self = this, gl = this.gl;
        if (this._tekstur) return this._tekstur;
        this._tekstur = muatImej(this.data.tekstur).then(function (im) {
            var t = gl.createTexture();
            gl.bindTexture(gl.TEXTURE_2D, t);
            gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);   // UV glTF bermula di bucu kiri-atas imej
            gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, im);
            // Palet warna: NEAREST supaya setiap petak warna kekal tepat dan tajam
            gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
            gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
            gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
            gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
            try {
                var c = document.createElement('canvas');
                c.width = im.naturalWidth; c.height = im.naturalHeight;
                var cx = c.getContext('2d');
                cx.drawImage(im, 0, 0);
                self.piksel = { data: cx.getImageData(0, 0, c.width, c.height).data, w: c.width, h: c.height };
            } catch (e) { self.piksel = null; }
            return t;
        });
        return this._tekstur;
    };

    Pemapar.prototype.muatModel = function (jenis) {
        var self = this, gl = this.gl, senarai = this.data.model || {};
        var url = senarai[jenis] || senarai.kereta;
        if (!url) return Promise.reject(new Error('Tiada model untuk jenis ' + jenis));
        if (this.model[url]) return this.model[url];
        this.model[url] = Promise.all([ambilGlb(url), this.tekstur()]).then(function (hasil) {
            var gltf = hasil[0], tekstur = hasil[1], json = gltf.json;
            var model = { primitif: [], min: [Infinity, Infinity, Infinity], max: [-Infinity, -Infinity, -Infinity], lampu: [] };
            var titikSiren = [], sampel = [];   // sampel: [z, y] bucu - profil ketinggian untuk meletakkan titik label di atas bumbung
            var adegan = json.scenes[json.scene || 0];
            var lawat = function (iNod, induk) {
                var nod = json.nodes[iNod];
                var tempatan = nod.matrix ? new Float32Array(nod.matrix) : M4.gubah(nod.translation, nod.rotation, nod.scale);
                var dunia = M4.darab(induk, tempatan);
                if (nod.mesh !== undefined) {
                    json.meshes[nod.mesh].primitives.forEach(function (p) {
                        if ((p.mode === undefined ? 4 : p.mode) !== 4 || p.attributes.POSITION === undefined) return;
                        var pos = bacaAtribut(gltf, p.attributes.POSITION);
                        var bil = pos.length / 3;
                        for (var sv = 0; sv < bil; sv++) {
                            var qs = M4.titik(dunia, [pos[sv * 3], pos[sv * 3 + 1], pos[sv * 3 + 2]]);
                            sampel.push(qs[2], qs[1]);
                        }
                        var norm = p.attributes.NORMAL !== undefined ? bacaAtribut(gltf, p.attributes.NORMAL) : new Float32Array(bil * 3);
                        var uv = p.attributes.TEXCOORD_0 !== undefined ? bacaAtribut(gltf, p.attributes.TEXCOORD_0) : new Float32Array(bil * 2);
                        var indeks = p.indices !== undefined ? bacaAkses(gltf, p.indices) : null;
                        var jenisIndeks = null;
                        if (indeks) {
                            if (indeks instanceof Uint8Array) jenisIndeks = gl.UNSIGNED_BYTE;
                            else if (indeks instanceof Uint16Array) jenisIndeks = gl.UNSIGNED_SHORT;
                            else if (self.extUint) jenisIndeks = gl.UNSIGNED_INT;
                            else if (bil <= 65536) { indeks = Uint16Array.from(indeks); jenisIndeks = gl.UNSIGNED_SHORT; }
                            else return;   // terlalu besar untuk peranti ini - abaikan bahagian ini
                        }
                        var bahan = (p.material !== undefined && json.materials) ? json.materials[p.material] : {};
                        var pbr = (bahan && bahan.pbrMetallicRoughness) || {};
                        // Kotak sempadan dalam ruang model
                        var a = json.accessors[p.attributes.POSITION], mn = a.min, mx = a.max;
                        if (!mn || !mx) {
                            mn = [Infinity, Infinity, Infinity]; mx = [-Infinity, -Infinity, -Infinity];
                            for (var v = 0; v < bil; v++) for (var k = 0; k < 3; k++) { mn[k] = Math.min(mn[k], pos[v * 3 + k]); mx[k] = Math.max(mx[k], pos[v * 3 + k]); }
                        }
                        for (var s = 0; s < 8; s++) {
                            var q = M4.titik(dunia, [s & 1 ? mx[0] : mn[0], s & 2 ? mx[1] : mn[1], s & 4 ? mx[2] : mn[2]]);
                            for (var kk = 0; kk < 3; kk++) { model.min[kk] = Math.min(model.min[kk], q[kk]); model.max[kk] = Math.max(model.max[kk], q[kk]); }
                        }
                        // Lampu siren ambulans: bucu yang UV-nya jatuh pada warna biru lampu dalam colormap
                        if (jenis === 'ambulan' && self.piksel) {
                            var px = self.piksel;
                            for (var t = 0; t < bil; t++) {
                                var ux = Math.min(px.w - 1, Math.max(0, Math.floor(uv[t * 2] * px.w)));
                                var uy = Math.min(px.h - 1, Math.max(0, Math.floor(uv[t * 2 + 1] * px.h)));
                                var o = (uy * px.w + ux) * 4;
                                for (var w = 0; w < WARNA_SIREN.length; w++) {
                                    var ws = WARNA_SIREN[w];
                                    if (Math.abs(px.data[o] - ws[0]) + Math.abs(px.data[o + 1] - ws[1]) + Math.abs(px.data[o + 2] - ws[2]) < 24) {
                                        titikSiren.push(M4.titik(dunia, [pos[t * 3], pos[t * 3 + 1], pos[t * 3 + 2]]));
                                        break;
                                    }
                                }
                            }
                        }
                        model.primitif.push({
                            dunia: dunia,
                            pos: self.penimbal(pos), norm: self.penimbal(norm), uv: self.penimbal(uv),
                            indeks: indeks ? self.penimbal(indeks, gl.ELEMENT_ARRAY_BUFFER) : null,
                            bil: indeks ? indeks.length : bil, jenisIndeks: jenisIndeks,
                            warna: pbr.baseColorFactor || [1, 1, 1, 1],
                            tekstur: pbr.baseColorTexture ? tekstur : null
                        });
                    });
                }
                (nod.children || []).forEach(function (c) { lawat(c, dunia); });
            };
            adegan.nodes.forEach(function (n) { lawat(n, M4.identiti()); });
            if (!model.primitif.length) throw new Error('Model 3D kosong');
            model.tengah = [(model.min[0] + model.max[0]) / 2, (model.min[1] + model.max[1]) / 2, (model.min[2] + model.max[2]) / 2];
            // Profil ketinggian sepanjang kenderaan (12 jalur): tinggi bumbung kabin vs kotak berbeza
            var BIN = 12, profil = [], z0 = model.min[2], dz = (model.max[2] - model.min[2]) / BIN || 1;
            for (var b = 0; b < BIN; b++) profil.push(-Infinity);
            for (var si = 0; si < sampel.length; si += 2) {
                var jb = Math.min(BIN - 1, Math.max(0, Math.floor((sampel[si] - z0) / dz)));
                if (sampel[si + 1] > profil[jb]) profil[jb] = sampel[si + 1];
            }
            model.tinggiPada = function (z) {
                var jb = Math.min(BIN - 1, Math.max(0, Math.floor((z - z0) / dz)));
                return profil[jb] > -Infinity ? profil[jb] : model.max[1];
            };
            // Kumpulkan titik siren: kiri/kanan x hadapan/belakang -> satu sumber cahaya setiap kumpulan
            if (titikSiren.length) {
                var kumpulan = {};
                titikSiren.forEach(function (q) {
                    var kunci = (q[0] < model.tengah[0] ? 'k' : 'n') + (q[2] < model.tengah[2] ? 'b' : 'd');
                    var g = kumpulan[kunci] || (kumpulan[kunci] = { s: [0, 0, 0], n: 0, maxY: -Infinity, kiri: q[0] < model.tengah[0] });
                    g.s[0] += q[0]; g.s[1] += q[1]; g.s[2] += q[2]; g.n++; g.maxY = Math.max(g.maxY, q[1]);
                });
                Object.keys(kumpulan).forEach(function (k) {
                    var g = kumpulan[k];
                    model.lampu.push({ p: [g.s[0] / g.n, g.maxY + 0.02, g.s[2] / g.n], kiri: g.kiri });
                });
            }
            return model;
        });
        return this.model[url];
    };

    // ── Adegan: satu kenderaan, atau garaj (kenderaan lain di fasiliti yang sama) ──
    Pemapar.prototype.sediakanAdegan = function (garaj) {
        var self = this;
        var senarai = garaj ? (this.data.garaj || []) : [this.data.utama];
        return Promise.all(senarai.map(function (k) { return self.muatModel(k.jenis); })).then(function (model) {
            var n = senarai.length;
            var lajur = garaj ? (n <= 4 ? n : Math.ceil(Math.sqrt(n * 1.6))) : 1;
            var baris = Math.ceil(n / lajur);
            var lebarMaks = 0, panjangMaks = 0;
            model.forEach(function (m) {
                lebarMaks = Math.max(lebarMaks, m.max[0] - m.min[0]);
                panjangMaks = Math.max(panjangMaks, m.max[2] - m.min[2]);
            });
            var jarakX = lebarMaks + 1.4, jarakZ = panjangMaks + 1.9;
            self.instans = senarai.map(function (k, i) {
                var m = model[i];
                var px = garaj ? (i % lajur - (lajur - 1) / 2) * jarakX : 0;
                var pz = garaj ? (Math.floor(i / lajur) - (baris - 1) / 2) * jarakZ : 0;
                var o = [px - m.tengah[0], -m.min[1], pz - m.tengah[2]];
                var mat = M4.alih(o[0], o[1], o[2]);
                var lebar = (m.max[0] - m.min[0]) / 2, panjang = (m.max[2] - m.min[2]) / 2;
                return {
                    data: k, model: m, offset: o, pusat: [px, pz],
                    tinggi: m.max[1] - m.min[1], lebar: lebar, panjang: panjang,
                    prim: m.primitif.map(function (p) { var mm = M4.darab(mat, p.dunia); return { m: mm, n: M4.normal(mm) }; }),
                    kotak: { mn: [m.min[0] + o[0], m.min[1] + o[1], m.min[2] + o[2]], mx: [m.max[0] + o[0], m.max[1] + o[1], m.max[2] + o[2]] },
                    gelang: self.gelangUntuk(lebar + 0.3, panjang + 0.3)
                };
            });
            self.modGaraj = garaj;
            self.sorot = -1;
            self.binaLabel();
            if (self.btnGaraj) self.btnGaraj.setAttribute('aria-pressed', garaj ? 'true' : 'false');
            self.kemasCip();
        });
    };

    Pemapar.prototype.sempadanAdegan = function () {
        var mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
        this.instans.forEach(function (it) {
            for (var k = 0; k < 3; k++) { mn[k] = Math.min(mn[k], it.kotak.mn[k]); mx[k] = Math.max(mx[k], it.kotak.mx[k]); }
        });
        return {
            mn: mn, mx: mx, tinggi: mx[1],
            tengah: [(mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, (mn[2] + mx[2]) / 2],
            jejari: Math.hypot(mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2]) / 2
        };
    };

    Pemapar.prototype.kiraJarak = function () {   // jarak kamera supaya adegan muat (ikut nisbah kanvas)
        var aspek = Math.max(0.3, this.saiz.w / this.saiz.h);
        var sepV = this.fov / 2, sepH = Math.atan(Math.tan(sepV) * aspek);
        return this.sempadan.jejari / Math.sin(Math.min(sepV, sepH)) * (this.modGaraj ? 1.0 : 1.06);
    };

    Pemapar.prototype.tetapKamera = function (animasi) {
        this.sempadan = this.sempadanAdegan();
        this.fov = 32 * Math.PI / 180;
        var s = this.sempadan, jarak = this.kiraJarak();
        var sasaran = { az: this.modGaraj ? 0.36 : 0.78, el: this.modGaraj ? 0.52 : 0.34, jarak: jarak,
                        pusat: [s.tengah[0], s.tinggi * (this.modGaraj ? 0.35 : 0.55), s.tengah[2]] };
        this.hadJarak = [s.jejari * 1.25, jarak * 3];
        this.zumManual = false;
        if (animasi && this.kam && !this.kurangGerak) this.tween = { dari: this.salin(this.kam), ke: sasaran, t: 0 };
        else { this.kam = sasaran; this.tween = null; }
        this.halaju = { az: 0, el: 0 };
    };

    Pemapar.prototype.salin = function (k) { return { az: k.az, el: k.el, jarak: k.jarak, pusat: k.pusat.slice() }; };

    // ── Label terapung & cip status ───────────────────────────────────────
    var SVG = 'http://www.w3.org/2000/svg';

    Pemapar.prototype.binaLabel = function () {
        var self = this;
        while (this.lapisan.firstChild) this.lapisan.removeChild(this.lapisan.firstChild);
        this.label = [];
        this.svg = null;
        if (this.modGaraj) {
            this.instans.forEach(function (it, i) {
                var d = it.data, e = el('div', 'p3d-label p3d-garaj' + (d.utama ? ' p3d-utama' : ''));
                e.appendChild(el('b', '', d.plat));
                e.appendChild(pilStatus(d.tahap, d.label_tahap));
                self.lapisan.appendChild(e);
                self.label.push({ e: e, instans: i, utama: !!d.utama, dunia: [it.pusat[0], it.tinggi + 0.3, it.pusat[1]] });
            });
        } else {
            this.svg = document.createElementNS(SVG, 'svg');
            this.svg.setAttribute('class', 'p3d-garis');
            this.svg.setAttribute('aria-hidden', 'true');
            this.lapisan.appendChild(this.svg);   // di bawah label
            var it = this.instans[0], m = it.model, o = it.offset;
            var t = m.max[1] - m.min[1], pj = m.max[2] - m.min[2];
            // Servis: bumbung bahagian hadapan · Semakan: bumbung bahagian belakang · Odometer: bampar · Kontrak: sisi kiri.
            // Bumbung sentiasa kelihatan dari atas; titik hadapan/sisi dipudarkan apabila model dipusing membelakangi kamera.
            var zDepan = m.max[2] - pj * 0.22, zBelakang = m.min[2] + pj * 0.2;
            var normal = { atas: [0, 1, 0], hadapan: [0, 0, 1], belakang: [0, 1, 0], sisi: [1, 0, 0] };   // arah muka titik
            var kedudukan = {
                atas: [m.tengah[0], m.tinggiPada(zDepan) + 0.06, zDepan],
                hadapan: [m.tengah[0], m.min[1] + t * 0.42, m.max[2] + 0.12],
                belakang: [m.tengah[0], m.tinggiPada(zBelakang) + 0.06, zBelakang],
                sisi: [m.max[0] + 0.15, m.min[1] + t * 0.38, m.tengah[2] - pj * 0.22]
            };
            ((this.data.utama || {}).label || []).forEach(function (lb) {
                var e = el('div', 'p3d-label');
                var tahap = IKON_LABEL[lb.tahap] ? lb.tahap : 'kosong';
                e.setAttribute('data-tahap', tahap);
                var tajuk = el('b');
                var ikon = el('i', 'fas ' + IKON_LABEL[tahap]);
                ikon.setAttribute('aria-hidden', 'true');
                tajuk.appendChild(ikon);
                tajuk.appendChild(document.createTextNode(lb.teks || ''));
                e.appendChild(tajuk);
                e.appendChild(el('span', '', lb.nilai));
                self.lapisan.appendChild(e);
                var p = kedudukan[lb.kedudukan] || kedudukan.atas;
                var garis = document.createElementNS(SVG, 'line'), titik = document.createElementNS(SVG, 'circle');
                titik.setAttribute('r', '3');
                self.svg.appendChild(garis);
                self.svg.appendChild(titik);
                self.label.push({ e: e, instans: 0, utama: true, dunia: [p[0] + o[0], p[1] + o[1], p[2] + o[2]], garis: garis, titik: titik,
                                  normal: normal[lb.kedudukan] || normal.atas });
            });
        }
        // Saiz label diukur sekali; ukur semula selepas fon web siap dimuatkan
        if (document.fonts && document.fonts.ready && !this._fonDiikat) {
            this._fonDiikat = true;
            document.fonts.ready.then(function () { self.label.forEach(function (l) { l.w = l.h = 0; }); self.mintaLukis(); });
        }
        this.kemasLabelNampak();
    };

    Pemapar.prototype.kemasLabelNampak = function () {
        if (!this.lapisan) return;
        var sempit = this.bekas.clientWidth < 520 && !this.modGaraj;
        var tunjuk = this.tunjukLabel && (!sempit || this.labelDipaksa);
        this.lapisan.style.display = tunjuk ? '' : 'none';
        if (this.btnLabel) this.btnLabel.setAttribute('aria-pressed', tunjuk ? 'true' : 'false');
    };

    Pemapar.prototype.kemasCip = function () {
        if (!this.cip) {
            this.cip = el('div', 'p3d-cip');
            this.cip.setAttribute('aria-live', 'polite');
            this.bekas.appendChild(this.cip);
        }
        while (this.cip.firstChild) this.cip.removeChild(this.cip.firstChild);
        this.cip.hidden = false;
        if (this.modGaraj) {
            var teks = el('span', '', 'Garaj · ' + this.instans.length + ' kenderaan');
            this.cip.appendChild(teks);
            this.cip.appendChild(el('small', '', this.sentuh ? 'Ketik kenderaan untuk membuka' : 'Klik kenderaan untuk membuka'));
        } else {
            var u = this.data.utama || {};
            this.cip.appendChild(el('span', '', u.plat || ''));
            this.cip.appendChild(pilStatus(u.tahap, u.label_tahap));
        }
    };

    // ── Alat & kawalan ────────────────────────────────────────────────────
    Pemapar.prototype.binaAlat = function () {
        var self = this;
        this.alatButang = [];
        var tambah = function (b) { b.hidden = true; self.alat.insertBefore(b, self.btn3D); self.alatButang.push(b); return b; };
        var bilGaraj = (this.data.garaj || []).length;
        if (bilGaraj > 1) {
            this.btnGaraj = tambah(this.butang('fa-warehouse', 'Garaj (' + bilGaraj + ')',
                'Paparan garaj: kenderaan lain di fasiliti yang sama', function () { self.tukarGaraj(!self.modGaraj); }));
            this.btnGaraj.setAttribute('aria-pressed', 'false');
        }
        this.btnLabel = tambah(this.butang('fa-tags', '', 'Tunjuk / sorok label', function () {
            if (self.bekas.clientWidth < 520 && !self.modGaraj) {
                self.labelDipaksa = !(self.lapisan.style.display !== 'none');
                self.tunjukLabel = true;
            } else self.tunjukLabel = !self.tunjukLabel;
            self.kemasLabelNampak();
            self.mintaLukis();
        }));
        this.btnPutar = tambah(this.butang(this.putarAuto ? 'fa-pause' : 'fa-play', '', 'Hentikan / mulakan putaran automatik', function () {
            self.putarAuto = !self.putarAuto;
            self.terakhirSentuh = 0;
            self.kemasBtnPutar();
            self.mintaLukis();
        }));
        this.btnPutar.setAttribute('aria-pressed', this.putarAuto ? 'true' : 'false');
        tambah(this.butang('fa-minus', '', 'Zum keluar', function () { self.zum(1.2); })).classList.add('p3d-zum');
        tambah(this.butang('fa-plus', '', 'Zum masuk', function () { self.zum(1 / 1.2); })).classList.add('p3d-zum');
        tambah(this.butang('fa-undo', '', 'Set semula paparan', function () { self.tetapKamera(true); self.mintaLukis(); }));
        tambah(this.butang('fa-image', '2D', 'Tukar ke gambar 2D', function () { self.paparan2D(true); }));
    };

    Pemapar.prototype.kemasBtnPutar = function () {
        this.btnPutar.querySelector('i').className = 'fas ' + (this.putarAuto ? 'fa-pause' : 'fa-play');
        this.btnPutar.setAttribute('aria-pressed', this.putarAuto ? 'true' : 'false');
    };

    Pemapar.prototype.tukarGaraj = function (garaj) {
        var self = this;
        if (garaj === this.modGaraj || this.btnGaraj.disabled) return;
        this.btnGaraj.disabled = true;
        this.sediakanAdegan(garaj).then(function () {
            self.tetapKamera(false);
            self.mintaLukis();
        }).catch(function (e) {
            if (window.console) console.warn('Pemapar 3D (garaj):', e);
            self.tunjukPetunjuk('Sebahagian model garaj gagal dimuatkan', 3000);
        }).then(function () { self.btnGaraj.disabled = false; });
    };

    Pemapar.prototype.zum = function (f) {
        if (!this.kam) return;
        this.kam.jarak = Math.min(this.hadJarak[1], Math.max(this.hadJarak[0], this.kam.jarak * f));
        this.zumManual = true;
        this.tween = null;
        this.terakhirSentuh = performance.now();
        this.mintaLukis();
    };

    Pemapar.prototype.tunjukPetunjuk = function (teks, tempoh) {
        var self = this;
        if (!this.petunjuk) { this.petunjuk = el('div', 'p3d-petunjuk'); this.bekas.appendChild(this.petunjuk); }
        this.petunjuk.hidden = false;
        this.petunjuk.textContent = teks || (this.sentuh ? 'Leret ke kiri atau kanan untuk memusing'
            : 'Seret untuk memusing · Ctrl + skrol untuk zum · Klik dua kali untuk set semula');
        this.petunjuk.style.opacity = '1';
        clearTimeout(this._petunjukMasa);
        this._petunjukMasa = setTimeout(function () { self.petunjuk.style.opacity = '0'; }, tempoh || 4000);
    };

    Pemapar.prototype.binaKawalan = function () {
        var self = this, k = this.kanvas, tekan = null;
        k.addEventListener('pointerdown', function (e) {
            if (e.pointerType === 'mouse' && e.button !== 0) return;
            tekan = { x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, seret: false, jenis: e.pointerType };
            try { k.setPointerCapture(e.pointerId); } catch (er) { /* abai */ }
            self.tween = null;
            self.halaju = { az: 0, el: 0 };
            self.terakhirSentuh = performance.now();
        });
        k.addEventListener('pointermove', function (e) {
            if (!tekan) { if (e.pointerType === 'mouse') self.kemasSorot(e); return; }
            if (!tekan.seret && Math.abs(e.clientX - tekan.x0) + Math.abs(e.clientY - tekan.y0) > 4) { tekan.seret = true; self.seret = true; }
            if (!tekan.seret) return;
            var dx = e.clientX - tekan.x, dy = e.clientY - tekan.y;
            tekan.x = e.clientX; tekan.y = e.clientY;
            var daz = -dx * 0.009, del = tekan.jenis === 'mouse' ? dy * 0.006 : 0;
            self.kam.az += daz;
            self.kam.el = Math.min(1.25, Math.max(0.06, self.kam.el + del));
            self.halaju = { az: daz, el: del };
            self._tGerak = self.terakhirSentuh = performance.now();
            self.mintaLukis();
        });
        var lepas = function (e) {
            if (!tekan) return;
            var klik = !tekan.seret;
            tekan = null;
            self.seret = false;
            try { k.releasePointerCapture(e.pointerId); } catch (er) { /* abai */ }
            if (klik) { self.halaju = { az: 0, el: 0 }; self.klik(e); }
            else if (self.kurangGerak || performance.now() - (self._tGerak || 0) > 80) self.halaju = { az: 0, el: 0 };
            else { self.halaju.az *= 0.6; self.halaju.el *= 0.6; }   // inersia ringan selepas leretan
            self.mintaLukis();
        };
        k.addEventListener('pointerup', lepas);
        k.addEventListener('pointercancel', function () { tekan = null; self.seret = false; });
        k.addEventListener('pointerleave', function () {
            if (!tekan && self.sorot !== -1) { self.sorot = -1; k.classList.remove('p3d-boleh-klik'); k.title = ''; self.mintaLukis(); }
        });
        k.addEventListener('dblclick', function () { self.tetapKamera(true); self.mintaLukis(); });
        k.addEventListener('wheel', function (e) {
            if (!(e.ctrlKey || e.metaKey)) { self.tunjukPetunjuk('Tekan Ctrl + skrol untuk zum', 1500); return; }
            e.preventDefault();
            self.zum(Math.exp(Math.max(-1, Math.min(1, e.deltaY * 0.0015))));
        }, { passive: false });
        k.addEventListener('keydown', function (e) {
            var kendali = true;
            if (e.key === 'ArrowLeft') self.kam.az += 0.15;
            else if (e.key === 'ArrowRight') self.kam.az -= 0.15;
            else if (e.key === 'ArrowUp') self.kam.el = Math.min(1.25, self.kam.el + 0.08);
            else if (e.key === 'ArrowDown') self.kam.el = Math.max(0.06, self.kam.el - 0.08);
            else if (e.key === '+' || e.key === '=') self.zum(1 / 1.2);
            else if (e.key === '-' || e.key === '_') self.zum(1.2);
            else if (e.key === 'r' || e.key === 'R' || e.key === 'Home') self.tetapKamera(true);
            else kendali = false;
            if (kendali) { e.preventDefault(); self.tween = self.tween && self.tween.t === 0 ? self.tween : null; self.terakhirSentuh = performance.now(); self.mintaLukis(); }
        });
        var ubahSaiz = function () {
            self.saizSemula();
            self.kemasLabelNampak();
            if (self.kam && self.sempadan && !self.zumManual && !self.tween) {
                var jarak = self.kiraJarak();
                self.kam.jarak = jarak;
                self.hadJarak = [self.sempadan.jejari * 1.25, jarak * 3];
            }
            self.mintaLukis();
        };
        if (window.ResizeObserver) new ResizeObserver(ubahSaiz).observe(this.bekas);
        else window.addEventListener('resize', ubahSaiz);
        if (window.IntersectionObserver) {
            new IntersectionObserver(function (e) { self.kelihatan = e[e.length - 1].isIntersecting; if (self.kelihatan) self.mintaLukis(); }).observe(this.bekas);
        }
        document.addEventListener('visibilitychange', function () { if (!document.hidden) self.mintaLukis(); });
    };

    Pemapar.prototype.saizSemula = function () {
        if (!this.kanvas) return;
        var cw = this.kanvas.clientWidth, ch = this.kanvas.clientHeight;
        if (!cw || !ch) return;
        this.saiz = { w: cw, h: ch };
        var dpr = Math.min(window.devicePixelRatio || 1, this.sentuh ? 1.5 : 2);
        var w = Math.round(cw * dpr), h = Math.round(ch * dpr);
        if (this.kanvas.width !== w || this.kanvas.height !== h) { this.kanvas.width = w; this.kanvas.height = h; }
    };

    Pemapar.prototype.pilih = function (e) {   // indeks kenderaan di bawah penunjuk (kotak sempadan di skrin)
        if (!this.vp || !this.modGaraj) return -1;
        var r = this.kanvas.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
        var terbaik = -1, dalam = Infinity, vp = this.vp;
        this.instans.forEach(function (it, i) {
            var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, wJumlah = 0, kt = it.kotak;
            for (var s = 0; s < 8; s++) {
                var q = M4.titik(vp, [s & 1 ? kt.mx[0] : kt.mn[0], s & 2 ? kt.mx[1] : kt.mn[1], s & 4 ? kt.mx[2] : kt.mn[2]]);
                if (q[3] <= 0) return;
                var sx = (q[0] / q[3] * 0.5 + 0.5) * r.width, sy = (1 - (q[1] / q[3] * 0.5 + 0.5)) * r.height;
                x0 = Math.min(x0, sx); x1 = Math.max(x1, sx); y0 = Math.min(y0, sy); y1 = Math.max(y1, sy); wJumlah += q[3];
            }
            if (mx >= x0 && mx <= x1 && my >= y0 && my <= y1 && wJumlah < dalam) { dalam = wJumlah; terbaik = i; }
        });
        return terbaik;
    };

    Pemapar.prototype.kemasSorot = function (e) {
        var i = this.pilih(e);
        if (i === this.sorot) return;
        this.sorot = i;
        var d = i >= 0 ? this.instans[i].data : null, bolehKlik = !!d && !d.utama && urlDalaman(d.url);
        this.kanvas.classList.toggle('p3d-boleh-klik', bolehKlik);
        this.kanvas.title = bolehKlik ? 'Buka ' + d.plat : (d && d.utama ? d.plat + ' (sedang dibuka)' : '');
        this.mintaLukis();
    };

    Pemapar.prototype.klik = function (e) {
        var i = this.pilih(e);
        if (i < 0) return;
        var d = this.instans[i].data;
        if (!d.utama && urlDalaman(d.url)) window.location.href = d.url;   // URL dalaman sahaja
    };

    // ── Gelung lukisan ────────────────────────────────────────────────────
    Pemapar.prototype.perluAnimasi = function () {
        var bergerak = !!this.tween || this.seret || Math.abs(this.halaju.az) > 1e-4 || Math.abs(this.halaju.el) > 1e-4;
        if (bergerak || this.putarAuto) return true;
        if (this.kurangGerak) return false;
        return this.instans.some(function (it) {
            var t = it.data.tahap;
            return (t === 'siaga' && it.model.lampu.length > 0) || t === 'tindakan' || t === 'tidak_siaga';
        });
    };

    Pemapar.prototype.mintaLukis = function () {
        var self = this;
        if (this.raf || this.tamat || !this.kam) return;
        this.raf = requestAnimationFrame(function (t) { self.raf = null; self.gelung(t); });
    };

    Pemapar.prototype.gelung = function (t) {
        if (this.tamat) return;
        var aktif = this.kelihatan && !document.hidden;
        var interaktif = this.seret || !!this.tween || performance.now() - this.terakhirSentuh < 1200;
        // Jimat bateri: animasi latar (siren, denyut, putaran) dihadkan ~30 fps
        if (!interaktif && this.terakhirLukis && t - this.terakhirLukis < 30) {
            if (aktif) this.mintaLukis(); else this.terakhirLukis = 0;
            return;
        }
        var dt = this.terakhirLukis ? Math.min(0.1, (t - this.terakhirLukis) / 1000) : 0;
        this.terakhirLukis = t;
        this.kemaskini(dt);
        this.lukis(t / 1000);
        if (aktif && this.perluAnimasi()) this.mintaLukis();
        else this.terakhirLukis = 0;
    };

    Pemapar.prototype.kemaskini = function (dt) {
        var k = this.kam;
        if (this.tween) {
            var tw = this.tween;
            tw.t = Math.min(1, tw.t + dt / 0.6);
            var e = tw.t < 0.5 ? 2 * tw.t * tw.t : 1 - Math.pow(-2 * tw.t + 2, 2) / 2;
            var daz = ((tw.ke.az - tw.dari.az) % (Math.PI * 2) + Math.PI * 3) % (Math.PI * 2) - Math.PI;
            k.az = tw.dari.az + daz * e;
            k.el = tw.dari.el + (tw.ke.el - tw.dari.el) * e;
            k.jarak = tw.dari.jarak + (tw.ke.jarak - tw.dari.jarak) * e;
            for (var i = 0; i < 3; i++) k.pusat[i] = tw.dari.pusat[i] + (tw.ke.pusat[i] - tw.dari.pusat[i]) * e;
            if (tw.t >= 1) this.tween = null;
            return;
        }
        if (this.seret) return;
        if (Math.abs(this.halaju.az) > 1e-4 || Math.abs(this.halaju.el) > 1e-4) {   // inersia selepas leretan
            var f = dt * 60;   // halaju disimpan per ~1/60 saat - sama laju pada skrin 60 Hz atau 120 Hz
            k.az += this.halaju.az * f;
            k.el = Math.min(1.25, Math.max(0.06, k.el + this.halaju.el * f));
            var redam = Math.pow(0.004, dt);
            this.halaju.az *= redam; this.halaju.el *= redam;
            if (dt === 0) this.halaju = { az: 0, el: 0 };
        }
        if (this.putarAuto && performance.now() - this.terakhirSentuh > 5000) k.az += dt * 0.22;
    };

    Pemapar.prototype.lukis = function (masa) {
        var gl = this.gl, k = this.kam, self = this;
        if (gl.isContextLost()) return;
        var w = this.kanvas.width, h = this.kanvas.height;
        gl.viewport(0, 0, w, h);
        gl.clearColor(LATAR[0], LATAR[1], LATAR[2], 1);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
        var mata = [k.pusat[0] + k.jarak * Math.cos(k.el) * Math.sin(k.az), k.pusat[1] + k.jarak * Math.sin(k.el),
                    k.pusat[2] + k.jarak * Math.cos(k.el) * Math.cos(k.az)];
        var paparan = M4.lihat(mata, k.pusat, [0, 1, 0]);
        var unjuran = M4.perspektif(this.fov, this.saiz.w / this.saiz.h, Math.max(0.05, k.jarak * 0.05), k.jarak * 6 + 20);
        var vp = M4.darab(unjuran, paparan);
        this.vp = vp;
        var animasi = !this.kurangGerak;
        var denyut = animasi ? 0.72 + 0.28 * Math.sin(masa * 3.2) : 1;
        var kelip = function (fasa) { return animasi ? Math.pow(Math.max(0, Math.sin(masa * 7.5 + fasa)), 2) : 0.75; };
        var kiri = kelip(0), kanan = kelip(Math.PI);

        gl.enable(gl.DEPTH_TEST);
        gl.depthFunc(gl.LEQUAL);

        // 1. Kenderaan (legap)
        gl.disable(gl.BLEND);
        gl.depthMask(true);
        var pm = this.progModel;
        gl.useProgram(pm.p);
        gl.uniformMatrix4fv(pm.u.uVP, false, vp);
        gl.uniform3f(pm.u.uCahaya, 0.45, 0.85, 0.55);
        gl.uniform3f(pm.u.uSirenA, WARNA_SIREN[0][0] / 255, WARNA_SIREN[0][1] / 255, WARNA_SIREN[0][2] / 255);
        gl.uniform3f(pm.u.uSirenB, WARNA_SIREN[1][0] / 255, WARNA_SIREN[1][1] / 255, WARNA_SIREN[1][2] / 255);
        gl.uniform1i(pm.u.uTex, 0);
        gl.uniform1f(pm.u.uKiri, kiri);
        gl.uniform1f(pm.u.uKanan, kanan);
        gl.enableVertexAttribArray(0); gl.enableVertexAttribArray(1); gl.enableVertexAttribArray(2);
        this.instans.forEach(function (it, i) {
            gl.uniform1f(pm.u.uSiren, it.data.tahap === 'siaga' && it.model.lampu.length > 0 ? 1 : 0);
            gl.uniform1f(pm.u.uTengahX, it.pusat[0]);
            gl.uniform1f(pm.u.uSorot, i === self.sorot && !it.data.utama ? 1 : 0);
            it.model.primitif.forEach(function (p, j) {
                gl.uniformMatrix4fv(pm.u.uModel, false, it.prim[j].m);
                gl.uniformMatrix3fv(pm.u.uNormal, false, it.prim[j].n);
                gl.uniform4fv(pm.u.uWarna, p.warna);
                gl.uniform1f(pm.u.uGunaTex, p.tekstur ? 1 : 0);
                if (p.tekstur) { gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, p.tekstur); }
                gl.bindBuffer(gl.ARRAY_BUFFER, p.pos); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
                gl.bindBuffer(gl.ARRAY_BUFFER, p.norm); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 0, 0);
                gl.bindBuffer(gl.ARRAY_BUFFER, p.uv); gl.vertexAttribPointer(2, 2, gl.FLOAT, false, 0, 0);
                if (p.indeks) { gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, p.indeks); gl.drawElements(gl.TRIANGLES, p.bil, p.jenisIndeks, 0); }
                else gl.drawArrays(gl.TRIANGLES, 0, p.bil);
            });
        });
        gl.disableVertexAttribArray(2);

        // 2. Lantai, bayang & pad status (lutsinar, tidak menulis kedalaman)
        var pr = this.progRata;
        gl.useProgram(pr.p);
        gl.uniformMatrix4fv(pr.u.uVP, false, vp);
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        gl.depthMask(false);
        var lukisRata = function (g, mat, darab) {
            gl.uniformMatrix4fv(pr.u.uModel, false, mat);
            gl.uniform4fv(pr.u.uDarab, darab);
            gl.bindBuffer(gl.ARRAY_BUFFER, g.pos); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
            gl.bindBuffer(gl.ARRAY_BUFFER, g.warna); gl.vertexAttribPointer(1, 4, gl.FLOAT, false, 0, 0);
            gl.drawArrays(gl.TRIANGLES, 0, g.bil);
        };
        var s = this.sempadan, jl = Math.max(s.jejari * 2.4, 4.5);
        lukisRata(this.geoLantai, M4.gubah([s.tengah[0], 0, s.tengah[2]], null, [jl, 1, jl]), [1, 1, 1, 1]);
        [0.48, 0.74].forEach(function (f) {
            lukisRata(self.geoGaris, M4.gubah([s.tengah[0], 0.001, s.tengah[2]], null, [jl * f, 1, jl * f]), [1, 1, 1, 1]);
        });
        this.instans.forEach(function (it, i) {
            var cx = it.pusat[0], cz = it.pusat[1], wr = RGB_TAHAP[it.data.tahap] || RGB_TAHAP.lupus;
            var a = it.data.tahap === 'tindakan' || it.data.tahap === 'tidak_siaga' ? denyut : 1;
            var tonjol = self.modGaraj && (it.data.utama || i === self.sorot) ? 1.5 : 1;   // kenderaan semasa / disorot
            lukisRata(self.geoBayang, M4.gubah([cx, 0.002, cz], null, [it.lebar * 1.25, 1, it.panjang * 1.1]), [1, 1, 1, 1]);
            lukisRata(it.gelang.dalam, M4.alih(cx, 0.003, cz), [wr[0], wr[1], wr[2], a]);
            lukisRata(it.gelang.garis, M4.alih(cx, 0.004, cz), [wr[0], wr[1], wr[2], 1]);
            lukisRata(it.gelang.luar, M4.alih(cx, 0.003, cz), [wr[0], wr[1], wr[2], Math.min(1, a * tonjol)]);
        });

        // 3. Cahaya lampu siren (campuran tambahan, menghadap kamera)
        if (this.instans.some(function (it) { return it.data.tahap === 'siaga' && it.model.lampu.length; })) {
            gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
            var kn = [paparan[0], paparan[4], paparan[8]], at = [paparan[1], paparan[5], paparan[9]], dp = [paparan[2], paparan[6], paparan[10]];
            this.instans.forEach(function (it) {
                if (it.data.tahap !== 'siaga') return;
                it.model.lampu.forEach(function (l) {
                    var nyala = l.kiri ? kiri : kanan;
                    if (nyala < 0.05) return;
                    var c = [l.p[0] + it.offset[0], l.p[1] + it.offset[1], l.p[2] + it.offset[2]], sz = 0.42 * (0.6 + 0.4 * nyala);
                    var m = new Float32Array([kn[0] * sz, kn[1] * sz, kn[2] * sz, 0, at[0] * sz, at[1] * sz, at[2] * sz, 0,
                                              dp[0], dp[1], dp[2], 0, c[0], c[1], c[2], 1]);
                    lukisRata(self.geoCahaya, m, [1, 1, 1, nyala]);
                });
            });
        }
        gl.depthMask(true);
        gl.disable(gl.BLEND);

        // 4. Label HTML
        if (this.lapisan.style.display === 'none') return;
        if (this.modGaraj) this.susunLabelGaraj(vp); else this.susunLabel(vp, mata);
    };

    function bertindih(x, y, w, h, senarai) {
        return senarai.some(function (o) { return x < o.x + o.w + 4 && x + w + 4 > o.x && y < o.y + o.h + 4 && y + h + 4 > o.y; });
    }

    Pemapar.prototype.halanganStatik = function () {   // cip status & bar alat - label tidak menindih kedua-duanya
        var out = [];
        [this.cip, this.alat].forEach(function (e) {
            if (e && !e.hidden && e.offsetWidth) out.push({ x: e.offsetLeft, y: e.offsetTop, w: e.offsetWidth, h: e.offsetHeight });
        });
        return out;
    };

    // Satu kenderaan: setiap label diletakkan berhampiran titiknya tanpa bertindih (atas, atas-kanan, atas-kiri,
    // kanan, kiri, bawah), dengan garis penunjuk ke titik pada model. Kedudukan sebelumnya diutamakan supaya label
    // tidak melompat-lompat semasa model berputar.
    Pemapar.prototype.susunLabel = function (vp, mata) {
        var cw = this.saiz.w, ch = this.saiz.h, J = 14, M = 4, diletak = this.halanganStatik();
        var calon = this.label.map(function (lb) {
            var q = M4.titik(vp, lb.dunia);
            return { lb: lb, depan: q[3] > 0, ax: (q[0] / q[3] * 0.5 + 0.5) * cw, ay: (1 - (q[1] / q[3] * 0.5 + 0.5)) * ch };
        });
        calon.sort(function (a, b) { return b.ay - a.ay; });   // titik paling bawah diletakkan dahulu
        calon.forEach(function (c) {
            var lb = c.lb;
            var sorok = !c.depan || c.ax < -20 || c.ax > cw + 20 || c.ay < -20 || c.ay > ch + 20;
            lb.e.classList.toggle('p3d-tersembunyi', sorok);
            lb.garis.style.display = lb.titik.style.display = sorok ? 'none' : '';
            if (sorok) return;
            // Titik di sebelah model yang membelakangi kamera: label dipudarkan (bukan disorok, supaya tidak melompat)
            var v = [mata[0] - lb.dunia[0], mata[1] - lb.dunia[1], mata[2] - lb.dunia[2]], pv = Math.hypot(v[0], v[1], v[2]) || 1;
            var terlindung = (lb.normal[0] * v[0] + lb.normal[1] * v[1] + lb.normal[2] * v[2]) / pv < -0.15;
            lb.e.classList.toggle('p3d-terlindung', terlindung);
            lb.garis.style.opacity = lb.titik.style.opacity = terlindung ? '0.35' : '';
            var w = lb.w || (lb.w = lb.e.offsetWidth), h = lb.h || (lb.h = lb.e.offsetHeight);
            var calonXY = [[c.ax - w / 2, c.ay - J - h], [c.ax + J * 0.6, c.ay - J - h + 6], [c.ax - w - J * 0.6, c.ay - J - h + 6],
                           [c.ax + J, c.ay - h / 2], [c.ax - w - J, c.ay - h / 2], [c.ax - w / 2, c.ay + J]];
            var muat = function (p) { return [Math.min(Math.max(p[0], M), cw - w - M), Math.min(Math.max(p[1], M), ch - h - M)]; };
            var urutan = [lb.pilihan || 0, 0, 1, 2, 3, 4, 5], dipilih = null;
            for (var n = 0; n < urutan.length && !dipilih; n++) {
                var xy = muat(calonXY[urutan[n]]);
                if (!bertindih(xy[0], xy[1], w, h, diletak)) { dipilih = xy; lb.pilihan = urutan[n]; }
            }
            if (!dipilih) {   // ruang sempit: tolak ke atas sehingga bebas
                dipilih = muat(calonXY[0]);
                for (var k = 0; k < 16 && bertindih(dipilih[0], dipilih[1], w, h, diletak); k++) dipilih[1] -= 10;
                dipilih[1] = Math.max(M, dipilih[1]);
                lb.pilihan = 0;
            }
            diletak.push({ x: dipilih[0], y: dipilih[1], w: w, h: h });
            lb.e.style.transform = 'translate(' + dipilih[0].toFixed(1) + 'px,' + dipilih[1].toFixed(1) + 'px)';
            // Garis penunjuk: dari titik pada model ke tepi label yang terdekat
            var ex = Math.min(Math.max(c.ax, dipilih[0]), dipilih[0] + w), ey = Math.min(Math.max(c.ay, dipilih[1]), dipilih[1] + h);
            lb.garis.setAttribute('x1', c.ax.toFixed(1)); lb.garis.setAttribute('y1', c.ay.toFixed(1));
            lb.garis.setAttribute('x2', ex.toFixed(1)); lb.garis.setAttribute('y2', ey.toFixed(1));
            lb.titik.setAttribute('cx', c.ax.toFixed(1)); lb.titik.setAttribute('cy', c.ay.toFixed(1));
        });
    };

    // Garaj: label tepat di atas setiap kenderaan; label yang bertindih disorok (kenderaan semasa / disorot diutamakan)
    Pemapar.prototype.susunLabelGaraj = function (vp) {
        var self = this, cw = this.saiz.w, ch = this.saiz.h, diletak = this.halanganStatik();
        var calon = this.label.map(function (lb) { return { lb: lb, q: M4.titik(vp, lb.dunia) }; });
        calon.sort(function (a, b) {
            var pa = a.lb.instans === self.sorot ? 3 : (a.lb.utama ? 2 : 0), pb = b.lb.instans === self.sorot ? 3 : (b.lb.utama ? 2 : 0);
            return (pb - pa) || (a.q[3] - b.q[3]);
        });
        calon.forEach(function (c) {
            var lb = c.lb, q = c.q;
            if (q[3] <= 0) { lb.e.classList.add('p3d-tersembunyi'); return; }
            var x = (q[0] / q[3] * 0.5 + 0.5) * cw, y = (1 - (q[1] / q[3] * 0.5 + 0.5)) * ch;
            var sorok = x < -40 || x > cw + 40 || y < 0 || y > ch + 60;
            if (!sorok) {
                var lw = lb.w || (lb.w = lb.e.offsetWidth), lh = lb.h || (lb.h = lb.e.offsetHeight);
                var r = { x: x - lw / 2, y: y - lh, w: lw, h: lh };
                sorok = bertindih(r.x, r.y, r.w, r.h, diletak);
                if (!sorok) diletak.push(r);
            }
            lb.e.classList.toggle('p3d-tersembunyi', sorok);
            lb.e.style.transform = 'translate(' + x.toFixed(1) + 'px,' + y.toFixed(1) + 'px) translate(-50%,-100%)';
        });
    };

    // ── Permulaan automatik: setiap elemen [data-pemapar3d="<id skrip JSON>"] ──
    function mula(bekas) {
        if (!bekas || bekas._pemapar3d) return null;
        var sumber = document.getElementById(bekas.getAttribute('data-pemapar3d'));
        if (!sumber) return null;
        var data;
        try { data = JSON.parse(sumber.textContent); } catch (e) { return null; }
        if (!data || !data.utama) return null;
        var p = new Pemapar(bekas, data);
        bekas._pemapar3d = p;
        p.mula();
        return p;
    }

    window.Pemapar3D = { mula: mula, _M4: M4, _huraiGlb: huraiGlb };
    function semua() { Array.prototype.forEach.call(document.querySelectorAll('[data-pemapar3d]'), mula); }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', semua);
    else semua();
})();
