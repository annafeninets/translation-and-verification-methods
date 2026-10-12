"""Сериализация аннотированного AST (JSON-совместимый dict) и текстовый дамп."""
from dataclasses import fields
from .nodes import Node, TypeAnn


def to_dict(n):
    d = {"node": type(n).__name__, "pos": f"{n.pos[0]}:{n.pos[1]}"}
    for f in fields(n):
        v = getattr(n, f.name)
        if f.name == "pos":
            continue
        if f.name == "ty":
            if v is not None:
                d["type"] = str(v)
        elif f.name == "sig":
            d["signature"] = str(v)
        elif f.name == "sym":
            if v is not None:
                d["symbol"] = {
                    "kind": v.kind,
                    "declared_at": "builtin" if v.pos is None else f"{v.pos[0]}:{v.pos[1]}",
                    "scope_depth": v.depth,
                    **({"inferred": True} if v.inferred else {}),
                }
        elif isinstance(v, TypeAnn):
            d[f.name] = str(v)
        elif isinstance(v, list):
            d[f.name] = [to_dict(x) for x in v]
        elif isinstance(v, Node):
            d[f.name] = to_dict(v)
        else:
            d[f.name] = v
    return d


def dump_tree(d, level=0, label=""):
    scal = [f"{k}={v!r}" for k, v in d.items()
            if k not in ("node", "pos", "type", "symbol", "signature") and not isinstance(v, (dict, list))
            and v is not None]
    head = "  " * level + label + d["node"] + (" " + " ".join(scal) if scal else "")
    if "type" in d:
        head += f" : {d['type']}"
    if "signature" in d:
        head += f" : {d['signature']}"
    if d.get("symbol", {}).get("inferred"):
        head += " (inferred)"
    lines = [head + f"   @{d['pos']}"]
    for k, v in d.items():
        if isinstance(v, dict) and "node" in v:
            lines += dump_tree(v, level + 1, k + ": ")
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, dict) and "node" in x:
                    lines += dump_tree(x, level + 1, k + "[]: ")
    return lines
