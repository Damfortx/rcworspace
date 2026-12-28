"""QR de las direcciones de donación, con las bibliotecas del sistema (libqrencode para crear, libzbar para leer): python3 docs/avion/tests/donate_qr.py
Escribe en community.js las filas de cada QR (entre las marcas QR) a partir de las direcciones que hay allí y comprueba que al leerlas sale lo mismo."""
import ctypes as C, os, re
F = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../app/static/plane/community.js")


class QR(C.Structure):
    _fields_ = [("version", C.c_int), ("width", C.c_int), ("data", C.POINTER(C.c_ubyte))]


def encode(s):
    q = C.CDLL("libqrencode.so.4"); q.QRcode_encodeString8bit.restype = C.POINTER(QR)
    r = q.QRcode_encodeString8bit(s.encode(), 0, 1).contents; n = r.width         # 1 = corrección M
    return [[r.data[y * n + x] & 1 for x in range(n)] for y in range(n)]


def decode(w, h, gray):
    """texto de un QR en una imagen gris (bytes, una por píxel)"""
    z = C.CDLL("libzbar.so.0"); V = C.c_void_p
    for f in ("zbar_image_scanner_create", "zbar_image_create", "zbar_image_first_symbol"): getattr(z, f).restype = V
    z.zbar_symbol_get_data.restype = C.c_char_p
    s, i = V(z.zbar_image_scanner_create()), V(z.zbar_image_create()); z.zbar_image_scanner_set_config(s, 0, 0, 1)
    z.zbar_image_set_format(i, C.c_ulong(int.from_bytes(b"Y800", "little"))); z.zbar_image_set_size(i, w, h); z.zbar_image_set_data(i, gray, C.c_ulong(w * h), None)
    if z.zbar_scan_image(s, i) < 1: return None
    return z.zbar_symbol_get_data(V(z.zbar_image_first_symbol(i))).decode()


if __name__ == "__main__":
    t = open(F, encoding="utf-8").read(); out = []
    for k, a in re.findall(r"^  (\w+): \{ a: '(\w+)'", t, re.M):
        m = encode(a); n, p = len(m), 8; W = (n + 8) * p
        g = bytes(0 if 0 <= y // p - 4 < n and 0 <= x // p - 4 < n and m[y // p - 4][x // p - 4] else 255 for y in range(W) for x in range(W))
        assert decode(W, W, g) == a, k
        out.append(f"  {k}: '" + ".".join(f"{int(''.join(map(str, r)), 2):x}" for r in m) + "',"); print(k, n, "ok", a)
    t2 = re.sub(r"(// <QR>.*?\n).*?(// </QR>)", lambda m: m[1] + "const QR = {\n" + "\n".join(out) + "\n};\n" + m[2], t, flags=re.S)
    if t2 != t: open(F, "w", encoding="utf-8").write(t2)
