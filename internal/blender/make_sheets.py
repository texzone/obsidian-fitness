import argparse
import os
from PIL import Image, ImageDraw, ImageFont


def load_font(size, bold=True):
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def make_contact_sheet(title, frame_nums, input_paths, output_path):
    imgs = [Image.open(p).convert("RGB") for p in input_paths]
    panel_w = 420
    panel_h = int(imgs[0].height * (panel_w / imgs[0].width))
    pad = 16
    header_h = 54
    footer_h = 34
    total_w = pad + len(imgs) * (panel_w + pad)
    total_h = header_h + panel_h + footer_h + pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)

    f_title = load_font(20, bold=True)
    f_sub = load_font(13, bold=False)
    f_badge = load_font(13, bold=True)

    # Top obsidian header with electric cyan accent bar
    draw.rectangle([pad, 14, pad + 4, 38], fill=(0, 229, 255))
    draw.text((pad + 14, 15), title, fill=(240, 245, 255), font=f_title)
    draw.text((total_w - pad, 19), "48-FRAME SEAMLESS LOOP • 24 FPS", fill=(120, 138, 165), font=f_sub, anchor="ra")

    for idx, (img, fnum) in enumerate(zip(imgs, frame_nums)):
        x = pad + idx * (panel_w + pad)
        y = header_h
        resized = img.resize((panel_w, panel_h), Image.Resampling.LANCZOS)
        # Hairline obsidian card frame
        draw.rectangle([x - 1, y - 1, x + panel_w, y + panel_h], outline=(35, 44, 61), width=1)
        canvas.paste(resized, (x, y))
        label = f"FRAME {fnum:02d}"
        draw.text((x + 4, y + panel_h + 10), label, fill=(0, 229, 255), font=f_badge)

    canvas.save(output_path, "PNG")


def make_showcase(items, output_path):
    """items = list of (path, title, subtitle)"""
    imgs = [Image.open(p).convert("RGB") for p, _, _ in items]
    card_w = 560
    card_h = 560
    pad = 28
    header_h = 84
    caption_h = 68
    total_w = pad + len(imgs) * (card_w + pad)
    total_h = header_h + card_h + caption_h + pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)

    f_brand = load_font(28, bold=True)
    f_tagline = load_font(14, bold=False)
    f_card_title = load_font(20, bold=True)
    f_card_sub = load_font(13, bold=False)

    # Header bar
    draw.rectangle([pad, 22, pad + 5, 62], fill=(0, 229, 255))
    draw.text((pad + 18, 20), "OBSIDIAN FIT  •  3D STUDIO PROTOTYPES", fill=(242, 246, 255), font=f_brand)
    draw.text((pad + 18, 52), "Blender 4.2.23 LTS  |  Cycles CPU + Intel OIDN  |  18-Zone Anatomical Muscle Telemetry", fill=(130, 148, 175), font=f_tagline)

    for idx, (img, (_, title, subtitle)) in enumerate(zip(imgs, items)):
        x = pad + idx * (card_w + pad)
        y = header_h
        resized = img.resize((card_w, card_h), Image.Resampling.LANCZOS)
        # Elevated obsidian card
        draw.rounded_rectangle([x - 2, y - 2, x + card_w + 1, y + card_h + caption_h], radius=14, fill=(15, 19, 27), outline=(35, 44, 61), width=2)
        canvas.paste(resized, (x, y))
        draw.line([(x, y + card_h), (x + card_w, y + card_h)], fill=(35, 44, 61), width=1)
        draw.text((x + 16, y + card_h + 13), title, fill=(242, 246, 255), font=f_card_title)
        draw.text((x + 16, y + card_h + 40), subtitle, fill=(0, 229, 255), font=f_card_sub)

    canvas.save(output_path, "PNG")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)

    p_c = sub.add_parser("contact")
    p_c.add_argument("--title", required=True)
    p_c.add_argument("--frames", required=True)
    p_c.add_argument("--inputs", nargs="+", required=True)
    p_c.add_argument("--output", required=True)

    p_s = sub.add_parser("showcase")
    p_s.add_argument("--out-dir", required=True)
    p_s.add_argument("--output", required=True)

    args = p.parse_args()
    if args.cmd == "contact":
        fnums = [int(x) for x in args.frames.split(",")]
        make_contact_sheet(args.title, fnums, args.inputs, args.output)
    elif args.cmd == "showcase":
        items = [
            (
                os.path.join(args.out_dir, "dumbbell_bench_press_hero.png"),
                "DUMBBELL BENCH PRESS",
                "Primary: Mid & Upper Chest   •   Secondary: Triceps, Front Delt",
            ),
            (
                os.path.join(args.out_dir, "cable_tricep_pushdown_hero.png"),
                "CABLE TRICEP PUSHDOWN",
                "Primary: Triceps   •   Secondary: Forearms",
            ),
            (
                os.path.join(args.out_dir, "lat_pulldown_hero.png"),
                "LAT PULLDOWN",
                "Primary: Lats   •   Secondary: Biceps, Mid Back",
            ),
        ]
        make_showcase(items, args.output)


if __name__ == "__main__":
    main()
