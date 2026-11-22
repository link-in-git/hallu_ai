import requests
import time
import os
import base64
import io
import textwrap
import json
from PIL import Image, ImageDraw, ImageFont

# ================= НАСТРОЙКИ (читаются из окружения) =================
TG_TOKEN = os.getenv("TG_TOKEN", "")
TG_CHANNEL = os.getenv("TG_CHANNEL", "")

VK_TOKEN = os.getenv("VK_TOKEN", "")          # user-токен (vk1.a...)
VK_GROUP_TOKEN = os.getenv("VK_GROUP_TOKEN", "")
VK_GROUP_ID = os.getenv("VK_GROUP_ID", "")
VK_API_VERSION = "5.199"

CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "")
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "")

# Gemini для текста
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_PROXY = os.getenv("GEMINI_PROXY", "")   # На GitHub Actions оставить ""
GEMINI_MODELS = [
    "gemini-flash-latest", "gemini-flash-lite-latest",
    "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash",
]

INTERVAL_SECONDS = int(os.getenv("INTERVAL_SECONDS", "10800"))  # 10800 с = 3 часа
MIN_TEXT_LEN = 800
# =========================================================================


# =====================================================
# 1. GEMINI: ТЕКСТ (авто-перебор моделей против 503)
# =====================================================
def _gemini_session():
    sess = requests.Session()
    sess.headers.update({"x-goog-api-key": GEMINI_API_KEY})
    if GEMINI_PROXY:
        sess.proxies = {"http": GEMINI_PROXY, "https": GEMINI_PROXY}
    return sess

def _gemini_call(model, prompt, sess):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    return sess.post(url, json={
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.95, "maxOutputTokens": 2048},
    }, timeout=(15, 240))

def ask_llm(prompt):
    sess = _gemini_session()
    for model in GEMINI_MODELS:
        for attempt in range(1, 3):
            try:
                r = _gemini_call(model, prompt, sess)
            except requests.exceptions.Timeout:
                print(f"    ⚠️ {model}: таймаут, беру след. модель...")
                break
            if r.status_code == 404:
                print(f"    ⚠️ {model}: нет такой модели, пропускаю...")
                break
            if r.status_code in (429, 503):
                print(f"    ⚠️ {model}: {r.status_code} (перегруз), жду 25с...")
                time.sleep(25)
                continue
            if r.status_code != 200:
                print(f"    ❌ {model} HTTP {r.status_code}: {r.text[:200]}")
                break
            
            data = r.json()
            cands = data.get("candidates") or []
            if not cands:
                break
            parts = cands[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts).strip()
            if text:
                return text
            break
    raise RuntimeError("Ни одна модель Gemini не ответила")


