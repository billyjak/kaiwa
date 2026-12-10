import re
import sqlite3
from functools import lru_cache
from typing import Any

import jamdict_data
from sudachipy import dictionary, tokenizer

TOKENIZER_VERSION = "5"

# Curated high-frequency conversational phrases that learners encounter
# as single idiomatic units rather than literal word-by-word parts.
CURATED_PHRASES: dict[str, dict[str, Any]] = {
    "ということで": {
        "reading": "ということで",
        "lemma": "ということで",
        "pos": "expression",
        "gloss": ["with that being said; so; therefore"],
    },
    "というわけで": {
        "reading": "というわけで",
        "lemma": "というわけで",
        "pos": "expression",
        "gloss": ["for that reason; so; that's why"],
    },
    "というのは": {
        "reading": "というのは",
        "lemma": "というのは",
        "pos": "expression",
        "gloss": ["the reason is; that is to say; meaning"],
    },
    "ということ": {
        "reading": "ということ",
        "lemma": "ということ",
        "pos": "expression",
        "gloss": ["that (clause); the fact that; what it means"],
    },
    "というわけではない": {
        "reading": "というわけではない",
        "lemma": "というわけではない",
        "pos": "expression",
        "gloss": ["it doesn't mean that; not necessarily"],
    },
    "というわけじゃない": {
        "reading": "というわけじゃない",
        "lemma": "というわけではない",
        "pos": "expression",
        "gloss": ["it doesn't mean that; not necessarily (casual)"],
    },
    "かもしれません": {
        "reading": "かもしれません",
        "lemma": "かもしれない",
        "pos": "expression",
        "gloss": ["may; might; perhaps (polite)"],
    },
    "かもしれない": {
        "reading": "かもしれない",
        "lemma": "かもしれない",
        "pos": "expression",
        "gloss": ["may; might; perhaps"],
    },
    "かもしれませんね": {
        "reading": "かもしれませんね",
        "lemma": "かもしれない",
        "pos": "expression",
        "gloss": ["might be, huh; perhaps so (polite)"],
    },
    "よろしくお願いします": {
        "reading": "よろしくおねがいします",
        "lemma": "よろしくお願いします",
        "pos": "expression",
        "gloss": ["nice to meet you; please treat me well; I look forward to working with you"],
    },
    "よろしくおねがいします": {
        "reading": "よろしくおねがいします",
        "lemma": "よろしくお願いします",
        "pos": "expression",
        "gloss": ["nice to meet you; please treat me well; I look forward to working with you"],
    },
    "よろしくお願いいたします": {
        "reading": "よろしくおねがいいたします",
        "lemma": "よろしくお願いいたします",
        "pos": "expression",
        "gloss": ["I humbly look forward to working with you (humble/formal)"],
    },
    "どういたしまして": {
        "reading": "どういたしまして",
        "lemma": "どういたしまして",
        "pos": "expression",
        "gloss": ["you're welcome; don't mention it"],
    },
    "お疲れ様です": {
        "reading": "おつかれさまです",
        "lemma": "お疲れ様です",
        "pos": "expression",
        "gloss": ["thank you for your hard work; good work"],
    },
    "お疲れ様でした": {
        "reading": "おつかれさまでした",
        "lemma": "お疲れ様でした",
        "pos": "expression",
        "gloss": ["thank you for your hard work (past); good job today"],
    },
    "しょうがない": {
        "reading": "しょうがない",
        "lemma": "しょうがない",
        "pos": "expression",
        "gloss": ["it can't be helped; nothing can be done"],
    },
    "仕方ない": {
        "reading": "しかたない",
        "lemma": "仕方ない",
        "pos": "expression",
        "gloss": ["it can't be helped; unavoidable"],
    },
    "仕方がない": {
        "reading": "しかたがない",
        "lemma": "仕方がない",
        "pos": "expression",
        "gloss": ["it can't be helped; unavoidable"],
    },
    "気がする": {
        "reading": "きがする",
        "lemma": "気がする",
        "pos": "expression",
        "gloss": ["to have a feeling that; to feel like"],
    },
    "ように": {
        "reading": "ように",
        "lemma": "ように",
        "pos": "expression",
        "gloss": ["in order to; so that; in the hope that", "like; as if"],
    },
    "何か": {
        "reading": "なにか",
        "lemma": "何か",
        "pos": "pronoun",
        "gloss": ["something; some; any"],
    },
    "でも": {
        "reading": "でも",
        "lemma": "でも",
        "pos": "conjunction / particle",
        "gloss": ["but; however; still", "even; or something (like ~)"],
    },
    "ので": {
        "reading": "ので",
        "lemma": "ので",
        "pos": "particle",
        "gloss": ["because; since (softer/objective)"],
    },
    "のに": {
        "reading": "のに",
        "lemma": "のに",
        "pos": "particle",
        "gloss": ["even though; despite; although"],
    },
    "ちなみに": {
        "reading": "ちなみに",
        "lemma": "ちなみに",
        "pos": "conjunction",
        "gloss": ["by the way; incidentally"],
    },
    "ところで": {
        "reading": "ところで",
        "lemma": "ところで",
        "pos": "conjunction",
        "gloss": ["by the way; speaking of which"],
    },
    "なるほど": {
        "reading": "なるほど",
        "lemma": "なるほど",
        "pos": "expression",
        "gloss": ["I see; that makes sense; indeed"],
    },
    "やっぱり": {
        "reading": "やっぱり",
        "lemma": "やはり",
        "pos": "adverb",
        "gloss": ["as expected; after all; still"],
    },
    "やはり": {
        "reading": "やはり",
        "lemma": "やはり",
        "pos": "adverb",
        "gloss": ["as expected; after all; still"],
    },
}

