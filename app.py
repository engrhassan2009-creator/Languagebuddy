import io
import json
import os
import random
import re
import uuid
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st
from groq import Groq

# ------------------------------------------------------------------
# Page setup
# ------------------------------------------------------------------
st.set_page_config(page_title="LinguaBuddy", page_icon="🌍", layout="centered")

LANGS = ["English", "Urdu", "Korean", "Chinese", "Khmer"]
LANG_FLAGS = {"English": "🇬🇧", "Urdu": "🇵🇰", "Korean": "🇰🇷", "Chinese": "🇨🇳", "Khmer": "🇰🇭"}
TTS_CODES = {"English": "en", "Urdu": "ur", "Korean": "ko", "Chinese": "zh-CN", "Khmer": "km"}
TIMEZONES = [
    "Asia/Phnom_Penh", "Asia/Bangkok", "Asia/Karachi", "Asia/Seoul",
    "Asia/Shanghai", "Europe/London", "America/New_York", "UTC",
]
DEFAULT_TZ = "Asia/Phnom_Penh"

# 70B gives much better Urdu/Khmer; falls back to the small model if rate-limited
_primary = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
MODELS = list(dict.fromkeys([_primary, "llama-3.1-8b-instant"]))

DATA_DIR = Path("user_data")

LEVELS = [(0, "🌱 Seedling"), (100, "🧭 Explorer"), (300, "📘 Learner"), (600, "🗣️ Speaker"), (1000, "🏆 Master")]

# ------------------------------------------------------------------
# Lessons (beginner vocabulary). Format "script|romanization"
# ------------------------------------------------------------------


def W(en, ur, ko, zh, km):
    def p(s):
        script, _, rom = s.partition("|")
        return (script.strip(), rom.strip())

    return {"English": (en, ""), "Urdu": p(ur), "Korean": p(ko), "Chinese": p(zh), "Khmer": p(km)}


