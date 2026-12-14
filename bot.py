import requests
import time
import random
import os
import sys
import base64
import io
import json
import re
import textwrap
import unicodedata
from PIL import Image, ImageDraw, ImageFont

# ================= НАСТРОЙКИ =================
TG_TOKEN = os.getenv("TG_TOKEN", "")
TG_CHANNEL = os.getenv("TG_CHANNEL", "")
TG_CHANNEL_URL = os.getenv("TG_CHANNEL_URL", "")
VK_TOKEN = os.getenv("VK_TOKEN", "")
VK_GROUP_TOKEN = os.getenv("VK_GROUP_TOKEN", "")
VK_GROUP_ID = os.getenv("VK_GROUP_ID", "")
VK_GROUP_URL = os.getenv("VK_GROUP_URL", "")
VK_API_VERSION = "5.199"
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "")
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_PROXY = os.getenv("GEMINI_PROXY", "")
GEMINI_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
USED_TOPICS_FILE = os.getenv("USED_TOPICS_FILE", "used_topics.json")
MAX_USED_TOPICS = 1000

# ИСПРАВЛЕНО: используем escape-последовательности для невидимых символов
GARBLE_RE = re.compile(r"[\u0300-\u036f\u1d00-\ud7ff\u200b-\u200f\ufeff\u00ad\u2060]")
LINE_SEPS = ("\u2028", "\u2029", "\u000b", "\u000c")
HYPHEN_VARIANTS = ("\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2015",
                   "\ufe58", "\ufe63", "\uff0d", "\u00ad")

SPARKS = [
    "быт и дом", "наука и лаборатории", "история и даты", "космос", "животные",
    "кулинария", "транспорт", "работа и офис", "учёба и экзамены", "спорт",
    "погода и сезоны", "техника и гаджеты", "медицина", "география",
]

PROMPT = """
Ты — генератор сюрреалистических галлюцинаций для канала «AI-Галлюны». Твоя задача — НЕСТИ БРЕД:
грамматически складный, но абсолютно невозможный, сонно-логичный поток образов. Как сон: всё звучит
уверенно и складно, но смысл рассыпается. Это и есть эстетика/юмор канала.

ШАГ 1: выбери случайную область/объект и искази её до неузнаваемости. Каждый пост — новый бред.

ШАГ 2: ТЕКСТ (2-3 абзаца, 300-600 симв): поток невозможных образов и псевдо-причинностей:
предметы ведут себя как живые, законы физики перепутаны, органы чувств обмениваются ролями
('запах шума', 'цвет температуры', 'квадратное солнце'). Пиши уверенно, как будто это факт,
но образы невозможны и не следуют друг из друга.
ЗАПРЕЩЕНО: связный научный факт, спокойное описание, структура 'хук+панч+вопрос+призыв',
эмодзи, вопросы читателю, призывы подписаться, строки 'ИИ утверждает' / 'Наука: нет'.
Именно БРЕД и сонная логика, сплошным текстом абзацев.
Внутри абзаца НЕ делай переносов строк и НЕ разрывай слова; абзацы разделяй только пустой строкой.
Чистый русский, обычные слова, без спецсимволов и невидимых знаков; проверь орфографию каждого слова.

ШАГ 3: ЗАГОЛОВОК до 40 символов: сюрреалистическая фраза-образ (как 'Стеклянные рельсы часового бульвара').

ШАГ 4: ПРОМПТ на АНГЛИЙСКОМ: начни с
'Surreal dreamlike oil painting, visible brushstrokes, palette knife texture, impossible objects, melting clocks, tentacles, floating eyes, vivid clashing colors,'
затем до 25 слов хаотичной невозможной сцены с множеством странных объектов. Мазок и фактура масла.
Цвета любые, кричащие. Без текста и букв.

Формат строго (без вступлений, без markdown, без звёздочек и решёток):
ТЕМА: [5-10 слов]
ЗАГОЛОВОК: [...]
ТЕКСТ: [бред-поток]
ПРОМПТ: [англ. хаотичная сцена маслом]
"""

PROOFREAD_PROMPT = """
Ты — корректор. Заголовок: {headline}
Исправь ВСЕ опечатки и орфографические ошибки; каждое слово — реальное русское слово в правильной форме.
Сохрани смысл и длину до 40 символов. Если ошибок нет — верни без изменений.
Верни ТОЛЬКО одну строку заголовка.
"""

