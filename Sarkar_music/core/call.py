# -----------------------------------------------
# 🔸 Sarkar_music Project
# 🔹 Developed & Maintained by: Sarkar (https://github.com/Simple-Boy-1k)
# 📅 Copyright © 2026 – All Rights Reserved
# -----------------------------------------------

import asyncio
import os
import random
import re
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from typing import Union

import aiohttp
from pyrogram import Client
from pyrogram.types import InlineKeyboardMarkup
from pytgcalls import PyTgCalls, StreamType
from pytgcalls.exceptions import (
    AlreadyJoinedError,
    NoActiveGroupCall,
    TelegramServerError,
)
from pytgcalls.types import Update
from pytgcalls.types.input_stream import AudioPiped, AudioVideoPiped
from pytgcalls.types.input_stream.quality import HighQualityAudio, MediumQualityVideo
from pytgcalls.types.stream import StreamAudioEnded
from youtubesearchpython.__future__ import VideosSearch

import config
from Sarkar_music import LOGGER, YouTube, app
from Sarkar_music.core.mongo import mongodb
from Sarkar_music.misc import db
from Sarkar_music.utils.database import (
    add_active_chat,
    add_active_video_chat,
    get_lang,
    get_loop,
    group_assistant,
    is_active_chat,
    is_autoend,
    music_on,
    remove_active_chat,
    remove_active_video_chat,
    set_loop,
)
from Sarkar_music.utils.exceptions import AssistantErr
from Sarkar_music.utils.formatters import (
    check_duration,
    seconds_to_min,
    speed_converter,
    time_to_seconds,
)
from Sarkar_music.utils.inline.play import set_autoplay_cache, stream_markup
from Sarkar_music.utils.stream.autoclear import auto_clean
from Sarkar_music.utils.thumbnails import gen_thumb
from strings import get_string

autoend = {}
counter = {}

autoplay_history = {}
autoplay_title_history = {}
autoplay_history_loaded = set()
autoplay_buffer = {}
autoplay_vibe = {}
autoplay_generated_vids = {}
autoplay_used_queries = {}
autoplay_busy = set()

autoplay_history_db = mongodb.autoplay_history
audio_cache_db = mongodb.audio_cache
bot_settings_db = mongodb.bot_settings

_CACHE_CHANNEL_ID = None
_CACHE_LOADED = False
_UPLOADING_VIDS = set()


def is_autoplay_busy(chat_id: int) -> bool:
    return int(chat_id) in autoplay_busy


async def get_cache_channel():
    global _CACHE_CHANNEL_ID, _CACHE_LOADED
    if not _CACHE_LOADED:
        _CACHE_LOADED = True
        try:
            doc = await bot_settings_db.find_one({"_id": "cache_channel"})
            if doc and doc.get("channel_id"):
                _CACHE_CHANNEL_ID = int(doc["channel_id"])
        except Exception as e:
            LOGGER(__name__).warning(f"Cache channel load error: {e}")
        if not _CACHE_CHANNEL_ID:
            env_val = getattr(config, "CACHE_CHANNEL_ID", None) or os.getenv(
                "CACHE_CHANNEL_ID"
            )
            if env_val:
                try:
                    _CACHE_CHANNEL_ID = int(str(env_val).strip())
                except Exception:
                    pass
    return _CACHE_CHANNEL_ID


async def set_cache_channel(channel_id):
    global _CACHE_CHANNEL_ID, _CACHE_LOADED
    _CACHE_LOADED = True
    if channel_id is None:
        _CACHE_CHANNEL_ID = None
        await bot_settings_db.delete_one({"_id": "cache_channel"})
    else:
        _CACHE_CHANNEL_ID = int(channel_id)
        await bot_settings_db.update_one(
            {"_id": "cache_channel"},
            {"$set": {"channel_id": _CACHE_CHANNEL_ID}},
            upsert=True,
        )


async def get_cached_count() -> int:
    try:
        return await audio_cache_db.count_documents({})
    except Exception:
        return 0


async def _cache_download(videoid: str, video: bool = False):
    if not videoid or str(videoid) in ("telegram", "soundcloud"):
        return None
    try:
        doc = await audio_cache_db.find_one(
            {"vidid": str(videoid), "is_video": bool(video)}
        )
        if not doc or not doc.get("file_id"):
            return None
        os.makedirs("downloads", exist_ok=True)
        ext = "mp4" if video else "webm"
        out_path = os.path.join("downloads", f"tgcache_{videoid}.{ext}")
        if os.path.isfile(out_path) and os.path.getsize(out_path) > 10_000:
            return out_path
        downloaded = await app.download_media(doc["file_id"], file_name=out_path)
        if downloaded and os.path.isfile(downloaded) and os.path.getsize(downloaded) > 10_000:
            return downloaded
    except Exception as e:
        LOGGER(__name__).warning(f"Telegram cache download failed for {videoid}: {e}")
    return None


async def _cache_upload_bg(
    videoid: str, file_path: str, title: str = "", dur: str = "", video: bool = False
):
    if not videoid or not file_path or not isinstance(file_path, str):
        return
    if not os.path.isfile(file_path):
        return
    key = (str(videoid), bool(video))
    if key in _UPLOADING_VIDS:
        return
    channel_id = await get_cache_channel()
    if not channel_id:
        return
    _UPLOADING_VIDS.add(key)
    try:
        exists = await audio_cache_db.find_one(
            {"vidid": str(videoid), "is_video": bool(video)}
        )
        if exists:
            return
        cap = f"{videoid} | {str(title)[:80]}"
        if video:
            msg = await app.send_video(
                chat_id=channel_id,
                video=file_path,
                caption=cap,
            )
            media = msg.video or msg.document
        else:
            msg = await app.send_audio(
                chat_id=channel_id,
                audio=file_path,
                title=str(title)[:60] or str(videoid),
                caption=cap,
            )
            media = msg.audio or msg.document
        if media and media.file_id:
            await audio_cache_db.update_one(
                {"vidid": str(videoid), "is_video": bool(video)},
                {
                    "$set": {
                        "file_id": media.file_id,
                        "msg_id": msg.id,
                        "title": str(title)[:120],
                        "dur": str(dur),
                    }
                },
                upsert=True,
            )
    except Exception as e:
        LOGGER(__name__).warning(f"Telegram cache upload failed for {videoid}: {e}")
    finally:
        _UPLOADING_VIDS.discard(key)


_STOP_WORDS = {
    "official", "video", "audio", "lyrics", "lyrical", "full", "song",
    "songs", "hd", "4k", "status", "slowed", "reverb", "lofi", "remix",
    "cover", "ft", "feat", "music", "new", "latest", "hindi", "punjabi",
    "bhojpuri", "bollywood", "track", "ringtone", "whatsapp", "version",
    "tseries", "series", "sony", "zee", "saregama", "tips", "yrf", "by",
    "from", "wave", "worldwide", "records", "superhit", "hit", "hits",
    "2024", "2025", "2026", "trending", "viral", "movie", "film", "ost",
}