LESSONS = [
    {
        "id": "greetings", "title": "Greetings", "icon": "👋",
        "words": [
            W("Hello", "السلام علیکم|assalam-o-alaikum", "안녕하세요|annyeonghaseyo", "你好|nǐ hǎo", "សួស្តី|suostei"),
            W("Goodbye", "خدا حافظ|khuda hafiz", "안녕히 가세요|annyeonghi gaseyo", "再见|zàijiàn", "លាសិនហើយ|lea sen haoy"),
            W("Good morning", "صبح بخیر|subah bakhair", "좋은 아침이에요|joeun achimieyo", "早上好|zǎoshang hǎo", "អរុណសួស្តី|arun suostei"),
            W("Good night", "شب بخیر|shab bakhair", "안녕히 주무세요|annyeonghi jumuseyo", "晚安|wǎn'ān", "រាត្រីសួស្តី|reatrey suostei"),
            W("How are you?", "آپ کیسے ہیں؟|aap kaise hain?", "잘 지내세요?|jal jinaeseyo?", "你好吗？|nǐ hǎo ma?", "សុខសប្បាយជាទេ?|sok sabay chea te?"),
            W("Thank you", "شکریہ|shukriya", "감사합니다|gamsahamnida", "谢谢|xièxie", "អរគុណ|arkun"),
            W("Sorry", "معاف کیجیے|maaf kijiye", "죄송합니다|joesonghamnida", "对不起|duìbuqǐ", "សុំទោស|som toh"),
            W("Please", "برائے مہربانی|baraye meherbani", "부탁합니다|butakamnida", "请|qǐng", "សូម|som"),
        ],
    },
    {
        "id": "basics", "title": "Everyday Words", "icon": "💬",
        "words": [
            W("Yes", "جی ہاں|ji haan", "네|ne", "是的|shì de", "បាទ / ចាស|bat / chas"),
            W("No", "نہیں|nahin", "아니요|aniyo", "不是|bú shì", "ទេ|te"),
            W("Help me!", "مدد!|madad!", "도와주세요!|dowajuseyo!", "请帮帮我|qǐng bāng bang wǒ", "ជួយខ្ញុំផង|chuoy khnhom phong"),
            W("I don't understand", "مجھے سمجھ نہیں آئی|mujhe samajh nahin aayi", "이해가 안 돼요|ihaega an dwaeyo", "我不明白|wǒ bù míngbai", "ខ្ញុំមិនយល់ទេ|khnhom min yol te"),
            W("I am hungry", "مجھے بھوک لگی ہے|mujhe bhook lagi hai", "배고파요|baegopayo", "我饿了|wǒ è le", "ខ្ញុំឃ្លាន|khnhom khlean"),
            W("Where is the toilet?", "باتھ روم کہاں ہے؟|bathroom kahan hai?", "화장실이 어디예요?|hwajangsiri eodiyeyo?", "洗手间在哪里？|xǐshǒujiān zài nǎlǐ?", "បន្ទប់ទឹកនៅឯណា?|bantub teuk nov ae na?"),
            W("How much is this?", "یہ کتنے کا ہے؟|yeh kitne ka hai?", "이거 얼마예요?|igeo eolmayeyo?", "这个多少钱？|zhège duōshao qián?", "នេះថ្លៃប៉ុន្មាន?|nih thlai ponman?"),
            W("My name is ...", "میرا نام ... ہے|mera naam ... hai", "제 이름은 ...입니다|je ireumeun ... imnida", "我叫...|wǒ jiào ...", "ខ្ញុំឈ្មោះ ...|khnhom chhmoh ..."),
        ],
    },
    {
        "id": "numbers", "title": "Numbers 1-10", "icon": "🔢",
        "words": [
            W("One", "ایک|aik", "하나|hana", "一|yī", "មួយ|muoy"),
            W("Two", "دو|do", "둘|dul", "二|èr", "ពីរ|pii"),
            W("Three", "تین|teen", "셋|set", "三|sān", "បី|bei"),
            W("Four", "چار|chaar", "넷|net", "四|sì", "បួន|buon"),
            W("Five", "پانچ|paanch", "다섯|daseot", "五|wǔ", "ប្រាំ|pram"),
            W("Six", "چھ|chhe", "여섯|yeoseot", "六|liù", "ប្រាំមួយ|pram muoy"),
            W("Seven", "سات|saat", "일곱|ilgop", "七|qī", "ប្រាំពីរ|pram pii"),
            W("Eight", "آٹھ|aath", "여덟|yeodeol", "八|bā", "ប្រាំបី|pram bei"),
            W("Nine", "نو|nau", "아홉|ahop", "九|jiǔ", "ប្រាំបួន|pram buon"),
            W("Ten", "دس|das", "열|yeol", "十|shí", "ដប់|dop"),
        ],
    },
    {
        "id": "family", "title": "Family & People", "icon": "👨‍👩‍👧",
        "words": [
            W("Mother", "امی|ammi", "엄마|eomma", "妈妈|māma", "ម្តាយ|mdaay"),
            W("Father", "ابو|abu", "아빠|appa", "爸爸|bàba", "ឪពុក|aupouk"),
            W("Child", "بچہ|bacha", "아이|ai", "孩子|háizi", "កុមារ|komar"),
            W("Friend", "دوست|dost", "친구|chingu", "朋友|péngyou", "មិត្ត|mit"),
            W("Teacher", "استاد|ustaad", "선생님|seonsaengnim", "老师|lǎoshī", "គ្រូ|kru"),
            W("Student", "طالب علم|taalib-e-ilm", "학생|haksaeng", "学生|xuésheng", "សិស្ស|sis"),
            W("Family", "خاندان|khaandaan", "가족|gajok", "家人|jiārén", "គ្រួសារ|kruosar"),
            W("Home", "گھر|ghar", "집|jip", "家|jiā", "ផ្ទះ|phteah"),
        ],
    },
    {
        "id": "colors", "title": "Colors", "icon": "🎨",
        "words": [
            W("Red", "لال|laal", "빨간색|ppalgansaek", "红色|hóngsè", "ក្រហម|krahom"),
            W("Blue", "نیلا|neela", "파란색|paransaek", "蓝色|lánsè", "ខៀវ|khiev"),
            W("Green", "ہرا|hara", "초록색|choroksaek", "绿色|lǜsè", "បៃតង|baitang"),
            W("Yellow", "پیلا|peela", "노란색|noransaek", "黄色|huángsè", "លឿង|leuang"),
            W("White", "سفید|safaid", "흰색|huinsaek", "白色|báisè", "ស|sor"),
            W("Black", "کالا|kaala", "검은색|geomeunsaek", "黑色|hēisè", "ខ្មៅ|khmau"),
        ],
    },
    {
        "id": "food", "title": "Food & Drink", "icon": "🍚",
        "words": [
            W("Water", "پانی|paani", "물|mul", "水|shuǐ", "ទឹក|teuk"),
            W("Rice", "چاول|chawal", "밥|bap", "米饭|mǐfàn", "បាយ|bai"),
            W("Bread", "روٹی|roti", "빵|ppang", "面包|miànbāo", "នំបុ័ង|nom pang"),
            W("Milk", "دودھ|doodh", "우유|uyu", "牛奶|niúnǎi", "ទឹកដោះគោ|teuk daoh ko"),
            W("Tea", "چائے|chai", "차|cha", "茶|chá", "តែ|tae"),
            W("Egg", "انڈا|anda", "계란|gyeran", "鸡蛋|jīdàn", "ពងមាន់|pong moan"),
            W("Apple", "سیب|saib", "사과|sagwa", "苹果|píngguǒ", "ផ្លែប៉ោម|phlae pom"),
            W("Chicken (meat)", "مرغی|murghi", "닭고기|dakgogi", "鸡肉|jīròu", "សាច់មាន់|sach moan"),
        ],
    },
    {
        "id": "animals", "title": "Animals", "icon": "🐾",
        "words": [
            W("Cat", "بلی|billi", "고양이|goyangi", "猫|māo", "ឆ្មា|chhma"),
            W("Dog", "کتا|kutta", "개|gae", "狗|gǒu", "ឆ្កែ|chkae"),
            W("Bird", "پرندہ|parinda", "새|sae", "鸟|niǎo", "បក្សី|baksey"),
            W("Fish", "مچھلی|machhli", "물고기|mulgogi", "鱼|yú", "ត្រី|trei"),
            W("Cow", "گائے|gaaye", "소|so", "牛|niú", "គោ|ko"),
            W("Elephant", "ہاتھی|haathi", "코끼리|kokkiri", "大象|dàxiàng", "ដំរី|domrei"),
            W("Horse", "گھوڑا|ghora", "말|mal", "马|mǎ", "សេះ|seh"),
            W("Rabbit", "خرگوش|khargosh", "토끼|tokki", "兔子|tùzi", "ទន្សាយ|tonsay"),
        ],
    },
]

