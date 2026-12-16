from datetime import datetime
from html import escape
import json
import os
from pathlib import Path
import re
import shutil
import urllib.parse
import urllib.request

from shiny import App, reactive, render, ui


UPLOAD_DIR = Path(__file__).parent / "www" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Konfigurasi API Key Supabase (isi lewat Environment Variables Posit Connect atau tempel langsung di sini)
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()


def is_cloud_enabled():
    """Mengecek apakah URL dan API Key Supabase sudah terpasang."""
    return bool(SUPABASE_URL and SUPABASE_KEY)


def sb_request(table, method="GET", query="", payload=None):
    """Mengirim permintaan REST API ke Supabase menggunakan pustaka standar Python."""
    if not is_cloud_enabled():
        return None
    url = f"{SUPABASE_URL}/rest/v1/{table}{query}"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else []
    except Exception:
        return None


def fetch_cloud_reports(phone=""):
    """Mengambil daftar laporan milik warga dari database cloud Supabase."""
    encoded_phone = urllib.parse.quote(phone, safe="")
    q = (
        f"?select=*&kontak_pelapor=eq.{encoded_phone}&order=created_at.desc"
        if phone
        else "?select=*&order=created_at.desc"
    )
    rows = sb_request("reports", method="GET", query=q)
    if rows is None:
        return None
    return [
        {
            "id": r.get("id", "-"),
            "waktu": r.get("waktu", "-"),
            "pelapor": r.get("pelapor", "-"),
            "kontak_pelapor": r.get("kontak_pelapor", "-"),
            "provinsi": r.get("provinsi", "-"),
            "kabupaten/kota": r.get("kabupaten_kota", "-"),
            "kecamatan": r.get("kecamatan", "-"),
            "desa/kelurahan": r.get("desa_kelurahan", "-"),
            "pengamatan": r.get("pengamatan", "-"),
            "peran pelapor": r.get("peran_pelapor", "Warga"),
            "lampiran": r.get("lampiran", "Tidak ada"),
            "status": r.get("status", "Menunggu verifikasi"),
        }
        for r in rows
    ]


def push_cloud_report(report_dict, details_text):
    """Mengirim laporan baru warga ke database cloud agar langsung terbaca di web petugas."""
    lat, lng = (
        (-7.7176, 110.3545)
        if report_dict.get("provinsi") == "DI Yogyakarta"
        else (-6.5971, 106.8060)
    )
    payload = {
        "id": report_dict["id"],
        "waktu": report_dict["waktu"],
        "pelapor": report_dict["pelapor"],
        "kontak_pelapor": report_dict["kontak_pelapor"],
        "provinsi": report_dict["provinsi"],
        "kabupaten_kota": report_dict["kabupaten/kota"],
        "kecamatan": report_dict["kecamatan"],
        "desa_kelurahan": report_dict["desa/kelurahan"],
        "pengamatan": report_dict["pengamatan"],
        "uraian": details_text,
        "peran_pelapor": report_dict["peran pelapor"],
        "lampiran": report_dict["lampiran"],
        "status": report_dict["status"],
        "rujukan": "Belum ditentukan",
        "catatan_petugas": "Menunggu verifikasi awal oleh petugas instansi.",
        "lat": lat,
        "lng": lng,
    }
    return sb_request("reports", method="POST", payload=payload)


def fetch_cloud_chats(report_id):
    """Mengambil riwayat chat koordinasi antara warga dan petugas."""
    encoded_id = urllib.parse.quote(report_id, safe="")
    rows = sb_request(
        "chat_messages",
        method="GET",
        query=f"?select=*&report_id=eq.{encoded_id}&order=created_at.asc",
    )
    if rows is None:
        return None
    return [
        {
            "sender": m.get("sender", "Petugas"),
            "is_officer": bool(m.get("is_officer", False)),
            "time": m.get("time_label", "-"),
            "text": m.get("text", ""),
        }
        for m in rows
    ]


def push_cloud_chat(report_id, sender, is_officer, time_label, text):
    """Menyimpan pesan chat baru ke database cloud."""
    return sb_request(
        "chat_messages",
        method="POST",
        payload={
            "report_id": report_id,
            "sender": sender,
            "is_officer": is_officer,
            "time_label": time_label,
            "text": text,
        },
    )


DEMO_SERVICES = [
    {
        "name": "UPTD Puskesmas Bogor Tengah",
        "level": "Puskesmas",
        "area": "Kota Bogor, Jawa Barat",
        "address": "Jl. Telepon No. 1, RT.03/RW.01, Pabaton, Kec. Bogor Tengah, Kota Bogor, Jawa Barat 16121",
        "contact": "(0251) 8326544",
        "distance": "0,8 km",
        "lat": -6.5928,
        "lng": 106.7944,
        "keywords": "bogor kota bogor pabaton bogor tengah jawa barat jabar puskesmas",
    },
    {
        "name": "Dinas Kesehatan Kabupaten Bogor",
        "level": "Dinas Kesehatan",
        "area": "Kabupaten Bogor, Jawa Barat",
        "address": "Jl. Tegar Beriman, Tengah, Kec. Cibinong, Kabupaten Bogor, Jawa Barat 16914",
        "contact": "(021) 87912518",
        "distance": "2,1 km",
        "lat": -6.4824,
        "lng": 106.8285,
        "keywords": "bogor kabupaten bogor cibinong jawa barat jabar dinkes dinas kesehatan",
    },
    {
        "name": "PKJN RSJ dr. H. Marzoeki Mahdi Bogor",
        "level": "Rumah Sakit",
        "area": "Kota Bogor, Jawa Barat",
        "address": "Jl. dr. Sumeru No. 114, Menteng, Kec. Bogor Barat, Kota Bogor, Jawa Barat 16111",
        "contact": "(0251) 8324024",
        "distance": "3,4 km",
        "lat": -6.5830,
        "lng": 106.7804,
        "keywords": "bogor kota bogor menteng bogor barat jawa barat jabar rsj rumah sakit jiwa marzoeki mahdi",
    },
    {
        "name": "RSJ Provinsi Jawa Barat",
        "level": "Rumah Sakit",
        "area": "Kabupaten Bandung Barat, Jawa Barat",
        "address": "Jl. Kolonel Masturi KM. 7, Jambudipa, Kec. Cisarua, Kabupaten Bandung Barat, Jawa Barat 40551",
        "contact": "(022) 2700260",
        "distance": "5,1 km",
        "lat": -6.8096,
        "lng": 107.5638,
        "keywords": "bandung bandung barat cisarua jawa barat jabar rsj rumah sakit jiwa",
    },
    {
        "name": "Puskesmas Mlati II Sleman",
        "level": "Puskesmas",
        "area": "Kabupaten Sleman, DI Yogyakarta",
        "address": "Cebongan, Sumberadi, Kec. Mlati, Kabupaten Sleman, DI Yogyakarta 55288",
        "contact": "(0274) 865909",
        "distance": "1,5 km",
        "lat": -7.7347,
        "lng": 110.3347,
        "keywords": "jogja yogyakarta diy daerah istimewa yogyakarta sleman mlati sumberadi puskesmas",
    },
    {
        "name": "Puskesmas Jetis Kota Yogyakarta",
        "level": "Puskesmas",
        "area": "Kota Yogyakarta, DI Yogyakarta",
        "address": "Jl. Pangeran Diponegoro No. 91, Bumijo, Kec. Jetis, Kota Yogyakarta, DI Yogyakarta 55231",
        "contact": "(0274) 554801",
        "distance": "1,9 km",
        "lat": -7.7831,
        "lng": 110.3623,
        "keywords": "jogja yogyakarta kota yogyakarta diy daerah istimewa yogyakarta jetis bumijo puskesmas",
    },
    {
        "name": "Dinas Kesehatan Kabupaten Sleman",
        "level": "Dinas Kesehatan",
        "area": "Kabupaten Sleman, DI Yogyakarta",
        "address": "Jl. Roro Jonggrang No. 6, Beran, Tridadi, Kec. Sleman, Kabupaten Sleman, DI Yogyakarta 55511",
        "contact": "(0274) 868409",
        "distance": "2,9 km",
        "lat": -7.7176,
        "lng": 110.3545,
        "keywords": "jogja yogyakarta diy daerah istimewa yogyakarta sleman tridadi dinkes dinas kesehatan",
    },
    {
        "name": "Dinas Kesehatan Provinsi DI Yogyakarta",
        "level": "Dinas Kesehatan",
        "area": "Kota Yogyakarta, DI Yogyakarta",
        "address": "Jl. Tompeyan TR III/201, Tegalrejo, Kota Yogyakarta, DI Yogyakarta 55244",
        "contact": "(0274) 563153",
        "distance": "2,4 km",
        "lat": -7.7815,
        "lng": 110.3522,
        "keywords": "jogja yogyakarta kota yogyakarta diy daerah istimewa yogyakarta tegalrejo dinkes dinas kesehatan",
    },
    {
        "name": "RS Jiwa Grhasia DIY",
        "level": "Rumah Sakit",
        "area": "Kabupaten Sleman, DI Yogyakarta",
        "address": "Jl. Kaliurang KM. 17, Duwetsari, Pakembinangun, Kec. Pakem, Kabupaten Sleman, DI Yogyakarta 55582",
        "contact": "(0274) 895143",
        "distance": "6,2 km",
        "lat": -7.6661,
        "lng": 110.4201,
        "keywords": "jogja yogyakarta diy daerah istimewa yogyakarta sleman pakem kaliurang rsj rumah sakit jiwa grhasia",
    },
]

