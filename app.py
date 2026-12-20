import streamlit as st
import spotipy
from spotipy.oauth2 import SpotifyClientCredentials
from openai import OpenAI
import os
import requests
import base64
from dotenv import load_dotenv

# --- 1. 準備と設定 ---
load_dotenv()

sp = spotipy.Spotify(client_credentials_manager=SpotifyClientCredentials(
    client_id=os.environ.get("SPOTIPY_CLIENT_ID", ""),
    client_secret=os.environ.get("SPOTIPY_CLIENT_SECRET", "")
))

client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
openai_api_key = os.environ.get("OPENAI_API_KEY", "")

# 履歴保存用のセッション初期化
if "history" not in st.session_state:
    st.session_state.history = []

# --- 2. 画面とタブの作成 ---
st.title("音楽×感性×マンガ")

tab_generate, tab_history = st.tabs(["🎨 マンガを作成する", "📜 生成履歴を見る"])

# =========================================================
# タブ1: マンガを作成する
# =========================================================
with tab_generate:
    st.write("曲名と感性インプットから、Spotifyデータと連携してカラーマンガを自動生成します！")

    # Step 1: 基本情報（曲名・アーティスト・言語・コマ数）
    col_song, col_artist = st.columns(2)
    with col_song:
        song_name = st.text_input("曲名（必須）", placeholder="例: カブトムシ")
    with col_artist:
        artist_name_input = st.text_input("アーティスト名（任意）", placeholder="例: aiko")

    col_lang, col_panels = st.columns(2)
    with col_lang:
        lang_option = st.selectbox(
            "マンガ内のセリフ・歌詞の言語",
            ["日本語 (邦楽向け)", "英語 (洋楽・K-POP向け)", "自動判定 (曲の雰囲気に合わせる)"]
        )
    with col_panels:
        num_panels = st.slider("コマ数の選択", min_value=1, max_value=10, value=4, help="1〜10コマの中から自由に選択できます")

    st.divider()

    # Step 2: 感性インプット（7つの感情選択 ＆ カラーピッカー ＋ 指定なし機能）
    st.subheader("💡 楽曲の雰囲気・感性インプット")
    
    col_emotion, col_color = st.columns([2, 1])
    
    with col_emotion:
        emotion_option = st.selectbox(
            "① 楽曲から感じ取る主な感情カテゴリー",
            [
                "指定なし (AIに自動おまかせ)",
                "歓喜・爽快 (明るい / ハイテンション / 躍動感)",
                "情熱・激しい (ロック / 葛藤 / 強い意志)",
                "切ない・エモい (失恋 / 寂しさ / 涙)",
                "癒やし・穏やか (チル / アコースティック / ぬくもり)",
                "幻想的・神秘 (静寂 / 夜空 / 夢の中)",
                "レトロ・哀愁 (ノスタルジック / 夕暮れ / 追憶)",
                "あたたかい・幸福 (愛おしさ / 日常 / ほのぼの)"
            ]
        )
    
    with col_color:
        st.write("② 曲のイメージカラー選択")
        use_custom_color = st.checkbox("カラーを指定する", value=False)
        if use_custom_color:
            selected_color = st.color_picker("イメージカラー", "#1E90FF")
        else:
            selected_color = "指定なし (AIにおまかせ)"

    # Step 3: 細かい感想・独自の解釈（任意）
    user_impression = st.text_area(
        "③ 細かい感想や独自の解釈・シーン指定（任意）",
        placeholder="例: 少し背の高い相手を見上げる恋心、甘く切ない想いの深まり。（空欄可）"
    )

    if st.button("マンガを生成する！"):
        if song_name:
            
            # --- 3. Spotify APIから楽曲データを取得 ---
            with st.spinner("Spotify APIから楽曲データを取得中..."):
                try:
                    search_query = f"{song_name} {artist_name_input}".strip()
                    results = sp.search(q=search_query, limit=1)
                    items = results.get('tracks', {}).get('items', [])
                    
                    if items:
                        track = items[0]
                        track_title = track.get('name', song_name)
                        artists = track.get('artists', [{}])
                        artist_name = artists[0].get('name', artist_name_input) if artists else artist_name_input
                        popularity = track.get('popularity', 75)
                        duration_sec = int(track.get('duration_ms', 200000) / 1000)
                        is_explicit = track.get('explicit', False)
                        
                        album_images = track.get('album', {}).get('images', [])
                        album_cover = album_images[0].get('url') if album_images else None
                        
                        st.success(f"🎵 『{track_title} / {artist_name}』を取得しました！")
                        st.caption(f"📊 人気度: {popularity}/100 ｜ 長さ: {duration_sec}秒 ｜ インパクト: {'高' if is_explicit else '標準'}")
                        if album_cover:
                            st.image(album_cover, width=120)
                    else:
                        st.error("曲が見つかりませんでした。入力内容を確認してください。")
                        st.stop()
                except Exception as e:
                    st.error(f"Spotify APIエラー: {e}")
                    st.stop()

            # --- 4. テキストAI (gpt-4o-mini) で構成作成（「指定なし」の条件分岐対応） ---
            with st.spinner(f"【{num_panels}コマ構成】感性パラメータを解析して構成案を作成中..."):
                
                if "日本語" in lang_option:
                    lang_instruction = f"吹き出し（speech bubbles）には、楽曲『{track_title}』の実際の歌詞フレーズやキーワード（日本語）を複数コマに分けて配置してください。"
                elif "英語" in lang_option:
                    lang_instruction = "吹き出しには、歌詞やテーマに沿った英語のキーフレーズ・単語を複数コマに分けて配置してください。"
                else:
                    lang_instruction = "曲の言語に合わせて、実際の歌詞フレーズや単語を複数の吹き出しに散りばめて配置してください。"

                # 感情のプロンプト処理
                if "指定なし" in emotion_option:
                    emotion_instruction = "特定感情の指定なし（楽曲『" + track_title + "』自体の世界観やメロディからAIが最も適した感情トーンを表現してください）"
                    emotion_prompt_part = "balanced fitting emotion matching the song"
                else:
                    emotion_instruction = f"選択感情カテゴリー: {emotion_option}"
                    emotion_prompt_part = f"emotion mood: {emotion_option}"

                # カラーのプロンプト処理
                if use_custom_color:
                    color_instruction = f"指定イメージカラー（HEXコード）: {selected_color}（画面全体のメインカラーとして強く反映）"
                    color_prompt_part = f"primary color palette hex {selected_color}"
                else:
                    color_instruction = "イメージカラーの指定なし（楽曲の雰囲気に合わせてAIが最も適したカラーパレットを選択してください）"
                    color_prompt_part = "harmonious color palette suitable for the song mood"

                impression_text = user_impression if user_impression.strip() else "特になし"

                system_prompt = f"""
                あなたはプロのマンガ構成作家です。
                楽曲『{track_title} ({artist_name})』と、以下の感性インプットに基づいて【{num_panels}コマカラーマンガ】の構成を作成してください。

                【感性インプット】
                ・指定コマ数: {num_panels}コマ構成
                ・{emotion_instruction}
                ・{color_instruction}
                ・詳細な感想・解釈: {impression_text}
                ・楽曲熱量（Popularity）: {popularity}/100

                【絶対条件】
                1. **感情とカラーの表現**:
                   インプット指示（指定がある場合はその色彩・感情、指定なしの場合は楽曲本来の雰囲気）に基づき、10コマ全体で表現してください。
                2. **{num_panels}コマレイアウト**:
                   1枚の画像内に正確に{num_panels}個のコマ（{num_panels} distinct panels）を配置すること。{"斜めのコマ割りや台形コマを含むメリハリのあるダイナミックなレイアウトにすること。" if num_panels > 1 else "単一の印象的なフルサイズコマとして配置すること。"}
                3. **ストーリーとキャラクターの一貫性**:
                   全{num_panels}コマで同一の主人公（同じ外見・衣装）が登場し、連続したストーリーを展開すること。
                4. **歌詞フレーズの盛り込み**:
                   {lang_instruction}

                以下のフォーマットで出力してください。

                [出力フォーマット]
                ---SCRIPT---
                (1コマ目から{num_panels}コマ目までの各コマのセリフや歌詞フレーズを改行して出力してください)
                1コマ目: [セリフや歌詞フレーズ]
                ...
                {num_panels}コマ目: [セリフや歌詞フレーズ]
                ---PROMPT---
                [1枚のキャンバスに{num_panels}コマのレイアウト（{num_panels} distinct panels with dynamic manga frames）、{color_prompt_part}、{emotion_prompt_part}、同一主人公の連続ストーリー、歌詞セリフ入りフルカラーアニメ風マンガを描画するための詳細な英文プロンプト]
                """
                
                response = client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": system_prompt}]
                )
                
                full_text = response.choices[0].message.content.strip()
                
                script_part = ""
                manga_prompt = ""
                
                if "---PROMPT---" in full_text:
                    parts = full_text.split("---PROMPT---")
                    script_part = parts[0].replace("---SCRIPT---", "").strip()
                    manga_prompt = parts[1].strip()
                else:
                    manga_prompt = full_text

                st.write(f"✅ 【{num_panels}コマ】の構成案が完成しました！作画に入ります...")

            # --- 5. 画像生成AI (gpt-image-2.5-sunburst) で作画 ---
            with st.spinner(f"gpt-image-2.5-sunburst が【{num_panels}コマカラーマンガ】を作画中... (数十秒かかります)"):
                headers = {
                    "Authorization": f"Bearer {openai_api_key}",
                    "Content-Type": "application/json"
                }
                
                try:
                    payload = {
                        "model": "gpt-image-2.5-sunburst",
                        "prompt": f"Full color {num_panels}-panel manga page layout, {num_panels} distinct panel layout, {color_prompt_part}, {emotion_prompt_part}, dynamic manga paneling with diagonal lines and trapezoidal frames, coherent sequential narrative story arc with consistent character appearance, bold legible speech bubbles with lyrics, high visual quality. {manga_prompt}",
                        "n": 1,
                        "size": "1024x1024",
                        "quality": "low"
                    }
                    
                    res = requests.post(
                        "https://api.openai.com/v1/images/generations",
                        headers=headers,
                        json=payload
                    )
                    
                    if res.status_code == 200:
                        res_json = res.json()
                        data_item = res_json.get("data", [{}])[0]
                        
                        image_data = None
                        if "b64_json" in data_item and data_item["b64_json"]:
                            image_data = base64.b64decode(data_item["b64_json"])
                        elif "url" in data_item and data_item["url"]:
                            image_data = data_item["url"]
                        
                        if image_data:
                            color_caption_text = f"メインカラー: {selected_color}" if use_custom_color else "メインカラー: AI自動判定"
                            st.image(image_data, caption=f"生成された{num_panels}コマカラーマンガ ({color_caption_text})", use_container_width=True)
                            
                            if script_part:
                                with st.expander("📖 各コマの歌詞フレーズ・セリフ一覧（クリックで開く）", expanded=True):
                                    st.markdown(script_part)

                            # 履歴データとして保存
                            st.session_state.history.append({
                                "input_song": song_name,
                                "input_artist": artist_name_input,
                                "input_lang": lang_option,
                                "input_num_panels": num_panels,
                                "input_emotion": emotion_option,
                                "input_color": selected_color,
                                "input_impression": user_impression or "なし",
                                "track_title": track_title,
                                "artist_name": artist_name,
                                "album_cover": album_cover,
                                "image_data": image_data,
                                "script_part": script_part
                            })
                            
                            st.balloons()
                            st.success("🎉 カラーマンガが完成しました！「生成履歴を見る」タブからも確認できます。")
                        else:
                            st.error(f"画像表示失敗: {data_item}")
                    else:
                        st.error(f"通信エラー詳細: {res.text}")
                except Exception as e:
                    st.error(f"システムエラー: {e}")

        else:
            st.warning("「曲名」を入力してください。")


