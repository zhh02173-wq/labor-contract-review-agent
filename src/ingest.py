"""按「条」把法规 docx 切成 JSONL。

用法：
    python src/ingest.py --raw data/raw --out data/laws.jsonl
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import zipfile
from pathlib import Path

DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "三": 3, "四": 4,
          "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
UNITS = {"十": 10, "百": 100, "千": 1000}

ART = re.compile(r"^(第[一二三四五六七八九十百零〇]+条)[\u3000\s]*(.*)$", re.S)
CHAP = re.compile(r"^(第[一二三四五六七八九十]+章)[\u3000\s]*(.*)$", re.S)
SECT = re.compile(r"^第[一二三四五六七八九十]+节")


def cn2int(s: str) -> int | None:
    if s.isdigit():
        return int(s)
    total = section = num = 0
    for ch in s:
        if ch in DIGITS:
            num = DIGITS[ch]
        elif ch in UNITS:
            section += (num or 1) * UNITS[ch]
            num = 0
        else:
            return None
    return total + section + num


def paragraphs(path: Path) -> list[str]:
    """从 docx 里抽出非空段落文字。"""
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    out = []
    for p in re.findall(r"<w:p\b[^>]*>(.*?)</w:p>", xml, re.S):
        p = re.sub(r"<w:br\s*/>", "\n", p)
        raw = "".join(re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", p, re.S))
        t = html.unescape(raw).strip()
        if t:
            out.append(t)
    return out


def clean_chapter(m: re.Match) -> str:
    """「第八章　附　　则」→「第八章 附则」。"""
    title = re.sub(r"[\u3000\s]+", "", m.group(2))
    return f"{m.group(1)} {title}" if title else m.group(1)


def find_version(paras: list[str]) -> str | None:
    """取文档开头最后一个日期，即修正日期。"""
    dates = re.findall(r"(\d{4})年(\d{1,2})月(\d{1,2})日", " ".join(paras[:3]))
    if not dates:
        return None
    y, m, d = dates[-1]
    return f"{y}-{int(m):02d}-{int(d):02d}"


def split_articles(paras: list[str], law: str) -> list[dict]:
    start = next((i for i, p in enumerate(paras) if ART.match(p)), None)
    if start is None:
        raise ValueError(f"{law}: 没找到任何「第X条」")

    chapter = None
    for j in range(start - 1, -1, -1):
        m = CHAP.match(paras[j])
        if m:
            chapter = clean_chapter(m)
            break

    records: list[dict] = []
    cur: dict | None = None
    for p in paras[start:]:
        if SECT.match(p):
            continue
        m = ART.match(p)
        if m:
            no = cn2int(m.group(1)[1:-1])
            if cur is None or no == cur["article_no"] + 1:
                if cur:
                    records.append(cur)
                cur = {"law": law, "article": m.group(1), "article_no": no,
                       "chapter": chapter, "text": m.group(2).strip()}
                continue
            print(f"[警告] {m.group(1)} 出现在第{cur['article_no']}条内，当续行处理",
                  file=sys.stderr)
        mc = CHAP.match(p)
        if mc:
            chapter = clean_chapter(mc)
            if cur:
                records.append(cur)
                cur = None
            continue
        if cur is not None:
            cur["text"] += "\n" + p
    if cur:
        records.append(cur)
    return records


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="law")
    ap.add_argument("--out", default="data/laws.jsonl")
    args = ap.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    raw = Path(args.raw)
    files = sorted(p for p in raw.iterdir() if p.suffix.lower() == ".docx")
    if not files:
        print(f"[错误] {raw} 里没有 .docx", file=sys.stderr)
        return 1

    all_records, problems = [], []
    for f in files:
        law = f.stem
        paras = paragraphs(f)
        version = find_version(paras)
        recs = split_articles(paras, law)
        for r in recs:
            r["version"] = version
        all_records.extend(recs)
        nums = [r["article_no"] for r in recs]
        if nums != list(range(1, len(recs) + 1)):
            problems.append(f"{law}: 编号不连续")
        empty = [r["article"] for r in recs if not r["text"]]
        if empty:
            problems.append(f"{law}: 空正文 {empty}")
        print(f"[ok] {law}: {len(recs)} 条, version={version}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for r in all_records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"\n总条数: {len(all_records)}")
    print(f"检查: {'通过' if not problems else '有问题'}")
    for p in problems:
        print("  -", p)
    print(f"已写入: {out}")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