# Ambiguous short strings that shouldn't auto-merge away normal grammar
_BLOCKED_AUTO_PHRASES: set[str] = {
    "いいから",
    "よいから",
    "なので",
    "だから",
}

# Auxiliary lemmas glued onto their host verb/adjective as part of ONE conjugated word.
# Excludes standalone copulas (だ/です) except past-polite でした after negative ません.
_VERB_CONJUGATION_AUX: set[str] = {
    "れる",
    "られる",
    "せる",
    "させる",
    "ます",
    "た",
    "ない",
    "ぬ",
    "ん",
    "ず",
    "たい",
    "う",
    "よう",
    "まい",
    "てる",
    "でる",
    "ちゃう",
    "じゃう",
    "とく",
    "どく",
}

# Conjunctive particles glued onto a verb/adjective stem to finish its conjugated form.
_VERB_CONJUGATION_PARTICLES: set[str] = {
    "て",
    "で",
    "ば",
    "たり",
    "だり",
    "ちゃ",
    "じゃ",
}

# Godan potential form (Ichidan e-row + る) -> base Godan u-row stem
_POTENTIAL_TO_GODAN: dict[str, str] = {
    "える": "う",
    "ける": "く",
    "げる": "ぐ",
    "せる": "す",
    "てる": "つ",
    "ねる": "ぬ",
    "べる": "ぶ",
    "める": "む",
    "れる": "る",
}

# Clean grammar glosses for core particles & auxiliaries so they never
# accidentally resolve to obscure homophone nouns (e.g. が -> moth, に -> baggage).
PARTICLE_GLOSSES: dict[str, tuple[str, list[str]]] = {
    "は": ("particle", ["topic marker (as for ~; speaking of ~)"]),
    "が": ("particle", ["subject marker", "but; however (at clause end)"]),
    "を": ("particle", ["direct object marker"]),
    "に": ("particle", ["to; toward (direction/target)", "at; in; on (time/location)", "for; by"]),
    "で": ("particle", ["at; in (location of action)", "by; with; using (means)"]),
    "へ": ("particle", ["to; toward (direction)"]),
    "と": ("particle", ["and; with", "quotation marker (that ~)", "when; if"]),
    "の": ("particle", ["possessive / modifier ('s; of)", "nominalizer (one; thing)"]),
    "も": ("particle", ["also; too; as well", "even"]),
    "から": ("particle", ["from; since", "because; so"]),
    "まで": ("particle", ["until; up to; as far as"]),
    "より": ("particle", ["than (comparison)", "from (formal)"]),
    "か": ("particle", ["question marker", "or; whether"]),
    "ね": ("particle", ["isn't it?; right? (seeking agreement/softening)"]),
    "よ": ("particle", ["you know; I tell you (emphasis/new info)"]),
    "よね": ("particle", ["right?; isn't it? (shared confirmation)"]),
    "な": ("particle", ["emotional emphasis / self-reflection", "don't ~ (prohibitive)"]),
    "わ": ("particle", ["soft sentence-ending emphasis"]),
    "て": ("particle", ["te-form connector (and; doing ~; requesting)"]),
    "けど": ("particle", ["but; although; however (casual)"]),
    "けれど": ("particle", ["but; although; however"]),
    "けれども": ("particle", ["but; although; however (polite)"]),
    "ので": ("particle", ["because; since (softer/objective)"]),
    "のに": ("particle", ["even though; despite; although"]),
    "ば": ("particle", ["if; when (conditional)"]),
    "たら": ("particle", ["if; when; after (conditional)"]),
    "たり": ("particle", ["doing things like ~ and ~"]),
    "ながら": ("particle", ["while doing ~"]),
    "だけ": ("particle", ["only; just"]),
    "しか": ("particle", ["only; nothing but (with negative verb)"]),
    "ほど": ("particle", ["to the extent of; about; as much as"]),
    "くらい": ("particle", ["about; approximately; to the extent of"]),
    "ぐらい": ("particle", ["about; approximately"]),
    "など": ("particle", ["and so on; etc."]),
    "なんて": ("particle", ["things like ~; such as ~ (often expressing surprise)"]),
    "って": ("particle", ["casual quotation marker (that ~ / speaking of ~)"]),
    "じゃ": ("particle", ["well then; in that case (casual では)"]),
}

