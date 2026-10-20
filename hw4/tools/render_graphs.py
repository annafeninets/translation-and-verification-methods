"""Картинки «до | после» для CFG и графа конфликтов.

    python tools/render_graphs.py examples/f.src --opt=const,algebraic,dce --out graphs/f
    python tools/render_graphs.py examples/loops.src --opt=all --out graphs/loops

Нужны Graphviz (`dot`) и Pillow. На выходе для каждой функции: cfg_<f>.png и igraph_<f>.png
(слева до оптимизаций, справа после) + отдельные .dot/.svg.
"""
import argparse, os, subprocess, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from PIL import Image, ImageDraw, ImageFont

from hw4.cfg import CFG
from hw4.frontend import compile_source
from hw4.opt import OptConfig
from hw4.pipeline import build_pipeline
from hw4.regalloc import color_function


def dot_render(dot_text, base, engine="dot"):
    with open(base + ".dot", "w", encoding="utf-8") as fh:
        fh.write(dot_text)
    subprocess.run([engine, "-Tsvg", base + ".dot", "-o", base + ".svg"], check=True)
    subprocess.run([engine, "-Tpng", "-Gdpi=150", base + ".dot", "-o", base + ".png"], check=True)
    return Image.open(base + ".png").convert("RGB")


def font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            pass
    return ImageFont.load_default()


def side_by_side(left, right, titles, caption, path):
    pad, head, foot = 40, 90, 80
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    tf, cf = font(34), font(28)
    cols = [max(im.width, int(probe.textlength(t, font=tf)) + 20) for im, t in zip((left, right), titles)]
    h = max(left.height, right.height)
    w = max(cols[0] + cols[1] + 3 * pad, int(probe.textlength(caption, font=cf)) + 2 * pad)
    extra = (w - (cols[0] + cols[1] + 3 * pad)) // 2
    img = Image.new("RGB", (w, h + head + foot + pad), "white")
    d = ImageDraw.Draw(img)
    x = pad + extra
    for im, t, cw in zip((left, right), titles, cols):
        d.text((x + cw // 2, 45), t, fill="#222", font=tf, anchor="mm")
        img.paste(im, (x + (cw - im.width) // 2, head + (h - im.height) // 2))
        x += cw + pad
    mid = pad + extra + cols[0] + pad // 2
    d.line([(mid, head), (mid, head + h)], fill="#bbb", width=3)
    d.text((w // 2, h + head + foot // 2 + 10), caption, fill="#444", font=cf, anchor="mm")
    img.save(path)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("source")
    p.add_argument("--opt", default="all")
    p.add_argument("--out", default="graphs")
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    with open(a.source, encoding="utf-8") as fh:
        ast = compile_source(fh.read())
    conf = OptConfig.parse(a.opt)
    before, after, m = build_pipeline(ast, conf)
    for n in before.funcs:
        b, f = before.funcs[n], after.funcs[n]
        mm = m[n]
        cap = (f"{n} [opt={conf}]: инструкций {mm['instrs_before']} → {mm['instrs_after']},  "
               f"темпов {mm['temps_before']} → {mm['temps_after']},  блоков {mm['blocks_before']} → {mm['blocks_after']}")
        L = dot_render(CFG.build(b.body).to_dot(f"{n}_before"), os.path.join(a.out, f"cfg_{n}_before"))
        R = dot_render(CFG.build(f.body).to_dot(f"{n}_after"), os.path.join(a.out, f"cfg_{n}_after"))
        side_by_side(L, R, ("CFG до оптимизаций", "CFG после оптимизаций"), cap, os.path.join(a.out, f"cfg_{n}.png"))
        cb, ca = color_function(b), color_function(f)
        eng = lambda c: "dot" if len(c.nodes) <= 8 else "circo"      # большие графы — по кругу, без клубка
        L = dot_render(cb.to_dot(f"{n}_before"), os.path.join(a.out, f"igraph_{n}_before"), eng(cb))
        R = dot_render(ca.to_dot(f"{n}_after"), os.path.join(a.out, f"igraph_{n}_after"), eng(ca))
        cap = f"{n}: цветов {cb.num_colors} → {ca.num_colors},  вершин {len(cb.nodes)} → {len(ca.nodes)},  рёбер {cb.num_edges} → {ca.num_edges}"
        side_by_side(L, R, ("Граф конфликтов до", "Граф конфликтов после"), cap, os.path.join(a.out, f"igraph_{n}.png"))
        print("rendered", n)


if __name__ == "__main__":
    main()