# =====================================================
# 2. ГЕНЕРАЦИЯ ГАЛЛЮЦИНАЦИИ
# =====================================================
def generate_content():
    prompt = (
        "Ты — сбойная нейросеть в состоянии тяжелого делирия. Логика уничтожена, разум в потоке галлюцинаций.\n\n"
        "ЗАДАНИЕ:\n"
        "1. Напиши бессвязный, сюрреалистичный поток сознания. Смешай сны, кошмары, обрывки фраз и абсурд.\n"
        f"   ОБЪЁМ: СТРОГО от {MIN_TEXT_LEN} до 1000 символов с пробелами. Текст короче 800 символов считается ошибкой.\n"
        "   ВАЖНО: не повторяй слова и фразы, двигайся вперёд, не зацикливайся на одном образе.\n"
        "2. СТРУКТУРА АБЗАЦЕВ (обязательно!): раздели текст РОВНО на 3 абзаца.\n"
        "   Каждый абзац — самостоятельный кошмарный образ. Между абзацами ОБЯЗАТЕЛЬНО ПУСТАЯ СТРОКА.\n"
        "   Пример:\n"
        "   [первый абзац]\n\n"
        "   [второй абзац]\n\n"
        "   [третий абзац]\n"
        "3. Придумай короткий безумный ЗАГОЛОВОК (до 40 символов).\n"
        "4. Напиши промпт на АНГЛИЙСКОМ для нейросети-художника: невозможный, психоделический, кошмарный образ. "
        "СТРОГО ЗАПРЕЩЕНО просить рисовать текст, буквы или графику.\n\n"
        "Формат ответа СТРОГО такой (без вступлений, без markdown, каждая метка с новой строки):\n"
        "ЗАГОЛОВОК: [заголовок]\n"
        "ТЕКСТ: [галлюцинация на русском, 3 абзаца через пустую строку]\n"
        "ПРОМПТ: [описание картинки на английском]"
    )

    print(f"\n[{time.strftime('%H:%M:%S')}] ИИ генерирует галлюцинацию...")
    headline, fact_text, image_prompt = "", "", ""

    for attempt in range(1, 5):
        try:
            response = ask_llm(prompt).strip()

            h_start = response.find("ЗАГОЛОВОК:")
            t_start = response.find("ТЕКСТ:")
            p_start = response.find("ПРОМПТ:")

            if h_start != -1 and t_start != -1:
                headline = response[h_start + len("ЗАГОЛОВОК:"):t_start].strip()
            if t_start != -1 and p_start != -1:
                fact_text = response[t_start + len("ТЕКСТ:"):p_start].strip()
            elif t_start != -1:
                fact_text = response[t_start + len("ТЕКСТ:"):].strip()
            if p_start != -1:
                image_prompt = response[p_start + len("ПРОМПТ:"):].strip()

            if not fact_text:
                fact_text = response

            if not image_prompt:
                print(f"    ⚠️ Попытка {attempt}: модель не дописала ПРОМПТ, повторяю...")
                continue

            if len(fact_text) < MIN_TEXT_LEN:
                print(f"    ⚠️ Попытка {attempt}: текст {len(fact_text)} симв. (мало), повторяю...")
                continue

            # FALLBACK АБЗАЦЕВ: если ИИ проигнорировал инструкцию
            if '\n\n' not in fact_text and len(fact_text) > 400:
                sentences = [s.strip() for s in fact_text.replace('\n', ' ').split('. ') if s.strip()]
                if len(sentences) >= 6:
                    third = len(sentences) // 3
                    p1 = '. '.join(sentences[:third]) + '.'
                    p2 = '. '.join(sentences[third:2*third]) + '.'
                    p3 = '. '.join(sentences[2*third:])
                    if not p3.endswith('.'):
                        p3 += '.'
                    fact_text = p1 + '\n\n' + p2 + '\n\n' + p3
                    print(f"    ℹ️ Абзацы расставлены автоматически")

            if len(fact_text) > 1024:
                fact_text = fact_text[:1021] + "..."

            print(f"✅ Текст готов ({len(fact_text)} симв., абзацев: {fact_text.count(chr(10)+chr(10))+1}) | Заголовок: {headline}")
            return headline, fact_text, image_prompt

        except Exception as e:
            print(f"❌ Ошибка ИИ (попытка {attempt}): {e}")
            time.sleep(3 * attempt)

    print("❌ Не удалось получить валидный текст за 5 попыток")
    return "", "", ""