_BAD_KEYWORDS = (
    "jukebox", "nonstop", "non stop", "1 hour", "2 hour", "3 hour",
    "compilation", "podcast", "interview", "trailer", "teaser", "reaction",
    "behind the scenes", "making of", "shorts", "ringtone", "whatsapp status",
    "mashup", "karaoke", "instrumental", "8d audio", "chipmunk", "unplugged cover",
    "live performance", "concert", "scene", "dialogue", "full movie",
    "slowed", "reverb", "dj remix", "dj song", "top 10", "top 20",
    "top 50", "all songs", "back to back", "status video", "reel",
    "piano cover", "guitar cover", "flute cover", "female cover",
    "male cover", "acoustic cover", "lofi flip", "bgm", "review",
    "roast", "vlog", "episode", "news", "prank", "comedy", "tutorial",
)

_OFFICIAL_CHANNELS = (
    "t-series", "sony music", "zee music", "yrf", "saregama", "tips",
    "desi music factory", "play dmf", "warner music", "universal music",
    "vyrl", "speed records", "white hill", "desi melodies", "coke studio",
    "eros now", "junglee music", "times music", "panorama music",
    "wave music", "hamar bhojpuri", "hum bhojpuri", "worldwide records",
    "team films", "aadishakti", "maa amma", "global music junction",
    "khesari music", "pawan singh", "drj records", "sur sangam",
    "venus", "geet mp3", "jass records", "humble music", "rehaan records",
    "arijit singh", "anuv jain", "karan aujla", "ap dhillon", "diljit dosanjh",
    "shubh", "sidhu moose", "king", "jubin nautiyal", "vishal mishra",
    "darshan raval", "atif aslam", "shreya ghoshal", "b praak", "shemaroo",
    "ultra bollywood", "vevo", "bhakti sagar", "shemaroo bhakti",
)

_MOOD_MARKERS = {
    "bhojpuri": (
        "bhojpuri", "baujpuri", "pawan singh", "khesari", "nirahua", "dinesh lal",
        "ritesh pandey", "pramod premi", "arvind akela", "kallu", "samar singh",
        "neelkamal", "shilpi raj", "akshara singh", "amrapali", "antara singh",
        "gunjan singh", "ankush raja", "manoj tiwari", "ravi kishan", "tuntun yadav",
        "shivani singh", "golu gold", "awdhesh premi", "kajal raghwani",
        "wave music", "hamar bhojpuri", "hum bhojpuri", "worldwide records bhojpuri",
        "team films bhojpuri", "aadishakti", "global music junction",
        "khesari music", "lollipop lagelu", "pudina", "raja ji", "kamariya",
        "lahanga", "lehenga", "choliya", "bhatar", "piyawa", "saiyan", "saiya",
        "balamua", "devru", "nathuniya", "chhalakata", "raate diya", "saj ke sawar ke",
        "laal ghaghra", "aara ke", "babuan", "jila top", "marad", "palang",
        "bhojpuriya", "othalali", "sadiya", "sorry sorry", "भोजपुरी", "खेसारी",
        "पवन सिंह", "शिल्पी राज", "निरहुआ", "नीलकमल",
    ),
    "punjabi": (
        "punjabi", "panjabi", "karan aujla", "sidhu moose", "moosewala", "moose wala",
        "diljit dosanjh", "ap dhillon", "shubh", "gurinder gill", "guru randhawa",
        "harrdy sandhu", "jass manak", "ammy virk", "parmish verma", "mankirt aulakh",
        "arjan dhillon", "prem dhillon", "cheema y", "navaan sandhu", "talwiinder",
        "babbu maan", "garry sandhu", "gippy grewal", "jazzy b", "tarsem jassar",
        "satinder sartaaj", "sharry mann", "gurnam bhullar", "nimrat khaira",
        "sunanda sharma", "speed records", "white hill music", "geet mp3",
        "jass records", "humble music", "brown munde", "tauba tauba", "softly",
        "excuses", "still rollin", "winning speech", "52 bars", "295", "jatt",
        "jatti", "gabru", "mutiyaar", "pendu", "patiala", "laung laachi", "daku",
    ),
    "bhakti": (
        "bhajan", "aarti", "chalisa", "mantra", "stotra", "tandav", "bhakti",
        "devotional", "hanuman", "mahadev", "shiv", "shiva", "bholenath", "krishna",
        "radha", "shyam", "khatu", "ram siya", "jai shri ram", "mata rani",
        "durga", "ganesh", "ganpati", "saraswati", "lakshmi", "sai baba",
        "har har shambhu", "namo namo", "deva shree ganesha", "भजन", "आरती",
        "चालीसा", "महादेव", "हनुमान", "कृष्णा", "भक्ति",
    ),
    "sad": (
        "sad", "breakup", "bewafa", "judai", "dard", "heartbreak", "rona", "aansu",
        "tanhai", "alvida", "channa mereya", "hamari adhuri", "bekhayali",
        "tum hi aana", "phir bhi tumko", "agar tum saath ho", "tujhe bhula diya",
        "humnava", "mann bharryaa", "pachtaoge", "filhall", "kabira", "khairiyat",
        "kal ho naa ho", "abhi mujh mein", "ae dil hai mushkil", "bedardeya",
        "o bedardeya", "tu jaane na", "main dhoondne ko", "raanjhan", "bewafai",
        "dhoka", "broken", "lonely", "dil tod",
    ),
    "party": (
        "party", "dance", "club", "item", "kala chashma", "badtameez dil",
        "aaj ki raat", "aayi nai", "kar gayi chull", "nashe si chadh",
        "london thumakda", "ghungroo", "dilbar", "o saki saki", "kamariya",
        "morni banke", "chogada", "sauda khara", "gallan goodiyaan", "balam pichkari",
        "hookah bar", "lungi dance", "saturday saturday", "abhi toh party",
        "dj waley babu", "garmi", "muqabla", "nachde ne saare",
    ),
    "lofi": (
        "lofi", "lo-fi", "chill", "indie", "acoustic", "anuv jain", "mitraz",
        "aditya rikhari", "faheem abdullah", "prateek kuhad", "zaeden",
        "when chai met toast", "local train", "husn", "jo tum mere ho", "baarishein",
        "alag aasmaan", "kasoor", "paro", "ishq", "tu hai kahan", "finding her",
        "co2", "gul", "akhiyaan gulaab", "raanjhanaa", "kun faya kun",
    ),
    "rap": (
        "rap", "hip hop", "hip-hop", "divine", "raftaar", "kr$na", "krsna",
        "emiway", "mc stan", "seedhe maut", "karma", "badshah", "honey singh",
        "yo yo", "bohemia", "king", "ikku", "ikka", "dino james", "bella",
        "paradox", "hanumankind", "big dawgs", "millionaire", "blue eyes",
        "brown rang", "desi kalakaar", "dope shope",
    ),
    "old90s": (
        "90s", "80s", "70s", "old hindi", "evergreen", "retro", "classic",
        "kumar sanu", "udit narayan", "alka yagnik", "kishore kumar",
        "lata mangeshkar", "mohammed rafi", "asha bhosle", "abhijeet",
        "kavita krishnamurthy", "jagjit singh", "pankaj udhas", "mukesh",
        "sonu nigam 90s", "tip tip barsa", "chura ke dil", "pehla nasha",
        "tujhe dekha to", "ek ladki ko dekha", "baazigar", "aashiqui",
        "dilwale dulhania", "kuch kuch hota hai", "lag ja gale", "pal pal dil",
    ),
    "english": (
        "the weeknd", "ed sheeran", "justin bieber", "taylor swift", "billie eilish",
        "alan walker", "dua lipa", "ariana grande", "eminem", "drake", "post malone",
        "bruno mars", "coldplay", "imagine dragons", "maroon 5", "shawn mendes",
        "charlie puth", "selena gomez", "chainsmokers", "dj snake", "marshmello",
        "blinding lights", "starboy", "shape of you", "perfect", "faded", "believer",
        "night changes", "one direction", "die with a smile", "apt", "espresso",
    ),
    "romantic": (
        "romantic", "love", "ishq", "pyaar", "pyar", "mohabbat", "dil", "sanam",
        "kesariya", "apna bana le", "satranga", "pehle bhi main", "heeriye",
        "chaleya", "o maahi", "sajni", "tum hi ho", "raataan lambiyan",
        "ve kamleya", "phir aur kya chahiye", "tere vaaste", "kaise hua",
        "tera ban jaunga", "tujhe kitna chahne", "shayad", "hawayein",
        "zaalima", "gerua", "dil diyan gallan", "jeene laga hoon", "tera hone laga",
        "pehli nazar", "tum se hi", "pee loon", "samjhawan", "mast magan",
        "sanam re", "sahiba", "zara sa", "khuda jaane", "tujh mein rab",
    ),
}