# Gaya antarmuka responsif mobile (430px) lengkap dengan animasi, kartu Figma, peta, modal, dan pop-up chat/notifikasi
CSS = """
:root {
    --blue: #2167d5;
    --blue-dark: #1b3d5b;
    --teal: #008f91;
    --muted: #71869b;
    --page: #f0f6fd;
    --white: #ffffff;
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; min-height: 100%; overflow-x: hidden; }
.container-fluid { padding-left: 0 !important; padding-right: 0 !important; }
body {
    background: var(--page);
    color: var(--blue-dark);
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    font-size: 14px;
}

/* Ukuran standar layar aplikasi mobile (430px) agar proporsional di HP & preview desktop */
.app-shell {
    position: relative;
    width: 100%;
    max-width: 430px;
    min-height: 100vh;
    min-height: 100dvh;
    margin: 0 auto;
    padding: calc(14px + env(safe-area-inset-top)) 16px calc(92px + env(safe-area-inset-bottom));
    background: var(--page);
}

.page-heading {
    display: flex; justify-content: space-between; align-items: flex-start;
    margin-bottom: 16px;
}
.page-heading h1 { margin: 0; font-size: 24px; line-height: 1.2; font-weight: 800; }
.page-heading p { color: var(--muted); margin: 4px 0 0; font-size: 13px; }
.bell { font-size: 22px; padding: 2px 4px; }

/* Kartu Hero Beranda */
.hero {
    position: relative; overflow: hidden;
    background: var(--blue); color: white;
    padding: 20px 18px; border-radius: 22px; margin-bottom: 18px;
    box-shadow: 0 8px 20px rgba(33,103,213,.12);
}
.hero:after {
    content: ""; position: absolute; width: 150px; height: 150px;
    right: -45px; top: -55px; border-radius: 50%;
    background: rgba(255,255,255,.07);
}
.brand-row { display: flex; align-items: center; gap: 11px; margin-bottom: 14px; }
.brand-mark {
    width: 48px; height: 48px; display: grid; place-items: center;
    background: white; color: var(--teal); border-radius: 14px;
    font-size: 24px; font-weight: 900; flex: 0 0 auto;
}
.brand-mark img { width: 100%; height: 100%; object-fit: contain; padding: 5px; }
.brand-name { font-size: 17px; line-height: 1.2; font-weight: 700; }
.hero .welcome { margin: 0 0 8px; font-size: 13px; opacity: .9; }
.hero h2 { position: relative; z-index: 1; margin: 0 0 14px; font-size: 18px; line-height: 1.35; }
.hero .disclaimer { margin: 0; font-size: 12px; opacity: .92; }

/* Tombol Pintasan Cepat di Beranda */
.quick-actions {
    display: grid; grid-template-columns: repeat(4, 1fr);
    gap: 8px; margin: 16px 0 20px;
}
.quick-action { text-align: center; min-width: 0; }
.quick-action button,
.quick-action button:focus {
    width: 100%; max-width: 66px; height: auto; aspect-ratio: 1 / 1;
    padding: 0 !important;
    border: 0 !important; border-radius: 18px !important;
    background: transparent !important; box-shadow: none !important;
    overflow: hidden; outline: none !important;
    transition: transform 0.15s ease, filter 0.15s ease !important;
}
.quick-action button:hover {
    filter: brightness(0.95);
    transform: translateY(-2px);
}
.quick-action button:active {
    filter: brightness(0.85);
    transform: scale(0.93);
}
.quick-action button img {
    width: 100%; height: 100%; object-fit: cover;
    transform: scale(1.42);
}
.quick-action span {
    display: block; margin-top: 6px; font-size: 12px;
    line-height: 1.3; font-weight: 650;
}

/* Kartu Metrik & Panel Umum */
.section-title {
    display: flex; justify-content: space-between; align-items: center;
    margin: 0 0 10px;
}
.section-title h2 { margin: 0; font-size: 17px; font-weight: 800; }
.section-title span { color: var(--muted); font-size: 12px; }
.metrics { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 14px; }
.metric {
    background: white; border-radius: 18px; padding: 14px 10px;
    min-height: 78px; box-shadow: 0 4px 14px rgba(27,61,91,.035);
}
.metric strong { display: block; color: var(--blue); font-size: 24px; line-height: 1.1; }
.metric:nth-child(2) strong { color: var(--teal); }
.metric:nth-child(3) strong { color: var(--blue-dark); }
.metric span { display: block; margin-top: 5px; color: var(--muted); font-size: 12px; }
.panel {
    background: white; border-radius: 18px; padding: 16px;
    margin-bottom: 14px; box-shadow: 0 4px 14px rgba(27,61,91,.035);
}
.latest-id { font-weight: 800; font-size: 14px; }
.pill {
    display: inline-block; background: #e0f4f1; color: var(--teal);
    border-radius: 9px; padding: 5px 9px; font-size: 11px; font-weight: 750;
}
.report-description { color: var(--muted); font-size: 13px; line-height: 1.45; margin: 12px 0 0; }
.notice {
    background: #e3f4f4; border-radius: 18px; padding: 16px;
    margin: 14px 0;
}
.notice h3 { margin: 0 0 8px; font-size: 15px; }
.notice p { margin: 0 0 10px; line-height: 1.45; font-size: 13px; }
.notice a { color: var(--teal); font-weight: 750; font-size: 13px; text-decoration: none; }
.page-card-title { margin: 0 0 6px; font-size: 17px; }
.helper { color: var(--muted); font-size: 12.5px; line-height: 1.45; margin-top: 0; }
.form-control, .shiny-input-container { width: 100%; }
.shiny-input-container { margin-bottom: 12px; }
.shiny-input-container label { color: var(--blue-dark); font-weight: 650; font-size: 12.5px; }
.form-control, .shiny-input-container input, .shiny-input-container textarea,
.shiny-input-container select {
    border: 1px solid #dce7f2 !important; border-radius: 11px !important;
    padding: 9px 11px !important; font-size: 13.5px !important; box-shadow: none !important;
}

/* Kotak Unggah Foto, Video, dan Dokumen */
.upload-box {
    border: 1.5px dashed #93b4d8;
    border-radius: 14px;
    background: #f8fbff;
    padding: 12px;
    margin-bottom: 12px;
}
.upload-header {
    font-size: 13px;
    font-weight: 700;
    color: var(--blue-dark);
    margin-bottom: 3px;
}
.upload-hint {
    font-size: 11.5px;
    color: var(--muted);
    margin-bottom: 10px;
    line-height: 1.4;
}
.upload-box .btn-file {
    background: var(--teal) !important;
    color: #ffffff !important;
    border: 1px solid var(--teal) !important;
    border-radius: 10px 0 0 10px !important;
    padding: 9px 12px !important;
    font-size: 12.5px !important;
    font-weight: 700 !important;
}
.upload-box .input-group .form-control {
    border-radius: 0 10px 10px 0 !important;
    background: #ffffff !important;
    font-size: 12.5px !important;
}
.upload-box .form-group {
    margin-bottom: 0 !important;
}
.media-preview-card {
    margin-top: 10px;
    padding: 10px;
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
}
.media-preview-card img,
.media-preview-card video {
    width: 100%;
    max-height: 240px;
    object-fit: cover;
    border-radius: 8px;
    display: block;
    margin-bottom: 6px;
}
.media-file-meta {
    font-size: 12px;
    color: #334155;
    font-weight: 600;
    word-break: break-all;
}

.btn-primary {
    width: 100%;
    background: var(--blue) !important; border-color: var(--blue) !important;
    border-radius: 12px !important; padding: 11px 16px !important;
    font-size: 14px !important; font-weight: 700 !important;
}
.notice-message {
    background: #e8f4f1; color: #176c69; border-radius: 11px;
    padding: 11px; margin-top: 12px; font-size: 12.5px;
}

/* Tabel Riwayat Laporan */
.table-wrap {
    width: 100%;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
}
.data-table { width: 100%; min-width: 480px; border-collapse: collapse; font-size: 12px; }
.data-table th, .data-table td { padding: 9px 7px; border-bottom: 1px solid #e8eef5; text-align: left; white-space: nowrap; }
.data-table th { color: var(--muted); }

/* Pencarian & Peta Layanan Rujukan */
.search-bar-wrap {
    position: relative;
    display: flex;
    align-items: center;
    background: #ffffff;
    border: 1.5px solid #cfe0f5;
    border-radius: 14px;
    padding: 2px 10px 2px 12px;
    margin-bottom: 10px;
    box-shadow: 0 3px 10px rgba(27,61,91,.04);
}
.search-bar-wrap:focus-within {
    border-color: var(--blue);
    box-shadow: 0 0 0 3px rgba(33,103,213,.12);
}
.search-icon {
    font-size: 15px;
    color: var(--muted);
    margin-right: 6px;
    flex: 0 0 auto;
}
.search-bar-wrap .shiny-input-container {
    margin-bottom: 0 !important;
    flex: 1;
}
.search-bar-wrap input {
    border: 0 !important;
    padding: 8px 4px !important;
    font-size: 13px !important;
    background: transparent !important;
}
.search-clear-btn {
    border: 0 !important;
    background: #eef4fb !important;
    color: var(--muted) !important;
    width: 24px;
    height: 24px;
    border-radius: 50% !important;
    padding: 0 !important;
    font-size: 14px !important;
    line-height: 1 !important;
    display: grid !important;
    place-items: center !important;
    flex: 0 0 auto;
}
.region-suggestions {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 12px;
}
.region-suggest-label {
    font-size: 11.5px;
    color: var(--muted);
    font-weight: 600;
}
.region-pill {
    border: 1px solid #d5e4f7 !important;
    background: #ffffff !important;
    color: var(--blue) !important;
    border-radius: 999px !important;
    padding: 3px 10px !important;
    font-size: 11.5px !important;
    font-weight: 650 !important;
    box-shadow: none !important;
}
.empty-search-box {
    background: #ffffff;
    border: 1.5px dashed #cfe0f5;
    border-radius: 18px;
    padding: 20px 16px;
    text-align: center;
    margin-top: 4px;
}
.empty-search-box strong {
    display: block;
    font-size: 14px;
    color: var(--blue-dark);
    margin-bottom: 6px;
}
.empty-search-box p {
    margin: 0;
    font-size: 12.5px;
    color: var(--muted);
    line-height: 1.45;
}
.map-wrapper {
    position: relative;
    width: 100%;
    height: 210px;
    border-radius: 18px;
    overflow: hidden;
    border: 1.5px solid #cfe0f5;
    margin-bottom: 12px;
    background: #e6f0fa;
    box-shadow: 0 4px 14px rgba(27,61,91,.05);
}
#service-map {
    width: 100%;
    height: 100%;
    z-index: 1;
}
.map-loc-pill {
    position: absolute;
    left: 10px;
    bottom: 10px;
    z-index: 500;
    background: rgba(255, 255, 255, 0.95);
    color: var(--blue-dark);
    font-size: 11.5px;
    font-weight: 700;
    padding: 6px 11px;
    border-radius: 999px;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.12);
    pointer-events: none;
}
.map-gps-btn {
    position: absolute;
    right: 10px;
    bottom: 10px;
    z-index: 500;
    width: 34px;
    height: 34px;
    border: 0;
    border-radius: 50%;
    background: #ffffff;
    color: var(--blue);
    font-size: 16px;
    font-weight: 800;
    display: grid;
    place-items: center;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.16);
    cursor: pointer;
}
.filter-chips {
    display: flex;
    gap: 7px;
    overflow-x: auto;
    padding-bottom: 4px;
    margin-bottom: 14px;
    scrollbar-width: none;
}
.filter-chips::-webkit-scrollbar { display: none; }
.filter-chip {
    border: 1px solid #dce7f2 !important;
    background: #ffffff !important;
    color: var(--blue-dark) !important;
    border-radius: 999px !important;
    padding: 6px 13px !important;
    font-size: 12px !important;
    font-weight: 650 !important;
    white-space: nowrap;
    box-shadow: none !important;
}
.filter-chip.active {
    background: var(--blue) !important;
    border-color: var(--blue) !important;
    color: #ffffff !important;
}
.service-card {
    background: #ffffff;
    border-radius: 18px;
    padding: 14px;
    margin-bottom: 11px;
    box-shadow: 0 4px 14px rgba(27,61,91,.04);
    border: 1px solid #edf2f8;
}
.service-card-top {
    display: flex;
    align-items: flex-start;
    gap: 11px;
}
.service-icon-box {
    width: 38px;
    height: 38px;
    border-radius: 11px;
    background: #e6f4f4;
    color: var(--teal);
    display: grid;
    place-items: center;
    font-weight: 800;
    font-size: 16px;
    flex: 0 0 auto;
    overflow: hidden;
}
.service-icon-box img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    transform: scale(1.22);
}
.service-card-body {
    flex: 1;
    min-width: 0;
}
.service-card-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 8px;
}
.service-level {
    font-size: 11px;
    font-weight: 750;
    color: var(--teal);
    margin-bottom: 2px;
}
.service-distance {
    font-size: 11.5px;
    font-weight: 750;
    color: var(--blue);
    white-space: nowrap;
}
.service-name {
    font-size: 14px;
    font-weight: 800;
    color: var(--blue-dark);
    margin: 0 0 4px;
}
.service-meta {
    font-size: 12px;
    color: var(--muted);
    line-height: 1.4;
    margin: 2px 0;
}
.service-card-footer {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-top: 10px;
    padding-top: 8px;
    border-top: 1px solid #f1f5f9;
}
.btn-rute {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    background: #eff6ff;
    color: var(--blue);
    font-size: 12px;
    font-weight: 750;
    padding: 6px 12px;
    border-radius: 10px;
    text-decoration: none;
}
.btn-rute:hover {
    background: #dbeafe;
    color: var(--blue);
}

/* Navigasi Bawah 5 Tab */
.bottom-nav {
    position: fixed; z-index: 100; bottom: 0; left: 50%; transform: translateX(-50%);
    width: 100%; max-width: 430px;
    display: grid; grid-template-columns: repeat(5, minmax(0, 1fr));
    background: rgba(255,255,255,.98); border-top: 1px solid #e6eef8;
    padding: 10px 8px calc(10px + env(safe-area-inset-bottom));
    box-shadow: 0 -4px 18px rgba(27,61,91,.05);
}
.nav-item {
    width: 100% !important; min-width: 0 !important; max-width: none !important;
    margin: 0 !important; justify-self: stretch !important;
    border: 0 !important; background: transparent !important; color: #64748b !important;
    padding: 4px 0 !important; font-size: 11px !important; font-weight: 500 !important;
    line-height: 1.25 !important; text-align: center !important;
    display: flex !important; flex-direction: column !important; align-items: center !important;
    justify-content: center !important;
    gap: 4px !important; box-shadow: none !important;
    transition: color 0.2s ease, transform 0.15s ease !important;
}
.nav-item:active {
    transform: scale(0.92);
}
.nav-item > div {
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    gap: 4px; width: 100%; margin: 0 auto; text-align: center;
}
.nav-item .nav-icon {
    display: flex; align-items: center; justify-content: center;
    width: 24px; height: 24px; margin: 0 auto;
}
.nav-item > div > span:last-child {
    display: block; width: 100%; text-align: center;
}
.nav-item .nav-icon svg {
    width: 22px; height: 22px;
    stroke: currentColor;
    fill: none;
    stroke-width: 1.9;
    stroke-linecap: round;
    stroke-linejoin: round;
}
.nav-item.active { color: var(--blue) !important; font-weight: 700 !important; }
.nav-item.active .nav-icon svg { stroke-width: 2.2; }

/* Bilah Status Koordinasi & Tombol Aksi Sekunder */
.role-badge-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    background: #ffffff;
    border: 1px solid #dce7f2;
    border-radius: 13px;
    padding: 8px 12px;
    margin-bottom: 12px;
    font-size: 12px;
}
.role-badge-info {
    font-weight: 700;
    color: var(--blue-dark);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}
.role-switch-btn {
    border: 1px solid #cfe0f5 !important;
    background: #f0f6fd !important;
    color: var(--blue) !important;
    border-radius: 8px !important;
    padding: 4px 9px !important;
    font-size: 11.5px !important;
    font-weight: 700 !important;
    white-space: nowrap;
    box-shadow: none !important;
}
.login-error-box {
    background: #fef2f2;
    border: 1px solid #fecaca;
    color: #b91c1c;
    border-radius: 11px;
    padding: 10px 12px;
    font-size: 12.5px;
    margin-bottom: 12px;
}
.login-success-box {
    background: #ecfdf5;
    border: 1px solid #a7f3d0;
    color: #065f46;
    border-radius: 11px;
    padding: 10px 12px;
    font-size: 12.5px;
    margin-bottom: 12px;
}

/* Animasi Transisi & Layar Pembuka (Splash Screen) */
@keyframes pageFadeSlide {
    from { opacity: 0; transform: translateY(12px); }
    to { opacity: 1; transform: translateY(0); }
}
@keyframes brandDropIn {
    from { opacity: 0; transform: translateY(-16px) scale(0.95); }
    to { opacity: 1; transform: translateY(0) scale(1); }
}
@keyframes cardPopIn {
    from { opacity: 0; transform: translateY(28px) scale(0.95); }
    to { opacity: 1; transform: translateY(0) scale(1); }
}
@keyframes formTabSlide {
    from { opacity: 0; transform: translateY(10px); }
    to { opacity: 1; transform: translateY(0); }
}
@keyframes splashLogoIn {
    0% { opacity: 0; transform: scale(0.68) translateY(14px); }
    70% { opacity: 1; transform: scale(1.05) translateY(-2px); }
    100% { opacity: 1; transform: scale(1) translateY(0); }
}
@keyframes splashPulseRing {
    0% { transform: scale(0.95); opacity: 0.65; }
    100% { transform: scale(1.55); opacity: 0; }
}
@keyframes splashTextUp {
    from { opacity: 0; transform: translateY(12px); }
    to { opacity: 1; transform: translateY(0); }
}
@keyframes splashFadeOut {
    0% { opacity: 1; transform: scale(1); }
    100% { opacity: 0; transform: scale(1.04); visibility: hidden; pointer-events: none; }
}
.page-view {
    width: 100%;
    animation: pageFadeSlide 0.34s cubic-bezier(0.22, 1, 0.36, 1) both;
}
#splash-overlay {
    position: absolute;
    inset: 0;
    z-index: 9999;
    pointer-events: none;
    border-radius: inherit;
    background: linear-gradient(165deg, #1a54be 0%, #2167d5 50%, #4d90f7 100%);
    color: #ffffff;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: calc(24px + env(safe-area-inset-top)) 28px calc(32px + env(safe-area-inset-bottom));
    text-align: center;
}
#splash-overlay.splash-go {
    animation: splashFadeOut 0.55s cubic-bezier(0.22, 1, 0.36, 1) 1.85s forwards;
}
.splash-logo-wrap {
    position: relative;
    width: 88px;
    height: 88px;
    margin-bottom: 18px;
    display: grid;
    place-items: center;
}
.splash-pulse-ring {
    position: absolute;
    inset: 0;
    border-radius: 50%;
    border: 2px solid rgba(255, 255, 255, 0.55);
    animation: splashPulseRing 1.5s cubic-bezier(0.16, 1, 0.3, 1) 0.25s infinite;
}
.splash-logo-circle {
    position: relative;
    z-index: 1;
    width: 88px;
    height: 88px;
    border-radius: 50%;
    background: #ffffff;
    padding: 8px;
    box-shadow: 0 14px 32px rgba(10, 32, 80, 0.28);
    display: grid;
    place-items: center;
    overflow: hidden;
    animation: splashLogoIn 0.65s cubic-bezier(0.22, 1, 0.36, 1) both;
}
.splash-logo-circle img {
    width: 100%;
    height: 100%;
    object-fit: contain;
}
.splash-title {
    margin: 0 0 6px;
    font-size: 21px;
    font-weight: 800;
    letter-spacing: -0.02em;
    color: #ffffff;
    animation: splashTextUp 0.5s cubic-bezier(0.22, 1, 0.36, 1) 0.25s both;
}
.splash-tagline {
    margin: 4px 0 0;
    font-size: 12.5px;
    font-weight: 500;
    letter-spacing: 0.01em;
    color: rgba(255, 255, 255, 0.9);
    animation: splashTextUp 0.5s cubic-bezier(0.22, 1, 0.36, 1) 0.38s both;
}
.splash-waiting .auth-top-brand,
.splash-waiting .auth-figma-card {
    opacity: 0;
}
.auth-reveal .auth-top-brand {
    animation: brandDropIn 0.55s cubic-bezier(0.22, 1, 0.36, 1) 1.85s both;
}
.auth-reveal .auth-figma-card {
    animation: cardPopIn 0.6s cubic-bezier(0.22, 1, 0.36, 1) 1.95s both;
}
.auth-form-panel {
    animation: formTabSlide 0.28s cubic-bezier(0.22, 1, 0.36, 1) both;
}

@media (max-width: 499px) {
    #splash-overlay {
        position: fixed;
        inset: 0;
        border-radius: 0;
    }
    .bottom-nav {
        left: 0; right: 0; transform: none; max-width: 100%;
    }
}
@media (min-width: 500px) {
    body { background: #e2ebf5; }
    .app-shell {
        margin-top: 16px; margin-bottom: 16px;
        min-height: calc(100vh - 32px);
        border-radius: 28px;
        box-shadow: 0 12px 32px rgba(15, 23, 42, 0.08);
    }
    .bottom-nav { bottom: 16px; border: 1px solid #dce7f2; border-radius: 0 0 28px 28px; }
}

/* Avatar & Kotak Identitas Pelapor */
.google-avatar {
    width: 38px;
    height: 38px;
    border-radius: 50%;
    background: linear-gradient(135deg, #2167d5, #008f91);
    color: #ffffff;
    font-weight: 800;
    font-size: 14px;
    display: grid;
    place-items: center;
    flex: 0 0 auto;
}
.sender-profile-box {
    display: flex;
    align-items: center;
    gap: 11px;
    background: #f0f7ff;
    border: 1px solid #bfdbfe;
    border-radius: 14px;
    padding: 11px 12px;
    margin-bottom: 14px;
}

/* Gaya Pop-up Modal Informasi & Panduan Aman */
.modal-dialog {
    max-width: 396px !important;
    margin: 24px auto !important;
}
.modal-content {
    border: 0 !important;
    border-radius: 24px !important;
    box-shadow: 0 20px 48px rgba(15, 23, 42, 0.22) !important;
    overflow: hidden;
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}
.modal-header {
    background: var(--blue);
    color: #ffffff;
    border-bottom: 0 !important;
    padding: 16px 18px !important;
}
.modal-title {
    font-size: 16px !important;
    font-weight: 800 !important;
    color: #ffffff !important;
}
.modal-header .btn-close {
    filter: invert(1) brightness(2);
    opacity: 0.9;
}
.modal-body {
    padding: 16px 18px !important;
    background: #f8fbff;
    color: var(--blue-dark);
    max-height: 70vh;
    overflow-y: auto;
}
.modal-footer {
    background: #ffffff;
    border-top: 1px solid #e2e8f0 !important;
    padding: 12px 18px !important;
}
.info-popup-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 16px;
    padding: 13px 14px;
    margin-bottom: 11px;
}
.info-popup-card:last-child {
    margin-bottom: 0;
}
.info-popup-card h4 {
    margin: 0 0 6px;
    font-size: 14px;
    font-weight: 800;
    color: var(--blue-dark);
}
.info-popup-card p, .info-popup-card li {
    font-size: 12.5px;
    line-height: 1.5;
    color: #475569;
    margin: 0;
}
.info-popup-card ol {
    margin: 4px 0 0;
    padding-left: 18px;
}
.info-popup-card li {
    margin-bottom: 5px;
}
.info-popup-emergency {
    background: #fff1f2;
    border: 1px solid #fecdd3;
    border-radius: 16px;
    padding: 13px 14px;
    margin-bottom: 11px;
}
.info-popup-emergency h4 {
    margin: 0 0 5px;
    font-size: 14px;
    font-weight: 800;
    color: #be123c;
}
.info-popup-emergency p {
    margin: 0;
    font-size: 12.5px;
    line-height: 1.45;
    color: #881337;
}
.notice-popup-link {
    display: inline-block;
    color: var(--teal) !important;
    font-weight: 750 !important;
    font-size: 13px !important;
    text-decoration: none !important;
    padding: 0 !important;
}

/* Desain Layar Login & Daftar Terpadu Warga (Header Brand + Kartu Putih + Gelombang Bawah) */
.auth-figma-screen {
    width: 100%;
    display: flex;
    flex-direction: column;
    justify-content: center;
    padding: 6px 2px 18px;
}
.auth-wave-bg {
    position: absolute;
    left: -18px;
    right: -18px;
    bottom: calc(-24px - env(safe-area-inset-bottom));
    height: 140px;
    pointer-events: none;
    z-index: 0;
    overflow: hidden;
}
.auth-wave-bg svg {
    width: 100%;
    height: 100%;
    display: block;
}
.auth-top-brand {
    position: relative;
    z-index: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 11px;
    margin: 4px 0 20px;
    animation: brandDropIn 0.45s cubic-bezier(0.22, 1, 0.36, 1) both;
}
.auth-top-logo {
    width: 48px;
    height: 48px;
    border-radius: 50%;
    background: #ffffff;
    padding: 4px;
    box-shadow: 0 6px 16px rgba(27, 61, 91, 0.14);
    display: grid;
    place-items: center;
    overflow: hidden;
    flex: 0 0 auto;
}
.auth-top-logo img {
    width: 100%;
    height: 100%;
    object-fit: contain;
}
.auth-top-title {
    font-size: 15px;
    font-weight: 800;
    color: var(--blue-dark);
    line-height: 1.2;
}
.auth-top-sub {
    font-size: 11px;
    font-weight: 600;
    color: #3b5978;
    margin-top: 2px;
}
.auth-figma-card {
    position: relative;
    z-index: 1;
    background: #ffffff;
    border-radius: 28px;
    padding: 26px 22px 24px;
    box-shadow: 0 18px 42px rgba(27, 61, 91, 0.15);
    text-align: left;
    animation: cardPopIn 0.45s cubic-bezier(0.22, 1, 0.36, 1) both;
}
.auth-tab-bar {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px;
    background: #eef4fc;
    padding: 4px;
    border-radius: 999px;
    margin-bottom: 18px;
}
.auth-tab-btn,
.btn-figma-pill,
.figma-text-link {
    position: relative;
    z-index: 5;
    cursor: pointer !important;
    pointer-events: auto !important;
}
.auth-tab-btn *,
.btn-figma-pill * {
    pointer-events: none;
}
.auth-tab-btn {
    border: 0 !important;
    border-radius: 999px !important;
    padding: 8px 12px !important;
    font-size: 13px !important;
    font-weight: 700 !important;
    background: transparent !important;
    color: var(--muted) !important;
    box-shadow: none !important;
    transition: all 0.2s ease !important;
}
.auth-tab-btn.active {
    background: #ffffff !important;
    color: var(--blue) !important;
    box-shadow: 0 3px 10px rgba(27, 61, 91, 0.10) !important;
}
.auth-figma-title {
    margin: 0 0 4px;
    font-size: 24px;
    font-weight: 800;
    color: var(--blue-dark);
    letter-spacing: -0.02em;
}
.auth-figma-sub {
    margin: 0 0 20px;
    font-size: 12px;
    color: var(--muted);
    line-height: 1.4;
}
.figma-input-row {
    display: flex;
    align-items: center;
    gap: 12px;
    border-bottom: 1.5px solid #cbd5e1;
    padding: 6px 2px 8px;
    margin-bottom: 15px;
    transition: border-color 0.2s ease;
}
.figma-input-row:focus-within {
    border-bottom-color: var(--blue);
}
.figma-field-icon {
    width: 34px;
    height: 34px;
    border-radius: 50%;
    flex: 0 0 auto;
    display: grid;
    place-items: center;
    background: linear-gradient(145deg, #3b82f6 0%, #1d63dc 100%);
    box-shadow:
        0 5px 12px rgba(33, 103, 213, 0.30),
        inset 0 1.5px 2px rgba(255, 255, 255, 0.45);
}
.figma-input-row .shiny-input-container {
    margin-bottom: 0 !important;
    flex: 1;
}
.figma-input-row input {
    border: 0 !important;
    border-radius: 0 !important;
    padding: 4px 2px !important;
    font-size: 13.5px !important;
    background: transparent !important;
    color: var(--blue-dark) !important;
    box-shadow: none !important;
}
.figma-input-row input::placeholder {
    color: #94a3b8 !important;
    font-weight: 500;
}
.figma-forgot-wrap {
    text-align: right;
    margin: -6px 0 16px;
}
.btn-figma-pill {
    width: 100%;
    border: 0 !important;
    border-radius: 999px !important;
    padding: 12px 18px !important;
    font-size: 14px !important;
    font-weight: 750 !important;
    color: #ffffff !important;
    background: linear-gradient(180deg, #367be8 0%, #1d5ec9 100%) !important;
    box-shadow: 0 8px 18px rgba(33, 103, 213, 0.28) !important;
    transition: transform 0.15s ease, filter 0.15s ease !important;
}
.btn-figma-pill:hover {
    filter: brightness(1.04);
    transform: translateY(-1px);
}
.btn-figma-pill:active {
    transform: scale(0.98);
}
.auth-switch-row {
    margin-top: 14px;
    padding-top: 12px;
    border-top: 1px solid #e2e8f0;
    text-align: center;
    font-size: 12.5px;
    color: var(--muted);
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 4px;
}
.figma-text-link {
    border: 0 !important;
    background: transparent !important;
    padding: 2px 4px !important;
    font-size: 12.5px !important;
    font-weight: 750 !important;
    color: var(--blue) !important;
    box-shadow: none !important;
    text-decoration: none !important;
}
.figma-text-link:hover {
    text-decoration: underline !important;
}

/* Gaya Pop-up Chat Koordinasi Petugas */
.chat-thread-box {
    display: flex;
    flex-direction: column;
    gap: 10px;
    max-height: 310px;
    overflow-y: auto;
    padding: 4px 2px 8px;
}
.chat-bubble-wrap {
    display: flex;
    flex-direction: column;
    max-width: 84%;
}
.chat-bubble-wrap.mine {
    align-self: flex-end;
    align-items: flex-end;
}
.chat-bubble-wrap.theirs {
    align-self: flex-start;
    align-items: flex-start;
}
.chat-sender-meta {
    font-size: 10.5px;
    font-weight: 700;
    color: var(--muted);
    margin-bottom: 3px;
}
.chat-bubble {
    padding: 10px 13px;
    border-radius: 16px;
    font-size: 12.5px;
    line-height: 1.45;
    word-break: break-word;
}
.chat-bubble-wrap.mine .chat-bubble {
    background: var(--blue);
    color: #ffffff;
    border-bottom-right-radius: 4px;
}
.chat-bubble-wrap.theirs .chat-bubble {
    background: #ffffff;
    color: var(--blue-dark);
    border: 1px solid #dce7f2;
    border-bottom-left-radius: 4px;
}
.chat-compose-row {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-top: 12px;
    padding-top: 10px;
    border-top: 1px solid #e2e8f0;
}
.chat-compose-row .shiny-input-container {
    margin-bottom: 0 !important;
    flex: 1;
}
.btn-chat-send {
    background: var(--teal) !important;
    border-color: var(--teal) !important;
    color: #ffffff !important;
    border-radius: 12px !important;
    padding: 9px 14px !important;
    font-size: 13px !important;
    font-weight: 700 !important;
    white-space: nowrap;
}
.chat-modal-backdrop {
    position: fixed;
    inset: 0;
    z-index: 1050;
    background: rgba(15, 23, 42, 0.55);
    backdrop-filter: blur(2px);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 16px;
    animation: pageFadeSlide 0.2s ease both;
}
.chat-modal-card {
    width: 100%;
    max-width: 396px;
    background: #f8fbff;
    border-radius: 24px;
    overflow: hidden;
    box-shadow: 0 22px 48px rgba(15, 23, 42, 0.28);
    animation: cardPopIn 0.26s cubic-bezier(0.22, 1, 0.36, 1) both;
}
.chat-modal-header {
    background: var(--blue);
    color: #ffffff;
    padding: 15px 18px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
}
.chat-modal-title {
    margin: 0;
    font-size: 15.5px;
    font-weight: 800;
    color: #ffffff;
}
.chat-modal-sub {
    margin: 2px 0 0;
    font-size: 11.5px;
    color: rgba(255, 255, 255, 0.88);
}
.chat-modal-close {
    border: 0 !important;
    background: rgba(255, 255, 255, 0.18) !important;
    color: #ffffff !important;
    width: 30px;
    height: 30px;
    border-radius: 50% !important;
    padding: 0 !important;
    font-size: 18px !important;
    line-height: 1 !important;
    display: grid !important;
    place-items: center !important;
    cursor: pointer !important;
}
.chat-modal-body {
    padding: 14px 16px;
}
.chat-modal-footer {
    background: #ffffff;
    border-top: 1px solid #e2e8f0;
    padding: 10px 16px;
    display: flex;
    justify-content: flex-end;
}

/* Gaya Tombol Lonceng & Pop-up Notifikasi */
.bell-btn {
    position: relative;
    width: 40px;
    height: 40px;
    border-radius: 50% !important;
    background: #ffffff !important;
    border: 1px solid #dce7f2 !important;
    padding: 0 !important;
    display: grid !important;
    place-items: center !important;
    box-shadow: 0 3px 10px rgba(27, 61, 91, 0.06) !important;
    cursor: pointer !important;
    transition: transform 0.15s ease, box-shadow 0.15s ease !important;
}
.bell-btn:hover {
    transform: translateY(-1px);
    box-shadow: 0 6px 14px rgba(33, 103, 213, 0.12) !important;
}
.bell-btn:active {
    transform: scale(0.93);
}
.bell-btn * {
    pointer-events: none;
}
.bell-badge {
    position: absolute;
    top: -3px;
    right: -3px;
    min-width: 18px;
    height: 18px;
    border-radius: 999px;
    background: #ef4444;
    color: #ffffff;
    font-size: 10px;
    font-weight: 800;
    display: grid;
    place-items: center;
    padding: 0 4px;
    border: 2px solid var(--page);
}
.notif-list-box {
    display: flex;
    flex-direction: column;
    gap: 9px;
    max-height: 330px;
    overflow-y: auto;
}
.notif-item-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 15px;
    padding: 12px 13px;
}
.notif-item-card.unread {
    background: #f0f7ff;
    border-color: #bfdbfe;
}
.notif-item-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    margin-bottom: 4px;
}
.notif-item-title {
    font-size: 13px;
    font-weight: 800;
    color: var(--blue-dark);
}
.notif-item-time {
    font-size: 11px;
    color: var(--muted);
    white-space: nowrap;
}
.notif-item-desc {
    margin: 0;
    font-size: 12.5px;
    line-height: 1.45;
    color: #475569;
}
"""