ALL_WORDS = []
for _lesson in LESSONS:
    for _i, _w in enumerate(_lesson["words"]):
        _w["id"] = f"{_lesson['id']}-{_i}"
        _w["lesson"] = _lesson["id"]
        ALL_WORDS.append(_w)
LESSON_BY_ID = {l["id"]: l for l in LESSONS}
WORDS_BY_ID = {w["id"]: w for w in ALL_WORDS}
TOTAL_WORDS = len(ALL_WORDS)

# ------------------------------------------------------------------
# Styling
# ------------------------------------------------------------------
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Khmer&family=Noto+Sans+KR&family=Noto+Sans+SC&family=Noto+Naskh+Arabic&display=swap');
    .block-container {max-width: 760px; padding-top: 1.2rem; padding-bottom: 3rem;}
    .stButton > button,
    [data-testid="stFormSubmitButton"] > button,
    [data-testid="stDownloadButton"] > button {
        width: 100%; min-height: 3.6rem; font-size: 1.15rem; font-weight: 600; border-radius: 18px;
    }
    button[kind="primary"],
    button[data-testid="stBaseButton-primary"],
    button[data-testid="stBaseButton-primaryFormSubmit"] {
        background-color: #4F46E5 !important; border-color: #4F46E5 !important; color: #ffffff !important;
    }
    [data-testid="stMetric"] {
        background: rgba(79, 70, 229, 0.10); border-radius: 18px; padding: 14px 16px;
    }
    [data-testid="stMetricValue"] {font-size: 1.9rem;}
    button[data-baseweb="tab"] {font-size: 1.05rem; padding: 12px 12px;}
    div[data-baseweb="select"] > div, .stTextInput input, .stNumberInput input, textarea {border-radius: 14px;}
    h1 {font-size: 2rem !important;}
    .hero {
        background: linear-gradient(135deg, #4F46E5, #06B6D4); color: #ffffff;
        border-radius: 22px; padding: 22px 20px; margin-bottom: 14px;
    }
    .hero-title {font-size: 1.6rem; font-weight: 700;}
    .hero-sub {font-size: 1.05rem; opacity: 0.95; margin-top: 4px;}
    .word-card {
        text-align: center; padding: 26px 14px; border-radius: 22px; margin: 10px 0 14px 0;
        background: rgba(79, 70, 229, 0.08); border: 2px solid rgba(79, 70, 229, 0.25);
        font-family: 'Noto Sans', 'Noto Sans KR', 'Noto Sans SC', 'Noto Sans Khmer', 'Noto Naskh Arabic', sans-serif;
    }
    .word-big {font-size: 2.4rem; font-weight: 700; line-height: 1.35; word-break: break-word;}
    .word-rom {font-size: 1.25rem; opacity: 0.8; margin-top: 4px;}
    .word-mean {font-size: 1.45rem; margin-top: 14px; padding-top: 12px; border-top: 1px dashed rgba(128,128,128,0.5);}
    </style>
    """,
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------
# Storage
# ------------------------------------------------------------------


def safe_name(raw: str) -> str:
    return re.sub(r"[^a-z0-9_-]", "", raw.strip().lower().replace(" ", "_"))[:30]


def data_path(user: str) -> Path:
    return DATA_DIR / f"{user}.json"


def to_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def normalize(d) -> dict:
    """Validate and clean data from disk or an uploaded backup."""
    if not isinstance(d, dict):
        d = {}
    out = {"profile": None, "xp": max(0, to_int(d.get("xp"))), "activity": {}, "learned": {}, "done": {}, "saved": []}

    p = d.get("profile")
    if isinstance(p, dict) and p.get("native") in LANGS and p.get("learning") in LANGS and p["native"] != p["learning"]:
        out["profile"] = {
            "native": p["native"],
            "learning": p["learning"],
            "daily_goal": min(max(to_int(p.get("daily_goal"), 10), 3), 50),
            "tz": p.get("tz") if p.get("tz") in TIMEZONES else DEFAULT_TZ,
        }

    act = d.get("activity")
    if isinstance(act, dict):
        for day, rec in act.items():
            try:
                date.fromisoformat(day)
            except (TypeError, ValueError):
                continue
            if isinstance(rec, dict):
                out["activity"][day] = {k: max(0, to_int(rec.get(k))) for k in ("questions", "correct", "words")}

    learned = d.get("learned")
    if isinstance(learned, dict):
        for lang, ids in learned.items():
            if lang in LANGS and isinstance(ids, list):
                out["learned"][lang] = [i for i in dict.fromkeys(x for x in ids if isinstance(x, str)) if i in WORDS_BY_ID]

    done = d.get("done")
    if isinstance(done, dict):
        for lang, ids in done.items():
            if lang in LANGS and isinstance(ids, list):
                out["done"][lang] = [i for i in dict.fromkeys(x for x in ids if isinstance(x, str)) if i in LESSON_BY_ID]

    saved = d.get("saved")
    if isinstance(saved, list):
        for s in saved[-200:]:
            if (
                isinstance(s, dict)
                and s.get("src_lang") in LANGS
                and s.get("tgt_lang") in LANGS
                and str(s.get("src", "")).strip()
                and str(s.get("tgt", "")).strip()
            ):
                out["saved"].append(
                    {
                        "id": str(s.get("id") or uuid.uuid4().hex[:8]),
                        "src_lang": s["src_lang"],
                        "tgt_lang": s["tgt_lang"],
                        "src": str(s["src"]).strip()[:500],
                        "tgt": str(s["tgt"]).strip()[:500],
                        "pron": str(s.get("pron", "")).strip()[:500],
                    }
                )
    return out


def load_data(user: str) -> dict:
    path = data_path(user)
    if path.exists():
        try:
            return normalize(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            pass
    return normalize({})


def save_data(user: str, data: dict) -> None:
    try:
        DATA_DIR.mkdir(exist_ok=True)
        path = data_path(user)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
    except OSError as e:
        st.warning(f"Could not save your data: {e}")


# ------------------------------------------------------------------
# Progress helpers
# ------------------------------------------------------------------


def now_date(tz_name: str) -> date:
    return datetime.now(ZoneInfo(tz_name)).date()


def day_rec(data: dict, day: str) -> dict:
    return data["activity"].setdefault(day, {"questions": 0, "correct": 0, "words": 0})


def add_learned(data: dict, lang: str, word_id: str) -> bool:
    lst = data["learned"].setdefault(lang, [])
    if word_id not in lst:
        lst.append(word_id)
        return True
    return False


def calc_streak(activity: dict, today: date) -> int:
    active = {
        d for d, r in activity.items() if r.get("questions", 0) + r.get("words", 0) > 0
    }
    cur = today if today.isoformat() in active else today - timedelta(days=1)
    streak = 0
    while cur.isoformat() in active:
        streak += 1
        cur -= timedelta(days=1)
    return streak


def level_info(xp: int):
    idx = max(i for i, (t, _) in enumerate(LEVELS) if xp >= t)
    name = LEVELS[idx][1]
    if idx + 1 < len(LEVELS):
        lo, hi = LEVELS[idx][0], LEVELS[idx + 1][0]
        return name, (xp - lo) / (hi - lo), hi - xp
    return name, 1.0, 0


def word_label(word: dict, lang: str, with_rom: bool = False) -> str:
    script, rom = word[lang]
    return f"{script} ({rom})" if with_rom and rom else script


# ------------------------------------------------------------------
# Groq + audio
# ------------------------------------------------------------------


def get_secret_key() -> str:
    try:
        return st.secrets["GROQ_API_KEY"]
    except Exception:
        return os.getenv("GROQ_API_KEY", "")


def groq_chat(messages, api_key, json_mode=False, temperature=0.2) -> str:
    client = Groq(api_key=api_key)
    last_err = None
    for model in MODELS:
        try:
            kwargs = {"model": model, "messages": messages, "temperature": temperature}
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            resp = client.chat.completions.create(**kwargs)
            return resp.choices[0].message.content
        except Exception as e:  # try the next model
            last_err = e
    raise last_err


def translate_text(text: str, src: str, tgt: str, api_key: str):
    system = (
        f"You are an accurate translator. Translate the user's text from {src} to {tgt}. "
        "Chinese means Simplified Chinese. Keep the meaning, tone and punctuation. "
        'Reply ONLY with JSON: {"translation": "...", "pronunciation": "..."}. '
        "pronunciation is an easy romanization of the translation for beginners: pinyin with tone marks for Chinese, "
        "Revised Romanization for Korean, Roman Urdu for Urdu, simple Latin letters for Khmer. "
        "Use an empty string if the target language is English."
    )
    raw = groq_chat(
        [{"role": "system", "content": system}, {"role": "user", "content": text[:500]}],
        api_key, json_mode=True, temperature=0.1,
    )
    res = json.loads(raw)
    tr = str(res.get("translation", "")).strip()
    pr = str(res.get("pronunciation", "") or "").strip()
    if not tr:
        raise ValueError("The model returned an empty translation.")
    return tr, pr


def ask_tutor(question: str, native: str, target: str, api_key: str) -> str:
    system = (
        f"You are a friendly, patient language tutor for beginners, including children. "
        f"The student speaks {native} and is learning {target}. Answer in very simple {native}. "
        f"Give short {target} examples with romanization. Keep the answer under 150 words. "
        "Only answer questions about languages or learning them; politely decline anything else. "
        "Keep everything safe and suitable for children."
    )
    return groq_chat(
        [{"role": "system", "content": system}, {"role": "user", "content": question[:400]}],
        api_key, temperature=0.4,
    )


@st.cache_data(show_spinner=False, max_entries=300)
def tts_bytes(text: str, lang: str) -> bytes:
    from gtts import gTTS

    buf = io.BytesIO()
    gTTS(text=text[:300], lang=TTS_CODES[lang]).write_to_fp(buf)
    return buf.getvalue()


def play_audio(text: str, lang: str):
    try:
        with st.spinner("Preparing audio..."):
            st.audio(tts_bytes(text, lang), format="audio/mp3")
    except Exception:
        st.warning("Audio is not available right now. Please try again later.")


# ------------------------------------------------------------------
# UI helpers
# ------------------------------------------------------------------


def word_card(main: str, sub: str = "", meaning: str = ""):
    parts = f'<div class="word-card"><div class="word-big" dir="auto">{escape(main)}</div>'
    if sub:
        parts += f'<div class="word-rom">{escape(sub)}</div>'
    if meaning:
        parts += f'<div class="word-mean" dir="auto">{escape(meaning)}</div>'
    st.markdown(parts + "</div>", unsafe_allow_html=True)


def profile_form(existing, button_label: str, key: str):
    ex = existing or {}
    with st.form(key):
        native = st.selectbox(
            "🗣️ I speak (my main language)", LANGS,
            index=LANGS.index(ex["native"]) if ex.get("native") in LANGS else 0,
            format_func=lambda x: f"{LANG_FLAGS[x]} {x}",
        )
        default_learn = ex.get("learning") if ex.get("learning") in LANGS else "Korean"
        learning = st.selectbox(
            "🎓 I want to learn", LANGS, index=LANGS.index(default_learn),
            format_func=lambda x: f"{LANG_FLAGS[x]} {x}",
        )
        goal_options = [5, 10, 20]
        cur_goal = ex.get("daily_goal", 10)
        goal = st.radio(
            "🎯 Daily practice goal", goal_options,
            index=goal_options.index(cur_goal) if cur_goal in goal_options else 1,
            horizontal=True, format_func=lambda x: f"{x} questions",
        )
        tz = st.selectbox(
            "🕒 My time zone", TIMEZONES,
            index=TIMEZONES.index(ex["tz"]) if ex.get("tz") in TIMEZONES else 0,
        )
        submitted = st.form_submit_button(button_label, type="primary")
    if submitted:
        if native == learning:
            st.error("Please choose two different languages.")
            return None
        return {"native": native, "learning": learning, "daily_goal": int(goal), "tz": tz}
    return None


def reset_session_learning_state():
    for k in ("fc", "q", "last_tr", "tr_src", "tr_tgt", "tutor_answer"):
        st.session_state.pop(k, None)


# ------------------------------------------------------------------
# Header + onboarding
# ------------------------------------------------------------------
st.title("🌍 LinguaBuddy")
st.caption("Translate and learn English · Urdu · Korean · Chinese · Khmer, a little every day")

if "user" not in st.session_state:
    st.subheader("👋 Welcome!")
    st.write("Choose a nickname to start. Your progress is saved under this nickname.")
    with st.form("name_form"):
        raw_name = st.text_input("Nickname", placeholder="e.g. star_learner")
        start = st.form_submit_button("Start", type="primary")
    if start:
        name = safe_name(raw_name)
        if len(name) < 3:
            st.error("Please use at least 3 letters or numbers.")
        else:
            st.session_state.user = name
            st.session_state.data = load_data(name)
            st.rerun()
    st.caption(
        "ℹ️ Children: ask a parent or teacher to help you. Use a nickname only and never share your real name, "
        "address or phone number. There is no password, so anyone who types the same nickname can open that profile."
    )
    st.stop()

user = st.session_state.user
data = st.session_state.data

if not data.get("profile"):
    st.subheader("🎒 Set up your learning")
    new_profile = profile_form(None, "Let's go! 🚀", "setup_form")
    if new_profile:
        data["profile"] = new_profile
        save_data(user, data)
        reset_session_learning_state()
        st.rerun()
    st.stop()

# ------------------------------------------------------------------
# Main app
# ------------------------------------------------------------------
profile = data["profile"]
native, target = profile["native"], profile["learning"]
daily_goal = profile["daily_goal"]
today = now_date(profile["tz"])
today_key = today.isoformat()

api_key = get_secret_key()
if not api_key:
    with st.sidebar:
        st.markdown("### Groq API key")
        api_key = st.text_input("Paste your key", type="password", help="Free key: https://console.groq.com/keys")

if st.session_state.pop("balloons", False):
    st.balloons()
    st.success("🎉 Daily goal reached! Amazing work!")
flash = st.session_state.pop("flash", None)
if flash:
    st.success(flash)

tab_home, tab_tr, tab_learn, tab_prac, tab_me = st.tabs(["🏠 Home", "🌐 Translate", "📚 Learn", "🎯 Practice", "⚙️ Me"])

# ---------------- Home / dashboard ----------------
with tab_home:
    lvl_name, lvl_frac, lvl_need = level_info(data["xp"])
    st.markdown(
        f'<div class="hero"><div class="hero-title">Hello, {escape(user)}! 👋</div>'
        f'<div class="hero-sub">{LANG_FLAGS[native]} {native} → {LANG_FLAGS[target]} {target} · {lvl_name}</div></div>',
        unsafe_allow_html=True,
    )

    rec_today = data["activity"].get(today_key, {"questions": 0, "correct": 0, "words": 0})
    streak = calc_streak(data["activity"], today)
    learned_n = len(data["learned"].get(target, []))

    c1, c2 = st.columns(2)
    c1.metric("🔥 Day streak", streak)
    c2.metric("⭐ Total XP", f"{data['xp']:,}")
    c3, c4 = st.columns(2)
    c3.metric(f"📖 {target} words learned", f"{learned_n} / {TOTAL_WORDS}")
    c4.metric("🎯 Today", f"{rec_today['questions']} / {daily_goal}")

    st.progress(min(rec_today["questions"] / daily_goal, 1.0), text="Today's practice goal")
    if rec_today["questions"] >= daily_goal:
        st.success("✅ Today's goal is complete. Come back tomorrow to keep your streak!")
    else:
        left = daily_goal - rec_today["questions"]
        st.info(f"👉 Open the **🎯 Practice** tab and answer {left} more question(s) today.")

    if lvl_need:
        st.progress(lvl_frac, text=f"{lvl_need} XP to the next level")
    else:
        st.progress(1.0, text="Top level reached! 🏆")

    st.markdown("### 🌟 Word of the day")
    wod = ALL_WORDS[today.toordinal() % TOTAL_WORDS]
    word_card(wod[target][0], wod[target][1], word_label(wod, native, True))

    st.markdown("### 📈 Last 7 days")
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    week = pd.DataFrame(
        [
            {
                "Day": d.strftime("%a %d"),
                "Questions": data["activity"].get(d.isoformat(), {}).get("questions", 0),
                "Correct": data["activity"].get(d.isoformat(), {}).get("correct", 0),
                "Goal": daily_goal,
            }
            for d in days
        ]
    )
    if week["Questions"].sum() == 0:
        st.info("Your chart will appear after your first practice. Let's start! 🚀")
    else:
        bars = (
            alt.Chart(week)
            .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
            .encode(
                x=alt.X("Day:N", sort=None, title=None),
                y=alt.Y("Questions:Q", title="Questions answered"),
                color=alt.condition(
                    alt.datum.Questions >= alt.datum.Goal, alt.value("#22C55E"), alt.value("#F59E0B")
                ),
                tooltip=["Day", "Questions", "Correct", "Goal"],
            )
        )
        rule = (
            alt.Chart(pd.DataFrame({"Goal": [daily_goal]}))
            .mark_rule(strokeDash=[6, 4], size=2, color="#888888")
            .encode(y="Goal:Q")
        )
        st.altair_chart((bars + rule).properties(width="container", height=260))
        st.caption("Green = goal reached · Orange = keep going · Dashed line = daily goal")

    st.markdown("### 🗺️ Your progress by language")
    shown = False
    for lang in LANGS:
        n = len(data["learned"].get(lang, []))
        if n > 0 or lang == target:
            st.progress(n / TOTAL_WORDS, text=f"{LANG_FLAGS[lang]} {lang}: {n} / {TOTAL_WORDS} words")
            shown = True
    if not shown:
        st.caption("Learn your first words in the 📚 Learn tab.")

# ---------------- Translate ----------------
with tab_tr:
    sub_tr, sub_tutor, sub_saved = st.tabs(["🌐 Translate", "🧑‍🏫 Ask tutor", "⭐ Saved words"])

    st.session_state.setdefault("tr_src", native)
    st.session_state.setdefault("tr_tgt", target)

    def swap_langs():
        a, b = st.session_state.tr_src, st.session_state.tr_tgt
        st.session_state.tr_src, st.session_state.tr_tgt = b, a

    with sub_tr:
        col_a, col_b, col_c = st.columns([5, 2, 5])
        src = col_a.selectbox("From", LANGS, key="tr_src", format_func=lambda x: f"{LANG_FLAGS[x]} {x}")
        col_b.markdown("<div style='height:1.9rem'></div>", unsafe_allow_html=True)
        col_b.button("⇄", on_click=swap_langs, help="Swap languages")
        tgt = col_c.selectbox("To", LANGS, key="tr_tgt", format_func=lambda x: f"{LANG_FLAGS[x]} {x}")

        text = st.text_area("Type your text", height=120, max_chars=500, placeholder="Type or paste text here...")
        if st.button("✨ Translate", type="primary"):
            if src == tgt:
                st.error("Please choose two different languages.")
            elif not text.strip():
                st.error("Please type something to translate.")
            elif not api_key:
                st.error("Add your Groq API key in the sidebar (or in Streamlit secrets).")
            else:
                with st.spinner("Translating..."):
                    try:
                        tr, pr = translate_text(text.strip(), src, tgt, api_key)
                        st.session_state["last_tr"] = {
                            "src_lang": src, "tgt_lang": tgt, "src": text.strip(), "tgt": tr, "pron": pr,
                        }
                    except Exception as e:
                        st.error(f"Translation failed: {e}")

        last = st.session_state.get("last_tr")
        if last:
            word_card(last["tgt"], last["pron"])
            b1, b2 = st.columns(2)
            listen = b1.button("🔊 Listen")
            save_it = b2.button("⭐ Save word")
            if listen:
                play_audio(last["tgt"], last["tgt_lang"])
            if save_it:
                exists = any(s["src"] == last["src"] and s["tgt"] == last["tgt"] for s in data["saved"])
                if not exists:
                    data["saved"].append({"id": uuid.uuid4().hex[:8], **last})
                    data["saved"] = data["saved"][-200:]
                    save_data(user, data)
                st.success("Saved to ⭐ Saved words.")
            st.caption("Machine translation can make mistakes, especially for Urdu and Khmer. Double-check important text.")

    with sub_tutor:
        st.write(f"Ask a question about **{target}**. The tutor answers in **{native}**.")
        question = st.text_area(
            "Your question", height=100, max_chars=400, key="tutor_q",
            placeholder="e.g. How do I say 'thank you' politely? What is the difference between ...?",
        )
        if st.button("🧑‍🏫 Ask tutor", type="primary"):
            if not api_key:
                st.error("Add your Groq API key in the sidebar (or in Streamlit secrets).")
            elif not question.strip():
                st.error("Please type a question.")
            else:
                with st.spinner("Thinking..."):
                    try:
                        st.session_state["tutor_answer"] = ask_tutor(question.strip(), native, target, api_key)
                    except Exception as e:
                        st.error(f"The tutor could not answer: {e}")
        if st.session_state.get("tutor_answer"):
            with st.container(border=True):
                st.markdown(st.session_state["tutor_answer"])

    with sub_saved:
        if not data["saved"]:
            st.info("No saved words yet. Translate something and tap ⭐ Save word.")
        for s in reversed(data["saved"]):
            ca, cb = st.columns([5, 1])
            pron = f"  \n_{s['pron']}_" if s["pron"] else ""
            ca.markdown(f"**{s['src']}** → **{s['tgt']}**{pron}  \n{LANG_FLAGS[s['src_lang']]} → {LANG_FLAGS[s['tgt_lang']]}")
            if cb.button("🗑️", key=f"sv_{s['id']}", help="Remove"):
                data["saved"] = [x for x in data["saved"] if x["id"] != s["id"]]
                save_data(user, data)
                st.rerun()

# ---------------- Learn (flashcards) ----------------
with tab_learn:
    st.subheader(f"Learn {LANG_FLAGS[target]} {target}")
    st.caption(f"Meanings are shown in {native}. Start with the first lesson and go step by step.")

    done_list = data["done"].get(target, [])
    lesson_id = st.selectbox(
        "Choose a lesson",
        [l["id"] for l in LESSONS],
        format_func=lambda i: f"{'✅ ' if i in done_list else ''}{LESSON_BY_ID[i]['icon']} {LESSON_BY_ID[i]['title']} ({len(LESSON_BY_ID[i]['words'])} words)",
    )
    lesson = LESSON_BY_ID[lesson_id]

    def start_lesson():
        order = list(range(len(lesson["words"])))
        random.shuffle(order)
        st.session_state["fc"] = {"lesson": lesson_id, "order": order, "i": 0, "show": False, "known": 0, "requeued": []}

    st.button("▶️ Start lesson", type="primary", on_click=start_lesson)

    def fc_show():
        st.session_state.fc["show"] = True

    def fc_next(known: bool):
        fc = st.session_state.fc
        d = st.session_state.data
        w = LESSON_BY_ID[fc["lesson"]]["words"][fc["order"][fc["i"]]]
        if known:
            fc["known"] += 1
            if add_learned(d, d["profile"]["learning"], w["id"]):
                d["xp"] += 5
                day = now_date(d["profile"]["tz"]).isoformat()
                day_rec(d, day)["words"] += 1
                save_data(st.session_state.user, d)
        else:
            idx = fc["order"][fc["i"]]
            if idx not in fc["requeued"]:
                fc["requeued"].append(idx)
                fc["order"].append(idx)
        fc["i"] += 1
        fc["show"] = False

    fc = st.session_state.get("fc")
    if fc and fc["lesson"] == lesson_id:
        total = len(fc["order"])
        if fc["i"] >= total:
            if lesson_id not in data["done"].setdefault(target, []):
                data["done"][target].append(lesson_id)
                data["xp"] += 20
                save_data(user, data)
                st.balloons()
            st.success(f"🎉 Lesson complete! You knew {fc['known']} word(s). +20 XP for finishing a new lesson.")
            st.button("🔁 Do this lesson again", on_click=start_lesson)
        else:
            w = lesson["words"][fc["order"][fc["i"]]]
            st.progress(fc["i"] / total, text=f"Card {fc['i'] + 1} of {total}")
            meaning = word_label(w, native, True) if fc["show"] else ""
            word_card(w[target][0], w[target][1], meaning)
            b1, b2 = st.columns(2)
            b1.button("👀 Show meaning", on_click=fc_show, disabled=fc["show"])
            listen = b2.button("🔊 Listen", key="fc_listen")
            b3, b4 = st.columns(2)
            b3.button("✅ I know it", type="primary", on_click=fc_next, args=(True,))
            b4.button("🔁 Again", on_click=fc_next, args=(False,))
            if listen:
                play_audio(w[target][0], target)

    with st.expander("📋 See all words in this lesson"):
        rows = [
            {native: word_label(w, native), target: w[target][0], "Pronunciation": w[target][1]}
            for w in lesson["words"]
        ]
        st.dataframe(pd.DataFrame(rows), hide_index=True)

# ---------------- Practice ----------------
with tab_prac:
    st.subheader("Daily practice")
    st.progress(min(rec_today["questions"] / daily_goal, 1.0), text=f"{rec_today['questions']} / {daily_goal} questions today")

    topic = st.selectbox(
        "Practice topic",
        ["all"] + [l["id"] for l in LESSONS],
        format_func=lambda x: "🌟 All topics" if x == "all" else f"{LESSON_BY_ID[x]['icon']} {LESSON_BY_ID[x]['title']}",
    )
    pool = ALL_WORDS if topic == "all" else LESSON_BY_ID[topic]["words"]

    def make_question():
        word = random.choice(pool)
        qtype = random.choice(["to_native", "to_target"])

        def lab(w):
            return word_label(w, native) if qtype == "to_native" else word_label(w, target, True)

        options, seen = [word], {lab(word)}
        others = [w for w in pool if w["id"] != word["id"]]
        random.shuffle(others)
        for w in others:
            if lab(w) not in seen:
                options.append(w)
                seen.add(lab(w))
            if len(options) == 4:
                break
        random.shuffle(options)
        if qtype == "to_native":
            instruction = f"What does this {target} word mean?"
            main, sub = word[target]
        else:
            instruction = f"How do you say this in {target}?"
            main, sub = word_label(word, native), ""
        return {
            "id": uuid.uuid4().hex[:8], "topic": topic, "native": native, "target": target,
            "instruction": instruction, "main": main, "sub": sub, "answer": word["id"], "chosen": None,
            "options": [{"id": w["id"], "label": lab(w)} for w in options],
        }

    q = st.session_state.get("q")
    if not q or q["topic"] != topic or q["native"] != native or q["target"] != target:
        q = make_question()
        st.session_state["q"] = q

    def handle_answer(opt_index: int):
        cur = st.session_state.q
        if cur["chosen"] is not None:
            return
        cur["chosen"] = opt_index
        d = st.session_state.data
        rec = day_rec(d, now_date(d["profile"]["tz"]).isoformat())
        rec["questions"] += 1
        if cur["options"][opt_index]["id"] == cur["answer"]:
            rec["correct"] += 1
            d["xp"] += 10
            add_learned(d, cur["target"], cur["answer"])
        if rec["questions"] == d["profile"]["daily_goal"]:
            st.session_state["balloons"] = True
        save_data(st.session_state.user, d)

    def next_question():
        st.session_state.pop("q", None)

    st.markdown(f"**{q['instruction']}**")
    word_card(q["main"], q["sub"])

    cols = st.columns(2)
    for i, opt in enumerate(q["options"]):
        col = cols[i % 2]
        if q["chosen"] is None:
            col.button(opt["label"], key=f"opt_{q['id']}_{i}", on_click=handle_answer, args=(i,))
        else:
            mark = "✅" if opt["id"] == q["answer"] else ("❌" if i == q["chosen"] else "▫️")
            col.button(f"{mark} {opt['label']}", key=f"opt_{q['id']}_{i}", disabled=True)

    if q["chosen"] is not None:
        correct_word = WORDS_BY_ID[q["answer"]]
        if q["options"][q["chosen"]]["id"] == q["answer"]:
            st.success("🎉 Correct! +10 XP")
        else:
            st.error(
                f"Not quite. The answer is: {correct_word[target][0]} ({correct_word[target][1]}) = "
                f"{word_label(correct_word, native)}"
            )
        lc, nc = st.columns(2)
        hear = lc.button("🔊 Hear it", key=f"hear_{q['id']}")
        nc.button("Next ➡️", type="primary", on_click=next_question, key=f"next_{q['id']}")
        if hear:
            play_audio(correct_word[target][0], target)

# ---------------- Me: settings + backup ----------------
with tab_me:
    st.subheader(f"Hello, {user} 👋")
    st.markdown("### My learning")
    updated = profile_form(profile, "Save changes", "profile_form")
    if updated:
        data["profile"] = updated
        save_data(user, data)
        reset_session_learning_state()
        st.session_state["flash"] = "Settings saved."
        st.rerun()

    st.markdown("### 💾 Backup")
    st.caption(
        "Your progress is saved automatically. On free hosting the storage can be wiped when the app restarts, "
        "so please download a backup from time to time."
    )
    st.download_button(
        "⬇️ Download my progress",
        data=json.dumps(data, ensure_ascii=False, indent=2),
        file_name=f"linguabuddy_{user}.json",
        mime="application/json",
    )
    uploaded = st.file_uploader("Restore from a backup file", type="json")
    if uploaded is not None and st.button("♻️ Restore this backup"):
        try:
            restored = normalize(json.loads(uploaded.getvalue().decode("utf-8")))
            st.session_state.data = restored
            save_data(user, restored)
            reset_session_learning_state()
            st.session_state["flash"] = "Backup restored."
            st.rerun()
        except Exception:
            st.error("That file could not be read.")

    st.markdown("### Account")
    if st.button("🔄 Switch profile"):
        for k in list(st.session_state.keys()):
            if k != "flash":
                del st.session_state[k]
        st.rerun()
    confirm = st.checkbox("I want to permanently delete all my progress")
    if st.button("🗑️ Delete my data", disabled=not confirm):
        try:
            data_path(user).unlink(missing_ok=True)
        except OSError:
            pass
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()

st.divider()
st.caption(
    "Translations and AI answers are made by AI and may contain mistakes. "
    "Pronunciations are simple guides. Use them together with a teacher or native speaker."
)