SUBJECTS = {
    "коты": ["кот", "кошк"], "космос/луна": ["космос", "лун", "планет"], "история/даты": ["истор", "дат", "век"],
    "кухня/еда": ["кухн", "еда", "борщ", "пельмен"], "транспорт/метро": ["транспорт", "метро", "автобус"],
    "офис/работа": ["офис", "работ", "начальник"], "учёба/экзамены": ["учёб", "экзамен", "сесс"],
    "погода/снег": ["погод", "снег", "дожд"], "гаджеты": ["гаджет", "телефон", "смартфон"],
    "сон/подушки": ["сон", "подушк", "спать"], "зеркала": ["зеркал"], "носки/стирка": ["носк", "стирк", "парн носк"],
    "посуда": ["посуд", "тарелк", "кружк"], "холодильник": ["холодильник", "морозилк"],
    "микроволновка": ["микроволновк", "свч"], "пылесос": ["пылесос", "уборк"], "утюг": ["утюг", "глажк"],
    "чайник": ["чайник", "кипят"], "кофе": ["кофе", "кофемашин"], "чай": ["чай", "заварк"],
    "хлеб": ["хлеб", "батон", "булк"], "соль/сахар": ["соль", "сахар", "перц"], "суп/борщ": ["суп", "борщ", "бульон"],
    "пельмени/вареники": ["пельмен", "вареник"], "пицца/суши": ["пицц", "суши", "ролл"],
    "шоколад": ["шоколад", "конфет"], "мороженое": ["морожен", "пломбир"], "арбуз/банан": ["арбуз", "банан", "фрукт"],
    "картофель/морковь": ["картоф", "морков", "овощ"], "лук/чеснок": ["лук", "чеснок"], "яйца": ["яйц", "омлет", "яичниц"],
    "молоко/сыр": ["молок", "сыр", "творог"], "масло": ["масл", "сливочн"], "колбаса/сосиски": ["колбас", "сосиск", "сардельк"],
    "макароны/рис": ["макарон", "рис", "гречк", "спагетти"], "овсянка/манка": ["овсянк", "манк", "каш"],
    "кефир/йогурт": ["кефир", "йогурт", "ряженк"], "сметана": ["сметан"], "лифт/подъезд": ["лифт", "подъезд", "этаж"],
    "очередь": ["очеред", "талон"], "пробка": ["пробк", "затор"], "будильник": ["будильник", "подъём"],
    "понедельник": ["понедельник", "пятниц"], "отпуск/дача": ["отпуск", "дач", "огород"],
    "зарплата": ["зарплат", "аванс", "преми"], "начальник/коллеги": ["начальник", "коллег", "совещан"],
    "принтер": ["принтер", "картридж", "печать"], "wi-fi": ["wi-fi", "вайфай", "интернет", "роутер"],
    "зарядка": ["зарядк", "батаре", "процент"], "обновления": ["обновлен", "апдейт", "верси"],
}

def subject_of(theme, headline=""):
    t = (theme + " " + headline).lower()
    for subj, kws in SUBJECTS.items():
        if any(k in t for k in kws):
            return subj
    return None

STYLE_PREFIX = ("Surreal dreamlike oil painting, visible brushstrokes, palette knife texture, "
                "absurd dream logic, impossible objects, melting clocks, tentacles, floating eyes, "
                "vivid clashing colors. ")
OIL_SUFFIX = (
    ", traditional oil painting on canvas, visible brushstrokes and palette knife texture, "
    "impasto paint ridges catching light, linen canvas showing through, painterly not photographic, "
    "any color palette (free choice of colors), "
    "no smooth surfaces, no flat shading, no vector, no airbrush, no photorealism, no 3d, "
    "no artifacts, no deformed anatomy, no text, no letters, no watermark"
)


