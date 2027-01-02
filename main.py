
import os
import json
import time
import subprocess
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageDraw, ImageFont

TODAY = datetime.now(ZoneInfo("Asia/Tokyo"))
DATE = TODAY.strftime("%Y-%m-%d")

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"

NAVY = "#142C4C"
BLUE = "#DCEFFA"
WHITE = "#FFFFFF"

ROOT = Path("posts") / DATE
ROOT.mkdir(parents=True, exist_ok=True)

IMAGE_PATH = ROOT / "post.jpg"
DATA_PATH = ROOT / "data.json"

TOPICS = [
    "AI活用術",
    "便利アプリ",
    "節約術",
    "大学生活",
    "勉強効率化",
    "スマホ便利機能",
    "ライフハック"
]

# 1. 投稿内容をAIで生成する
def generate_content():

    topic = TOPICS[TODAY.weekday()]

    history = []

    for path in Path("posts").glob("*/data.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        history.append(data["title"])

    prompt = f"""
あなたはLIFE PLUSのSNS運用担当者です。

テーマ：{topic}

過去の投稿：
{json.dumps(history[-60:], ensure_ascii=False)}

過去の投稿と重複しない内容を考えてください。
大学生や若者に役立つ情報を5つ紹介してください。

条件：
・日本語
・正確で実用的な情報
・確認できない数値や料金は書かない
・タイトルは22文字以内
・各見出しは16文字以内
・各説明は38文字以内
・投稿文章とハッシュタグも作る
・itemsは必ず5個
・JSON形式のみで出力

出力形式：
{{
  "title": "投稿タイトル",
  "items": [
    {{
      "heading": "見出し",
      "description": "説明"
    }}
  ],
  "caption": "投稿文章とハッシュタグ"
}}
"""

    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{MODEL}:generateContent"
    )

    response = requests.post(
        url,
        headers={"x-goog-api-key": GEMINI_API_KEY},
        json={
            "contents": [
                {"parts": [{"text": prompt}]}
            ],
            "generationConfig": {
                "responseMimeType": "application/json"
            }
        },
        timeout=120
    )

    response.raise_for_status()

    text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
    data = json.loads(text)

    if len(data["items"]) != 5:
        raise ValueError("紹介項目が5個ではありません")

    if len(data["title"]) > 22:
        raise ValueError("タイトルが長すぎます")

    for item in data["items"]:
        if len(item["heading"]) > 16 or len(item["description"]) > 38:
            raise ValueError("紹介文が長すぎます")

    return data


# 2. 日本語を画像内で折り返す
def wrap_text(draw, text, font, max_width):

    lines = []
    line = ""

    for char in text:

        if draw.textlength(line + char, font=font) > max_width:
            lines.append(line)
            line = char
        else:
            line += char

    if line:
        lines.append(line)

    return "\n".join(lines)


# 3. 投稿画像を作成する
def create_image(data):

    img = Image.new("RGB", (1080, 1350), NAVY)
    draw = ImageDraw.Draw(img)

    title_font = ImageFont.truetype(BOLD, 54)
    heading_font = ImageFont.truetype(BOLD, 38)
    body_font = ImageFont.truetype(FONT, 30)
    small_font = ImageFont.truetype(FONT, 25)
    number_font = ImageFont.truetype(BOLD, 38)

    draw.text(
        (60, 35),
        "LIFE PLUS  |  保存版",
        font=small_font,
        fill=BLUE
    )

    draw.multiline_text(
        (60, 90),
        wrap_text(draw, data["title"], title_font, 960),
        font=title_font,
        fill=WHITE,
        spacing=8
    )

    for i, item in enumerate(data["items"]):

        y = 260 + i * 190

        draw.rounded_rectangle(
            (50, y, 1030, y + 170),
            radius=24,
            fill=WHITE
        )

        draw.ellipse(
            (75, y + 25, 155, y + 105),
            fill=NAVY
        )

        draw.text(
            (115, y + 65),
            f"{i + 1:02}",
            font=number_font,
            fill=WHITE,
            anchor="mm"
        )

        draw.text(
            (180, y + 15),
            item["heading"],
            font=heading_font,
            fill=NAVY
        )

        description = wrap_text(
            draw,
            item["description"],
            body_font,
            800
        )

        draw.multiline_text(
            (180, y + 75),
            description,
            font=body_font,
            fill=NAVY,
            spacing=6
        )

    draw.text(
        (60, 1245),
        "LIFE PLUS｜暮らしの便利帳",
        font=small_font,
        fill=WHITE
    )

    draw.text(
        (60, 1290),
        "保存してあとで見返そう",
        font=small_font,
        fill=BLUE
    )

    img.save(IMAGE_PATH, quality=92)