# Kerangka utama UI aplikasi Shiny
app_ui = ui.page_fluid(
    ui.tags.head(
        ui.tags.title("Sahabat Pulih"),
        ui.tags.meta(
            name="viewport",
            content="width=device-width, initial-scale=1, maximum-scale=1, viewport-fit=cover",
        ),
        ui.tags.link(rel="manifest", href="manifest.json"),
        ui.tags.link(rel="apple-touch-icon", href="logo.png"),
        ui.tags.meta(name="theme-color", content="#2167d5"),
        ui.tags.meta(name="apple-mobile-web-app-capable", content="yes"),
        ui.tags.meta(name="apple-mobile-web-app-status-bar-style", content="default"),
        ui.tags.meta(name="apple-mobile-web-app-title", content="Sahabat Pulih"),
        ui.tags.link(
            rel="stylesheet",
            href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",
        ),
        ui.tags.script(
            src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js",
        ),
        ui.tags.style(CSS),
    ),
    ui.div(
        {"class": "app-shell splash-waiting", "id": "app-shell"},
        # Layar pembuka animasi (Splash Screen) yang mulai setelah koneksi server siap
        ui.div(
            {"id": "splash-overlay"},
            ui.div(
                {"class": "splash-logo-wrap"},
                ui.div({"class": "splash-pulse-ring"}),
                ui.div(
                    {"class": "splash-logo-circle"},
                    ui.tags.img(src="logo.png", alt="Logo Sahabat Pulih"),
                ),
            ),
            ui.h1("Sahabat Pulih", class_="splash-title"),
            ui.p("Kepedulian Anda, awal pemulihan mereka.", class_="splash-tagline"),
        ),
        ui.tags.script(
            """
            (function() {
                if ('serviceWorker' in navigator) {
                    window.addEventListener('load', function() {
                        navigator.serviceWorker.register('sw.js').catch(function() {});
                    });
                }

                // Simpan & pulihkan sesi login, akun terdaftar, serta riwayat laporan di perangkat
                var STORAGE_KEY = 'fstr_app_state_v1';

                function initPersistenceHandlers() {
                    if (!window.Shiny) return;
                    Shiny.addCustomMessageHandler('save_fstr_state', function(payload) {
                        try {
                            localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
                        } catch (e) {}
                    });
                }

                function restoreStateToShiny() {
                    try {
                        var raw = localStorage.getItem(STORAGE_KEY);
                        Shiny.setInputValue('client_saved_state', raw || '{}', {priority: 'event'});
                    } catch (e) {
                        Shiny.setInputValue('client_saved_state', '{}', {priority: 'event'});
                    }
                }

                var started = false;
                function startSplashSequence() {
                    if (started) return;
                    started = true;
                    var splash = document.getElementById('splash-overlay');
                    var shell = document.getElementById('app-shell');
                    if (splash) splash.classList.add('splash-go');
                    if (shell) shell.classList.add('auth-reveal');
                    setTimeout(function() {
                        if (splash) splash.remove();
                        if (shell) {
                            shell.classList.remove('splash-waiting');
                            shell.classList.remove('auth-reveal');
                        }
                    }, 2600);
                }

                initPersistenceHandlers();

                if (window.jQuery) {
                    window.jQuery(document).one('shiny:connected', function() {
                        initPersistenceHandlers();
                        setTimeout(restoreStateToShiny, 60);
                        setTimeout(startSplashSequence, 150);
                    });
                }
                setTimeout(startSplashSequence, 2500);
            })();
            """
        ),
        ui.output_ui("page_content"),
        ui.output_ui("bottom_nav"),
        ui.output_ui("chat_popup_ui"),
        ui.output_ui("notif_popup_ui"),
        ui.output_ui("state_sync_ui"),
    ),
)