AUXILIARY_GLOSSES: dict[str, tuple[str, list[str]]] = {
    "でしょう": ("auxiliary", ["probably; I suppose; must have ~ (polite)"]),
    "だろう": ("auxiliary", ["probably; I suppose (plain)"]),
    "ます": ("auxiliary", ["polite verb suffix"]),
    "です": ("auxiliary", ["polite copula (is; am; are)"]),
    "だ": ("auxiliary", ["plain copula (is; am; are)"]),
    "な": ("auxiliary", ["na-adjective linker (connects na-adjective to a noun)"]),
    "に": ("auxiliary", ["adverbial linker (turns a na-adjective into an adverb)"]),
    "た": ("auxiliary", ["past / completed tense suffix"]),
    "ない": ("auxiliary", ["negative suffix (not ~)"]),
    "ぬ": ("auxiliary", ["negative suffix (literary/polite ません)"]),
    "ん": ("auxiliary", ["casual negative / explanatory contraction"]),
    "たい": ("auxiliary", ["want to ~ (desire suffix)"]),
    "れる": ("auxiliary", ["passive / potential / honorific suffix"]),
    "られる": ("auxiliary", ["passive / potential / honorific suffix"]),
    "せる": ("auxiliary", ["causative suffix (make/let someone do ~)"]),
    "させる": ("auxiliary", ["causative suffix (make/let someone do ~)"]),
    "そう": ("auxiliary", ["looks like ~; seems ~; I heard that ~"]),
    "よう": ("auxiliary", ["volitional (let's ~)", "looks like ~; appears to ~"]),
    "らしい": ("auxiliary", ["seems like; apparently; typical of"]),
    "べき": ("auxiliary", ["should; ought to"]),
    "まい": ("auxiliary", ["probably not; intend not to"]),
}

_KANJI_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\u3005]")
_PURE_PUNCT_OR_SPACE_RE = re.compile(
    r"^[\s\u3000-\u303f\uff00-\uff0f\uff1a-\uff20\uff3b-\uff40\uff5b-\uff65!\"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~・…「」『』（）【】！？。、ー―〜～]+$"
)


def katakana_to_hiragana(text: str) -> str:
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if 0x30A1 <= code <= 0x30F6:
            out.append(chr(code - 0x60))
        else:
            out.append(ch)
    return "".join(out)


def has_kanji(text: str) -> bool:
    return bool(_KANJI_RE.search(text))


