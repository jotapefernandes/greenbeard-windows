"""Gera os .ico do Greenbeard para Windows a partir da arte (roda só na hora de montar o .exe; precisa do Pillow).

Bandeja: o desenho do pirata em uma cor só, recortado e centralizado, em vários tamanhos (o Windows escolhe
conforme a escala da tela). Verde = ativo; branco/preto = parado (conforme a barra de tarefas for escura/clara);
apagado = desligado. App: o ícone colorido do Greenbeard.
"""
import sys
from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
FONTE = RAIZ / "icones-fonte"
SAIDA = RAIZ / "icones"
TAMANHOS_BANDEJA = [(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64)]
CORES = {
    "bandeja-ativo": ((63, 185, 80), 255),
    "bandeja-mexendo": ((126, 231, 135), 255),
    "bandeja-parado-claro": ((255, 255, 255), 255),
    "bandeja-parado-escuro": ((27, 27, 27), 255),
    "bandeja-desligado-claro": ((255, 255, 255), 115),
    "bandeja-desligado-escuro": ((27, 27, 27), 115),
}


def glifo():
    """O desenho recortado no conteúdo e posto num quadrado com uma folguinha."""
    img = Image.open(FONTE / "bandeja.png").convert("RGBA")
    caixa = img.getchannel("A").getbbox()
    img = img.crop(caixa)
    lado = int(max(img.size) * 1.08)
    quadrado = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    quadrado.paste(img, ((lado - img.width) // 2, (lado - img.height) // 2))
    return quadrado


def pintar(base, cor, opacidade):
    alfa = base.getchannel("A").point(lambda a: a * opacidade // 255)
    pintada = Image.new("RGBA", base.size, cor + (0,))
    pintada.putalpha(alfa)
    return pintada


def main():
    SAIDA.mkdir(exist_ok=True)
    base = glifo()
    for nome, (cor, opacidade) in CORES.items():
        pintar(base, cor, opacidade).save(SAIDA / f"{nome}.ico", sizes=TAMANHOS_BANDEJA)
    maior = Image.open(FONTE / "app_256x256.png").convert("RGBA")
    maior.save(SAIDA / "app.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ícones:", ", ".join(sorted(p.name for p in SAIDA.glob("*.ico"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