def make_table(rows, columns):
    """Membangun tabel HTML responsif untuk daftar riwayat laporan."""
    if not rows:
        return ui.p("Belum ada data.", class_="helper")
    header = ui.tags.tr(*[ui.tags.th(col[1]) for col in columns])
    body = []
    for row in rows:
        body.append(
            ui.tags.tr(
                *[ui.tags.td(escape(str(row.get(col[0], "")))) for col in columns]
            )
        )
    return ui.div(
        {"class": "table-wrap"},
        ui.tags.table(
            {"class": "data-table"},
            ui.tags.thead(header),
            ui.tags.tbody(*body),
        ),
    )


def page_header(title, subtitle, icon=""):
    """Header seragam di setiap halaman aplikasi."""
    return ui.div(
        {"class": "page-heading"},
        ui.div(
            ui.h1(title),
            ui.p(subtitle),
        ),
        ui.span({"class": "bell"}, icon),
    )


def _auth_wave_background():
    """Latar belakang gelombang putih bertumpuk di dasar layar login/daftar."""
    return ui.div(
        {"class": "auth-wave-bg"},
        ui.HTML(
            '<svg viewBox="0 0 430 170" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">'
            '<path d="M0,65 C95,125 185,15 290,72 C355,108 400,82 430,68 L430,170 L0,170 Z" fill="rgba(255,255,255,0.42)"/>'
            '<path d="M0,102 C110,48 215,152 330,96 C380,72 410,90 430,102 L430,170 L0,170 Z" fill="rgba(255,255,255,0.85)"/>'
            "</svg>"
        ),
    )


def _auth_gradient_style():
    """Memastikan gradasi biru & posisi gelombang tetap menempel rapi di bawah layar."""
    return ui.tags.style(
        "@media (max-width: 499px) { "
        "html, body { background: linear-gradient(180deg, #e8f1fd 0%, #8fb8f6 52%, #4c89ec 100%) !important; background-attachment: fixed !important; } "
        ".app-shell { max-width: 100% !important; width: 100% !important; min-height: 100dvh !important; margin: 0 !important; border-radius: 0 !important; } "
        "} "
        ".app-shell { background: linear-gradient(180deg, #e8f1fd 0%, #8fb8f6 52%, #4c89ec 100%) !important; "
        "display: flex; flex-direction: column; justify-content: center; overflow: hidden; "
        "padding: calc(14px + env(safe-area-inset-top)) 18px calc(24px + env(safe-area-inset-bottom)) !important; } "
        ".app-shell > #page_content { flex: 1; display: flex; flex-direction: column; width: 100%; } "
        ".app-shell > #page_content > .page-view { flex: 1; display: flex; flex-direction: column; justify-content: center; width: 100%; }"
    )


def _figma_icons():
    """Ikon SVG putih untuk kolom input nama pengguna, nomor ponsel, dan kata sandi."""
    user_svg = ui.HTML(
        '<svg width="17" height="17" viewBox="0 0 24 24" fill="white" xmlns="http://www.w3.org/2000/svg">'
        '<circle cx="12" cy="8" r="4"/>'
        '<path d="M4 20c0-3.866 3.582-7 8-7s8 3.134 8 7H4z"/>'
        "</svg>"
    )
    phone_svg = ui.HTML(
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="white" xmlns="http://www.w3.org/2000/svg">'
        '<path d="M6.62 10.79a15.05 15.05 0 0 0 6.59 6.59l2.2-2.2a1 1 0 0 1 1.01-.24c1.12.37 2.33.57 3.58.57a1 1 0 0 1 1 1V20a1 1 0 0 1-1 1C10.07 21 3 13.93 3 5a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.25.2 2.46.57 3.58a1 1 0 0 1-.25 1.01l-2.2 2.2z"/>'
        "</svg>"
    )
    lock_svg = ui.HTML(
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="white" xmlns="http://www.w3.org/2000/svg">'
        '<path d="M17 9h-1V7a4 4 0 0 0-8 0v2H7a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-8a2 2 0 0 0-2-2zm-7-2a2 2 0 1 1 4 0v2h-4V7zm3 8.73V17a1 1 0 1 1-2 0v-1.27a2 2 0 1 1 2 0z"/>'
        "</svg>"
    )
    return user_svg, phone_svg, lock_svg