def build_ruby_segments(surface: str, reading_hira: str) -> list[dict[str, str | None]]:
    """
    Split a Japanese word into manga-style ruby segments so furigana sits
    ONLY over kanji clusters and not over surrounding okurigana.
    Example: 申し込み (もうしこみ) -> [申(もう), し, 込(こ), み]
    """
    if not surface or not reading_hira or not has_kanji(surface):
        return [{"text": surface, "ruby": None}]

    runs: list[tuple[str, bool]] = []
    buf: list[str] = []
    cur_is_kanji = bool(_KANJI_RE.match(surface[0]))
    for ch in surface:
        ch_is_kanji = bool(_KANJI_RE.match(ch))
        if ch_is_kanji == cur_is_kanji:
            buf.append(ch)
        else:
            runs.append(("".join(buf), cur_is_kanji))
            buf = [ch]
            cur_is_kanji = ch_is_kanji
    if buf:
        runs.append(("".join(buf), cur_is_kanji))

    pattern_parts: list[str] = ["^"]
    for text, is_k in runs:
        if is_k:
            pattern_parts.append("(.+?)")
        else:
            pattern_parts.append(re.escape(katakana_to_hiragana(text)))
    pattern_parts.append("$")

    m = re.match("".join(pattern_parts), reading_hira)
    if not m:
        return [{"text": surface, "ruby": reading_hira}]

    segments: list[dict[str, str | None]] = []
    group_idx = 1
    for text, is_k in runs:
        if is_k:
            segments.append({"text": text, "ruby": m.group(group_idx)})
            group_idx += 1
        else:
            segments.append({"text": text, "ruby": None})
    return segments


def _describe_conjugation_tail(tail_tokens: list[dict[str, Any]]) -> list[str]:
    """Produce concise learner-friendly labels for glued inflectional suffixes."""
    labels: list[str] = []
    for tok in tail_tokens:
        surf = tok["surface"]
        lem = tok["lemma"]
        pos = tok["pos"]
        conj_form = pos[5] if len(pos) > 5 else ""

        label = ""
        if lem in ("れる", "られる"):
            label = "passive/potential/honorific"
        elif lem in ("せる", "させる"):
            label = "causative"
        elif lem == "たい":
            label = "desire (~たい)"
        elif lem == "ます":
            label = "polite"
        elif lem in ("ない", "ぬ", "ん", "ず"):
            label = "negative"
        elif lem in ("てる", "でる"):
            label = "progressive (~ている)"
        elif lem in ("ちゃう", "じゃう"):
            label = "casual ~てしまう"
        elif lem in ("とく", "どく"):
            label = "casual ~ておく"
        elif lem == "た":
            if "仮定" in conj_form or surf in ("たら", "だら"):
                label = "conditional (~たら)"
            else:
                label = "past"
        elif lem in ("う", "よう"):
            label = "volitional"
        elif lem == "まい":
            label = "negative volitional"
        elif surf in ("て", "で"):
            label = "te-form"
        elif surf == "ば":
            label = "conditional (~ば)"
        elif surf in ("たり", "だり"):
            label = "listing (~たり)"
        elif surf in ("ちゃ", "じゃ"):
            label = "casual ~ては"

        if label and (not labels or labels[-1] != label):
            labels.append(label)
    return labels