# =====================================================
# 0. ОЧИСТКА + САНИТАР + ФОРМАТИРОВАНИЕ
# =====================================================
def _clean(s):
    s = (s or "").replace("**", "").replace("*", "").replace("#", "").replace("`", "")
    for ls in LINE_SEPS:
        if ls:
            s = s.replace(ls, "\n")
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    for h in HYPHEN_VARIANTS:
        if h:
            s = s.replace(h, "-")
    s = unicodedata.normalize("NFKC", s)
    s = "".join(ch for ch in s
                if unicodedata.category(ch) not in ("Mn", "Cf", "Co")
                and not (0x1D00 <= ord(ch) <= 0x1D7F))
    return "\n".join(ln.strip() for ln in s.split("\n")).strip()

def format_post(text):
    for ls in LINE_SEPS:
        if ls:
            text = text.replace(ls, "\n")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for h in HYPHEN_VARIANTS:
        if h:
            text = text.replace(h, "-")
    # Сшиваем дефисные разрывы
    text = re.sub(r"([а-яёa-z,;:])-\s*\n+\s*([а-яёa-z])", r"\1-\2", text, flags=re.I)
    text = re.sub(r"([а-яёa-z,;:])\s*\n+\s*-([а-яёa-z])", r"\1-\2", text, flags=re.I)
    paras = re.split(r"\n\s*\n", text)
    merged = [re.sub(r"\s*\n\s*", " ", p).strip() for p in paras]
    merged = [p for p in merged if p]
    out = []
    for p in merged:
        if out and (p.startswith("-")
                    or (p[:1].islower() and not out[-1].endswith((".", "!", "?", "…", ":")))):
            out[-1] = (out[-1] + p) if p.startswith("-") else (out[-1] + " " + p)
        else:
            out.append(p)
    text = "\n\n".join(out)
    
    # ИСПРАВЛЕНО: используем \u2011 для неразрывного дефиса
    text = re.sub(r"(?<=[а-яёa-z])-(?=[а-яёa-z])", "\u2011", text, flags=re.I)
    
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    text = "\n\n".join(lines)
    
    # ИСПРАВЛЕНО: \u2011 вместо литерала, безопасная строка замены
    text = re.sub(r"([а-яёa-z,;:])\s*\n+\s*-(?=[а-яёa-z])", "\\1\u2011", text, flags=re.I)
    return text

def final_text(t):
    t = (t or "").replace("\u2028", "\n").replace("\u2029", "\n")
    t = re.sub(r"([а-яёa-z,;:])\s*\n+\s*-\s*([а-яёa-z])", r"\1-\2", t, flags=re.I)
    t = re.sub(r"([а-яёa-z,;:])-\s*\n+\s*([а-яёa-z])", r"\1-\2", t, flags=re.I)
    t = re.sub(r"(?<=[а-яёa-z])-(?=[а-яёa-z])", "\u2011", t, flags=re.I)
    return t


# =====================================================
# 1. ИСТОРИЯ + ЗАЩИТА ОТ ПОВТОРОВ
# =====================================================
def _stem_tokens(s):
    return {w[:6] for w in re.findall(r"[а-яё]{4,}", (s or "").lower())}

def _fp_of(theme, headline):
    return sorted(_stem_tokens(f"{theme} {headline}"))