# =========================================================
# タブ2: 生成履歴を見る
# =========================================================
with tab_history:
    st.subheader("📜 過去の生成履歴")
    
    if not st.session_state.history:
        st.info("まだ生成履歴がありません。「マンガを作成する」タブから生成してみてください！")
    else:
        st.caption(f"全 {len(st.session_state.history)} 件の履歴")
        
        for idx, item in enumerate(reversed(st.session_state.history)):
            history_num = len(st.session_state.history) - idx
            num_p = item.get('input_num_panels', 10)
            
            with st.expander(f"第 {history_num} 回生成：『{item['track_title']} / {item['artist_name']}』({num_p}コマ)", expanded=(idx==0)):
                
                st.markdown("### 📝 生成前の入力情報")
                col_h1, col_h2 = st.columns(2)
                with col_h1:
                    st.write(f"**曲名:** {item['input_song']}")
                    st.write(f"**アーティスト名:** {item['input_artist'] or '未指定'}")
                    st.write(f"**言語設定:** {item['input_lang']}")
                    st.write(f"**設定コマ数:** {num_p}コマ")
                with col_h2:
                    st.write(f"**感情カテゴリー:** {item['input_emotion']}")
                    st.write(f"**イメージカラー:** {item['input_color']}")
                    if "指定なし" not in str(item['input_color']):
                        st.color_picker("選択されたカラー", item['input_color'], disabled=True, key=f"cp_{history_num}")
                
                st.write(f"**詳細な感想・解釈:**")
                st.info(item['input_impression'])
                
                st.divider()
                
                st.markdown("### 🖼️ 生成されたマンガ画像")
                st.image(item['image_data'], caption=f"『{item['track_title']}』{num_p}コマカラーマンガ", use_container_width=True)
                
                if item['script_part']:
                    st.markdown("### 📖 各コマの歌詞・セリフ一覧")
                    st.markdown(item['script_part'])