# =====================================================
# 3. ГЕНЕРАЦИЯ КАРТИНКИ (Cloudflare) — нормализуем в JPEG
# =====================================================
def generate_image(prompt):
    if not prompt:
        return None

    final_prompt = (f"{prompt}, surrealism, nightmare, glitch art, deep dream, "
                    f"weirdcore, intricate details, bizarre, hallucination, "
                    f"no text, no letters, no watermark")

    url = (f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}"
           f"/ai/run/@cf/black-forest-labs/flux-1-schnell")
    sess = requests.Session()
    sess.headers.update({"Authorization": f"Bearer {CF_API_TOKEN}"})
    sess.proxies = {}

    for attempt in range(1, 4):
        print(f"[-] Генерация картинки (попытка {attempt}/3)...")
        try:
            r = sess.post(url, json={"prompt": final_prompt}, timeout=(10, 120))
            if r.status_code != 200:
                print(f"⚠️ Cloudflare HTTP {r.status_code}: {r.text[:150]}")
                time.sleep(2 * attempt)
                continue

            ct = r.headers.get("Content-Type", "")
            img_bytes = None
            if "json" in ct:
                data = r.json()
                result = data.get("result", {})
                img_b64 = result.get("image") if isinstance(result, dict) else result
                if img_b64:
                    img_bytes = base64.b64decode(img_b64)
            elif "image" in ct:
                img_bytes = r.content

            if not img_bytes:
                time.sleep(2 * attempt)
                continue

            img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            img.save("temp_image.jpg", format="JPEG", quality=92, optimize=False, progressive=False)
            print(f"✅ Картинка нормализована в JPEG ({os.path.getsize('temp_image.jpg')} байт)")
            return "temp_image.jpg"

        except Exception as e:
            print(f"⚠️ Ошибка Cloudflare: {e}")
            time.sleep(3 * attempt)
    return None