def load_history():
    if os.path.exists(USED_TOPICS_FILE):
        try:
            with open(USED_TOPICS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            out = []
            if isinstance(data, list):
                for d in data:
                    if isinstance(d, dict):
                        if not d.get("fp"):
                            d["fp"] = _fp_of(d.get("theme", ""), d.get("headline", ""))
                        if not d.get("subject"):
                            d["subject"] = subject_of(d.get("theme", ""), d.get("headline", ""))
                        out.append(d)
                    elif isinstance(d, str):
                        out.append({"theme": d, "headline": "", "subject": subject_of(d), "fp": _fp_of(d, "")})
            return out
        except Exception:
            pass
    return []

def save_history(lst):
    try:
        with open(USED_TOPICS_FILE, "w", encoding="utf-8") as f:
            json.dump(lst[-MAX_USED_TOPICS:], f, ensure_ascii=False)
    except Exception:
        pass

HISTORY = load_history()
USED_SET = {d.get("theme", "") for d in HISTORY}
USED_SUBJECTS = {d.get("subject") for d in HISTORY if d.get("subject")}

def variety_block():
    spark = random.choice(SPARKS)
    recent = [d.get("theme", "") for d in HISTORY[-10:]]
    return (
        f"\n\nСЛУЧАЙНАЯ ИСКРА (НЕ ограничение, можно игнорировать): {spark}.\n"
        "СВОБОДА: придумывай ЛЮБУЮ область и объект, даже вне списков; чем неожиданнее, тем лучше.\n"
        "АНТИ-ПОВТОР: тема, объект и ЗАГОЛОВОК должны быть принципиально другими, чем в недавних ниже.\n"
        f"НЕ ПОВТОРЯЙ недавние темы и близкие варианты: {'; '.join(recent)}\n"
    )

def _contain(a, b):
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0

def too_similar(theme, headline):
    if headline and headline.lower() in [d.get("headline", "").lower() for d in HISTORY]:
        return True
    nt = _stem_tokens(theme + " " + headline)
    nh = _stem_tokens(headline)
    nt_theme = _stem_tokens(theme)
    if not nt:
        return False
    for d in HISTORY:
        ot = set(d.get("fp") or [])
        if ot and _contain(nt, ot) >= 0.8:
            return True
        oh = _stem_tokens(d.get("headline", ""))
        if nh and oh and _contain(nh, oh) >= 0.8:
            return True
        ot2 = _stem_tokens(d.get("theme", ""))
        if ot2 and nt_theme:
            thr = 0.60 if min(len(nt_theme), len(ot2)) <= 3 else 0.35
            if len(nt_theme & ot2) / len(nt_theme | ot2) >= thr:
                return True
    return False


# =====================================================
# 2. GEMINI (текст)
# =====================================================
def _extract(response, marker, next_markers, clean=True):
    i = response.find(marker)
    if i == -1:
        return ""
    start = i + len(marker)
    ends = [response.find(m, start) for m in next_markers]
    ends = [e for e in ends if e != -1]
    end = min(ends) if ends else len(response)
    seg = response[start:end]
    return _clean(seg) if clean else seg.strip()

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
        "generationConfig": {"temperature": 1.0, "maxOutputTokens": 1500},
    }, timeout=(15, 240))