_MOOD_SEARCH_QUERIES = {
    "bhojpuri": [
        "Pawan Singh superhit bhojpuri official song",
        "Khesari Lal Yadav superhit bhojpuri official song",
        "Neelkamal Singh Shilpi Raj superhit bhojpuri song",
        "Ritesh Pandey superhit bhojpuri official song",
        "Wave Music T-Series Hamar Bhojpuri hit songs",
    ],
    "punjabi": [
        "Karan Aujla top hit punjabi official song",
        "Diljit Dosanjh popular punjabi official song",
        "AP Dhillon Shubh hit punjabi official song",
        "Sidhu Moose Wala hit punjabi official song",
        "Speed Records trending punjabi official songs",
    ],
    "bhakti": [
        "most popular hindi bhajan devotional official song",
        "T-Series Bhakti Sagar hit shiv hanuman krishna bhajan",
        "popular mahadev krishna bhakti song official",
    ],
    "sad": [
        "Arijit Singh sad bollywood hit songs official",
        "most popular hindi heartbreak sad songs official",
        "Vishal Mishra Jubin Nautiyal B Praak sad songs official",
        "T-Series Sony Music sad romantic hindi songs",
    ],
    "party": [
        "most popular bollywood party dance hit songs official",
        "T-Series bollywood dance club hit songs official",
        "trending bollywood party songs official",
    ],
    "lofi": [
        "Anuv Jain Mitraz Aditya Rikhari indie hindi songs official",
        "popular indian indie chill romantic songs official",
        "Faheem Abdullah Prateek Kuhad AUR hindi songs official",
    ],
    "rap": [
        "Yo Yo Honey Singh Badshah hit songs official",
        "Divine Raftaar KR$NA Emiway indian hip hop official",
        "King Seedhe Maut desi rap hit songs official",
    ],
    "old90s": [
        "90s bollywood superhit romantic songs Kumar Sanu Udit Narayan official",
        "evergreen 90s hindi love songs Alka Yagnik Tips Official",
        "classic Kishore Kumar Lata Mangeshkar evergreen hindi songs official",
    ],
    "english": [
        "most popular english pop hit songs official music video",
        "The Weeknd Ed Sheeran Justin Bieber Alan Walker hit songs",
        "top trending english songs official video",
    ],
    "romantic": [
        "Arijit Singh most popular romantic bollywood songs official",
        "T-Series most popular hindi romantic love songs official",
        "Atif Aslam KK Pritam romantic bollywood hit songs official",
        "Vishal Mishra Jubin Nautiyal romantic hindi songs official",
        "Sony Music Zee Music popular bollywood romantic songs",
    ],
}


def _match_mood_text(text: str):
    raw = str(text or "")
    low = raw.lower()
    # Priority order: distinct languages/genres first, then Bollywood moods
    if re.search(r"[\u0A00-\u0A7F]", raw):
        return "punjabi"
    for mood in (
        "bhojpuri",
        "punjabi",
        "bhakti",
        "rap",
        "old90s",
        "lofi",
        "sad",
        "party",
        "english",
        "romantic",
    ):
        if any(m in low for m in _MOOD_MARKERS[mood]):
            return mood
    return None


async def _detect_mood_smart(title: str, vidid: str = "") -> str:
    direct = _match_mood_text(title)
    if direct:
        return direct

    if vidid and len(str(vidid)) == 11:
        try:
            search = VideosSearch(f"https://www.youtube.com/watch?v={vidid}", limit=1)
            res = (await search.next()).get("result") or []
            if res:
                item = res[0]
                full_title = item.get("title") or ""
                channel = (item.get("channel") or {}).get("name") or ""
                desc = " ".join(
                    s.get("text", "") for s in (item.get("descriptionSnippet") or [])
                )
                detected = _match_mood_text(f"{full_title} {channel} {desc}")
                if detected:
                    return detected
        except Exception as e:
            LOGGER(__name__).warning(f"Smart mood lookup error: {e}")

    return "romantic"


def _clean_text(text: str) -> str:
    text = re.sub(r"[\(\[\{].*?[\)\]\}]", " ", str(text).lower())
    words = re.findall(r"\w+", text)
    filtered = [w for w in words if w not in _STOP_WORDS and len(w) > 1]
    return " ".join(filtered) if filtered else " ".join(words)


def _primary_segment(title: str) -> str:
    parts = re.split(r"\s*[\|\-\–\—\:/•]+\s*", str(title))
    for part in parts:
        cleaned = _clean_text(part)
        if len(cleaned) >= 3:
            return cleaned
    return _clean_text(title)


def _is_same_song(title_a: str, title_b: str) -> bool:
    full_a = _clean_text(title_a)
    full_b = _clean_text(title_b)
    if not full_a or not full_b:
        return False

    seg_a = _primary_segment(title_a)
    seg_b = _primary_segment(title_b)

    if seg_a and seg_b:
        if seg_a == seg_b:
            return True
        if len(seg_a) >= 4 and (seg_a in full_b or seg_a in seg_b):
            return True
        if len(seg_b) >= 4 and (seg_b in full_a or seg_b in seg_a):
            return True
        if SequenceMatcher(None, seg_a, seg_b).ratio() >= 0.64:
            return True

    if SequenceMatcher(None, full_a, full_b).ratio() >= 0.60:
        return True

    set_a = set(full_a.split())
    set_b = set(full_b.split())
    common = set_a & set_b
    if len(common) >= 2 and (len(common) / min(len(set_a), len(set_b))) >= 0.55:
        return True

    return False


async def _load_history_db(chat_id: int):
    if chat_id in autoplay_history_loaded:
        return
    autoplay_history_loaded.add(chat_id)
    try:
        doc = await autoplay_history_db.find_one({"chat_id": chat_id})
        if doc:
            vid_hist = autoplay_history.setdefault(chat_id, [])
            for v in doc.get("vidids", []):
                if v and v not in vid_hist:
                    vid_hist.append(v)
            autoplay_history[chat_id] = vid_hist[-200:]

            title_hist = autoplay_title_history.setdefault(chat_id, [])
            for t in doc.get("titles", []):
                if t and t not in title_hist:
                    title_hist.append(t)
            autoplay_title_history[chat_id] = title_hist[-200:]
    except Exception as e:
        LOGGER(__name__).warning(f"Autoplay history load error: {e}")