class JapaneseNLP:
    """Fast local Japanese tokenizer + conjugation grouper + JMdict lookup."""

    def __init__(self) -> None:
        dict_obj = dictionary.Dictionary(dict="full")
        self._tokenizer = (
            dict_obj.tokenizer()
            if hasattr(dict_obj, "tokenizer")
            else dict_obj.create()
        )
        self._mode = tokenizer.Tokenizer.SplitMode.C
        self._db = sqlite3.connect(
            f"file:{jamdict_data.JAMDICT_DB_PATH}?mode=ro",
            uri=True,
            check_same_thread=False,
        )
        self._db.row_factory = sqlite3.Row
        self._phrase_readings: dict[str, set[str]] = self._load_expression_forms()

    def _load_expression_forms(self) -> dict[str, set[str]]:
        """Load JMdict expressions/conjunctions/interjections WITH their valid readings."""
        forms: dict[str, set[str]] = {}
        for surface, info in CURATED_PHRASES.items():
            forms.setdefault(surface, set()).add(info["reading"])

        cur = self._db.cursor()
        kanji_query = """
            SELECT DISTINCT k.text AS surface, kn.text AS reading
            FROM Kanji k
            JOIN Kana kn ON kn.idseq = k.idseq
            JOIN Sense s ON s.idseq = k.idseq
            JOIN pos p ON p.sid = s.ID
            WHERE LENGTH(k.text) >= 2
              AND (
                  p.text LIKE 'expressions%'
                  OR p.text = 'conjunction'
                  OR p.text = 'interjection (kandoushi)'
              )
        """
        for surface, reading in cur.execute(kanji_query):
            if surface and surface not in _BLOCKED_AUTO_PHRASES:
                forms.setdefault(surface, set()).add(katakana_to_hiragana(reading))

        kana_query = """
            SELECT DISTINCT kn.text AS surface
            FROM Kana kn
            JOIN Sense s ON s.idseq = kn.idseq
            JOIN pos p ON p.sid = s.ID
            WHERE LENGTH(kn.text) >= 4
              AND (
                  p.text LIKE 'expressions%'
                  OR p.text = 'conjunction'
                  OR p.text = 'interjection (kandoushi)'
              )
        """
        for (surface,) in cur.execute(kana_query):
            if surface and surface not in _BLOCKED_AUTO_PHRASES:
                hira = katakana_to_hiragana(surface)
                forms.setdefault(surface, set()).add(hira)

        return forms

    def _matches_phrase(self, surface: str, reading_hira: str) -> bool:
        if surface in CURATED_PHRASES:
            return True
        valid_readings = self._phrase_readings.get(surface)
        if not valid_readings:
            return False
        return reading_hira in valid_readings

    def _query_jmdict_candidates(
        self,
        candidates: list[str],
        reading_hira: str,
        pos_hint: str,
    ) -> dict[str, Any] | None:
        cur = self._db.cursor()
        for cand in candidates:
            cand_is_kana = 0 if has_kanji(cand) else 1
            rows = cur.execute(
                """
                WITH matched AS (
                    SELECT k.idseq,
                           CASE
                               WHEN EXISTS(SELECT 1 FROM KJP WHERE kid = k.ID AND text IN ('spec1', 'ichi1')) THEN 2
                               WHEN EXISTS(SELECT 1 FROM KJP WHERE kid = k.ID) THEN 1
                               ELSE 0
                           END AS pri_score,
                           1 AS kanji_match
                    FROM Kanji k
                    WHERE k.text = ?
                    UNION ALL
                    SELECT kn.idseq,
                           CASE
                               WHEN EXISTS(SELECT 1 FROM KNP WHERE kid = kn.ID AND text IN ('spec1', 'ichi1')) THEN 2
                               WHEN EXISTS(SELECT 1 FROM KNP WHERE kid = kn.ID) THEN 1
                               ELSE 0
                           END AS pri_score,
                           0 AS kanji_match
                    FROM Kana kn
                    WHERE kn.text = ?
                )
                SELECT m.idseq,
                       MAX(m.pri_score) AS pri,
                       MAX(m.kanji_match) AS kmatch,
                       (SELECT kn2.text FROM Kana kn2 WHERE kn2.idseq = m.idseq LIMIT 1) AS primary_reading,
                       EXISTS(
                           SELECT 1 FROM Sense s JOIN pos p ON p.sid = s.ID
                           WHERE s.idseq = m.idseq AND LOWER(p.text) LIKE '%' || ? || '%'
                       ) AS pos_match,
                       EXISTS(
                           SELECT 1 FROM Sense s JOIN misc mi ON mi.sid = s.ID
                           WHERE s.idseq = m.idseq AND LOWER(mi.text) LIKE '%kana alone%'
                       ) AS usually_kana
                FROM matched m
                GROUP BY m.idseq
                ORDER BY
                    CASE WHEN ? != '' THEN pos_match ELSE 0 END DESC,
                    CASE WHEN ? = 1 THEN usually_kana ELSE 0 END DESC,
                    pri DESC,
                    CASE WHEN primary_reading = ? THEN 1 ELSE 0 END DESC,
                    kmatch DESC,
                    m.idseq ASC
                LIMIT 1
                """,
                (cand, cand, pos_hint, pos_hint, cand_is_kana, reading_hira),
            ).fetchall()

            if not rows:
                continue

            idseq = rows[0]["idseq"]
            primary_reading = rows[0]["primary_reading"] or reading_hira

            gloss_rows = cur.execute(
                """
                SELECT s.ID AS sid, sg.text
                FROM Sense s
                JOIN SenseGloss sg ON sg.sid = s.ID
                WHERE s.idseq = ? AND sg.lang = 'eng'
                ORDER BY s.ID ASC
                """,
                (idseq,),
            ).fetchall()

            senses: list[str] = []
            by_sense: dict[int, list[str]] = {}
            for r in gloss_rows:
                by_sense.setdefault(r["sid"], []).append(r["text"])
            for sid in list(by_sense.keys())[:3]:
                senses.append("; ".join(by_sense[sid][:3]))

            pos_row = cur.execute(
                """
                SELECT p.text
                FROM Sense s
                JOIN pos p ON p.sid = s.ID
                WHERE s.idseq = ?
                ORDER BY s.ID ASC
                LIMIT 1
                """,
                (idseq,),
            ).fetchone()

            if senses:
                return {
                    "gloss": senses,
                    "pos": pos_row["text"] if pos_row else "",
                    "reading": katakana_to_hiragana(primary_reading),
                    "lemma": cand,
                    "extra_conjugation": "",
                }
        return None

    @lru_cache(maxsize=8192)
    def lookup_jmdict(
        self,
        surface: str,
        lemma: str,
        reading_hira: str,
        major_pos: str = "",
        conj_type: str = "",
    ) -> dict[str, Any]:
        """Return POS-aware English glosses, including Godan potential de-inflection."""
        if surface in CURATED_PHRASES:
            c = CURATED_PHRASES[surface]
            return {
                "gloss": c["gloss"],
                "pos": c["pos"],
                "reading": c["reading"],
                "lemma": c["lemma"],
                "extra_conjugation": "",
            }
        if lemma in CURATED_PHRASES:
            c = CURATED_PHRASES[lemma]
            return {
                "gloss": c["gloss"],
                "pos": c["pos"],
                "reading": c["reading"],
                "lemma": c["lemma"],
                "extra_conjugation": "",
            }

        if major_pos == "助詞":
            for key in (surface, lemma):
                if key in PARTICLE_GLOSSES:
                    pos, gloss = PARTICLE_GLOSSES[key]
                    return {
                        "gloss": gloss,
                        "pos": pos,
                        "reading": reading_hira,
                        "lemma": lemma,
                        "extra_conjugation": "",
                    }
        if major_pos == "助動詞":
            for key in (surface, lemma):
                if key in AUXILIARY_GLOSSES:
                    pos, gloss = AUXILIARY_GLOSSES[key]
                    return {
                        "gloss": gloss,
                        "pos": pos,
                        "reading": reading_hira,
                        "lemma": lemma,
                        "extra_conjugation": "",
                    }

        if major_pos in ("動詞", "形容詞"):
            raw_candidates = (lemma, surface, reading_hira)
        else:
            raw_candidates = (surface, lemma, reading_hira)

        candidates: list[str] = []
        for cand in raw_candidates:
            if cand and cand not in candidates:
                candidates.append(cand)

        pos_hint_map = {
            "動詞": "verb",
            "形容詞": "adjective",
            "形状詞": "adjectival noun",
            "名詞": "noun",
            "副詞": "adverb",
            "接続詞": "conjunction",
            "感動詞": "interjection",
            "助詞": "particle",
            "助動詞": "auxiliary",
        }
        pos_hint = pos_hint_map.get(major_pos, "")
        if major_pos == "動詞":
            if conj_type.startswith(("上一段", "下一段")):
                pos_hint = "ichidan verb"
            elif conj_type.startswith("五段"):
                pos_hint = "godan verb"

        # 1. Direct lookup
        direct = self._query_jmdict_candidates(candidates, reading_hira, pos_hint)
        if direct is not None:
            return direct

        # 2. Godan potential-form de-inflection (e.g. 手伝える -> 手伝う, 泳げる -> 泳ぐ)
        if major_pos == "動詞" and len(lemma) >= 3:
            tail2 = lemma[-2:]
            godan_end = _POTENTIAL_TO_GODAN.get(tail2)
            if godan_end:
                godan_lemma = lemma[:-2] + godan_end
                godan_reading = (
                    reading_hira[:-2] + godan_end
                    if len(reading_hira) >= 3 and reading_hira.endswith(tail2)
                    else reading_hira
                )
                deinflected = self._query_jmdict_candidates(
                    [godan_lemma, godan_reading], godan_reading, "verb"
                )
                if deinflected is not None:
                    deinflected["extra_conjugation"] = "potential (can ~)"
                    return deinflected

        return {
            "gloss": [],
            "pos": "",
            "reading": reading_hira,
            "lemma": lemma,
            "extra_conjugation": "",
        }

    def _is_word_morpheme(self, surface: str, pos_tuple: tuple[str, ...]) -> bool:
        if not surface or not surface.strip():
            return False
        if _PURE_PUNCT_OR_SPACE_RE.match(surface):
            return False
        major_pos = pos_tuple[0] if pos_tuple else ""
        if major_pos in ("補助記号", "空白"):
            return False
        return True

    def _absorb_conjugation_end(
        self, raw_morphemes: list[dict[str, Any]], start: int
    ) -> int:
        """
        Option 1 per-verb conjugation grouping:
        Given a verb (動詞) or i-adjective (形容詞) at `start`, return the exclusive
        end index absorbing its own inflectional auxiliaries (れる/られる/せる/ます/た/ない/たい...)
        and terminal conjunctive suffix (て/で/ば/たり), while keeping separate helper
        verbs (いる, ください) and standalone clause particles (から, けど, ね, か) separate.
        """
        n = len(raw_morphemes)
        end = start + 1
        while end < n:
            nxt = raw_morphemes[end]
            if not nxt["is_word"]:
                break
            nxt_major = nxt["major_pos"]
            nxt_sub = nxt["pos"][1] if len(nxt["pos"]) > 1 else ""
            nxt_lemma = nxt["lemma"]
            nxt_surf = nxt["surface"]

            # 1. Inflectional auxiliary verb belonging to this verb/adjective
            if nxt_major == "助動詞" and nxt_lemma in _VERB_CONJUGATION_AUX:
                end += 1
                continue

            # 2. Past polite でした immediately after negative ません (e.g. 食べませんでした)
            if (
                nxt_major == "助動詞"
                and nxt_surf == "でし"
                and end > start + 1
                and raw_morphemes[end - 1]["lemma"] in ("ぬ", "ん")
            ):
                end += 1
                continue

            # 3. Conjunctive te-form / ba / tari ends this single conjugated verb cleanly
            if (
                nxt_major == "助詞"
                and nxt_sub in ("接続助詞", "副助詞")
                and nxt_surf in _VERB_CONJUGATION_PARTICLES
            ):
                end += 1
                break

            break
        return end

    def tokenize(self, text: str) -> list[dict[str, Any]]:
        """
        Tokenize Japanese text into lossless display tokens:
        1. Merges reading-verified JMdict/curated idioms (e.g. ということで, よろしくお願いします).
        2. Groups per-verb/adjective conjugations (e.g. された, ありましたら, 落ち着いて, いられます).
        3. Resolves Godan potential forms (e.g. 手伝える -> 手伝う).
        4. Builds manga-style kanji-only <ruby> segments.
        """
        if not text:
            return []

        raw_morphemes = []
        for m in self._tokenizer.tokenize(text, self._mode):
            surface = m.surface()
            pos = m.part_of_speech()
            reading_raw = m.reading_form() or surface
            reading_hira = katakana_to_hiragana(reading_raw)
            lemma = m.dictionary_form() or surface
            is_word = self._is_word_morpheme(surface, pos)
            raw_morphemes.append(
                {
                    "surface": surface,
                    "reading": reading_hira,
                    "lemma": lemma,
                    "pos": pos,
                    "major_pos": pos[0] if pos else "",
                    "is_word": is_word,
                }
            )

        merged: list[dict[str, Any]] = []
        i = 0
        n = len(raw_morphemes)
        word_index = 1

        while i < n:
            m0 = raw_morphemes[i]
            if not m0["is_word"]:
                merged.append(
                    {
                        "index": None,
                        "surface": m0["surface"],
                        "reading": "",
                        "lemma": m0["surface"],
                        "pos": "",
                        "conjugation": "",
                        "is_word": False,
                        "is_phrase": False,
                        "has_kanji": False,
                        "segments": [{"text": m0["surface"], "ruby": None}],
                        "gloss": [],
                    }
                )
                i += 1
                continue

            # 1. Try longest reading-verified phrase match from 6 tokens down to 2 tokens
            matched_span: tuple[int, str, str, str] | None = None
            max_end = min(n, i + 6)
            for end in range(max_end, i + 1, -1):
                span = raw_morphemes[i:end]
                if any(not tok["is_word"] for tok in span):
                    continue
                combined_surface = "".join(tok["surface"] for tok in span)
                combined_reading = "".join(tok["reading"] for tok in span)
                if self._matches_phrase(combined_surface, combined_reading):
                    matched_span = (
                        end,
                        combined_surface,
                        combined_surface,
                        combined_reading,
                    )
                    break
                if len(span) >= 2 and span[-1]["lemma"] != span[-1]["surface"]:
                    lemma_surface = (
                        "".join(tok["surface"] for tok in span[:-1]) + span[-1]["lemma"]
                    )
                    if lemma_surface in CURATED_PHRASES:
                        matched_span = (
                            end,
                            combined_surface,
                            lemma_surface,
                            combined_reading,
                        )
                        break

            if matched_span is not None:
                end, combined_surface, matched_lemma, combined_reading = matched_span
                entry = self.lookup_jmdict(
                    combined_surface, matched_lemma, combined_reading, ""
                )
                final_reading = (
                    CURATED_PHRASES[combined_surface]["reading"]
                    if combined_surface in CURATED_PHRASES
                    else combined_reading
                )
                merged.append(
                    {
                        "index": word_index,
                        "surface": combined_surface,
                        "reading": final_reading,
                        "lemma": entry["lemma"] or matched_lemma,
                        "pos": entry["pos"] or "expression",
                        "conjugation": entry.get("extra_conjugation", ""),
                        "is_word": True,
                        "is_phrase": True,
                        "has_kanji": has_kanji(combined_surface),
                        "segments": build_ruby_segments(combined_surface, final_reading),
                        "gloss": entry["gloss"],
                    }
                )
                word_index += 1
                i = end
                continue

            # 2. Per-verb / per-adjective conjugation grouping (Option 1)
            if m0["major_pos"] in ("動詞", "形容詞"):
                conj_end = self._absorb_conjugation_end(raw_morphemes, i)
                if conj_end > i + 1:
                    span = raw_morphemes[i:conj_end]
                    combined_surface = "".join(tok["surface"] for tok in span)
                    combined_reading = "".join(tok["reading"] for tok in span)
                    head_lemma = m0["lemma"]
                    head_reading = m0["reading"]
                    entry = self.lookup_jmdict(
                        m0["surface"],
                        head_lemma,
                        head_reading,
                        m0["major_pos"],
                        m0["pos"][4] if len(m0["pos"]) > 4 else "",
                    )
                    conj_parts = []
                    if entry.get("extra_conjugation"):
                        conj_parts.append(entry["extra_conjugation"])
                    conj_parts.extend(_describe_conjugation_tail(span[1:]))

                    merged.append(
                        {
                            "index": word_index,
                            "surface": combined_surface,
                            "reading": combined_reading,
                            "lemma": entry["lemma"] or head_lemma,
                            "pos": entry["pos"] or m0["major_pos"],
                            "conjugation": " · ".join(conj_parts),
                            "is_word": True,
                            "is_phrase": False,
                            "has_kanji": has_kanji(combined_surface),
                            "segments": build_ruby_segments(
                                combined_surface, combined_reading
                            ),
                            "gloss": entry["gloss"],
                        }
                    )
                    word_index += 1
                    i = conj_end
                    continue

            # 3. Single standalone word / particle
            surface = m0["surface"]
            reading = m0["reading"]
            lemma = m0["lemma"]
            major_pos = m0["major_pos"]
            conj_type = m0["pos"][4] if len(m0["pos"]) > 4 else ""
            entry = self.lookup_jmdict(surface, lemma, reading, major_pos, conj_type)
            merged.append(
                {
                    "index": word_index,
                    "surface": surface,
                    "reading": reading,
                    "lemma": entry["lemma"] or lemma,
                    "pos": entry["pos"] or major_pos,
                    "conjugation": entry.get("extra_conjugation", ""),
                    "is_word": True,
                    "is_phrase": False,
                    "has_kanji": has_kanji(surface),
                    "segments": build_ruby_segments(surface, reading),
                    "gloss": entry["gloss"],
                }
            )
            word_index += 1
            i += 1

        return merged


_nlp_instance: JapaneseNLP | None = None


def get_nlp() -> JapaneseNLP:
    global _nlp_instance
    if _nlp_instance is None:
        _nlp_instance = JapaneseNLP()
    return _nlp_instance