def _ask_once(prompt):
    sess = _gemini_session()
    for model in GEMINI_MODELS:
        try:
            r = _gemini_call(model, prompt, sess)
        except requests.exceptions.Timeout:
            print(f"    ⚠️ {model}: таймаут, след. модель...")
            continue
        if r.status_code == 404:
            print(f"    ⚠️ {model}: нет модели, пропускаю...")
            continue
        if r.status_code == 429:
            print(f"    ⚠️ {model}: 429 (лимит), пробую следующую...")
            continue
        if r.status_code == 503:
            print(f"    ⚠️ {model}: 503 (перегрузка), жду 10с...")
            time.sleep(10)
            continue
        if r.status_code != 200:
            print(f"    ❌ {model} HTTP {r.status_code}: {r.text[:200]}")
            continue
        data = r.json()
        cands = data.get("candidates") or []
        if not cands:
            print(f"    ⚠️ {model}: пустой ответ (возможно, блокировка)")
            continue
        parts = cands[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        if text:
            return text
    return ""

def ask_llm(prompt):
    return _ask_once(prompt)

def proofread_headline(headline):
    cur = headline
    for _ in range(2):
        try:
            out = _clean(_ask_once(PROOFREAD_PROMPT.format(headline=cur)))
            out = out.split("\n")[0].strip().strip('"«»')
            if not out or len(out) > 45:
                break
            if out == cur:
                return cur
            cur = out
        except Exception:
            break
    return cur


# =====================================================
# 3. ГЕНЕРАЦИЯ ПОСТА
# =====================================================
def generate_post():
    print(f"\n[{time.strftime('%H:%M:%S')}] Галлюны, генерирую (в базе {len(HISTORY)} тем)")
    for attempt in range(1, 6):
        try:
            response = ask_llm(PROMPT + variety_block())
            raw_text = _extract(response, "ТЕКСТ:", ["ПРОМПТ:"], clean=False)
            if len(GARBLE_RE.findall(raw_text)) > 10:
                print(f"    ⚠️ Попытка {attempt}: сильное искажение символов, перегенерирую...")
                continue
            theme = _extract(response, "ТЕМА:", ["ЗАГОЛОВОК:", "ТЕКСТ:", "ПРОМПТ:"])
            headline = _extract(response, "ЗАГОЛОВОК:", ["ТЕКСТ:", "ПРОМПТ:"])
            text = _clean(raw_text)
            img_prompt = _extract(response, "ПРОМПТ:", [])
            if not theme or not text or not img_prompt:
                print(f"    ⚠️ Попытка {attempt}: неполный ответ. Сырой: {response[:300]!r}")
                continue
            headline = proofread_headline(headline)
            norm = " ".join(theme.lower().split()).strip().rstrip(".,!?;:")
            subj = subject_of(theme, headline)
            if norm in USED_SET or too_similar(theme, headline) or (subj and subj in USED_SUBJECTS):
                print(f"    ⚠️ Попытка {attempt}: тема/subject уже были, повторяю...")
                continue
            fp = _fp_of(theme, headline)
            HISTORY.append({"theme": norm, "headline": headline, "subject": subj, "fp": fp})
            USED_SET.add(norm)
            if subj:
                USED_SUBJECTS.add(subj)
            save_history(HISTORY)
            print(f"✅ Пост готов! Тема: «{theme}»")
            return headline, text, img_prompt
        except Exception as e:
            print(f"❌ Ошибка ИИ (попытка {attempt}): {e}")
            time.sleep(3 * attempt)
    return "", "", ""


# =====================================================
# 4. КАРТИНКИ (сначала Cloudflare — хаотичный сюрреализм)
# =====================================================
def _final_prompt(prompt):
    return f"{STYLE_PREFIX}{prompt}{OIL_SUFFIX}"

def generate_image_cloudflare(prompt):
    url = (f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}"
           f"/ai/run/@cf/black-forest-labs/flux-1-schnell")
    sess = requests.Session()
    sess.headers.update({"Authorization": f"Bearer {CF_API_TOKEN}"})
    sess.proxies = {}
    for attempt in range(1, 4):
        print(f"[-] Cloudflare-картинка ({attempt}/3)...")
        try:
            r = sess.post(url, json={"prompt": _final_prompt(prompt)}, timeout=(10, 180))
            if r.status_code != 200:
                print(f"⚠️ Cloudflare HTTP {r.status_code}: {r.text[:150]}")
                time.sleep(2 * attempt)
                continue
            ct = r.headers.get("Content-Type", "")
            img_bytes = None
            if "json" in ct:
                res = r.json().get("result", {})
                b64 = res.get("image") if isinstance(res, dict) else res
                if b64:
                    img_bytes = base64.b64decode(b64)
            elif "image" in ct:
                img_bytes = r.content
            if not img_bytes:
                time.sleep(2 * attempt)
                continue
            img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            img.save("temp_post.jpg", format="JPEG", quality=92, optimize=False, progressive=False)
            print(f"✅ Cloudflare-картинка ({os.path.getsize('temp_post.jpg')} байт)")
            return "temp_post.jpg"
        except Exception as e:
            print(f"⚠️ Cloudflare: {e}")
            time.sleep(3 * attempt)
    return None

def generate_image_gemini(prompt):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_IMAGE_MODEL}:generateContent"
    sess = _gemini_session()
    for attempt in range(1, 4):
        try:
            r = sess.post(url, json={"contents": [{"parts": [{"text": _final_prompt(prompt)}]}]},
                          timeout=(15, 240))
            if r.status_code in (429, 503):
                print(f"    ⚠️ Gemini-image {r.status_code}, жду 30с ({attempt}/3)...")
                time.sleep(30)
                continue
            if r.status_code == 404:
                return None
            if r.status_code != 200:
                print(f"    ⚠️ Gemini-image HTTP {r.status_code}: {r.text[:200]}")
                time.sleep(3 * attempt)
                continue
            for cand in r.json().get("candidates", []):
                for part in cand.get("content", {}).get("parts", []):
                    inline = part.get("inlineData") or part.get("inline_data")
                    if inline and inline.get("data"):
                        img = Image.open(io.BytesIO(base64.b64decode(inline["data"]))).convert("RGB")
                        img.save("temp_post.jpg", format="JPEG", quality=92, optimize=False, progressive=False)
                        print(f"✅ Gemini-картинка ({os.path.getsize('temp_post.jpg')} байт)")
                        return "temp_post.jpg"
            time.sleep(3 * attempt)
        except Exception as e:
            print(f"    ⚠️ Gemini-image: {e}")
            time.sleep(3 * attempt)
    return None