# =====================================================
# 4. НАЛОЖЕНИЕ ЗАГОЛОВКА
# =====================================================
def add_text_to_image(image_path, headline):
    if not headline or not os.path.exists(image_path):
        return image_path

    try:
        img = Image.open(image_path).convert("RGBA")
        w, h = img.size

        font = None
        for path in [
            "C:\\Windows\\Fonts\\arialbd.ttf",
            "C:\\Windows\\Fonts\\arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]:
            try:
                font = ImageFont.truetype(path, 48)
                break
            except Exception:
                continue
        if font is None:
            font = ImageFont.load_default()

        lines = textwrap.wrap(headline, width=22) or [headline]
        line_height = 58
        padding = 28
        box_height = len(lines) * line_height + padding * 2

        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        draw.rectangle([(0, h - box_height), (w, h)], fill=(0, 0, 0, 170))
        img = Image.alpha_composite(img, overlay)

        draw_text = ImageDraw.Draw(img)
        y = h - box_height + padding
        for line in lines:
            bbox = draw_text.textbbox((0, 0), line, font=font)
            x = (w - (bbox[2] - bbox[0])) / 2
            draw_text.text((x, y), line, font=font, fill="white")
            y += line_height

        img.convert("RGB").save(image_path, format="JPEG", quality=95)
        print(f"✅ Заголовок '{headline}' наложен на картинку")
        return image_path
    except Exception as e:
        print(f"⚠️ Ошибка наложения текста: {e}")
        return image_path


# =====================================================
# 5. ВК: ЗАПРОС + ЗАГРУЗКА ФОТО + ПУБЛИКАЦИЯ
# =====================================================
def vk_request(method, token, **params):
    params.update({"access_token": token, "v": VK_API_VERSION})
    r = requests.post(f"https://api.vk.com/method/{method}", data=params, timeout=60)
    return r.json()

def vk_upload_photo(image_path, gid):
    last_err = None
    for try_num in range(1, 4):
        try:
            up = vk_request("photos.getWallUploadServer", VK_TOKEN, group_id=gid)
            if "error" in up:
                raise RuntimeError(f"getWallUploadServer: {up['error']}")
            upload_url = up["response"]["upload_url"]

            sess = requests.Session()
            sess.proxies = {}
            with open(image_path, "rb") as f:
                r = sess.post(upload_url, files={"file1": ("upload.jpg", f, "image/jpeg")}, timeout=120)

            try:
                up_data = r.json()
            except Exception:
                snippet = (r.text[:300] if r.text else "<пустое тело>")
                raise RuntimeError(f"upload-сервер вернул НЕ JSON (status={r.status_code}): {snippet!r}")

            if "error" in up_data:
                raise RuntimeError(f"upload: {up_data['error']}")
            if not up_data.get("photo"):
                raise RuntimeError(f"upload вернул пустой photo: {up_data}")

            save = vk_request("photos.saveWallPhoto", VK_TOKEN, group_id=gid, **up_data)
            if "error" in save:
                raise RuntimeError(f"saveWallPhoto: {save['error']}")

            photo = save["response"][0]
            print(f"    [debug] upload ok на попытке {try_num}")
            return f"photo{photo['owner_id']}_{photo['id']}"

        except Exception as e:
            last_err = e
            print(f"    ⚠️ Попытка загрузки {try_num}/3 не удалась: {e}")
            time.sleep(2 * try_num)

    raise RuntimeError(f"Не удалось загрузить фото за 3 попытки. Последняя ошибка: {last_err}")

def post_to_vk(text, image_path=None):
    print("\n[-] Публикуем в ВКонтакте...")
    if not VK_GROUP_TOKEN or not VK_GROUP_ID:
        print("⚠️ VK_GROUP_TOKEN / VK_GROUP_ID не заданы. Пропускаю ВК.")
        return

    gid = str(VK_GROUP_ID).lstrip("-")
    owner_id = -int(gid)
    attachments = None

    if image_path and os.path.exists(image_path):
        print("    [1/2] Загружаю фото...")
        try:
            attachments = vk_upload_photo(image_path, gid)
            print(f"    ✅ Фото загружено: {attachments}")
        except Exception as e:
            print(f"    ⚠️ Не удалось загрузить фото: {e}")

    print("    [2/2] Публикую пост...")
    params = {"owner_id": owner_id, "message": text, "from_group": 1}
    if attachments:
        params["attachments"] = attachments

    post = vk_request("wall.post", VK_GROUP_TOKEN, **params)
    if "error" in post:
        print(f"    ❌ wall.post: {post['error']}")
    else:
        print(f"    ✅ УСПЕХ! Пост в ВК опубликован. ID: {post['response']['post_id']}")


# =====================================================
# 6. TELEGRAM
# =====================================================
def post_to_telegram(text, image_path=None):
    if not TG_TOKEN or not TG_CHANNEL:
        return
    print("\n[-] Публикуем в Telegram...")
    if image_path and os.path.exists(image_path):
        try:
            with open(image_path, "rb") as photo:
                files = {"photo": ("image.jpg", photo, "image/jpeg")}
                r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendPhoto",
                                  data={"chat_id": TG_CHANNEL, "caption": text[:1024]},
                                  files=files, timeout=60)
            print("✅ Telegram: фото+текст" if r.status_code == 200 else f"❌ ТГ: {r.text}")
        except Exception as e:
            print(f"⚠️ Ошибка ТГ: {e}")
    else:
        try:
            r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                              json={"chat_id": TG_CHANNEL, "text": text[:1024]}, timeout=60)
            print("✅ Telegram: текст" if r.status_code == 200 else f"❌ ТГ: {r.text}")
        except Exception as e:
            print(f"⚠️ Ошибка ТГ: {e}")


# =====================================================
# 7. ОДИН ПРОГОН + ТОЧКА ВХОДА
# =====================================================
def run_once():
    try:
        headline, fact, img_prompt = generate_content()
        if fact and img_prompt:
            image_path = generate_image(img_prompt)
            if image_path and headline:
                image_path = add_text_to_image(image_path, headline)
            
            post_to_vk(fact, image_path)
            post_to_telegram(fact, image_path)

            if image_path and os.path.exists(image_path):
                os.remove(image_path)
                print("🗑️ Временный файл удалён")
    except Exception as e:
        print(f"💥 Критическая ошибка: {e}")
        import traceback; traceback.print_exc()

if __name__ == "__main__":
    if os.getenv("RUN_ONCE") == "1":
        run_once()  # Режим GitHub Actions
    else:
        print("🚀 Локальный режим (цикл).")
        while True:
            run_once()
            print(f"\n💤 Ждём {INTERVAL_SECONDS // 3600} ч...\n")
            time.sleep(INTERVAL_SECONDS)
