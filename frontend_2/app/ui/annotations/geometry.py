"""Original pixel geometry, independent of Qt and HTTP."""
import math


def clamp(value, low, high):
    return max(low, min(high, value))


def rectangle(a, b, width, height):
    x1, x2 = sorted((clamp(a[0], 0, width), clamp(b[0], 0, width)))
    y1, y2 = sorted((clamp(a[1], 0, height), clamp(b[1], 0, height)))
    return {"x": x1, "y": y1, "width": x2 - x1, "height": y2 - y1}


def valid(g, width, height):
    return (set(g) == {"x", "y", "width", "height"}
            and all(type(v) in (int, float) and math.isfinite(v) for v in g.values())
            and g["x"] >= 0 and g["y"] >= 0 and g["width"] > 0 and g["height"] > 0
            and g["x"] + g["width"] <= width and g["y"] + g["height"] <= height)


def move(g, dx, dy, width, height):
    return {**g, "x": clamp(g["x"] + dx, 0, width - g["width"]),
            "y": clamp(g["y"] + dy, 0, height - g["height"])}