def make_image(prompt):
    img = generate_image_cloudflare(prompt)
    if img:
        return img
    print("    ⚠️ Cloudflare не смог, пробую Gemini...")
    return generate_image_gemini(prompt)


# =====================================================
# 5. ЗАГОЛОВОК НА КАРТИНКУ
# =====================================================
def add_text_to_image(image_path, headline):
    if not headline or not os.path.exists(image_path):
        return image_path
    try:
        img = Image.open(image_path).convert("RGBA")
        w, h = img.size
        font = None
        for path in ["C:\\Windows\\Fonts\\arialbd.ttf", "C:\\Windows\\Fonts\\arial.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                     "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]:
            try:
                font = ImageFont.truetype(path, 48)
                break
            except Exception:
                continue
        if font is None:
            font = ImageFont.load_default()
        lines = textwrap.wrap(headline, width=22) or [headline]
        lh, pad = 58, 28
        box = len(lines) * lh + pad * 2
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(overlay).rectangle([(0, h - box), (w, h)], fill=(0, 0, 0, 170))
        img = Image.alpha_composite(img, overlay)
        d = ImageDraw.Draw(img)
        y = h - box + pad
        for ln in lines:
            bb = d.textbbox((0, 0), ln, font=font)
            d.text(((w - (bb[2] - bb[0])) / 2, y), ln, font=font, fill="white")
            y += lh
        img.convert("RGB").save(image_path, format="JPEG", quality=95)
        print(f"✅ Заголовок '{headline}' наложен")
        return image_path
    except Exception as e:
        print(f"⚠️ Наложение текста: {e}")
        return image_path


# =====================================================
# 6. ВК
# =====================================================
def vk_request(method, token, **params):
    params.update({"access_token": token, "v": VK_API_VERSION})
    return requests.post(f"https://api.vk.com/method/{method}", data=params, timeout=60).json()

def vk_upload_photo(image_path, gid):
    last = None
    for t in range(1, 4):
        try:
            up = vk_request("photos.getWallUploadServer", VK_TOKEN, group_id=gid)
            if "error" in up:
                raise RuntimeError(f"getWallUploadServer: {up['error']}")
            upload_url = up["response"]["upload_url"]
            sess = requests.Session()
            sess.proxies = {}
            with open(image_path, "rb") as f:
                r = sess.post(upload_url,
                              files={"file1": ("upload.jpg", f, "image/jpeg")}, timeout=120)
            try:
                ud = r.json()
            except Exception:
                raise RuntimeError(f"upload не JSON ({r.status_code}): {r.text[:200]!r}")
            if "error" in ud:
                raise RuntimeError(f"upload: {ud['error']}")
            if not ud.get("photo"):
                raise RuntimeError(f"пустой photo: {ud}")
            save = vk_request("photos.saveWallPhoto", VK_TOKEN, group_id=gid, **ud)
            if "error" in save:
                raise RuntimeError(f"saveWallPhoto: {save['error']}")
            ph = save["response"][0]
            if ph["owner_id"] > 0:
                print(f"    ⚠️ фото на личной стене (owner={ph['owner_id']}) — добавьте владельца токена в руководители!")
            return f"photo{ph['owner_id']}_{ph['id']}"
        except Exception as e:
            last = e
            print(f"    ⚠️ загрузка {t}/3: {e}")
            time.sleep(2 * t)
    raise RuntimeError(f"фото не загружено: {last}")

