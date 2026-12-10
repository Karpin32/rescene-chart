"""리센느 곡 목록과 차트 줄 매칭."""
import json
import os
import re

RESCENE_ARTIST_ID = "3709231"
_DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "songs.json")
_ARTIST_WORDS = ("리센느", "rescene")


def load_songs(path=None):
    with open(path or _DEFAULT_PATH, encoding="utf-8") as f:
        return json.load(f)


def song_by_melon_id(songs):
    return {mid: s for s in songs for mid in s["melon_ids"]}


def normalize_title(title):
    """괄호 안 부제와 공백을 지우고 소문자로 바꾼다."""
    title = re.sub(r"\([^)]*\)", "", title)
    return re.sub(r"\s+", "", title).lower()


def match_entry(songs, entry, platform):
    """번호({platform}_ids) 우선, 없으면 리센느 아티스트 + 제목 일치."""
    song_id = str(entry["song_id"])
    for s in songs:
        if song_id in s.get(platform + "_ids", []):
            return s
    artist = entry.get("artist", "").lower()
    if not any(w in artist for w in _ARTIST_WORDS):
        return None
    title = normalize_title(entry["title"])
    for s in songs:
        if normalize_title(s["title"]) == title:
            return s
    return None


def best_rank(songs_entries):
    return min(songs_entries, key=lambda e: e["rank"])
