"""Testes do Greenbeard num Windows de verdade (rodam no GitHub Actions, em windows-latest).

Uso:  python testes/teste_windows.py                  testa o código-fonte
      python testes/teste_windows.py --exe CAMINHO    testa também o Greenbeard.exe montado
      python testes/teste_windows.py --release-publicada   só a release do GitHub e o instalar.ps1 (job separado)

Mexe no mouse de verdade por alguns segundos. Salva capturas de tela em testes/saida/.
"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "testes" / "saida"
SAIDA.mkdir(exist_ok=True)
sys.path.insert(0, str(RAIZ))
os.environ["GREENBEARD_DADOS"] = tempfile.mkdtemp()
import greenbeard_win as g  # noqa: E402

falhas = []
EXE = sys.argv[sys.argv.index("--exe") + 1] if "--exe" in sys.argv else None


def confere(cond, nome):
    print(("  ok   " if cond else "  FALHA ") + nome, flush=True)
    if not cond:
        falhas.append(nome)


def captura(nome):
    try:
        from PIL import ImageGrab
        ImageGrab.grab(all_screens=True).save(SAIDA / f"{nome}.png")
    except Exception as e:
        print(f"  (sem captura {nome}: {e!r})")


def teste_sistema():
    g.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    print(f"  info: tela {g.area_da_tela(*g.posicao_mouse())}, bloqueada={g.tela_bloqueada()}, "
          f"bateria={g.ler_bateria()}, app da frente={g.app_da_frente()!r}, protetor={g.protetor_de_tela_ligado()}")
    confere(not g.tela_bloqueada(), "sessão interativa (não bloqueada) — dá para testar o mouse de verdade")
    confere(isinstance(g.ler_bateria(), tuple), "lê a bateria")
    confere(g.manter_acordado(True) and g.manter_acordado(False), "liga e desliga o 'não deixar dormir'")
    nome = "GreenbeardTeste"
    g.abrir_ao_iniciar(True, Path(r"C:\x\Greenbeard.exe"), nome_valor=nome)
    ligado = g.abrir_ao_iniciar(nome_valor=nome)
    g.abrir_ao_iniciar(False, nome_valor=nome)
    confere(ligado and not g.abrir_ao_iniciar(nome_valor=nome), "liga e desliga o início com o Windows (registro)")


def teste_mouse():
    x0, y0, w, h = g.area_da_tela(*g.posicao_mouse())
    cx, cy = x0 + w // 2, y0 + h // 2
    g.mover_para(cx, cy)
    time.sleep(0.2)
    antes = g.ultima_entrada()
    time.sleep(0.3)
    ok = g.mover_para(cx + 37, cy + 21)
    time.sleep(0.1)
    x, y = g.posicao_mouse()
    confere(ok and abs(x - (cx + 37)) <= 1 and abs(y - (cy + 21)) <= 1, f"SendInput põe o cursor no lugar ({x},{y})")
    confere(g.ultima_entrada() != antes, "o movimento zera a inatividade do Windows (o que o Teams lê)")

    estat = g.Estatisticas()
    cfg = dict(g.PADRAO, inatividade=1)
    r = g.Robo(cfg, estat)
    r.pos_esperada = g.posicao_mouse()
    r.tick_robo = g.ultima_entrada()
    r.ultimo_manual = time.time() - 10
    confere(not r.usuario_ativo(), "movimento do robô não conta como você")
    # tecla Shift de mentira: deve contar como você
    ent = (g.INPUT * 2)()
    for i, flag in enumerate((0, 2)):
        ent[i].type = 1
        ent[i].u.ki = g.KEYBDINPUT(wVk=0x10, wScan=0, dwFlags=flag, time=0, dwExtraInfo=0)
    g.user32.SendInput(2, ent, ctypes.sizeof(g.INPUT))
    time.sleep(0.1)
    confere(r.usuario_ativo(), "tecla sua conta como atividade e o robô para")
    g.mover_para(x + 50, y + 50)  # "você" mexendo o mouse
    time.sleep(0.1)
    r.ultimo_manual = time.time() - 10
    r.tick_robo = g.ultima_entrada()
    confere(r.usuario_ativo(), "cursor fora de onde o robô deixou conta como você")


def rodar_app(comando, segundos, nome, cfg_extra=None):
    dados = Path(tempfile.mkdtemp())
    (dados / "config.json").write_text(json.dumps(dict(g.PADRAO, inatividade=1, **(cfg_extra or {}))),
                                       encoding="utf-8")
    env = dict(os.environ, GREENBEARD_DADOS=str(dados))
    inicio = time.time()
    proc = subprocess.Popen(comando + ["--autoteste", str(segundos)], env=env)
    time.sleep(segundos * 0.6)
    captura(nome)
    try:
        proc.wait(timeout=segundos + 30)
    except subprocess.TimeoutExpired:
        proc.kill()
        confere(False, f"{nome}: fechou sozinho no fim do autoteste")
        return None, dados
    print(f"  info: {nome} rodou {time.time() - inicio:.1f}s, código {proc.returncode}")
    try:
        return json.loads((dados / "autoteste.json").read_text(encoding="utf-8")), dados
    except (OSError, ValueError):
        log = (dados / "greenbeard.log")
        print(log.read_text(encoding="utf-8") if log.exists() else "(sem log)")
        return None, dados


def teste_app(comando, nome):
    r, dados = rodar_app(comando, 14, nome)
    log = (dados / "greenbeard.log").read_text(encoding="utf-8") if (dados / "greenbeard.log").exists() else ""
    print("  log:\n    " + "\n    ".join(log.strip().splitlines()[-8:]))
    confere(r is not None, f"{nome}: abriu, rodou e fechou sozinho")
    if r is None:
        return
    print(f"  info: {r}")
    confere(r.get("bandeja"), f"{nome}: ícone na bandeja")
    confere(r.get("painel_abriu"), f"{nome}: painel abre")
    confere(r.get("alternou", 0) >= 2, f"{nome}: clique no ícone da bandeja fecha e reabre o painel ({r.get('alternou')}x)")
    confere(r.get("movimentos", 0) >= 1, f"{nome}: mexeu o mouse sozinho ({r.get('movimentos')} movimentos)")
    confere(r.get("manter_acordado") is True, f"{nome}: não deixa o PC dormir enquanto ativo")
    confere(r.get("halo_clique_passa"), f"{nome}: círculo deixa o clique passar")
    confere(r.get("busca_versao") is not None,
            f"{nome}: procura atualização no GitHub por dentro do app (achou {r.get('busca_versao')})")
    confere(r.get("tema_trocado", 0) >= 1, f"{nome}: troca o ícone quando o tema claro/escuro muda")
    confere(r.get("salvou_ao_desligar"), f"{nome}: salva as estatísticas quando o Windows vai desligar")
    confere(r.get("balao"), f"{nome}: mostra o aviso de versão nova saindo do ícone")
    mem, cpu = r.get("memoria_mb", 999), r.get("cpu_s", 999)
    confere(mem < 80, f"{nome}: memória baixa ({mem} MB)")
    confere(cpu < 4, f"{nome}: CPU baixa ({cpu}s de CPU em ~14s, contando a abertura)")
    if nome == "exe":
        print(f"  info: ícone posto na barra do Windows 11: {r.get('icone_promovido', False)}")
    confere("travou" not in log and "erro" not in log.lower() and "não carregou" not in log,
            f"{nome}: nenhum erro no registro")


def teste_fora_do_horario(comando, nome):
    """Fora do horário: não mexe e deixa o PC dormir (o problema que apareceu no Mac)."""
    import datetime
    agora = datetime.datetime.now()
    fora = "todos_8_22" if not (8 <= agora.hour < 22) else None
    if fora is None:  # durante o dia: usa um horário que já acabou hoje
        cfg = {"pausado_ate": time.time() + 3600}
        rotulo = "pausado"
    else:
        cfg = {"horario": fora}
        rotulo = "fora do horário"
    r, _ = rodar_app(comando, 8, f"{nome}-{rotulo.replace(' ', '-')}", cfg)
    confere(r is not None and r.get("movimentos", 1) == 0, f"{nome}: {rotulo} não mexe")
    confere(r is not None and r.get("manter_acordado") is False, f"{nome}: {rotulo} deixa o PC dormir")


def teste_uma_copia(comando, nome):
    dados = Path(tempfile.mkdtemp())
    env = dict(os.environ, GREENBEARD_DADOS=str(dados))
    a = subprocess.Popen(comando + ["--autoteste", "10"], env=env)
    time.sleep(4)
    inicio = time.time()
    b = subprocess.run(comando, env=env, timeout=30)
    confere(b.returncode == 0 and time.time() - inicio < 10, f"{nome}: segunda cópia só avisa a primeira e sai")
    a.wait(timeout=40)
    confere(a.returncode == 0, f"{nome}: a primeira cópia não travou ao receber o aviso (código {a.returncode})")



def esperar(condicao, segundos):
    fim = time.time() + segundos
    while time.time() < fim:
        if condicao():
            return True
        time.sleep(0.25)
    return False


def valor_inicio():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, g.CHAVE_INICIO) as k:
            return winreg.QueryValueEx(k, "Greenbeard")[0]
    except OSError:
        return None


def janelas_greenbeard():
    """Quantas cópias do Greenbeard estão abertas (cada uma tem uma janela escondida da bandeja)."""
    achadas = []
    tipo = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cada(hwnd, _):
        nome = ctypes.create_unicode_buffer(64)
        g.user32.GetClassNameW(ctypes.c_void_p(hwnd), nome, 64)
        if nome.value == g.CLASSE_JANELA:
            achadas.append(hwnd)
        return True
    ctypes.windll.user32.EnumWindows(tipo(cada), 0)
    return len(achadas)


def fechar_dica():
    """Fecha a caixa "O Greenbeard foi instalado" (senão ela segura a cópia nova)."""
    for titulo in ("Greenbeard is installed", "O Greenbeard foi instalado"):
        h = g.user32.FindWindowW("#32770", titulo)
        if h:
            g.user32.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE
            return True
    return False


def teste_ciclo_de_vida(exe_montado):
    """Do jeito que um usuário faz: baixa o .exe, abre (ele se instala), atualiza e desinstala.
    Usa um LOCALAPPDATA/APPDATA de mentira para não mexer no perfil de verdade."""
    base = Path(tempfile.mkdtemp())
    local, roaming, downloads = base / "Local", base / "Roaming", base / "Downloads"
    for d in (local, roaming, downloads):
        d.mkdir()
    antes = dict(os.environ)
    os.environ.update(LOCALAPPDATA=str(local), APPDATA=str(roaming))
    os.environ.pop("GREENBEARD_DADOS", None)
    try:
        baixado = downloads / "Greenbeard.exe"
        shutil.copy2(exe_montado, baixado)
        pasta = local / "Programs" / "Greenbeard"
        instalado = pasta / "Greenbeard.exe"
        log = local / "Greenbeard" / "greenbeard.log"
        r = subprocess.run([str(baixado)], timeout=60)
        confere(r.returncode == 0 and instalado.exists(), "instalar: o .exe baixado se copia para Programs\\Greenbeard")
        confere(valor_inicio() == f'"{instalado}"', f"instalar: abre junto com o Windows ({valor_inicio()})")
        confere(esperar(g.outra_copia_aberta, 20), "instalar: a cópia instalada abriu sozinha")
        confere(esperar(fechar_dica, 10), "instalar: mostrou a dica de onde fica o ícone")
        time.sleep(1)
        captura("instalado")

        # atualizar: troca o .exe em uso (mesmo caminho que o app usa depois de conferir a assinatura)
        novo = g.trocar_exe(instalado, Path(exe_montado).read_bytes())
        time.sleep(1)
        confere(g.pedir_para_outra("Greenbeard-sair"), "atualizar: avisou a versão velha para fechar")
        iniciou = lambda: log.exists() and log.read_text(encoding="utf-8").count(" iniciado (exe") >= 2
        confere(esperar(iniciou, 30) and novo.poll() is None and esperar(g.outra_copia_aberta, 10),
                "atualizar: a versão nova abre depois que a velha fecha")
        time.sleep(2)
        confere(janelas_greenbeard() == 1, f"atualizar: fica uma cópia só aberta ({janelas_greenbeard()})")
        confere(esperar(lambda: not (pasta / "Greenbeard.velho.exe").exists(), 40),
                "atualizar: a versão velha é apagada")

        # desinstalar pelo script
        d = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                            str(RAIZ / "desinstalar.ps1")], capture_output=True, text=True, timeout=60)
        print("  desinstalar.ps1:", d.stdout.strip(), d.stderr.strip()[:300])
        confere(esperar(lambda: not g.outra_copia_aberta(), 15), "desinstalar: fecha o app")
        confere(not pasta.exists() and not (roaming / "Greenbeard").exists() and valor_inicio() is None,
                "desinstalar: apaga programa, ajustes e início automático")
        if log.exists() or (local / "Greenbeard").exists():
            print("  info: sobrou", list((local / "Greenbeard").glob("*")))
    finally:
        os.environ.clear()
        os.environ.update(antes)
        if g.outra_copia_aberta():
            g.pedir_para_outra("Greenbeard-sair")



def teste_assinatura_powershell():
    """A conferência Ed25519 em PowerShell puro do instalar.ps1, com os mesmos vetores do app (chave oficial),
    no PowerShell 5.1 (o que vem no Windows) e no 7."""
    v = RAIZ / "testes" / "vetores"
    script = (f"$env:GREENBEARD_SO_FUNCOES='1'; $env:GREENBEARD_DEPURAR='1'; . '{RAIZ / 'instalar.ps1'}'; $v='{v}'; "
              "function T($m,$s){ ConfereSshsig ([IO.File]::ReadAllBytes(\"$v\\$m\")) ([IO.File]::ReadAllText(\"$v\\$s\")) }; "
              "$t0=Get-Date; "
              "'certo=' + (T 'manifesto.txt' 'manifesto.txt.sig'); "
              "'alterado=' + (T 'alterado.txt' 'alterado.txt.sig'); "
              "'outra=' + (T 'outra_chave.txt' 'outra_chave.txt.sig'); "
              "'trocado=' + (T 'alterado.txt' 'manifesto.txt.sig'); "
              "'lixo=' + (ConfereSshsig ([byte[]](1,2,3)) 'lixo'); "
              "'segundos=' + [int]((Get-Date)-$t0).TotalSeconds")
    for ps in ("powershell", "pwsh"):
        r = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                           capture_output=True, text=True, timeout=300)
        saida = dict(l.split("=", 1) for l in r.stdout.split() if "=" in l)
        print(f"  info: {ps}: {saida} {r.stderr.strip()[:300]}")
        confere(saida.get("certo") == "True", f"instalar.ps1 ({ps}): aceita a assinatura verdadeira")
        confere(all(saida.get(k) == "False" for k in ("alterado", "outra", "trocado", "lixo")),
                f"instalar.ps1 ({ps}): recusa manifesto alterado, outra chave e lixo")


def teste_release_publicada():
    """A última release no GitHub passa pela mesma conferência que o app faz antes de atualizar."""
    achou = g.buscar_ultima_versao()
    if achou is None:
        print("  info: ainda não há release publicada (ou sem internet)")
        return
    exe = g.baixar(achou["exe"], 200_000_000)
    manifesto = g.baixar(achou["manifesto"], 10_000)
    assinatura = g.baixar(achou["assinatura"], 10_000).decode("ascii", "replace")
    erro = g.conferir_pacote(achou["versao"], exe, manifesto, assinatura, versao_atual="0")
    confere(erro is None, f"release publicada {achou['versao']} passa na conferência de assinatura ({erro})")



def teste_instalador_powershell():
    """instalar.ps1 de verdade: baixa a última release do GitHub, confere o hash e instala (perfil de mentira)."""
    if g.buscar_ultima_versao() is None:
        print("  info: sem release publicada; instalar.ps1 não testado")
        return
    base = Path(tempfile.mkdtemp())
    local, roaming = base / "Local", base / "Roaming"
    local.mkdir(); roaming.mkdir()
    antes = dict(os.environ)
    os.environ.update(LOCALAPPDATA=str(local), APPDATA=str(roaming))
    os.environ.pop("GREENBEARD_DADOS", None)
    ps = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
    try:
        r = subprocess.run(ps + [str(RAIZ / "instalar.ps1")], capture_output=True, text=True, timeout=180)
        print("  instalar.ps1:", r.stdout.strip().replace("\n", " | "), r.stderr.strip()[:300])
        instalado = local / "Programs" / "Greenbeard" / "Greenbeard.exe"
        confere(r.returncode == 0 and instalado.exists(), "instalar.ps1: baixa, confere e instala a última versão")
        confere(esperar(g.outra_copia_aberta, 20), "instalar.ps1: o Greenbeard abre depois de instalar")
        esperar(fechar_dica, 10)
        subprocess.run(ps + [str(RAIZ / "desinstalar.ps1")], capture_output=True, timeout=60)
        confere(esperar(lambda: not g.outra_copia_aberta(), 15) and not instalado.exists(),
                "instalar.ps1 → desinstalar.ps1 deixa tudo limpo")
    finally:
        os.environ.clear()
        os.environ.update(antes)


if "--release-publicada" in sys.argv:
    # job separado no CI, sem nenhum arquivo enviado: aqui roda o .exe baixado da release publicada, que NÃO
    # pode dividir a máquina com o .exe que vai ser assinado (um .exe trocado na release poderia mexer nele)
    teste_release_publicada()
    teste_instalador_powershell()
    print("\nRESULTADO:", "TUDO OK" if not falhas else f"{len(falhas)} FALHA(S): {falhas}")
    sys.exit(1 if falhas else 0)

teste_sistema()
teste_mouse()
teste_assinatura_powershell()
fonte = [sys.executable, str(RAIZ / "greenbeard_win.py")]
teste_app(fonte, "fonte")
teste_fora_do_horario(fonte, "fonte")
teste_uma_copia(fonte, "fonte")
if EXE:
    exe = [str(Path(EXE).resolve())]
    tam = Path(EXE).stat().st_size / 1e6
    print(f"  info: Greenbeard.exe tem {tam:.1f} MB")
    teste_app(exe, "exe")
    teste_fora_do_horario(exe, "exe")
    teste_ciclo_de_vida(EXE)

print("\nRESULTADO:", "TUDO OK" if not falhas else f"{len(falhas)} FALHA(S): {falhas}")
sys.exit(1 if falhas else 0)