def citizen_auth_page(active_tab="login", error_msg="", success_msg="", prefill_phone=""):
    """Halaman terpadu Login & Daftar khusus Warga dengan tab Masuk | Daftar."""
    user_svg, phone_svg, lock_svg = _figma_icons()
    is_login = active_tab == "login"

    form_body = (
        ui.div(
            ui.h2("Login", class_="auth-figma-title"),
            ui.p("Masuk dengan akun warga Anda untuk mulai melapor.", class_="auth-figma-sub"),
            ui.div({"class": "login-success-box"}, success_msg) if success_msg else ui.div(),
            ui.div({"class": "login-error-box"}, error_msg) if error_msg else ui.div(),
            ui.div(
                {"class": "figma-input-row"},
                ui.div({"class": "figma-field-icon"}, phone_svg),
                ui.input_text("login_phone", label=None, value=prefill_phone, placeholder="Nomor ponsel"),
            ),
            ui.div(
                {"class": "figma-input-row"},
                ui.div({"class": "figma-field-icon"}, lock_svg),
                ui.input_password("login_password", label=None, placeholder="Kata sandi"),
            ),
            ui.div(
                {"class": "figma-forgot-wrap"},
                ui.input_action_button("btn_forgot_citizen_pass", "Lupa kata sandi?", class_="figma-text-link"),
            ),
            ui.input_action_button("btn_submit_citizen_login", "Masuk", class_="btn-figma-pill"),
            ui.div(
                {"class": "auth-switch-row"},
                ui.span("Belum punya akun?"),
                ui.input_action_button("btn_citizen_switch_to_reg", "Daftar", class_="figma-text-link"),
            ),
        )
        if is_login
        else ui.div(
            ui.h2("Daftar", class_="auth-figma-title"),
            ui.p("Buat akun pelapor baru agar profil Anda tersimpan.", class_="auth-figma-sub"),
            ui.div({"class": "login-error-box"}, error_msg) if error_msg else ui.div(),
            ui.div(
                {"class": "figma-input-row"},
                ui.div({"class": "figma-field-icon"}, user_svg),
                ui.input_text("reg_name", label=None, placeholder="Nama pengguna"),
            ),
            ui.div(
                {"class": "figma-input-row"},
                ui.div({"class": "figma-field-icon"}, phone_svg),
                ui.input_text("reg_phone", label=None, placeholder="Nomor ponsel"),
            ),
            ui.div(
                {"class": "figma-input-row"},
                ui.div({"class": "figma-field-icon"}, lock_svg),
                ui.input_password("reg_password", label=None, placeholder="Kata sandi"),
            ),
            ui.input_action_button("btn_submit_register", "Daftar", class_="btn-figma-pill"),
            ui.div(
                {"class": "auth-switch-row"},
                ui.span("Sudah punya akun?"),
                ui.input_action_button("btn_citizen_switch_to_login", "Masuk", class_="figma-text-link"),
            ),
        )
    )

    return ui.div(
        {"class": "auth-figma-screen"},
        _auth_gradient_style(),
        _auth_wave_background(),
        ui.div(
            {"class": "auth-top-brand"},
            ui.div({"class": "auth-top-logo"}, ui.tags.img(src="logo.png", alt="Logo")),
            ui.div(
                ui.div("From Street to Recovery", class_="auth-top-title"),
                ui.div("Layanan pelaporan & rujukan warga", class_="auth-top-sub"),
            ),
        ),
        ui.div(
            {"class": "auth-figma-card"},
            ui.div(
                {"class": "auth-tab-bar"},
                ui.input_action_button(
                    "btn_citizen_tab_login",
                    "Masuk",
                    class_="auth-tab-btn active" if is_login else "auth-tab-btn",
                ),
                ui.input_action_button(
                    "btn_citizen_tab_register",
                    "Daftar",
                    class_="auth-tab-btn active" if not is_login else "auth-tab-btn",
                ),
            ),
            ui.div({"class": "auth-form-panel"}, form_body),
        ),
    )


def home_page(reports, user_profile=None, unread_notif=0):
    """Halaman utama Beranda untuk warga pelapor."""
    total = len(reports)
    pending = sum(r["status"] == "Menunggu verifikasi" for r in reports)
    done = sum(r["status"] == "Ditindaklanjuti" for r in reports)

    if reports:
        latest = reports[0]
        latest_card = ui.div(
            {"class": "panel"},
            ui.div(
                {"style": "display:flex;justify-content:space-between;gap:8px;align-items:center"},
                ui.span({"class": "latest-id"}, latest["id"]),
                ui.span({"class": "pill"}, latest["status"]),
            ),
            ui.p(
                f"Laporan dari {latest['desa/kelurahan']}, {latest['kabupaten/kota']} • Pelapor: {latest.get('pelapor', '-')}.",
                class_="report-description",
            ),
        )
    else:
        latest_card = ui.div(
            {"class": "panel"},
            ui.div(
                {"style": "display:flex;justify-content:space-between;gap:8px;align-items:center"},
                ui.span({"class": "latest-id"}, "Belum ada laporan"),
                ui.span({"class": "pill"}, "Siap digunakan"),
            ),
            ui.p(
                "Laporan yang kamu kirim akan muncul di bagian ini.",
                class_="report-description",
            ),
        )

    welcome_text = (
        f"Halo, {user_profile['name']}"
        if user_profile and user_profile.get("name")
        else "Selamat datang, Sahabat Peduli"
    )

    # Kartu pintasan Chat Petugas hanya tampil setelah warga mengirim laporan
    chat_panel = (
        ui.div(
            {"class": "panel", "style": "display:flex;align-items:center;justify-content:space-between;gap:10px;"},
            ui.div(
                ui.div({"style": "font-size:14px;font-weight:800;color:#1b3d5b;"}, "💬 Konsultasi & Chat Petugas"),
                ui.div(
                    {"style": "font-size:12px;color:#71869b;margin-top:2px;"},
                    f"Koordinasi tindak lanjut laporan {reports[0]['id']} dengan kader atau petugas.",
                ),
            ),
            ui.input_action_button("btn_open_chat_home", "Buka Chat", class_="role-switch-btn"),
        )
        if reports
        else ui.div()
    )

    bell_button = ui.input_action_button(
        "btn_open_notif",
        ui.div(
            {"style": "position:relative;display:grid;place-items:center;width:100%;height:100%;"},
            ui.tags.img(src="Lonceng.png", alt="Notifikasi", style="width: 22px; height: 22px; object-fit: contain;"),
            ui.span({"class": "bell-badge"}, str(unread_notif)) if unread_notif > 0 else ui.div(),
        ),
        class_="bell-btn",
    )

    return ui.div(
        page_header(
            ui.tags.span("Beranda", style="font-weight: 680;"),
            "Bersama, hadirkan kepedulian.",
            bell_button,
        ),
        ui.div(
            {"class": "hero"},
            ui.div(
                {"class": "brand-row"},
                ui.div({"class": "brand-mark"}, ui.tags.img(src="logo.png", alt="Logo")),
                ui.div({"class": "brand-name"}, "From Street", ui.tags.br(), "to Recovery"),
            ),
            ui.p(welcome_text, class_="welcome"),
            ui.h2("Kepedulian Anda, awal pemulihan mereka.", style="font-weight: 680; font-size: 18px;"),
            ui.p(
                ui.HTML(
                    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                    'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" '
                    'style="vertical-align:-3px;margin-right:6px;">'
                    '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>'
                    '<polyline points="9 12 11 14 15 10"/>'
                    "</svg>"
                ),
                "Pelaporan aman • Bukan layanan diagnosis",
                class_="disclaimer",
            ),
        ),
        ui.div(
            {"class": "quick-actions"},
            ui.div(
                {"class": "quick-action"},
                ui.input_action_button(
                    "quick_report",
                    ui.tags.img(src="icon_lapor.png", style="width: 100%; height: 100%; object-fit: contain;"),
                    class_="",
                ),
                ui.span("Buat Laporan"),
            ),
            ui.div(
                {"class": "quick-action"},
                ui.input_action_button(
                    "quick_services",
                    ui.tags.img(src="icon_peta.png", style="width: 100%; height: 100%; object-fit: contain;"),
                    class_="",
                ),
                ui.span("Peta Layanan"),
            ),
            ui.div(
                {"class": "quick-action"},
                ui.input_action_button(
                    "quick_status",
                    ui.tags.img(src="icon_status.png", style="width: 100%; height: 100%; object-fit: contain;"),
                    class_="",
                ),
                ui.span("Status Laporan"),
            ),
            ui.div(
                {"class": "quick-action"},
                ui.input_action_button(
                    "quick_info",
                    ui.tags.img(src="icon_info.png", style="width: 100%; height: 100%; object-fit: contain;"),
                    class_="",
                ),
                ui.span("Informasi"),
            ),
        ),
        ui.div(
            {"class": "section-title"},
            ui.h2("Laporan Anda"),
            ui.span("Selama sesi ini"),
        ),
        ui.div(
            {"class": "metrics"},
            ui.div({"class": "metric"}, ui.tags.strong(str(total)), ui.span("Total")),
            ui.div({"class": "metric"}, ui.tags.strong(str(pending)), ui.span("Diproses")),
            ui.div({"class": "metric"}, ui.tags.strong(str(done)), ui.span("Selesai")),
        ),
        latest_card,
        chat_panel,
        ui.div(
            {"class": "notice"},
            ui.h3(
                ui.tags.img(
                    src="icon_telpon.png",
                    alt="Telepon",
                    style="width: 24px; height: 24px; vertical-align: -5px; margin-right: 6px; mix-blend-mode: multiply;",
                ),
                "Ada bahaya langsung?",
            ),
            ui.p(
                "Jaga jarak aman. Hubungi 112 jika tersedia di wilayah Anda, "
                "atau layanan darurat setempat."
            ),
            ui.input_action_link(
                "btn_open_info_modal",
                "Lihat panduan bantuan aman  →",
                class_="notice-popup-link",
            ),
        ),
        ui.p(
            "Bersama masyarakat, menuju akses bantuan yang lebih baik.",
            class_="helper",
            style="text-align:center;margin:20px 0",
        ),
    )


def report_page(user_profile=None):
    """Halaman formulir pelaporan pengamatan oleh warga."""
    sender_name = (user_profile or {}).get("name") or "Pelapor Terdaftar"
    sender_phone = (user_profile or {}).get("phone") or "-"
    initials = "".join([part[0].upper() for part in sender_name.split()[:2]]) or "P"

    return ui.div(
        page_header("Buat laporan", "Sampaikan pengamatan secara aman."),
        ui.div(
            {"class": "panel"},
            ui.h2("Formulir laporan pengamatan", class_="page-card-title"),
            ui.p(
                "Identitas dan nomor HP akun Anda otomatis dilampirkan agar rumah sakit/petugas mengetahui pengirim laporan.",
                class_="helper",
            ),
            ui.div(
                {"class": "sender-profile-box"},
                ui.div({"class": "google-avatar"}, initials),
                ui.div(
                    {"style": "min-width:0;flex:1;"},
                    ui.div({"style": "font-size:11px;font-weight:700;color:#2167d5;"}, "Profil Pelapor Tercatat"),
                    ui.div({"style": "font-size:13.5px;font-weight:800;color:#1b3d5b;"}, sender_name),
                    ui.div(
                        {"style": "font-size:11.5px;color:#475569;"},
                        f"No. HP / WhatsApp: {sender_phone}",
                    ),
                ),
            ),
            ui.input_select("province", "Provinsi", ["Jawa Barat", "DI Yogyakarta", "Lainnya"]),
            ui.input_text("regency", "Kabupaten/Kota", placeholder="Contoh: Kabupaten Bogor"),
            ui.input_text("district", "Kecamatan", placeholder="Nama kecamatan"),
            ui.input_text("village", "Desa/Kelurahan", placeholder="Nama desa/kelurahan"),
            ui.input_select(
                "observation",
                "Jenis pengamatan",
                {
                    "warning": "Tanda membutuhkan perhatian/dukungan",
                    "confinement": "Dugaan pemasungan atau pembatasan kebebasan",
                    "other": "Lainnya / belum yakin",
                },
            ),
            ui.input_text_area(
                "details",
                "Apa yang diamati? (uraian kondisi & lokasi spesifik)",
                rows=4,
                placeholder="Tuliskan fakta yang diamati, kapan terlihat, dan informasi relevan lainnya.",
            ),
            ui.input_select(
                "reporter_role",
                "Peran pelapor",
                ["Warga", "Kader kesehatan", "Petugas kesehatan", "Lainnya"],
            ),
            ui.div(
                {"class": "upload-box"},
                ui.div({"class": "upload-header"}, "Lampiran Bukti (Opsional)"),
                ui.div(
                    {"class": "upload-hint"},
                    "Unggah foto, rekam video, atau pilih dokumen pendukung (maks. 15 MB). Hindari menampilkan wajah secara jelas.",
                ),
                ui.input_file(
                    "media_file",
                    label=None,
                    button_label="Pilih Foto / Video / File",
                    placeholder="Belum ada file dipilih",
                    accept=["image/*", "video/*", ".pdf", ".doc", ".docx"],
                    multiple=False,
                ),
                ui.output_ui("media_preview_ui"),
            ),
            ui.input_checkbox(
                "consent",
                "Saya memahami bahwa laporan ini perlu diverifikasi oleh petugas berwenang.",
            ),
            ui.input_action_button("submit_report", "Kirim laporan", class_="btn-primary"),
            ui.output_ui("submit_feedback"),
        ),
    )


def services_page(selected_filter="Semua"):
    """Halaman pencarian direktori & peta layanan rujukan."""
    filter_buttons = [
        ("filter_all", "Semua"),
        ("filter_puskesmas", "Puskesmas"),
        ("filter_rs", "Rumah Sakit"),
        ("filter_dinkes", "Dinas Kesehatan"),
    ]

    chips_ui = [
        ui.input_action_button(
            btn_id,
            label,
            class_="filter-chip active" if selected_filter == label else "filter-chip",
        )
        for btn_id, label in filter_buttons
    ]

    return ui.div(
        page_header("Peta layanan", "Cari layanan rujukan sesuai wilayah."),
        ui.div(
            {"class": "search-bar-wrap"},
            ui.span({"class": "search-icon"}, "🔍"),
            ui.input_text(
                "service_search",
                label=None,
                placeholder="Cari wilayah (mis. Jogja, DIY, Sleman, Bogor, Jabar)...",
            ),
            ui.output_ui("clear_search_btn_ui"),
        ),
        ui.div(
            {"class": "region-suggestions"},
            ui.span("Contoh wilayah:", class_="region-suggest-label"),
            ui.input_action_button("suggest_jogja", "Jogja / DIY", class_="region-pill"),
            ui.input_action_button("suggest_sleman", "Sleman", class_="region-pill"),
            ui.input_action_button("suggest_bogor", "Bogor", class_="region-pill"),
            ui.input_action_button("suggest_jabar", "Jawa Barat", class_="region-pill"),
        ),
        ui.div({"class": "filter-chips"}, *chips_ui),
        ui.output_ui("services_results_ui"),
    )