def post_to_vk(text, image_path=None):
    print("\n[-] ВК...")
    if not VK_GROUP_TOKEN or not VK_GROUP_ID:
        print("⚠️ пропуск ВК")
        return False
    if not image_path or not os.path.exists(image_path):
        print("🚫 Нет фото — ВК НЕ публикуем")
        return False
    gid = str(VK_GROUP_ID).lstrip("-")
    owner_id = -int(gid)
    print("    [1/2] Загружаю фото...")
    try:
        att = vk_upload_photo(image_path, gid)
        print(f"    ✅ Фото: {att}")
    except Exception as e:
        print(f"    🚫 Фото не загружено: {e} — ВК НЕ публикуем")
        return False
    text = final_text(text)
    if TG_CHANNEL_URL:
        text = f"{text}\n\n🔵 Посты каждый день и в Telegram:\n{TG_CHANNEL_URL}"
    print("    ОТПРАВКА ВК:", repr(text[:220]))
    print("    [2/2] Публикую пост...")
    params = {"owner_id": owner_id, "message": text, "from_group": 1, "attachments": att}
    post = vk_request("wall.post", VK_GROUP_TOKEN, **params)
    if "error" in post:
        print(f"    ❌ wall.post: {post['error']}")
        return False
    print(f"    ✅ ВК опубликован. ID: {post['response']['post_id']}")
    return True


# =====================================================
# 7. TELEGRAM
# =====================================================
def _tg_request(method, data=None, files=None):
    for attempt in range(1, 6):
        try:
            r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/{method}",
                              data=data, files=files, timeout=60)
            if r.status_code == 429:
                ra = r.json().get("parameters", {}).get("retry_after", 30)
                time.sleep(ra + 10 + attempt * 5)
                continue
            return r
        except Exception as e:
            print(f"⚠️ ТГ ({attempt}): {e}")
            time.sleep(10 * attempt)
    return None

def post_to_telegram(text, image_path=None):
    if not TG_TOKEN or not TG_CHANNEL:
        return False
    print("\n[-] Telegram...")
    if not image_path or not os.path.exists(image_path):
        print("🚫 Нет фото — Telegram НЕ публикуем")
        return False
    text = final_text(text)
    link = f"\n\n🔵 Посты каждый день и в ВК:\n{VK_GROUP_URL}" if VK_GROUP_URL else ""
    full = text + link
    if len(full) <= 1024:
        caption, extra = full, None
    else:
        caption, extra = final_text(text.split("\n")[0][:200]), full
    print("    ОТПРАВКА ТГ:", repr(caption[:220]))
    with open(image_path, "rb") as ph:
        r = _tg_request("sendPhoto",
                        data={"chat_id": TG_CHANNEL, "caption": caption},
                        files={"photo": ("image.jpg", ph, "image/jpeg")})
    ok = False
    if r is not None and r.status_code == 200:
        print("✅ Telegram: фото")
        ok = True
        if extra:
            r2 = _tg_request("sendMessage", data={"chat_id": TG_CHANNEL, "text": extra})
            if r2 is not None and r2.status_code == 200:
                print("✅ Telegram: полный текст")
            else:
                print(f"❌ ТГ текст: {r2.text[:200] if r2 is not None else 'нет ответа'}")
    else:
        print(f"❌ ТГ: {r.text[:200] if r is not None else 'нет ответа'}")
    return ok


# =====================================================
# 8. ПРОГОН
# =====================================================
def run_once():
    try:
        headline, text, img_prompt = generate_post()
        text = format_post(_clean(text))
        if not text or not img_prompt:
            print("🚫 ИТОГ: поста НЕТ — генерация не дала валидный текст/промпт")
            return False
        image_path = make_image(img_prompt)
        if not image_path:
            print("🚫 ИТОГ: поста НЕТ — картинка не получена")
            return False
        if headline:
            image_path = add_text_to_image(image_path, headline)
        ok_vk = post_to_vk(text, image_path)
        ok_tg = post_to_telegram(text, image_path)
        if image_path and os.path.exists(image_path):
            os.remove(image_path)
            print("🗑️ временный файл удалён")
        if ok_vk or ok_tg:
            print(f"✅ ИТОГ: пост опубликован (ВК={ok_vk}, ТГ={ok_tg})")
            return True
        print("🚫 ИТОГ: поста НЕТ — обе площадки отказали")
        return False
    except Exception as e:
        print(f"💥 ИТОГ: поста НЕТ — исключение: {e}")
        import traceback; traceback.print_exc()
        return False

if __name__ == "__main__":
    if os.getenv("RUN_ONCE") == "1":
        print("🚀 GitHub Actions: AI-Галлюны")
        sys.exit(0 if run_once() else 1)
    else:
        print("🚀 локальный цикл: AI-Галлюны")
        while True:
            run_once()
            time.sleep(21600)
