"""`on_gpu()` antes de abrir un ui_cdp.Page: Chrome dibuja con la tarjeta gráfica."""


def on_gpu():
    """Chrome sin ventana con la tarjeta gráfica (como test_foam_fold_ui.py --gpu): con la máquina llena, dibujar por programa tarda minutos."""
    import subprocess, ui_cdp
    real = subprocess.Popen

    def start(cmd, *x, **y):
        if "--use-angle=swiftshader" in cmd:
            cmd = [c for c in cmd if c not in ("--use-angle=swiftshader", "--enable-unsafe-swiftshader")]
            cmd[4:4] = ["--enable-gpu", "--use-angle=gl-egl", "--ignore-gpu-blocklist"]
        return real(cmd, *x, **y)
    ui_cdp.subprocess.Popen = start
