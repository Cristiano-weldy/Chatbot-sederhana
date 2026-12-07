import asyncio
import json

from pyscript import document, fetch, when, window

GEMINI_API_KEY = "AQ.Ab8RN6J1Sat1do3WYjWuhuXSknxsBQHZP2-C3HsIuaH3ovfqTQ"

DAFTAR_MODEL = [
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
]

SYSTEM_PROMPT = (
    "Kamu adalah Chatbot Sederhana, asisten yang membantu menjawab pertanyaan apa pun. "
    "Jawab dalam bahasa yang dipakai pengguna (utamakan bahasa Indonesia), "
    "dengan jelas, langsung ke inti, dan tidak bertele-tele. "
    "Kalau tidak yakin atau tidak tahu, katakan terus terang."
)

# ---------- Elemen halaman ----------
kotak = document.getElementById("pesan")
input_pesan = document.getElementById("input")
tombol = document.getElementById("tombol")
bar_kunci = document.getElementById("kunci")
input_kunci = document.getElementById("inputKunci")
tombol_ganti = document.getElementById("ganti")

riwayat = []  # percakapan: {"role": "user" / "assistant", "content": "..."}


def baca_key():
    try:
        return window.localStorage.getItem("gemini_key") or ""
    except Exception:
        return ""


def simpan_key(k):
    try:
        window.localStorage.setItem("gemini_key", k)
    except Exception:
        pass


pakai_key_bawaan = GEMINI_API_KEY.strip() != ""
api_key = GEMINI_API_KEY.strip() or baca_key()


def perbarui_tampilan_kunci():
    bar_kunci.style.display = "none" if api_key else "block"
    ada_ganti = (not pakai_key_bawaan) and bool(api_key)
    tombol_ganti.style.display = "inline-block" if ada_ganti else "none"


def tambah(teks, pengirim):
    el = document.createElement("div")
    el.className = "bubble " + pengirim
    el.textContent = teks
    kotak.appendChild(el)
    kotak.scrollTop = kotak.scrollHeight
    return el


# ---------- Memanggil Gemini ----------
class GeminiError(Exception):
    def __init__(self, status, pesan=""):
        super().__init__(pesan)
        self.status = status
        self.pesan = pesan


def ke_python(data):
    """Mengubah objek JavaScript menjadi dict/list Python kalau perlu."""
    if hasattr(data, "to_py"):
        return data.to_py()
    return data


async def tanya_gemini():
    percakapan = riwayat[-20:]
    while percakapan and percakapan[0]["role"] != "user":
        percakapan = percakapan[1:]

    # Gemini memakai peran "user" dan "model" (bukan "assistant")
    isi = [
        {
            "role": "user" if m["role"] == "user" else "model",
            "parts": [{"text": m["content"]}],
        }
        for m in percakapan
    ]
    badan = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": isi,
    }

    kunci_bersih = api_key.strip()
    error_terakhir = None

    for model_aktif in DAFTAR_MODEL:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_aktif}:generateContent?key={kunci_bersih}"
        )
        respons = await fetch(
            url,
            method="POST",
            headers={"Content-Type": "application/json"},
            body=json.dumps(badan),
        )

        try:
            data = ke_python(await respons.json())
        except Exception:
            data = {}
        if not isinstance(data, dict):
            data = {}

        if bool(respons.ok):
            kandidat = data.get("candidates") or []
            bagian = []
            if kandidat:
                bagian = (kandidat[0].get("content") or {}).get("parts") or []
            teks = "".join(p.get("text", "") for p in bagian)
            return teks or "Maaf, saya tidak bisa menjawab itu."

        galat = data.get("error") or {}
        pesan = galat.get("message", "") if isinstance(galat, dict) else ""
        status = int(respons.status)
        error_terakhir = GeminiError(status, pesan)

        # Jika server sedang sibuk (503), kuota penuh (429), atau model tidak ada (404), coba model berikutnya
        if status in (503, 429, 404):
            continue
        raise error_terakhir

    raise error_terakhir


def pesan_error(err):
    if not isinstance(err, GeminiError):
        return "Tidak bisa terhubung. Periksa koneksi internet lalu coba lagi."
    s = err.status
    if s == 503:
        return "Server sedang sibuk (high demand). Tunggu beberapa detik lalu kirim ulang."
    if s == 429:
        return "Batas pemakaian sedang habis. Tunggu sebentar lalu coba lagi."
    if s == 404:
        return (
            "Nama model tidak ditemukan."
        )
    if s in (400, 401) and "api key" in err.pesan.lower():
        return "API key tidak valid. Periksa lagi key-nya."
    if s == 403:
        return "API key ditolak. Pastikan key benar dan tidak dibatasi ke alamat website lain."
    return f"Maaf, terjadi kesalahan ({s}): {err.pesan or 'Coba lagi nanti.'}"


def key_ditolak(err):
    return isinstance(err, GeminiError) and (
        err.status == 403 or (err.status in (400, 401) and "api key" in err.pesan.lower())
    )


# ---------- Menangani aksi pengguna ----------
async def proses_kirim():
    global api_key
    teks = str(input_pesan.value).strip()
    if not teks:
        return
    if not api_key:
        perbarui_tampilan_kunci()
        input_kunci.focus()
        return

    tambah(teks, "user")
    riwayat.append({"role": "user", "content": teks})
    input_pesan.value = ""
    tombol.disabled = True
    tunggu = tambah("Sedang mengetik...", "bot")

    try:
        jawaban = await tanya_gemini()
        tunggu.textContent = jawaban
        riwayat.append({"role": "assistant", "content": jawaban})
    except Exception as err:
        tunggu.textContent = pesan_error(err)
        riwayat.pop()  # buang pertanyaan yang gagal dijawab
        # Kalau key milik pengunjung ditolak, minta key baru
        if not pakai_key_bawaan and key_ditolak(err):
            api_key = ""
            simpan_key("")
            perbarui_tampilan_kunci()

    tombol.disabled = False
    input_pesan.focus()
    kotak.scrollTop = kotak.scrollHeight


@when("submit", "#form")
def saat_kirim(event):
    event.preventDefault()
    asyncio.ensure_future(proses_kirim())


@when("click", "#simpanKunci")
def saat_simpan_kunci(event):
    global api_key
    k = str(input_kunci.value).strip()
    if not k:
        return
    api_key = k
    simpan_key(k)
    input_kunci.value = ""
    perbarui_tampilan_kunci()
    input_pesan.focus()


@when("click", "#ganti")
def saat_ganti_key(event):
    global api_key
    api_key = ""
    simpan_key("")
    perbarui_tampilan_kunci()
    input_kunci.focus()


# ---------- Mulai ----------
muat = document.getElementById("muat")
if muat:
    muat.remove()
input_pesan.disabled = False
tombol.disabled = False
perbarui_tampilan_kunci()
tambah("Halo! Saya Chatbot Sederhana. Tanyakan apa saja, nanti saya jawab.", "bot")