async def _save_history_db(chat_id: int):
    try:
        await autoplay_history_db.update_one(
            {"chat_id": chat_id},
            {
                "$set": {
                    "vidids": autoplay_history.get(chat_id, [])[-200:],
                    "titles": autoplay_title_history.get(chat_id, [])[-200:],
                }
            },
            upsert=True,
        )
    except Exception as e:
        LOGGER(__name__).warning(f"Autoplay history save error: {e}")


def _record_history(chat_id: int, vidid: str, title: str):
    changed = False
    vid_hist = autoplay_history.setdefault(chat_id, [])
    if vidid and vidid not in vid_hist:
        vid_hist.append(vidid)
        changed = True
    if len(vid_hist) > 200:
        autoplay_history[chat_id] = vid_hist[-200:]

    title_hist = autoplay_title_history.setdefault(chat_id, [])
    if title and title not in title_hist:
        title_hist.append(title)
        changed = True
    if len(title_hist) > 200:
        autoplay_title_history[chat_id] = title_hist[-200:]

    if changed:
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(_save_history_db(chat_id))
        except RuntimeError:
            pass


async def _is_autoplay_enabled(chat_id: int, original_chat_id: int = None) -> bool:
    try:
        data = await mongodb.autoplay.find_one({"chat_id": chat_id})
        if data and data.get("enabled", False):
            set_autoplay_cache(chat_id, True)
            return True
        if original_chat_id and original_chat_id != chat_id:
            data2 = await mongodb.autoplay.find_one({"chat_id": original_chat_id})
            if data2 and data2.get("enabled", False):
                set_autoplay_cache(chat_id, True)
                set_autoplay_cache(original_chat_id, True)
                return True
        set_autoplay_cache(chat_id, False)
        return False
    except Exception as e:
        LOGGER(__name__).warning(f"Autoplay DB check error: {e}")
        return False


async def _safe_gen_thumb(videoid: str) -> str:
    try:
        img = await gen_thumb(videoid)
        if img and (
            (isinstance(img, str) and img.startswith("http"))
            or (isinstance(img, str) and os.path.exists(img))
        ):
            return img
    except Exception as e:
        LOGGER(__name__).warning(f"gen_thumb failed for {videoid}: {e}")
    return f"https://i.ytimg.com/vi/{videoid}/hqdefault.jpg"


def _extract_yt_text(obj) -> str:
    if not isinstance(obj, dict):
        return ""
    if obj.get("simpleText"):
        return str(obj["simpleText"])
    return "".join(str(r.get("text", "")) for r in (obj.get("runs") or []))


def _extract_mix_tracks(data: dict):
    found = []
    seen = set()

    def _add(vid, title, dur, channel):
        if vid and len(str(vid)) == 11 and title and vid not in seen:
            seen.add(vid)
            found.append((str(vid), str(title).strip(), str(dur).strip(), str(channel).strip()))

    def _walk(obj):
        if isinstance(obj, dict):
            if "playlistPanelVideoRenderer" in obj:
                r = obj["playlistPanelVideoRenderer"]
                _add(
                    r.get("videoId"),
                    _extract_yt_text(r.get("title")),
                    _extract_yt_text(r.get("lengthText")),
                    _extract_yt_text(r.get("shortBylineText") or r.get("longBylineText")),
                )
            elif "compactVideoRenderer" in obj:
                r = obj["compactVideoRenderer"]
                _add(
                    r.get("videoId"),
                    _extract_yt_text(r.get("title")),
                    _extract_yt_text(r.get("lengthText")),
                    _extract_yt_text(r.get("shortBylineText") or r.get("longBylineText")),
                )
            elif "lockupViewModel" in obj:
                lv = obj["lockupViewModel"]
                if lv.get("contentType") == "LOCKUP_CONTENT_TYPE_VIDEO":
                    vid = lv.get("contentId")
                    meta = lv.get("metadata", {}).get("lockupMetadataViewModel", {})
                    title = meta.get("title", {}).get("content", "")
                    dur = ""
                    overlays = (
                        lv.get("contentImage", {})
                        .get("thumbnailViewModel", {})
                        .get("overlays", [])
                    )
                    for ov in overlays:
                        badges = ov.get("thumbnailOverlayBadgeViewModel", {}).get(
                            "thumbnailBadges", []
                        )
                        for b in badges:
                            txt = b.get("thumbnailBadgeViewModel", {}).get("text", "")
                            if re.match(r"^\d{1,2}:\d{2}(:\d{2})?$", txt.strip()):
                                dur = txt.strip()
                                break
                    _add(vid, title, dur, "")
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    _walk(data)
    return found


async def _fetch_youtube_radio_mix(vidid: str):
    """FREE YouTube Mix Radio (RD + videoId) — returns 20-25 exact same-mood hit songs in 1 call."""
    if not vidid or len(str(vidid)) != 11:
        return []
    url = "https://www.youtube.com/youtubei/v1/next"
    payload = {
        "videoId": str(vidid),
        "playlistId": f"RD{vidid}",
        "context": {
            "client": {
                "clientName": "WEB",
                "clientVersion": "2.20260101.00.00",
                "hl": "en",
                "gl": "IN",
            }
        },
    }
    headers = {
        "Content-Type": "application/json",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/128.0.0.0 Safari/537.36"
        ),
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                url,
                json=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
                return _extract_mix_tracks(data)
    except Exception as e:
        LOGGER(__name__).warning(f"YouTube Radio Mix fetch error: {e}")
        return []


def _filter_candidates(raw_items, vid_hist, title_hist, queued_vids, mood: str):
    official = []
    regular = []
    seen_vids = set()
    seen_titles = []

    for vid, title, dur, channel in raw_items:
        if not vid or not title or vid in vid_hist or vid in queued_vids or vid in seen_vids:
            continue
        low_title = title.lower()
        if any(bad in low_title for bad in _BAD_KEYWORDS):
            continue
        if any(_is_same_song(title, old) for old in title_hist):
            continue
        if any(_is_same_song(title, prev) for prev in seen_titles):
            continue

        sec = 0
        if dur:
            try:
                sec = int(time_to_seconds(dur))
            except Exception:
                continue
            if sec < 110 or sec > 450:
                continue
        else:
            dur = "3:30"
            sec = 210

        # Protect language-locked moods from drifting into random songs
        ch_low = channel.lower()
        combined = f"{low_title} {ch_low}"
        if mood == "bhojpuri" and not any(m in combined for m in _MOOD_MARKERS["bhojpuri"]):
            continue
        if mood == "bhakti" and not any(m in combined for m in _MOOD_MARKERS["bhakti"]):
            continue

        seen_vids.add(vid)
        seen_titles.append(title)
        is_official = any(lbl in ch_low for lbl in _OFFICIAL_CHANNELS)
        if is_official:
            official.append((vid, title, dur, sec))
        else:
            regular.append((vid, title, dur, sec))

    random.shuffle(official)
    random.shuffle(regular)
    return official + regular