# 4. GitHubに画像と投稿履歴を保存する
def save_to_github():

    subprocess.run(
        ["git", "config", "user.name", "lifeplus-bot"],
        check=True
    )

    subprocess.run(
        ["git", "config", "user.email", "bot@users.noreply.github.com"],
        check=True
    )

    subprocess.run(
        ["git", "add", "posts/"],
        check=True
    )

    result = subprocess.run(
        ["git", "diff", "--cached", "--quiet"]
    )

    if result.returncode == 1:
        subprocess.run(
            ["git", "commit", "-m", f"Post {DATE}"],
            check=True
        )

        subprocess.run(["git", "push"], check=True)


# 5. Meta APIとの通信
def meta_request(path, token, method="POST", **params):

    version = os.environ["META_API_VERSION"]

    url = f"https://graph.facebook.com/{version}/{path}"

    response = requests.request(
        method,
        url,
        headers={"Authorization": f"Bearer {token}"},
        params=params if method == "GET" else None,
        data=params if method == "POST" else None,
        timeout=60
    )

    if not response.ok:
        error = response.json().get("error", {})
        raise RuntimeError(
            f"Meta API error: {error.get('code')}, "
            f"subcode: {error.get('error_subcode')}"
        )

    return response.json()


# 6. Instagramへ投稿
def post_instagram(image_url, caption, state):

    account_id = os.environ["INSTAGRAM_ID"]
    token = os.environ["META_ACCESS_TOKEN"]

    if not state.get("instagram_container"):

        result = meta_request(
            f"{account_id}/media",
            token,
            image_url=image_url,
            caption=caption
        )

        state["instagram_container"] = result["id"]
        save_state(state)

    container_id = state["instagram_container"]

    for _ in range(24):

        status = meta_request(
            container_id,
            token,
            method="GET",
            fields="status_code"
        )["status_code"]

        if status == "PUBLISHED":
            return "already_published"

        if status == "FINISHED":
            break

        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram: {status}")

        time.sleep(5)

    else:
        raise RuntimeError("画像処理のタイムアウト")

    result = meta_request(
        f"{account_id}/media_publish",
        token,
        creation_id=container_id
    )

    return result["id"]


# 7. Facebookへ投稿
def post_facebook(image_url, caption):

    page_id = os.environ["FACEBOOK_PAGE_ID"]
    token = os.environ["META_ACCESS_TOKEN"]

    pages = meta_request(
        "me/accounts",
        token,
        method="GET",
        fields="id,access_token"
    )

    page_token = next(
        (p["access_token"] for p in pages["data"]
         if p["id"] == page_id),
        None
    )

    if not page_token:
        raise RuntimeError("Facebookページトークンがありません")

    result = meta_request(
        f"{page_id}/photos",
        page_token,
        url=image_url,
        message=caption,
        published="true"
    )

    return result["id"]
# 8. 投稿状況を記録する
STATE_PATH = ROOT / "state.json"

def save_state(state):

    STATE_PATH.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    save_to_github()


# 9. 全体を実行する
def main():

    if DATA_PATH.exists():
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    else:
        data = generate_content()

        DATA_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    create_image(data)

    print("画像・文章の作成完了")
    print(data["caption"])

    # テスト時はSNSに投稿しない
    if os.getenv("PUBLISH", "false").lower() != "true":
        return

    save_to_github()

    repo = os.environ["GITHUB_REPOSITORY"]
    branch = os.environ["GITHUB_REF_NAME"]

    image_url = (
        f"https://raw.githubusercontent.com/"
        f"{repo}/{branch}/{IMAGE_PATH.as_posix()}"
    )

    # 公開URLが利用可能になるまで待機
    for _ in range(12):
        response = requests.get(image_url, timeout=30)
        if response.ok:
            break
        time.sleep(5)
    else:
        raise RuntimeError("画像URLを取得できません")

    state = {}

    if STATE_PATH.exists():
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))

    if not state.get("instagram_id"):

        state["instagram_id"] = post_instagram(
            image_url, data["caption"], state
        )

        save_state(state)
        print("Instagram投稿完了")

    if not state.get("facebook_id"):

        if state.get("facebook_pending"):
            raise RuntimeError("Facebookの投稿状況を手動確認してください")

        state["facebook_pending"] = True
        save_state(state)

        state["facebook_id"] = post_facebook(
            image_url, data["caption"]
        )

        state["facebook_pending"] = False
        save_state(state)

        print("Facebook投稿完了")


if __name__ == "__main__":
    main()
