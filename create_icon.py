from PIL import Image, ImageDraw, ImageFilter

def create_modern_glowing_icon():
    # --- 1. 設定 ---
    # サイズ設定 (Windowsアイコンの標準)
    size = (256, 256)

    # 色設定
    # 背景: 完全に不透明な深いダークブルー
    bg_color = (20, 20, 30, 255)
    # アクセント: ネオンシアン
    accent_color = (0, 255, 213)

    # グロー（発光）の設定
    glow_radius = 12  # ぼかしの強さ（大きいほど広く光る）
    # グローの色（アクセントカラーと同じだが、少し透明度を下げるとなじみが良い）
    glow_color_rgba = (accent_color[0], accent_color[1], accent_color[2], 150)

    # --- 2. レイヤーの準備 ---
    # 最終的な合成用のベース画像（背景色で塗りつぶし）
    # ※背景を透明にしたい場合は bg_color を (0,0,0,0) にしてください
    base_image = Image.new("RGBA", size, bg_color)

    # ネオンの本体を描画する透明なレイヤー
    shape_layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(shape_layer)

    # --- 3. デザイン描画 (元のコードと同じロジック) ---
    # 中心座標
    cx, cy = size[0] // 2, size[1] // 2

    # バーの設定
    bar_width = 30
    gap = 20
    radius = 15

    # 真ん中の長いバー
    h_center = 140
    draw.rounded_rectangle(
        (cx - bar_width//2, cy - h_center//2, cx + bar_width//2, cy + h_center//2),
        radius=radius, fill=accent_color
    )

    # 左のバー
    h_side = 90
    offset_x = bar_width + gap
    draw.rounded_rectangle(
        (cx - offset_x - bar_width//2, cy - h_side//2, cx - offset_x + bar_width//2, cy + h_side//2),
        radius=radius, fill=accent_color
    )

    # 右のバー
    draw.rounded_rectangle(
        (cx + offset_x - bar_width//2, cy - h_side//2, cx + offset_x + bar_width//2, cy + h_side//2),
        radius=radius, fill=accent_color
    )

    # --- 4. グロー効果の作成と合成 ---

    # 手順A: グロー用のレイヤーを作成
    # shape_layerをコピーし、不透明部分をグロー色で塗りつぶす（シルエット化）
    glow_layer = Image.new("RGBA", size, (0,0,0,0))
    glow_draw = ImageDraw.Draw(glow_layer)
    # shape_layerのアルファチャンネルをマスクとして使用
    glow_draw.bitmap((0,0), shape_layer, fill=glow_color_rgba)

    # 手順B: グローレイヤーをぼかす
    glow_layer_blurred = glow_layer.filter(ImageFilter.GaussianBlur(radius=glow_radius))

    # 手順C: レイヤーを順番に重ね合わせる (下から上へ)
    # 背景の上にぼかしたグローを重ねる
    final_image = Image.alpha_composite(base_image, glow_layer_blurred)
    # その上にクッキリした本体のシェイプを重ねる
    final_image = Image.alpha_composite(final_image, shape_layer)

    # (オプション) プレビュー表示（開発用）
    # final_image.show()

    # --- 5. 保存 ---
    filename = "modern_glow_icon.ico"
    # ICO形式で保存（サイズ情報を含める）
    # 高品質な縮小のために resampling=Image.LANCZOS を指定（Pillowのバージョンによるが推奨）
    final_image.save(filename, format='ICO', sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])

    print(f"Created icon: {filename}")

if __name__ == "__main__":
    try:
        create_modern_glowing_icon()
    except ImportError:
        print("Error: Pillow required. Run 'pip install pillow'")