def render_services_results(search_query="", selected_filter="Semua"):
    """Merender peta interaktif Leaflet (Esri World Street Map tanpa API Key) dan daftar faskes."""
    query = search_query.strip()

    if not query:
        default_map_script = """
        (function() {
            function initDefaultMap() {
                var mapEl = document.getElementById('service-map');
                if (!mapEl || typeof L === 'undefined') return;
                if (window._fstrMap) {
                    window._fstrMap.remove();
                }
                var map = L.map('service-map', { zoomControl: false }).setView([-7.15, 108.5], 6);
                window._fstrMap = map;
                L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
                    attribution: 'Tiles &copy; Esri',
                    maxZoom: 19
                }).addTo(map);
            }
            window.locateUserOnMap = function() {
                var pill = document.getElementById('map-loc-label');
                if (!navigator.geolocation || !window._fstrMap) {
                    if (pill) pill.textContent = 'GPS tidak tersedia';
                    return;
                }
                if (pill) pill.textContent = 'Mencari lokasi...';
                navigator.geolocation.getCurrentPosition(function(pos) {
                    var lat = pos.coords.latitude;
                    var lng = pos.coords.longitude;
                    if (pill) pill.textContent = 'Lokasi Anda aktif';
                    window._fstrMap.setView([lat, lng], 14);
                    L.circleMarker([lat, lng], {
                        radius: 8,
                        fillColor: '#2167d5',
                        color: '#ffffff',
                        weight: 3,
                        fillOpacity: 1
                    }).addTo(window._fstrMap).bindPopup('Posisi Anda saat ini').openPopup();
                }, function() {
                    if (pill) pill.textContent = 'Izin lokasi ditolak';
                });
            };
            setTimeout(initDefaultMap, 80);
        })();
        """
        return ui.div(
            ui.div(
                {"class": "map-wrapper"},
                ui.div({"id": "service-map"}),
                ui.div({"class": "map-loc-pill", "id": "map-loc-label"}, "Ketik wilayah di kolom pencarian"),
                ui.tags.button(
                    "⌖",
                    type="button",
                    class_="map-gps-btn",
                    title="Deteksi lokasi saya",
                    onclick="locateUserOnMap()",
                ),
            ),
            ui.div(
                {"class": "empty-search-box"},
                ui.tags.strong("Cari wilayah untuk menampilkan layanan"),
                ui.p(
                    "Masukkan nama kota/kabupaten, kecamatan, atau fasilitas kesehatan di kolom pencarian "
                    "agar hanya layanan di wilayah tersebut yang muncul."
                ),
            ),
            ui.tags.script(default_map_script),
        )

    tokens = [t for t in re.split(r"[\s,/+-]+", query.lower()) if t]
    matched_by_region = []
    for s in DEMO_SERVICES:
        searchable_text = " ".join(
            [
                s["name"],
                s["area"],
                s["address"],
                s["level"],
                s.get("keywords", ""),
            ]
        ).lower()
        if all(tok in searchable_text for tok in tokens):
            matched_by_region.append(s)

    filtered_services = (
        matched_by_region
        if selected_filter == "Semua"
        else [s for s in matched_by_region if s["level"] == selected_filter]
    )

    cards_ui = []
    for svc in filtered_services:
        gmaps_url = f"https://www.google.com/maps/dir/?api=1&destination={svc['lat']},{svc['lng']}"
        tel_href = "tel:" + re.sub(r"[^0-9+]", "", svc["contact"])
        icon_file = (
            "icon_puskesmas.png"
            if svc["level"] == "Puskesmas"
            else ("icon_rs.png" if svc["level"] == "Rumah Sakit" else "icon_instansi.png")
        )
        cards_ui.append(
            ui.div(
                {"class": "service-card"},
                ui.div(
                    {"class": "service-card-top"},
                    ui.div(
                        {"class": "service-icon-box"},
                        ui.tags.img(
                            src=icon_file,
                            alt=svc["level"],
                            onerror="this.style.display='none';this.parentElement.textContent='🏥';",
                        ),
                    ),
                    ui.div(
                        {"class": "service-card-body"},
                        ui.div(
                            {"class": "service-card-header"},
                            ui.div({"class": "service-level"}, svc["level"]),
                            ui.div({"class": "service-distance"}, svc["distance"]),
                        ),
                        ui.div({"class": "service-name"}, svc["name"]),
                        ui.div({"class": "service-meta"}, svc["address"]),
                    ),
                ),
                ui.div(
                    {"class": "service-card-footer"},
                    ui.tags.a(
                        f"☎ {svc['contact']}",
                        href=tel_href,
                        class_="service-meta",
                        style="text-decoration:none;font-weight:650;color:#1b3d5b;",
                    ),
                    ui.tags.a(
                        "➤ Rute",
                        href=gmaps_url,
                        target="_blank",
                        rel="noopener noreferrer",
                        class_="btn-rute",
                    ),
                ),
            )
        )

    markers_js_items = []
    for svc in filtered_services:
        gmaps_url = f"https://www.google.com/maps/dir/?api=1&destination={svc['lat']},{svc['lng']}"
        color = "#008f91" if svc["level"] == "Puskesmas" else "#2167d5"
        markers_js_items.append(
            f"{{name: {svc['name']!r}, level: {svc['level']!r}, lat: {svc['lat']}, lng: {svc['lng']}, color: {color!r}, url: {gmaps_url!r}}}"
        )
    markers_array_js = "[" + ", ".join(markers_js_items) + "]"

    map_script = f"""
    (function() {{
        function initServiceMap() {{
            var mapEl = document.getElementById('service-map');
            if (!mapEl || typeof L === 'undefined') return;
            if (window._fstrMap) {{
                window._fstrMap.remove();
            }}
            var services = {markers_array_js};
            var centerLat = services.length ? services[0].lat : -6.5971;
            var centerLng = services.length ? services[0].lng : 106.8060;

            var map = L.map('service-map', {{ zoomControl: false }}).setView([centerLat, centerLng], 12);
            window._fstrMap = map;

            L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
                attribution: 'Tiles &copy; Esri',
                maxZoom: 19
            }}).addTo(map);

            var bounds = [];
            services.forEach(function(s) {{
                var pinHtml = '<div style="width:28px;height:28px;border-radius:50%;background:' + s.color +
                    ';border:3px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.3);display:grid;place-items:center;color:#fff;font-weight:800;font-size:12px;">+</div>';
                var icon = L.divIcon({{
                    html: pinHtml,
                    className: '',
                    iconSize: [28, 28],
                    iconAnchor: [14, 14]
                }});
                var popupHtml = '<div style="font-family:Inter,sans-serif;font-size:12px;">' +
                    '<strong style="color:#1b3d5b;">' + s.name + '</strong><br>' +
                    '<span style="color:#71869b;">' + s.level + '</span><br>' +
                    '<a href="' + s.url + '" target="_blank" style="display:inline-block;margin-top:5px;color:#2167d5;font-weight:700;text-decoration:none;">Buka Rute Google Maps →</a>' +
                    '</div>';
                L.marker([s.lat, s.lng], {{ icon: icon }}).addTo(map).bindPopup(popupHtml);
                bounds.push([s.lat, s.lng]);
            }});

            if (bounds.length > 1) {{
                map.fitBounds(bounds, {{ padding: [32, 32], maxZoom: 13 }});
            }} else if (bounds.length === 1) {{
                map.setView(bounds[0], 14);
            }}
        }}

        window.locateUserOnMap = function() {{
            var pill = document.getElementById('map-loc-label');
            if (!navigator.geolocation || !window._fstrMap) {{
                if (pill) pill.textContent = 'GPS tidak tersedia';
                return;
            }}
            if (pill) pill.textContent = 'Mencari lokasi...';
            navigator.geolocation.getCurrentPosition(function(pos) {{
                var lat = pos.coords.latitude;
                var lng = pos.coords.longitude;
                if (pill) pill.textContent = 'Lokasi Anda aktif';
                window._fstrMap.setView([lat, lng], 14);
                L.circleMarker([lat, lng], {{
                    radius: 8,
                    fillColor: '#2167d5',
                    color: '#ffffff',
                    weight: 3,
                    fillOpacity: 1
                }}).addTo(window._fstrMap).bindPopup('Posisi Anda saat ini').openPopup();
            }}, function() {{
                if (pill) pill.textContent = 'Izin lokasi ditolak';
            }});
        }};

        setTimeout(initServiceMap, 80);
    }})();
    """

    results_body = (
        cards_ui
        if cards_ui
        else [
            ui.div(
                {"class": "empty-search-box"},
                ui.tags.strong("Layanan tidak ditemukan"),
                ui.p(
                    f"Tidak ada fasilitas yang cocok dengan pencarian '{query}' "
                    f"pada kategori '{selected_filter}'. Coba kata kunci wilayah lain."
                ),
            )
        ]
    )

    return ui.div(
        ui.div(
            {"class": "map-wrapper"},
            ui.div({"id": "service-map"}),
            ui.div({"class": "map-loc-pill", "id": "map-loc-label"}, f"Wilayah: {query}"),
            ui.tags.button(
                "⌖",
                type="button",
                class_="map-gps-btn",
                title="Deteksi lokasi saya",
                onclick="locateUserOnMap()",
            ),
        ),
        ui.div(
            {"class": "section-title"},
            ui.h2("Layanan rujukan"),
            ui.span(f"{len(filtered_services)} fasilitas"),
        ),
        *results_body,
        ui.tags.script(map_script),
    )


def status_page(reports):
    """Halaman riwayat & status tindak lanjut laporan."""
    chat_coordination_bar = (
        ui.div(
            {"class": "role-badge-bar"},
            ui.span({"class": "role-badge-info"}, f"Koordinasi laporan {reports[0]['id']}"),
            ui.input_action_button("btn_open_chat_status", "💬 Chat Petugas", class_="role-switch-btn"),
        )
        if reports
        else ui.div()
    )

    return ui.div(
        page_header("Status laporan", "Pantau tindak lanjut laporan Anda."),
        chat_coordination_bar,
        ui.div(
            {"class": "panel"},
            ui.h2("Riwayat laporan", class_="page-card-title"),
            ui.p(
                "Data tersimpan di perangkat Anda dan otomatis tersinkronisasi jika terhubung ke server rujukan.",
                class_="helper",
            ),
            make_table(
                reports,
                [
                    ("id", "ID"),
                    ("waktu", "Waktu"),
                    ("pelapor", "Pelapor"),
                    ("kontak_pelapor", "No. HP / WA"),
                    ("kabupaten/kota", "Kabupaten/Kota"),
                    ("desa/kelurahan", "Desa/Kelurahan"),
                    ("pengamatan", "Pengamatan"),
                    ("lampiran", "Lampiran"),
                    ("status", "Status"),
                ],
            ),
        ),
    )


def profile_page(reports, user_profile=None):
    """Halaman Profil untuk mengelola identitas pelapor warga dan statistik laporan."""
    total_reports = len(reports)
    pending_reports = sum(r["status"] == "Menunggu verifikasi" for r in reports)
    done_reports = sum(r["status"] == "Ditindaklanjuti" for r in reports)

    if user_profile and user_profile.get("name"):
        display_name = user_profile["name"]
        display_sub = f"No. HP: {user_profile.get('phone') or '-'}"
        display_contact = user_profile.get("phone") or "-"
        badge_label = "Akun Warga"
        btn_text = "Keluar Akun"
    else:
        display_name = "Warga Pelapor"
        display_sub = "Belum masuk akun"
        display_contact = "-"
        badge_label = "Belum Login"
        btn_text = "Masuk / Daftar Akun"

    initials = "".join([part[0].upper() for part in display_name.split()[:2]]) or "W"

    edit_profile_card = ui.div()
    if user_profile and user_profile.get("name"):
        edit_profile_card = ui.div(
            {"class": "panel"},
            ui.h2("Perbarui Data Profil Pelapor", class_="page-card-title"),
            ui.p(
                "Pastikan nama dan nomor WhatsApp aktif agar pihak rumah sakit atau puskesmas mudah menghubungi Anda.",
                class_="helper",
            ),
            ui.input_text(
                "prof_edit_name",
                "Nama Lengkap",
                value=user_profile.get("name", ""),
            ),
            ui.input_text(
                "prof_edit_phone",
                "Nomor HP / WhatsApp",
                value=user_profile.get("phone", ""),
            ),
            ui.input_action_button(
                "btn_save_profile",
                "Simpan Perubahan Profil",
                class_="btn-primary",
            ),
            ui.output_ui("profile_feedback_ui"),
        )

    return ui.div(
        page_header("Profil", "Identitas akun dan ringkasan aktivitas."),
        ui.div(
            {"class": "panel"},
            ui.div(
                {"style": "display:flex;align-items:center;gap:12px;margin-bottom:14px;"},
                ui.div(
                    {"class": "google-avatar", "style": "width:52px;height:52px;font-size:18px;"},
                    initials,
                ),
                ui.div(
                    {"style": "min-width:0;flex:1;"},
                    ui.div(
                        {"style": "display:flex;align-items:center;justify-content:space-between;gap:6px;"},
                        ui.span(
                            {"style": "font-size:16px;font-weight:800;color:#1b3d5b;"},
                            display_name,
                        ),
                        ui.span({"class": "pill"}, badge_label),
                    ),
                    ui.div(
                        {"style": "font-size:12.5px;color:#475569;margin-top:3px;"},
                        display_sub,
                    ),
                    ui.div(
                        {"style": "font-size:12px;color:#71869b;margin-top:2px;"},
                        f"Kontak aktif: {display_contact}",
                    ),
                ),
            ),
            ui.input_action_button(
                "btn_switch_role",
                btn_text,
                class_="role-switch-btn",
                style="width:100%;padding:9px 12px !important;font-size:12.5px !important;",
            ),
        ),
        ui.div(
            {"class": "section-title"},
            ui.h2("Ringkasan Aktivitas"),
            ui.span("Sesi saat ini"),
        ),
        ui.div(
            {"class": "metrics"},
            ui.div({"class": "metric"}, ui.tags.strong(str(total_reports)), ui.span("Total Laporan")),
            ui.div({"class": "metric"}, ui.tags.strong(str(pending_reports)), ui.span("Diproses")),
            ui.div({"class": "metric"}, ui.tags.strong(str(done_reports)), ui.span("Selesai")),
        ),
        edit_profile_card,
    )


