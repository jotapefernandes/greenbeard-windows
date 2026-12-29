"""Monta o Greenbeard.exe (roda no Windows, no GitHub Actions): ícones, dados de versão e PyInstaller."""
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def main():
    versao = re.search(r'^VERSAO = "([\d.]+)"', (RAIZ / "greenbeard_win.py").read_text(encoding="utf-8"), re.M).group(1)
    numeros = (tuple(int(x) for x in versao.split(".")) + (0, 0, 0, 0))[:4]
    subprocess.run([sys.executable, str(RAIZ / "ferramentas" / "gerar_icones.py")], check=True)
    info = RAIZ / "ferramentas" / "versao_exe.txt"
    info.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numeros}, prodvers={numeros}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                    subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('041604b0', [
        StringStruct('CompanyName', 'Greenbeard'),
        StringStruct('FileDescription', 'Greenbeard - mantém seu status ativo'),
        StringStruct('FileVersion', '{versao}'),
        StringStruct('InternalName', 'Greenbeard'),
        StringStruct('OriginalFilename', 'Greenbeard.exe'),
        StringStruct('ProductName', 'Greenbeard'),
        StringStruct('ProductVersion', '{versao}')])]),
        VarFileInfo([VarStruct('Translation', [0x0416, 1200])])]
)
""", encoding="utf-8")
    sep = ";" if sys.platform == "win32" else ":"
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
                    "--name", "Greenbeard", "--icon", str(RAIZ / "icones" / "app.ico"),
                    "--add-data", f"{RAIZ / 'icones'}{sep}icones", "--version-file", str(info),
                    "--distpath", str(RAIZ / "dist"), "--workpath", str(RAIZ / "build"), "--specpath", str(RAIZ / "build"),
                    str(RAIZ / "greenbeard_win.py")], check=True)
    exe = RAIZ / "dist" / "Greenbeard.exe"
    print(f"montado: {exe} ({exe.stat().st_size / 1e6:.1f} MB), versão {versao}")
    # o hash logo depois de montar, antes de qualquer teste rodar: publicar_windows.sh exige que o .exe
    # publicado tenha exatamente este hash (nada que rode depois no CI consegue trocar o .exe sem ser notado)
    import hashlib
    print(f"SHA256-MONTADO: {hashlib.sha256(exe.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