async def _refill_autoplay_buffer(
    chat_id: int, last_vidid: str, mood: str, strict_history: bool = True
):
    vid_hist = (
        set(autoplay_history.get(chat_id, []))
        if strict_history
        else set(autoplay_history.get(chat_id, [])[-20:])
    )
    title_hist = (
        list(autoplay_title_history.get(chat_id, []))
        if strict_history
        else list(autoplay_title_history.get(chat_id, [])[-20:])
    )
    queued_vids = {
        x.get("vidid") for x in (db.get(chat_id) or []) if isinstance(x, dict)
    }

    candidates = []

    # 1. Primary (FREE): YouTube Radio Mix for exact mood/vibe of user's song
    if last_vidid and len(str(last_vidid)) == 11:
        mix_items = await _fetch_youtube_radio_mix(last_vidid)
        candidates = _filter_candidates(mix_items, vid_hist, title_hist, queued_vids, mood)

    # 2. Secondary (1 single search call -> fills 15-20 songs into buffer)
    if len(candidates) < 4:
        mood_queries = _MOOD_SEARCH_QUERIES.get(mood, _MOOD_SEARCH_QUERIES["romantic"])
        used_q = autoplay_used_queries.setdefault((chat_id, mood), set())
        avail_q = [q for q in mood_queries if q not in used_q]
        if not avail_q:
            used_q.clear()
            avail_q = list(mood_queries)
        chosen_q = random.choice(avail_q)
        used_q.add(chosen_q)

        try:
            search = VideosSearch(chosen_q, limit=22)
            results = (await search.next()).get("result") or []
            raw_search = []
            for item in results:
                vid = item.get("id")
                title = item.get("title")
                dur = item.get("duration")
                ch = (item.get("channel") or {}).get("name") or ""
                if vid and title and dur:
                    raw_search.append((vid, title, dur, ch))
            extra = _filter_candidates(raw_search, vid_hist, title_hist, queued_vids, mood)
            existing_vids = {c[0] for c in candidates}
            for item in extra:
                if item[0] not in existing_vids:
                    candidates.append(item)
        except Exception as e:
            LOGGER(__name__).warning(f"Autoplay mood search error ({mood}): {e}")

    autoplay_buffer[chat_id] = candidates[:20]


async def _get_autoplay_track(
    chat_id: int, last_title: str, last_vidid: str, last_by: str = ""
):
    await _load_history_db(chat_id)
    _record_history(chat_id, last_vidid, last_title)

    gen_vids = autoplay_generated_vids.setdefault(chat_id, set())
    was_autoplay = (
        "ᴀᴜᴛᴏᴘʟᴀʏ" in str(last_by)
        or "autoplay" in str(last_by).lower()
        or (last_vidid and last_vidid in gen_vids)
    )

    if not was_autoplay:
        mood = await _detect_mood_smart(last_title, last_vidid)
        if autoplay_vibe.get(chat_id) != mood:
            autoplay_buffer[chat_id] = []
        autoplay_vibe[chat_id] = mood
    else:
        mood = autoplay_vibe.get(chat_id) or await _detect_mood_smart(
            last_title, last_vidid
        )
        autoplay_vibe[chat_id] = mood

    def _pop_valid_from_buffer(strict: bool):
        buf = autoplay_buffer.setdefault(chat_id, [])
        vid_hist = (
            autoplay_history.get(chat_id, [])
            if strict
            else autoplay_history.get(chat_id, [])[-20:]
        )
        title_hist = (
            autoplay_title_history.get(chat_id, [])
            if strict
            else autoplay_title_history.get(chat_id, [])[-20:]
        )
        queued_vids = {
            x.get("vidid") for x in (db.get(chat_id) or []) if isinstance(x, dict)
        }
        while buf:
            vid, title, dur, sec = buf.pop(0)
            if vid in vid_hist or vid in queued_vids:
                continue
            if any(_is_same_song(title, old) for old in title_hist):
                continue
            return (vid, title, dur, sec)
        return None

    # 1. Try instant memory buffer (0 API calls)
    picked = _pop_valid_from_buffer(strict=True)

    # 2. Refill buffer with strict 200-song history
    if not picked:
        await _refill_autoplay_buffer(chat_id, last_vidid, mood, strict_history=True)
        picked = _pop_valid_from_buffer(strict=True)

    # 3. Unlimited cycle fallback (keep last 20 so recent tracks never repeat)
    if not picked:
        autoplay_history[chat_id] = autoplay_history.get(chat_id, [])[-20:]
        autoplay_title_history[chat_id] = autoplay_title_history.get(chat_id, [])[-20:]
        await _refill_autoplay_buffer(chat_id, last_vidid, mood, strict_history=False)
        picked = _pop_valid_from_buffer(strict=False)

    if picked:
        vid, title, dur, sec = picked
        _record_history(chat_id, vid, title)
        await _save_history_db(chat_id)
        gen_vids.add(vid)
        return (vid, title, dur, sec)

    LOGGER(__name__).warning(f"No autoplay candidates found for chat: {chat_id} ({mood})")
    return None


async def _clear_(chat_id):
    db[chat_id] = []
    await remove_active_video_chat(chat_id)
    await remove_active_chat(chat_id)