def normalize_phone(raw_phone):
    """Membersihkan spasi/tanda baca pada nomor HP agar pencocokan login konsisten."""
    return re.sub(r"[^0-9+]", "", (raw_phone or "").strip())


def server(input, output, session):
    """Logika reaktif aplikasi: autentikasi warga, pelaporan, peta, chat petugas, dan notifikasi."""
    has_restored = reactive.value(False)
    reports = reactive.value([])
    feedback = reactive.value("")
    profile_feedback = reactive.value("")
    auth_mode = reactive.value("citizen_auth")  # "citizen_auth" atau "citizen"
    citizen_auth_tab = reactive.value("login")  # "login" atau "register"
    registered_accounts = reactive.value(
        [
            {
                "name": "Budi Santoso",
                "phone": "081234567890",
                "password": "123456",
            }
        ]
    )
    chat_messages = reactive.value(
        [
            {
                "sender": "Kader Puskesmas Bogor Tengah",
                "is_officer": True,
                "time": "Hari ini",
                "text": "Halo, selamat datang di layanan koordinasi. Silakan sampaikan pertanyaan atau perkembangan kondisi di lapangan.",
            }
        ]
    )
    user_profile = reactive.value({"name": "", "phone": ""})
    login_error = reactive.value("")
    login_success = reactive.value("")
    prefill_phone = reactive.value("")
    current_page = reactive.value("home")
    service_filter = reactive.value("Semua")
    chat_open = reactive.value(False)
    notif_open = reactive.value(False)
    unread_notif = reactive.value(1)
    notifications = reactive.value(
        [
            {
                "title": "Selamat datang di From Street to Recovery",
                "time": "Hari ini",
                "desc": "Akun Anda siap digunakan untuk melaporkan pengamatan dan memantau rujukan secara aman.",
                "unread": True,
            }
        ]
    )

    # --- Pemulihan & Penyimpanan Otomatis ke Perangkat (localStorage) ---
    @reactive.effect
    @reactive.event(input.client_saved_state)
    def _restore_client_state():
        raw = input.client_saved_state() or "{}"
        try:
            data = json.loads(raw)
        except Exception:
            data = {}

        if isinstance(data, dict) and data:
            saved_accounts = data.get("accounts")
            if isinstance(saved_accounts, list) and saved_accounts:
                registered_accounts.set(saved_accounts)

            saved_reports = data.get("reports")
            if isinstance(saved_reports, list):
                reports.set(saved_reports)

            saved_chats = data.get("chat_messages")
            if isinstance(saved_chats, list) and saved_chats:
                chat_messages.set(saved_chats)

            saved_notifs = data.get("notifications")
            if isinstance(saved_notifs, list) and saved_notifs:
                notifications.set(saved_notifs)

            if isinstance(data.get("unread_notif"), int):
                unread_notif.set(data["unread_notif"])

            saved_user = data.get("user_profile")
            if isinstance(saved_user, dict) and saved_user.get("name") and saved_user.get("phone"):
                user_profile.set(
                    {
                        "name": str(saved_user["name"]),
                        "phone": str(saved_user["phone"]),
                    }
                )
                auth_mode.set("citizen")

        has_restored.set(True)

    @output
    @render.ui
    def state_sync_ui():
        """Menyinkronkan sesi login, akun, dan laporan ke localStorage browser secara aman."""
        if not has_restored.get():
            return ui.div()
        active_user = (
            user_profile.get()
            if auth_mode.get() == "citizen"
            else {"name": "", "phone": ""}
        )
        payload = {
            "user_profile": active_user,
            "accounts": registered_accounts.get(),
            "reports": reports.get(),
            "chat_messages": chat_messages.get(),
            "notifications": notifications.get(),
            "unread_notif": unread_notif.get(),
        }
        safe_json = json.dumps(payload).replace("</", "<\\/")
        return ui.tags.script(
            f"try {{ localStorage.setItem('fstr_app_state_v1', JSON.stringify({safe_json})); }} catch (e) {{}}"
        )

    @reactive.effect
    def _sync_cloud_mobile():
        """Menarik pembaruan status laporan & balasan chat petugas secara otomatis jika API Key aktif."""
        if not is_cloud_enabled():
            return
        reactive.invalidate_later(8)
        phone = (user_profile.get().get("phone") or "").strip()
        if not phone:
            return
        cloud_rpts = fetch_cloud_reports(phone)
        if cloud_rpts is not None:
            reports.set(cloud_rpts)
        active_rpt_id = cloud_rpts[0]["id"] if cloud_rpts else "UMUM"
        cloud_msgs = fetch_cloud_chats(active_rpt_id)
        if cloud_msgs:
            chat_messages.set(cloud_msgs)

    # --- Navigasi Autentikasi Warga (Masuk | Daftar) ---
    @reactive.effect
    @reactive.event(input.btn_citizen_tab_login, input.btn_citizen_switch_to_login)
    def _citizen_tab_login():
        login_error.set("")
        login_success.set("")
        citizen_auth_tab.set("login")

    @reactive.effect
    @reactive.event(input.btn_citizen_tab_register, input.btn_citizen_switch_to_reg)
    def _citizen_tab_register():
        login_error.set("")
        login_success.set("")
        citizen_auth_tab.set("register")

    @reactive.effect
    @reactive.event(input.btn_forgot_citizen_pass)
    def _forgot_citizen_pass():
        login_error.set("")
        login_success.set("Akun demo warga: 081234567890 • Kata sandi: 123456")

    @reactive.effect
    @reactive.event(input.btn_submit_register)
    def _submit_citizen_register():
        name = (input.reg_name() or "").strip()
        phone = normalize_phone(input.reg_phone())
        password = (input.reg_password() or "").strip()

        if not name or not phone or not password:
            login_error.set("Lengkapi nama pengguna, nomor ponsel, dan kata sandi.")
            return
        if len(phone) < 8:
            login_error.set("Nomor ponsel minimal 8 digit angka.")
            return
        if len(password) < 4:
            login_error.set("Kata sandi minimal 4 karakter.")
            return

        existing = registered_accounts.get()
        if any(acc["phone"] == phone for acc in existing):
            login_error.set("Nomor ponsel sudah terdaftar. Silakan pindah ke tab Masuk.")
            return

        registered_accounts.set(
            existing + [{"name": name, "phone": phone, "password": password}]
        )
        has_restored.set(True)
        prefill_phone.set(phone)
        login_error.set("")
        login_success.set("Pendaftaran berhasil! Silakan masuk dengan nomor ponsel dan kata sandi Anda.")
        citizen_auth_tab.set("login")

    @reactive.effect
    @reactive.event(input.btn_submit_citizen_login)
    def _submit_citizen_login():
        phone = normalize_phone(input.login_phone())
        password = (input.login_password() or "").strip()

        if not phone or not password:
            login_error.set("Masukkan nomor ponsel dan kata sandi terlebih dahulu.")
            return

        matched = next(
            (
                acc
                for acc in registered_accounts.get()
                if acc["phone"] == phone and acc["password"] == password
            ),
            None,
        )
        if not matched:
            login_error.set("Nomor ponsel atau kata sandi tidak cocok. Coba akun demo 081234567890 / 123456 atau daftar baru.")
            return

        user_profile.set({"name": matched["name"], "phone": matched["phone"]})
        has_restored.set(True)
        login_error.set("")
        login_success.set("")
        auth_mode.set("citizen")
        current_page.set("home")

    @reactive.effect
    @reactive.event(input.btn_switch_role)
    def _logout_citizen():
        user_profile.set({"name": "", "phone": ""})
        has_restored.set(True)
        login_error.set("")
        login_success.set("")
        profile_feedback.set("")
        citizen_auth_tab.set("login")
        auth_mode.set("citizen_auth")

    @reactive.effect
    @reactive.event(input.btn_save_profile)
    def _save_profile():
        new_name = (input.prof_edit_name() or "").strip()
        new_phone = normalize_phone(input.prof_edit_phone())
        if not new_name or not new_phone:
            profile_feedback.set("Nama lengkap dan nomor HP tidak boleh kosong.")
            return
        user_profile.set({"name": new_name, "phone": new_phone})
        profile_feedback.set("Perubahan profil berhasil disimpan.")

    @output
    @render.ui
    def profile_feedback_ui():
        msg = profile_feedback.get()
        return ui.div({"class": "notice-message"}, msg) if msg else ui.div()

    # --- Filter & Pencarian Peta Layanan ---
    @reactive.effect
    @reactive.event(input.filter_all)
    def _filter_all():
        service_filter.set("Semua")

    @reactive.effect
    @reactive.event(input.filter_puskesmas)
    def _filter_puskesmas():
        service_filter.set("Puskesmas")

    @reactive.effect
    @reactive.event(input.filter_rs)
    def _filter_rs():
        service_filter.set("Rumah Sakit")

    @reactive.effect
    @reactive.event(input.filter_dinkes)
    def _filter_dinkes():
        service_filter.set("Dinas Kesehatan")

    @reactive.effect
    @reactive.event(input.suggest_jogja)
    def _suggest_jogja():
        ui.update_text("service_search", value="Jogja")

    @reactive.effect
    @reactive.event(input.suggest_sleman)
    def _suggest_sleman():
        ui.update_text("service_search", value="Sleman")

    @reactive.effect
    @reactive.event(input.suggest_bogor)
    def _suggest_bogor():
        ui.update_text("service_search", value="Bogor")

    @reactive.effect
    @reactive.event(input.suggest_jabar)
    def _suggest_jabar():
        ui.update_text("service_search", value="Jawa Barat")

    @reactive.effect
    @reactive.event(input.clear_service_search)
    def _clear_service_search():
        ui.update_text("service_search", value="")

    @output
    @render.ui
    def clear_search_btn_ui():
        if (input.service_search() or "").strip():
            return ui.input_action_button("clear_service_search", "×", class_="search-clear-btn")
        return ui.div()

    @output
    @render.ui
    def services_results_ui():
        return render_services_results(
            search_query=input.service_search() or "",
            selected_filter=service_filter.get(),
        )

    # --- Navigasi Halaman Utama ---
    @reactive.effect
    @reactive.event(input.nav_home)
    def _go_home():
        current_page.set("home")

    @reactive.effect
    @reactive.event(input.nav_report, input.quick_report)
    def _go_report():
        current_page.set("report")

    @reactive.effect
    @reactive.event(input.nav_services, input.quick_services)
    def _go_services():
        current_page.set("services")

    @reactive.effect
    @reactive.event(input.nav_status, input.quick_status)
    def _go_status():
        current_page.set("status")

    @reactive.effect
    @reactive.event(input.nav_info)
    def _go_profile():
        current_page.set("info")

    # --- Pop-up Informasi & Panduan Aman ---
    @reactive.effect
    @reactive.event(input.quick_info, input.btn_open_info_modal)
    def _show_info_popup():
        m = ui.modal(
            ui.div(
                ui.div(
                    {"class": "info-popup-card"},
                    ui.h4("Setiap orang berhak mendapat dukungan."),
                    ui.p(
                        "Keselamatan, martabat, dan hak asasi harus selalu diutamakan. "
                        "Aplikasi ini membantu pelaporan dan rujukan, bukan menentukan diagnosis medis."
                    ),
                ),
                ui.div(
                    {"class": "info-popup-emergency"},
                    ui.h4("☎ Jika ada bahaya langsung (Darurat 112)"),
                    ui.p(
                        "Jaga jarak aman dan jangan melakukan tindakan yang membahayakan diri sendiri maupun orang lain. "
                        "Segera hubungi 112 atau layanan darurat setempat."
                    ),
                ),
                ui.div(
                    {"class": "info-popup-card"},
                    ui.h4("Panduan menggunakan aplikasi"),
                    ui.tags.ol(
                        ui.tags.li("Sampaikan pengamatan secara faktual dan tidak menghakimi."),
                        ui.tags.li("Profil & nomor HP terdaftar Anda dilampirkan untuk memudahkan konfirmasi petugas puskesmas atau rumah sakit."),
                        ui.tags.li("Laporan perlu diperiksa dan diverifikasi petugas berwenang sebelum tindak lanjut."),
                        ui.tags.li("Jangan melakukan tindakan yang membahayakan diri sendiri atau orang lain."),
                    ),
                ),
                ui.div(
                    {"class": "info-popup-card"},
                    ui.h4("Privasi dan batas penggunaan"),
                    ui.p(
                        "Versi ini adalah prototipe akademik. Data laporan tersimpan lokal di perangkat "
                        "dan siap disinkronkan ke dashboard petugas berwenang."
                    ),
                ),
            ),
            title="Informasi & Panduan Aman",
            easy_close=True,
            footer=ui.modal_button("Tutup", class_="btn-primary"),
        )
        ui.modal_show(m)

    @output
    @render.ui
    def bottom_nav():
        # Sembunyikan navigasi bawah saat masih di halaman daftar / login warga
        if auth_mode.get() == "citizen_auth":
            return ui.div()

        active = current_page.get()
        items = [
            (
                "nav_home",
                "home",
                '<svg viewBox="0 0 24 24"><path d="M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5.5v-6h-5v6H4a1 1 0 0 1-1-1v-9.5z"/></svg>',
                "Beranda",
            ),
            (
                "nav_report",
                "report",
                '<svg viewBox="0 0 24 24"><rect x="8" y="2.5" width="8" height="3.5" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><line x1="8.5" y1="10.5" x2="15.5" y2="10.5"/><line x1="8.5" y1="14" x2="15.5" y2="14"/><line x1="8.5" y1="17.5" x2="13" y2="17.5"/></svg>',
                "Lapor",
            ),
            (
                "nav_services",
                "services",
                '<svg viewBox="0 0 24 24"><polygon points="3 6 9 3 15 6 21 3 21 18 15 21 9 18 3 21"/><line x1="9" y1="3" x2="9" y2="18"/><line x1="15" y1="6" x2="15" y2="21"/></svg>',
                "Layanan",
            ),
            (
                "nav_status",
                "status",
                '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 13.5"/></svg>',
                "Status",
            ),
            (
                "nav_info",
                "info",
                '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 20c0-3.8 3.6-6.5 8-6.5s8 2.7 8 6.5"/></svg>',
                "Profil",
            ),
        ]
        buttons = []
        for button_id, page, icon_svg, label in items:
            css_class = "nav-item active" if active == page else "nav-item"
            buttons.append(
                ui.input_action_button(
                    button_id,
                    ui.div(
                        ui.span({"class": "nav-icon"}, ui.HTML(icon_svg)),
                        ui.span(label),
                    ),
                    class_=css_class,
                )
            )
        return ui.div({"class": "bottom-nav"}, *buttons)

    @output
    @render.ui
    def page_content():
        mode = auth_mode.get()
        if mode == "citizen_auth":
            content = citizen_auth_page(
                active_tab=citizen_auth_tab.get(),
                error_msg=login_error.get(),
                success_msg=login_success.get(),
                prefill_phone=prefill_phone.get(),
            )
        else:
            prof = user_profile.get()
            page = current_page.get()
            if page == "home":
                content = home_page(
                    reports.get(),
                    user_profile=prof,
                    unread_notif=unread_notif.get(),
                )
            elif page == "report":
                content = report_page(user_profile=prof)
            elif page == "services":
                content = services_page(service_filter.get())
            elif page == "status":
                content = status_page(reports.get())
            else:
                content = profile_page(
                    reports.get(),
                    user_profile=prof,
                )

        return ui.div({"class": "page-view"}, content)

    # --- Pratinjau File Lampiran ---
    @output
    @render.ui
    def media_preview_ui():
        files = input.media_file()
        if not files:
            return ui.div()

        file_info = files[0]
        file_name = file_info["name"]
        file_type = file_info.get("type", "")
        file_size_mb = file_info["size"] / (1024 * 1024)

        if file_size_mb > 15:
            return ui.div(
                {"class": "media-preview-card", "style": "border-color: #fca5a5; color: #b91c1c;"},
                f"Ukuran file terlalu besar ({file_size_mb:.1f} MB). Maksimal 15 MB.",
            )

        safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", file_name)
        preview_path = UPLOAD_DIR / f"preview_{safe_name}"
        try:
            shutil.copy2(file_info["datapath"], preview_path)
        except Exception:
            return ui.div(
                {"class": "media-preview-card"},
                ui.div({"class": "media-file-meta"}, f"File siap dikirim: {file_name}"),
            )

        public_url = f"uploads/preview_{safe_name}"

        if file_type.startswith("image/"):
            preview_el = ui.tags.img(src=public_url, alt="Pratinjau Foto")
        elif file_type.startswith("video/"):
            preview_el = ui.tags.video(
                src=public_url,
                controls=True,
                playsinline=True,
            )
        else:
            preview_el = ui.div(
                {"style": "padding: 8px 0; font-weight: 700; color: #0f766e;"},
                "Dokumen terlampir siap dikirim",
            )

        return ui.div(
            {"class": "media-preview-card"},
            preview_el,
            ui.div(
                {"class": "media-file-meta"},
                f"{file_name} ({file_size_mb:.2f} MB)",
            ),
        )

    # --- Simpan Laporan Baru ---
    @reactive.effect
    @reactive.event(input.submit_report)
    def _add_report():
        if not input.consent():
            feedback.set("Centang pernyataan persetujuan terlebih dahulu.")
            return
        if not input.regency().strip() or not input.village().strip() or not input.details().strip():
            feedback.set("Lengkapi minimal kabupaten/kota, desa/kelurahan, dan uraian pengamatan.")
            return

        all_cloud = fetch_cloud_reports("") if is_cloud_enabled() else None
        next_num = (len(all_cloud) if all_cloud is not None else len(reports.get())) + 1
        report_id = f"RPT-{next_num:03d}"
        lampiran_nama = "Tidak ada"
        uploaded = input.media_file()
        if uploaded:
            f = uploaded[0]
            if f["size"] <= 15 * 1024 * 1024:
                safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", f["name"])
                saved_name = f"{report_id}_{safe_name}"
                try:
                    shutil.copy2(f["datapath"], UPLOAD_DIR / saved_name)
                    lampiran_nama = f["name"]
                except Exception:
                    lampiran_nama = f["name"]

        prof = user_profile.get()
        sender_label = prof.get("name") or "Warga Pelapor"
        sender_contact = prof.get("phone") or "-"
        details_clean = input.details().strip()

        new_report = {
            "id": report_id,
            "waktu": datetime.now().strftime("%d-%m-%Y %H:%M"),
            "pelapor": sender_label,
            "kontak_pelapor": sender_contact,
            "provinsi": input.province(),
            "kabupaten/kota": input.regency().strip(),
            "kecamatan": input.district().strip() or "-",
            "desa/kelurahan": input.village().strip(),
            "pengamatan": {
                "warning": "Tanda peringatan",
                "confinement": "Dugaan pemasungan",
                "other": "Lainnya",
            }.get(input.observation(), "Lainnya"),
            "peran pelapor": input.reporter_role(),
            "lampiran": lampiran_nama,
            "status": "Menunggu verifikasi",
        }
        if is_cloud_enabled():
            push_cloud_report(new_report, details_clean)
        reports.set([new_report] + reports.get())
        notifications.set(
            [
                {
                    "title": f"Laporan {new_report['id']} berhasil dikirim",
                    "time": new_report["waktu"],
                    "desc": f"Pengamatan di {new_report['desa/kelurahan']}, {new_report['kabupaten/kota']} sedang menunggu verifikasi petugas.",
                    "unread": True,
                }
            ]
            + notifications.get()
        )
        unread_notif.set(unread_notif.get() + 1)
        feedback.set(
            f"Laporan {new_report['id']} atas nama {sender_label} tersimpan pada sesi ini."
        )

    @output
    @render.ui
    def submit_feedback():
        message = feedback.get()
        if not message:
            return ui.div()
        chat_action = (
            ui.div(
                {"style": "margin-top:8px;"},
                ui.input_action_button(
                    "btn_open_chat_after_submit",
                    "💬 Chat Petugas Sekarang",
                    class_="role-switch-btn",
                ),
            )
            if reports.get() and "tersimpan" in message
            else ui.div()
        )
        return ui.div({"class": "notice-message"}, ui.div(message), chat_action)

    # --- Pop-up Notifikasi Lonceng ---
    @reactive.effect
    @reactive.event(input.btn_open_notif)
    def _open_notif():
        notif_open.set(True)
        unread_notif.set(0)

    @reactive.effect
    @reactive.event(input.btn_close_notif, input.btn_close_notif_x)
    def _close_notif():
        notif_open.set(False)
        notifications.set([{**n, "unread": False} for n in notifications.get()])

    @output
    @render.ui
    def notif_popup_ui():
        if not notif_open.get():
            return ui.div()

        items = notifications.get()
        notif_cards = [
            ui.div(
                {"class": "notif-item-card unread" if n.get("unread") else "notif-item-card"},
                ui.div(
                    {"class": "notif-item-top"},
                    ui.span({"class": "notif-item-title"}, n["title"]),
                    ui.span({"class": "notif-item-time"}, n["time"]),
                ),
                ui.p(n["desc"], class_="notif-item-desc"),
            )
            for n in items
        ]

        return ui.div(
            {"class": "chat-modal-backdrop", "id": "notif-modal-backdrop"},
            ui.div(
                {"class": "chat-modal-card"},
                ui.div(
                    {"class": "chat-modal-header"},
                    ui.div(
                        ui.h3("Notifikasi", class_="chat-modal-title"),
                        ui.p("Pembaruan laporan & info aktivitas", class_="chat-modal-sub"),
                    ),
                    ui.input_action_button("btn_close_notif_x", "×", class_="chat-modal-close"),
                ),
                ui.div(
                    {"class": "chat-modal-body"},
                    ui.div({"class": "notif-list-box"}, *notif_cards),
                ),
                ui.div(
                    {"class": "chat-modal-footer"},
                    ui.input_action_button("btn_close_notif", "Tutup", class_="role-switch-btn"),
                ),
            ),
        )

    # --- Pop-up Chat Koordinasi Petugas ---
    @reactive.effect
    @reactive.event(input.btn_send_chat)
    def _send_chat_message():
        txt = (input.chat_input_text() or "").strip()
        if not txt:
            return
        sender_name = user_profile.get().get("name") or "Warga Pelapor"
        now_str = datetime.now().strftime("%H:%M")
        latest_rpt = reports.get()[0]["id"] if reports.get() else "UMUM"
        if is_cloud_enabled():
            push_cloud_chat(latest_rpt, sender_name, False, now_str, txt)
        updated = chat_messages.get() + [
            {
                "sender": sender_name,
                "is_officer": False,
                "time": now_str,
                "text": txt,
            }
        ]
        chat_messages.set(updated)
        ui.update_text("chat_input_text", value="")

    @reactive.effect
    @reactive.event(input.btn_open_chat_home, input.btn_open_chat_status, input.btn_open_chat_after_submit)
    def _open_chat():
        chat_open.set(True)

    @reactive.effect
    @reactive.event(input.btn_close_chat, input.btn_close_chat_x)
    def _close_chat():
        chat_open.set(False)

    @output
    @render.ui
    def chat_popup_ui():
        if not chat_open.get():
            return ui.div()

        msgs = chat_messages.get()
        latest_rpt = reports.get()[0]["id"] if reports.get() else "Umum"

        bubbles = []
        for m in msgs:
            is_mine = not m.get("is_officer")
            wrap_cls = "chat-bubble-wrap mine" if is_mine else "chat-bubble-wrap theirs"
            bubbles.append(
                ui.div(
                    {"class": wrap_cls},
                    ui.span({"class": "chat-sender-meta"}, f"{m['sender']} • {m['time']}"),
                    ui.div({"class": "chat-bubble"}, m["text"]),
                )
            )

        return ui.div(
            {"class": "chat-modal-backdrop", "id": "chat-modal-backdrop"},
            ui.div(
                {"class": "chat-modal-card"},
                ui.div(
                    {"class": "chat-modal-header"},
                    ui.div(
                        ui.h3("Chat Koordinasi Petugas", class_="chat-modal-title"),
                        ui.p(f"Terkait laporan {latest_rpt}", class_="chat-modal-sub"),
                    ),
                    ui.input_action_button("btn_close_chat_x", "×", class_="chat-modal-close"),
                ),
                ui.div(
                    {"class": "chat-modal-body"},
                    ui.div({"class": "chat-thread-box", "id": "chat-thread-box"}, *bubbles),
                    ui.div(
                        {"class": "chat-compose-row"},
                        ui.input_text(
                            "chat_input_text",
                            label=None,
                            placeholder="Tulis pesan koordinasi...",
                        ),
                        ui.input_action_button("btn_send_chat", "Kirim", class_="btn-chat-send"),
                    ),
                ),
                ui.div(
                    {"class": "chat-modal-footer"},
                    ui.input_action_button("btn_close_chat", "Tutup", class_="role-switch-btn"),
                ),
            ),
            ui.tags.script(
                """
                setTimeout(function() {
                    var box = document.getElementById('chat-thread-box');
                    if (box) box.scrollTop = box.scrollHeight;
                }, 40);
                """
            ),
        )


app = App(app_ui, server, static_assets=Path(__file__).parent / "www")
