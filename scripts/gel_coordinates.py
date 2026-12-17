"""Affine transforms for image-edge coordinates with a top-left origin."""


def apply(matrix, point):
    a, b, c, d, e, f = matrix
    x, y = point
    return [a * x + b * y + c, d * x + e * y + f]


def inverse(matrix):
    a, b, c, d, e, f = matrix
    det = a * e - b * d
    return [e / det, -b / det, (b * f - e * c) / det,
            -d / det, a / det, (d * c - a * f) / det]


def rotation_frame(size, angle):
    """Clockwise rotation in pixel-edge space, expanded about the image center."""
    import math
    w,h=size
    if not isinstance(angle,(int,float)) or not math.isfinite(angle):
        raise ValueError('Invalid angle')
    c=round(math.cos(math.radians(angle)),14)
    s=round(math.sin(math.radians(angle)),14)
    W=math.ceil(abs(w*c)+abs(h*s))
    H=math.ceil(abs(h*c)+abs(w*s))
    return [W,H],[c,-s,(W-w*c+h*s)/2,s,c,(H-w*s-h*c)/2]


def transforms(original_size, rotation, crop, canvas):
    w, h = original_size
    x, y, _, _ = crop
    _, oriented = rotation_frame(original_size, rotation)
    return {
        "origin": "top-left; x right, y down; pixel center i+0.5",
        "matrix_order": "[a,b,c,d,e,f] maps (x,y) to (ax+by+c, dx+ey+f)",
        "raw_size_px": list(original_size),
        "raw_to_oriented_px": oriented,
        "oriented_to_crop_px": [1, 0, -x, 0, 1, -y],
        "crop_to_canvas_pt": canvas,
    }


def raw_rectangle(geometry, crop):
    unrotate = inverse(geometry["raw_to_oriented_px"])
    x, y, right, bottom = crop
    corners = [apply(unrotate, (i,j)) for i in (x,right) for j in (y,bottom)]
    xs,ys=zip(*corners)
    return [min(xs), min(ys), max(xs), max(ys)]