class Call(PyTgCalls):
    def __init__(self):
        self.userbot1 = Client(
            name="SarkarAss1",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            session_string=str(config.STRING1),
        )
        self.one = PyTgCalls(
            self.userbot1,
            cache_duration=100,
        )
        self.userbot2 = Client(
            name="SarkarAss2",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            session_string=str(config.STRING2),
        )
        self.two = PyTgCalls(
            self.userbot2,
            cache_duration=100,
        )
        self.userbot3 = Client(
            name="SarkarAss3",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            session_string=str(config.STRING3),
        )
        self.three = PyTgCalls(
            self.userbot3,
            cache_duration=100,
        )
        self.userbot4 = Client(
            name="SarkarAss4",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            session_string=str(config.STRING4),
        )
        self.four = PyTgCalls(
            self.userbot4,
            cache_duration=100,
        )
        self.userbot5 = Client(
            name="SarkarAss5",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            session_string=str(config.STRING5),
        )
        self.five = PyTgCalls(
            self.userbot5,
            cache_duration=100,
        )

    async def register_manual_track(self, chat_id: int, vidid: str, title: str):
        await _load_history_db(chat_id)
        _record_history(chat_id, vidid, title)
        await _save_history_db(chat_id)
        mood = await _detect_mood_smart(title, vidid)
        autoplay_vibe[chat_id] = mood
        autoplay_buffer[chat_id] = []

    async def pause_stream(self, chat_id: int):
        assistant = await group_assistant(self, chat_id)
        await assistant.pause_stream(chat_id)

    async def resume_stream(self, chat_id: int):
        assistant = await group_assistant(self, chat_id)
        await assistant.resume_stream(chat_id)

    async def stop_stream(self, chat_id: int):
        autoplay_busy.discard(int(chat_id))
        autoplay_buffer.pop(chat_id, None)
        await _save_history_db(chat_id)
        assistant = await group_assistant(self, chat_id)
        try:
            await _clear_(chat_id)
            await assistant.leave_group_call(chat_id)
        except:
            pass

    async def stop_stream_force(self, chat_id: int):
        autoplay_busy.discard(int(chat_id))
        autoplay_buffer.pop(chat_id, None)
        await _save_history_db(chat_id)
        try:
            if config.STRING1:
                await self.one.leave_group_call(chat_id)
        except:
            pass
        try:
            if config.STRING2:
                await self.two.leave_group_call(chat_id)
        except:
            pass
        try:
            if config.STRING3:
                await self.three.leave_group_call(chat_id)
        except:
            pass
        try:
            if config.STRING4:
                await self.four.leave_group_call(chat_id)
        except:
            pass
        try:
            if config.STRING5:
                await self.five.leave_group_call(chat_id)
        except:
            pass
        try:
            await _clear_(chat_id)
        except:
            pass

    async def speedup_stream(self, chat_id: int, file_path, speed, playing):
        assistant = await group_assistant(self, chat_id)
        if str(speed) != str("1.0"):
            base = os.path.basename(file_path)
            chatdir = os.path.join(os.getcwd(), "playback", str(speed))
            if not os.path.isdir(chatdir):
                os.makedirs(chatdir)
            out = os.path.join(chatdir, base)
            if not os.path.isfile(out):
                if str(speed) == str("0.5"):
                    vs = 2.0
                if str(speed) == str("0.75"):
                    vs = 1.35
                if str(speed) == str("1.5"):
                    vs = 0.68
                if str(speed) == str("2.0"):
                    vs = 0.5
                proc = await asyncio.create_subprocess_shell(
                    cmd=(
                        "ffmpeg "
                        "-i "
                        f"{file_path} "
                        "-filter:v "
                        f"setpts={vs}*PTS "
                        "-filter:a "
                        f"atempo={speed} "
                        f"{out}"
                    ),
                    stdin=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                await proc.communicate()
            else:
                pass
        else:
            out = file_path
        dur = await asyncio.get_event_loop().run_in_executor(None, check_duration, out)
        dur = int(dur)
        played, con_seconds = speed_converter(playing[0]["played"], speed)
        duration = seconds_to_min(dur)
        stream = (
            AudioVideoPiped(
                out,
                audio_parameters=HighQualityAudio(),
                video_parameters=MediumQualityVideo(),
                additional_ffmpeg_parameters=f"-ss {played} -to {duration}",
            )
            if playing[0]["streamtype"] == "video"
            else AudioPiped(
                out,
                audio_parameters=HighQualityAudio(),
                additional_ffmpeg_parameters=f"-ss {played} -to {duration}",
            )
        )
        if str(db[chat_id][0]["file"]) == str(file_path):
            await assistant.change_stream(chat_id, stream)
        else:
            raise AssistantErr("Umm")
        if str(db[chat_id][0]["file"]) == str(file_path):
            exis = (playing[0]).get("old_dur")
            if not exis:
                db[chat_id][0]["old_dur"] = db[chat_id][0]["dur"]
                db[chat_id][0]["old_second"] = db[chat_id][0]["seconds"]
            db[chat_id][0]["played"] = con_seconds
            db[chat_id][0]["dur"] = duration
            db[chat_id][0]["seconds"] = dur
            db[chat_id][0]["speed_path"] = out
            db[chat_id][0]["speed"] = speed

    async def force_stop_stream(self, chat_id: int):
        autoplay_busy.discard(int(chat_id))
        assistant = await group_assistant(self, chat_id)
        try:
            check = db.get(chat_id)
            check.pop(0)
        except:
            pass
        await remove_active_video_chat(chat_id)
        await remove_active_chat(chat_id)
        try:
            await assistant.leave_group_call(chat_id)
        except:
            pass

    async def skip_stream(
        self,
        chat_id: int,
        link: str,
        video: Union[bool, str] = None,
        image: Union[bool, str] = None,
    ):
        assistant = await group_assistant(self, chat_id)
        if video:
            stream = AudioVideoPiped(
                link,
                audio_parameters=HighQualityAudio(),
                video_parameters=MediumQualityVideo(),
            )
        else:
            stream = AudioPiped(link, audio_parameters=HighQualityAudio())
        await assistant.change_stream(
            chat_id,
            stream,
        )

    async def seek_stream(self, chat_id, file_path, to_seek, duration, mode):
        assistant = await group_assistant(self, chat_id)
        stream = (
            AudioVideoPiped(
                file_path,
                audio_parameters=HighQualityAudio(),
                video_parameters=MediumQualityVideo(),
                additional_ffmpeg_parameters=f"-ss {to_seek} -to {duration}",
            )
            if mode == "video"
            else AudioPiped(
                file_path,
                audio_parameters=HighQualityAudio(),
                additional_ffmpeg_parameters=f"-ss {to_seek} -to {duration}",
            )
        )
        await assistant.change_stream(chat_id, stream)

    async def stream_call(self, link):
        assistant = await group_assistant(self, config.LOG_GROUP_ID)
        await assistant.join_group_call(
            config.LOG_GROUP_ID,
            AudioVideoPiped(link),
            stream_type=StreamType().pulse_stream,
        )
        await asyncio.sleep(0.2)
        await assistant.leave_group_call(config.LOG_GROUP_ID)

    async def join_call(
        self,
        chat_id: int,
        original_chat_id: int,
        link,
        video: Union[bool, str] = None,
        image: Union[bool, str] = None,
    ):
        assistant = await group_assistant(self, chat_id)
        language = await get_lang(chat_id)
        _ = get_string(language)
        if video:
            stream = AudioVideoPiped(
                link,
                audio_parameters=HighQualityAudio(),
                video_parameters=MediumQualityVideo(),
            )
        else:
            stream = AudioPiped(link, audio_parameters=HighQualityAudio())
        try:
            await assistant.join_group_call(
                chat_id,
                stream,
                stream_type=StreamType().pulse_stream,
            )
        except NoActiveGroupCall:
            raise AssistantErr(_["call_8"])
        except AlreadyJoinedError:
            raise AssistantErr(_["call_9"])
        except TelegramServerError:
            raise AssistantErr(_["call_10"])
        await add_active_chat(chat_id)
        await music_on(chat_id)
        await _is_autoplay_enabled(chat_id, original_chat_id)
        if video:
            await add_active_video_chat(chat_id)
        if await is_autoend():
            counter[chat_id] = {}
            users = len(await assistant.get_participants(chat_id))
            if users == 1:
                autoend[chat_id] = datetime.now() + timedelta(minutes=1)

    async def trigger_autoplay(
        self,
        chat_id: int,
        original_chat_id: int,
        popped: dict,
        _,
        reply_msg=None,
        client=None,
    ) -> bool:
        if int(chat_id) in autoplay_busy:
            return True

        autoplay_busy.add(int(chat_id))
        mystic = None
        try:
            streamtype = popped.get("streamtype", "audio")
            video = True if str(streamtype) == "video" else False
            last_title = popped.get("title", "")
            last_vidid = popped.get("vidid", "")
            last_by = popped.get("by", "")

            try:
                if reply_msg:
                    mystic = await reply_msg.reply_text(_["call_7"])
                else:
                    mystic = await app.send_message(original_chat_id, _["call_7"])
            except Exception:
                mystic = None

            for _attempt in range(5):
                if not await is_active_chat(chat_id):
                    break
                if not await _is_autoplay_enabled(chat_id, original_chat_id):
                    break

                next_track = await _get_autoplay_track(
                    chat_id, last_title, last_vidid, last_by
                )
                if not next_track:
                    await asyncio.sleep(1)
                    continue

                next_vid, next_title, next_dur, next_sec = next_track
                last_title = next_title
                last_vidid = next_vid
                last_by = "ᴀᴜᴛᴏᴘʟᴀʏ"

                # 1. Check Telegram Cache Channel first (0 YouTube API calls!)
                from_cache = False
                file_path = await _cache_download(next_vid, video=video)
                if file_path:
                    from_cache = True
                else:
                    try:
                        file_path, direct = await YouTube.download(
                            next_vid,
                            mystic,
                            videoid=True,
                            video=video,
                        )
                    except Exception as e:
                        LOGGER(__name__).warning(
                            f"Autoplay download retry ({_attempt + 1}/5) for {next_vid}: {e}"
                        )
                        continue

                if not file_path:
                    continue

                if not await is_active_chat(chat_id) or not await _is_autoplay_enabled(
                    chat_id, original_chat_id
                ):
                    break

                try:
                    if client is not None:
                        stream = (
                            AudioVideoPiped(
                                file_path,
                                audio_parameters=HighQualityAudio(),
                                video_parameters=MediumQualityVideo(),
                            )
                            if video
                            else AudioPiped(
                                file_path,
                                audio_parameters=HighQualityAudio(),
                            )
                        )
                        await client.change_stream(chat_id, stream)
                    else:
                        await self.skip_stream(chat_id, file_path, video=video)
                except Exception as e:
                    LOGGER(__name__).warning(
                        f"Autoplay stream retry ({_attempt + 1}/5) for {next_vid}: {e}"
                    )
                    continue

                # Save newly downloaded song to Telegram Cache Channel in background
                if not from_cache and os.path.isfile(str(file_path)):
                    asyncio.create_task(
                        _cache_upload_bg(next_vid, file_path, next_title, next_dur, video)
                    )

                entry = {
                    "title": next_title,
                    "dur": next_dur,
                    "streamtype": streamtype,
                    "by": "ᴀᴜᴛᴏᴘʟᴀʏ",
                    "chat_id": original_chat_id,
                    "file": file_path,
                    "vidid": next_vid,
                    "seconds": next_sec,
                    "played": 0,
                }
                db.setdefault(chat_id, []).insert(0, entry)

                if mystic:
                    try:
                        await mystic.delete()
                    except Exception:
                        pass
                    mystic = None

                img = await _safe_gen_thumb(next_vid)
                button = stream_markup(_, chat_id)
                cap = _["stream_1"].format(
                    f"https://t.me/{app.username}?start=info_{next_vid}",
                    next_title.title()[:23],
                    next_dur,
                    "ᴀᴜᴛᴏᴘʟᴀʏ",
                )
                try:
                    if reply_msg:
                        run = await reply_msg.reply_photo(
                            photo=img,
                            caption=cap,
                            reply_markup=InlineKeyboardMarkup(button),
                        )
                    else:
                        run = await app.send_photo(
                            chat_id=original_chat_id,
                            photo=img,
                            caption=cap,
                            reply_markup=InlineKeyboardMarkup(button),
                        )
                except Exception:
                    if reply_msg:
                        run = await reply_msg.reply_photo(
                            photo=config.STREAM_IMG_URL,
                            caption=cap,
                            reply_markup=InlineKeyboardMarkup(button),
                        )
                    else:
                        run = await app.send_photo(
                            chat_id=original_chat_id,
                            photo=config.STREAM_IMG_URL,
                            caption=cap,
                            reply_markup=InlineKeyboardMarkup(button),
                        )
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "stream"
                return True

            if mystic:
                try:
                    await mystic.delete()
                except Exception:
                    pass
            return False
        finally:
            autoplay_busy.discard(int(chat_id))

    async def change_stream(self, client, chat_id):
        if int(chat_id) in autoplay_busy:
            return
        check = db.get(chat_id)
        popped = None
        loop = await get_loop(chat_id)
        try:
            if loop == 0:
                popped = check.pop(0)
            else:
                loop = loop - 1
                await set_loop(chat_id, loop)
            if popped:
                _record_history(
                    chat_id, popped.get("vidid", ""), popped.get("title", "")
                )
                await _save_history_db(chat_id)
                try:
                    await auto_clean(popped)
                except Exception:
                    pass
            if not check:
                if popped and await _is_autoplay_enabled(
                    chat_id, popped.get("chat_id")
                ):
                    language = await get_lang(chat_id)
                    _ = get_string(language)
                    played_ok = await self.trigger_autoplay(
                        chat_id=chat_id,
                        original_chat_id=popped.get("chat_id", chat_id),
                        popped=popped,
                        _=_,
                        client=client,
                    )
                    if played_ok:
                        return
                await _clear_(chat_id)
                return await client.leave_group_call(chat_id)
        except Exception as e:
            LOGGER(__name__).warning(f"change_stream error: {e}")
            try:
                await _clear_(chat_id)
                return await client.leave_group_call(chat_id)
            except:
                return
        else:
            queued = check[0]["file"]
            language = await get_lang(chat_id)
            _ = get_string(language)
            title = (check[0]["title"]).title()
            user = check[0]["by"]
            original_chat_id = check[0]["chat_id"]
            streamtype = check[0]["streamtype"]
            videoid = check[0]["vidid"]
            db[chat_id][0]["played"] = 0
            exis = (check[0]).get("old_dur")
            if exis:
                db[chat_id][0]["dur"] = exis
                db[chat_id][0]["seconds"] = check[0]["old_second"]
                db[chat_id][0]["speed_path"] = None
                db[chat_id][0]["speed"] = 1.0
            video = True if str(streamtype) == "video" else False
            if "live_" in queued:
                n, link = await YouTube.video(videoid, True)
                if n == 0:
                    return await app.send_message(
                        original_chat_id,
                        text=_["call_6"],
                    )
                if video:
                    stream = AudioVideoPiped(
                        link,
                        audio_parameters=HighQualityAudio(),
                        video_parameters=MediumQualityVideo(),
                    )
                else:
                    stream = AudioPiped(
                        link,
                        audio_parameters=HighQualityAudio(),
                    )
                try:
                    await client.change_stream(chat_id, stream)
                except Exception:
                    return await app.send_message(
                        original_chat_id,
                        text=_["call_6"],
                    )
                img = await _safe_gen_thumb(videoid)
                button = stream_markup(_, chat_id)
                cap = _["stream_1"].format(
                    f"https://t.me/{app.username}?start=info_{videoid}",
                    title[:23],
                    check[0]["dur"],
                    user,
                )
                try:
                    run = await app.send_photo(
                        chat_id=original_chat_id,
                        photo=img,
                        caption=cap,
                        reply_markup=InlineKeyboardMarkup(button),
                    )
                except Exception:
                    run = await app.send_photo(
                        chat_id=original_chat_id,
                        photo=config.STREAM_IMG_URL,
                        caption=cap,
                        reply_markup=InlineKeyboardMarkup(button),
                    )
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"
            elif "vid_" in queued:
                mystic = await app.send_message(original_chat_id, _["call_7"])
                from_cache = False
                file_path = await _cache_download(videoid, video=video)
                if file_path:
                    from_cache = True
                else:
                    try:
                        file_path, direct = await YouTube.download(
                            videoid,
                            mystic,
                            videoid=True,
                            video=video,
                        )
                    except Exception as e:
                        LOGGER(__name__).warning(f"Queue download error: {e}")
                        return await mystic.edit_text(_["call_6"])
                if not file_path:
                    return await mystic.edit_text(_["call_6"])
                db[chat_id][0]["file"] = file_path
                if video:
                    stream = AudioVideoPiped(
                        file_path,
                        audio_parameters=HighQualityAudio(),
                        video_parameters=MediumQualityVideo(),
                    )
                else:
                    stream = AudioPiped(
                        file_path,
                        audio_parameters=HighQualityAudio(),
                    )
                try:
                    await client.change_stream(chat_id, stream)
                except Exception as e:
                    LOGGER(__name__).warning(f"Queue stream switch error: {e}")
                    try:
                        await mystic.edit_text(_["call_6"])
                    except Exception:
                        pass
                    return
                if not from_cache and os.path.isfile(str(file_path)):
                    asyncio.create_task(
                        _cache_upload_bg(videoid, file_path, title, check[0]["dur"], video)
                    )
                img = await _safe_gen_thumb(videoid)
                button = stream_markup(_, chat_id)
                try:
                    await mystic.delete()
                except Exception:
                    pass
                cap = _["stream_1"].format(
                    f"https://t.me/{app.username}?start=info_{videoid}",
                    title[:23],
                    check[0]["dur"],
                    user,
                )
                try:
                    run = await app.send_photo(
                        chat_id=original_chat_id,
                        photo=img,
                        caption=cap,
                        reply_markup=InlineKeyboardMarkup(button),
                    )
                except Exception:
                    run = await app.send_photo(
                        chat_id=original_chat_id,
                        photo=config.STREAM_IMG_URL,
                        caption=cap,
                        reply_markup=InlineKeyboardMarkup(button),
                    )
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "stream"
            elif "index_" in queued:
                stream = (
                    AudioVideoPiped(
                        videoid,
                        audio_parameters=HighQualityAudio(),
                        video_parameters=MediumQualityVideo(),
                    )
                    if str(streamtype) == "video"
                    else AudioPiped(videoid, audio_parameters=HighQualityAudio())
                )
                try:
                    await client.change_stream(chat_id, stream)
                except:
                    return await app.send_message(
                        original_chat_id,
                        text=_["call_6"],
                    )
                button = stream_markup(_, chat_id)
                run = await app.send_photo(
                    chat_id=original_chat_id,
                    photo=config.STREAM_IMG_URL,
                    caption=_["stream_2"].format(user),
                    reply_markup=InlineKeyboardMarkup(button),
                )
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"
            else:
                if video:
                    stream = AudioVideoPiped(
                        queued,
                        audio_parameters=HighQualityAudio(),
                        video_parameters=MediumQualityVideo(),
                    )
                else:
                    stream = AudioPiped(
                        queued,
                        audio_parameters=HighQualityAudio(),
                    )
                try:
                    await client.change_stream(chat_id, stream)
                except:
                    return await app.send_message(
                        original_chat_id,
                        text=_["call_6"],
                    )
                if videoid == "telegram":
                    button = stream_markup(_, chat_id)
                    run = await app.send_photo(
                        chat_id=original_chat_id,
                        photo=config.TELEGRAM_AUDIO_URL
                        if str(streamtype) == "audio"
                        else config.TELEGRAM_VIDEO_URL,
                        caption=_["stream_1"].format(
                            config.SUPPORT_GROUP, title[:23], check[0]["dur"], user
                        ),
                        reply_markup=InlineKeyboardMarkup(button),
                    )
                    db[chat_id][0]["mystic"] = run
                    db[chat_id][0]["markup"] = "tg"
                elif videoid == "soundcloud":
                    button = stream_markup(_, chat_id)
                    run = await app.send_photo(
                        chat_id=original_chat_id,
                        photo=config.SOUNCLOUD_IMG_URL,
                        caption=_["stream_1"].format(
                            config.SUPPORT_GROUP, title[:23], check[0]["dur"], user
                        ),
                        reply_markup=InlineKeyboardMarkup(button),
                    )
                    db[chat_id][0]["mystic"] = run
                    db[chat_id][0]["markup"] = "tg"
                else:
                    img = await _safe_gen_thumb(videoid)
                    button = stream_markup(_, chat_id)
                    cap = _["stream_1"].format(
                        f"https://t.me/{app.username}?start=info_{videoid}",
                        title[:23],
                        check[0]["dur"],
                        user,
                    )
                    try:
                        run = await app.send_photo(
                            chat_id=original_chat_id,
                            photo=img,
                            caption=cap,
                            reply_markup=InlineKeyboardMarkup(button),
                        )
                    except Exception:
                        run = await app.send_photo(
                            chat_id=original_chat_id,
                            photo=config.STREAM_IMG_URL,
                            caption=cap,
                            reply_markup=InlineKeyboardMarkup(button),
                        )
                    db[chat_id][0]["mystic"] = run
                    db[chat_id][0]["markup"] = "stream"

    async def ping(self):
        pings = []
        if config.STRING1:
            pings.append(await self.one.ping)
        if config.STRING2:
            pings.append(await self.two.ping)
        if config.STRING3:
            pings.append(await self.three.ping)
        if config.STRING4:
            pings.append(await self.four.ping)
        if config.STRING5:
            pings.append(await self.five.ping)
        return str(round(sum(pings) / len(pings), 3))

    async def start(self):
        LOGGER(__name__).info("Starting PyTgCalls Client...\n")
        try:
            async for doc in mongodb.autoplay.find({"enabled": True}):
                if doc.get("chat_id") is not None:
                    set_autoplay_cache(doc["chat_id"], True)
        except Exception as e:
            LOGGER(__name__).warning(f"Autoplay cache preload error: {e}")
        await get_cache_channel()
        if config.STRING1:
            await self.one.start()
        if config.STRING2:
            await self.two.start()
        if config.STRING3:
            await self.three.start()
        if config.STRING4:
            await self.four.start()
        if config.STRING5:
            await self.five.start()

    async def decorators(self):
        @self.one.on_kicked()
        @self.two.on_kicked()
        @self.three.on_kicked()
        @self.four.on_kicked()
        @self.five.on_kicked()
        @self.one.on_closed_voice_chat()
        @self.two.on_closed_voice_chat()
        @self.three.on_closed_voice_chat()
        @self.four.on_closed_voice_chat()
        @self.five.on_closed_voice_chat()
        @self.one.on_left()
        @self.two.on_left()
        @self.three.on_left()
        @self.four.on_left()
        @self.five.on_left()
        async def stream_services_handler(_, chat_id: int):
            await self.stop_stream(chat_id)

        @self.one.on_stream_end()
        @self.two.on_stream_end()
        @self.three.on_stream_end()
        @self.four.on_stream_end()
        @self.five.on_stream_end()
        async def stream_end_handler1(client, update: Update):
            if not isinstance(update, StreamAudioEnded):
                return
            await self.change_stream(client, update.chat_id)


Sarkar = Call()
