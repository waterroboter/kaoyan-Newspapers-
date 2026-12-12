#!/usr/bin/env python3
"""
28考研英语一同源外刊 · GitHub Actions 每日自动抓取与中文翻译脚本（仅用 Python 标准库，零依赖）
每天北京时间 00:05 在 GitHub 海外服务器运行，更新 daily_articles.json，国内用户免翻墙秒开。
"""
import datetime
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (compatible; KaoyanEng1Bot/1.0; +https://github.com/waterroboter/kaoyan-Newspapers-)"

FEEDS = [
    ("atlantic", "The Atlantic 大西洋月刊 · 英语一", "社会", "https://www.theatlantic.com/feed/all/"),
    ("sixthtone", "Sixth Tone 第六声 · 中国深度", "社会", "https://www.sixthtone.com/rss"),
    ("time", "Time 时代周刊 · 英语一", "商业", "https://time.com/feed/"),
    ("scmp_tech", "SCMP 南华早报 · 中国科技", "科技", "https://www.scmp.com/rss/36/feed"),
    ("guardian_opinion", "The Guardian 卫报·评论 · 英语一", "社会", "https://www.theguardian.com/uk/commentisfree/rss"),
    ("scmp_china", "SCMP 南华早报 · 中国观察", "经济", "https://www.scmp.com/rss/4/feed"),
    ("guardian_science", "The Guardian 卫报·科学 · 英语一", "科技", "https://www.theguardian.com/science/rss"),
    ("guardian_biz", "The Guardian 卫报·商业 · 英语一", "经济", "https://www.theguardian.com/uk/business/rss"),
]


def http_json(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def translate_zh(text):
    text = (text or "").strip()
    if not text:
        return ""
    try:
        q = urllib.parse.quote(text[:480])
        data = http_json(f"https://api.mymemory.translated.net/get?q={q}&langpair=en|zh-CN", timeout=10)
        res = (data.get("responseData") or {}).get("translatedText", "").strip()
        if res and "MYMEMORY WARNING" not in res.upper():
            return res
    except Exception:
        pass
    return ""


def strip_html_paragraphs(raw_html):
    text = re.sub(r"<(script|style|figure|figcaption|aside|iframe)[^>]*>.*?</\1>", " ", raw_html or "", flags=re.S | re.I)
    p_matches = re.findall(r"<p[^>]*>(.*?)</p>", text, flags=re.S | re.I)
    paras = []
    for p in p_matches:
        clean = html.unescape(re.sub(r"<[^>]+>", " ", p))
        clean = re.sub(r"\s+", " ", clean).strip()
        if len(clean) >= 65 and not re.match(r"^(read more|continue reading|sign up)", clean, re.I):
            paras.append(clean)
    if len(paras) < 2:
        plain = html.unescape(re.sub(r"<[^>]+>", " ", text))
        plain = re.sub(r"\s+", " ", plain).strip()
        sents = re.findall(r"[^.!?]+[.!?]+", plain) or [plain]
        paras = []
        for i in range(0, len(sents), 3):
            chunk = " ".join(s.strip() for s in sents[i : i + 3]).strip()
            if len(chunk) > 45:
                paras.append(chunk)
    selected, wc_total = [], 0
    for p in paras:
        wc = len(re.findall(r"[A-Za-z]+", p))
        if len(selected) >= 8 or (wc_total >= 520 and len(selected) >= 4):
            break
        selected.append(p)
        wc_total += wc
    return selected, wc_total


def infer_category(text, fallback):
    low = (text or "").lower()
    if re.search(r"\b(ai|artificial intelligence|algorithm|robot|chip|software|digital|cyber|science|climate|gene|brain)\b", low):
        return "科技"
    if re.search(r"\b(market|economy|inflation|bank|trade|gdp|fiscal|tariff|recession|wage)\b", low):
        return "经济"
    if re.search(r"\b(company|brand|startup|retail|consumer|ceo|profit|business|industry)\b", low):
        return "商业"
    return fallback


def extract_press_photo(item):
    urls = []
    enc = item.get("enclosure") or {}
    if isinstance(enc, dict):
        media = enc.get("media") or []
        if isinstance(media, list):
            for m in sorted(media, key=lambda x: int(x.get("width") or 0), reverse=True):
                if isinstance(m, dict) and m.get("link"):
                    urls.append(m["link"])
        if enc.get("link"):
            urls.append(enc["link"])
        if enc.get("thumbnail"):
            urls.append(enc["thumbnail"])
    if item.get("thumbnail"):
        urls.append(item["thumbnail"])
    raw = (item.get("content") or "") + " " + (item.get("description") or "")
    m = re.search(r'<img[^>]+src=["\'](https://[^"\']+)["\']', raw, re.I)
    if m:
        urls.append(m.group(1))
    for u in urls:
        if isinstance(u, str) and u.startswith("https://") and "width=140" not in u and not re.search(r"pixel|tracker|logo|icon", u, re.I):
            return u
    return ""


def detect_long_sentences(para_text):
    sents = re.findall(r"[^.!?]+[.!?]+", para_text)
    for s in sents:
        t = s.strip()
        wc = len(re.findall(r"[A-Za-z]+", t))
        m = re.search(r"\b(which|that|although|whereas|while|because|despite|whose)\b", t, re.I)
        if wc >= 26 and m:
            cw = m.group(1)
            return [{
                "snippet": t,
                "backbone": f"英语一长难句拆解提示：先定位主句谓语动词，再剥离由 {cw} 引导的从句与插入成分。",
                "structure": [{
                    "label": f"英语一长难句自动识别（{wc}词）",
                    "text": t,
                    "desc": f"检测到复合从句连接词「{cw}」，结构贴近考研英语一阅读与翻译真题。"
                }],
                "grammarTip": f"考研英语一高频长难句策略：先抓主干（主+谓+宾），再将 {cw} 从句拆分顺译。",
                "polishedTrans": translate_zh(t) or "（可查看本段完整中文译文）"
            }]
    return []


def main():
    out_path = "daily_articles.json"
    existing = []
    if os.path.exists(out_path):
        try:
            existing = json.load(open(out_path, encoding="utf-8"))
            if not isinstance(existing, list):
                existing = []
        except Exception:
            existing = []

    # Beijing time (UTC+8)
    now_bj = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=8)
    today_key = now_bj.strftime("%Y-%m-%d")
    exam_date = datetime.date(2027, 12, 18)
    days_left = max(0, (exam_date - now_bj.date()).days)

    # Skip if today's article already fetched
    if any(a.get("syncedDate") == today_key for a in existing):
        print(f"Already synced for {today_key}, skipping.")
        return

    seen_titles = {a.get("title", "").strip().lower() for a in existing}
    offset = days_left % len(FEEDS)
    ordered_feeds = FEEDS[offset:] + FEEDS[:offset]

    new_article = None
    for _, source_name, default_cat, rss_url in ordered_feeds:
        try:
            api_url = "https://api.rss2json.com/v1/api.json?rss_url=" + urllib.parse.quote(rss_url, safe="")
            data = http_json(api_url)
            if data.get("status") != "ok":
                continue
            for item in data.get("items") or []:
                title = html.unescape((item.get("title") or "").strip())
                if not title or title.lower() in seen_titles:
                    continue
                paras_raw, wc_total = strip_html_paragraphs(item.get("content") or item.get("description") or "")
                min_wc = 85 if source_name.startswith(("Sixth Tone", "SCMP")) else 160
                if wc_total < min_wc or not paras_raw:
                    continue

                zh_title = translate_zh(title) or "28考研英语一同源外刊精读"
                category = infer_category(title + " " + paras_raw[0], default_cat)
                paragraphs = []
                for idx, ptxt in enumerate(paras_raw):
                    zh_p = translate_zh(ptxt)
                    time.sleep(0.25)
                    paragraphs.append({
                        "id": f"p{idx + 1}",
                        "text": ptxt,
                        "translation": zh_p,
                        "phrases": [],
                        "longSentences": detect_long_sentences(ptxt),
                    })

                first_sent = (re.findall(r"[^.!?]+[.!?]+", paragraphs[0]["text"]) or [paragraphs[0]["text"]])[0].strip()
                last_sent = (re.findall(r"[^.!?]+[.!?]+", paragraphs[-1]["text"]) or [paragraphs[-1]["text"]])[0].strip()
                questions = [
                    {
                        "id": "aq1",
                        "type": "英语一·主旨题",
                        "stem": "Based on the opening paragraph and headline, what is the central focus of this passage?",
                        "options": [
                            {"key": "A", "text": title},
                            {"key": "B", "text": "A purely fictional narrative unrelated to contemporary debate."},
                            {"key": "C", "text": "A step-by-step repair guide for consumer hardware."},
                            {"key": "D", "text": "A dismissal of analytical journalism in modern society."},
                        ],
                        "answer": "A",
                        "evidencePara": "p1",
                        "explanation": f"定位首段（P1）与标题：文章开篇即聚焦「{title}」（首句线索：{first_sent[:90]}...），故选 A。",
                    },
                    {
                        "id": "aq2",
                        "type": "英语一·结构推理题",
                        "stem": f"How does the concluding paragraph (P{len(paragraphs)}) function within the author's overall argument?",
                        "options": [
                            {"key": "A", "text": "It abandons the opening topic to introduce unrelated trivia."},
                            {"key": "B", "text": "It synthesizes the discussion and offers a concluding perspective."},
                            {"key": "C", "text": "It repeats the title word-for-word without elaboration."},
                            {"key": "D", "text": "It lists bibliographic references without commentary."},
                        ],
                        "answer": "B",
                        "evidencePara": f"p{len(paragraphs)}",
                        "explanation": f"定位末段（P{len(paragraphs)}）：末段收束全文核心观点（{last_sent[:90]}...），符合考研英语一外刊经典行文结构。",
                    },
                ]

                new_article = {
                    "id": f"daily-{today_key}",
                    "day": f"距28考研 {days_left}天",
                    "category": category,
                    "source": source_name,
                    "sourceUrl": item.get("link") or "",
                    "title": title,
                    "subtitle": zh_title,
                    "cover": extract_press_photo(item),
                    "wordCount": wc_total,
                    "readMin": max(2, round(wc_total / 170)),
                    "difficulty": 3,
                    "syllabusCount": 0,
                    "featured": True,
                    "isAutoSynced": True,
                    "syncedDate": today_key,
                    "paragraphs": paragraphs,
                    "questions": questions,
                }
                break
        except Exception as e:
            print("Feed error:", source_name, e)
            continue
        if new_article:
            break

    if new_article:
        existing.insert(0, new_article)
        existing = existing[:60]
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)
        print(f"SYNCED_OK: {new_article['title']} ({new_article['wordCount']} words)")
    else:
        print("No new article fetched today.")


if __name__ == "__main__":
    main()
