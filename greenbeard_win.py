"""
Greenbeard para Windows — mantém seu status ativo (verde) mexendo o mouse de leve quando você fica parado.

Fica só no ícone perto do relógio (bandeja). Clique no ícone para o painel; botão direito para o menu.
Quando você fica parado alguns segundos, mexe o mouse de leve com SendInput (o mesmo caminho de um mouse de
verdade, que zera o contador de inatividade do Windows que o Teams usa). Quando você mexe o mouse ou usa o
teclado, devolve o controle na hora.

Nunca mexe: com a tela bloqueada/apagada/no protetor, fora do horário escolhido, com bateria baixa, com um
app da lista "não mexer" na frente, ou enquanto você segura um botão do mouse.

Só usa a biblioteca padrão do Python (ctypes + tkinter). Testado por testes/teste_logica.py (qualquer sistema)
e testes/teste_windows.py (Windows de verdade, no GitHub Actions).
"""

VERSAO = "1.3"
NOME = "Greenbeard"

import json
import math
import os
import queue
import random
import sys
import threading
import time
import traceback
from pathlib import Path

WINDOWS = sys.platform == "win32"
REPOSITORIO = "jotapefernandes/greenbeard-windows"  # de onde vêm as atualizações (repositório público)


# ───────────────────────── pastas ─────────────────────────
def _pasta(variavel, padrao):
    base = os.environ.get(variavel) or padrao
    return Path(base)


PASTA_DADOS = Path(os.environ.get("GREENBEARD_DADOS") or _pasta("APPDATA", Path.home() / "AppData/Roaming") / NOME)
PASTA_LOCAL = Path(os.environ.get("GREENBEARD_DADOS") or _pasta("LOCALAPPDATA", Path.home() / "AppData/Local") / NOME)
PASTA_PROGRAMA = _pasta("LOCALAPPDATA", Path.home() / "AppData/Local") / "Programs" / NOME
EXE_INSTALADO = PASTA_PROGRAMA / f"{NOME}.exe"
ARQUIVO_CONFIG = PASTA_DADOS / "config.json"
ARQUIVO_ESTATISTICAS = PASTA_DADOS / "estatisticas.json"
ARQUIVO_LOG = PASTA_LOCAL / "greenbeard.log"
CHAVE_INICIO = r"Software\Microsoft\Windows\CurrentVersion\Run"


def pasta_recursos():
    """Onde estão os ícones: dentro do .exe (PyInstaller) ou ao lado deste arquivo."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "icones"


# ───────────────────────── opções ─────────────────────────
TEMPOS = [5, 15, 30, 60, 120, 300]
PADRAO = {"ligado": True, "inatividade": 5, "manter_acordado": True, "halo": True, "intensidade": "normal",
          "horario": "sempre", "pausado_ate": 0, "poupar_bateria": True, "cor_halo": "verde", "tamanho_halo": 56,
          "desligar_em": 0, "apps_excluidos": [], "idioma": "auto", "dica_mostrada": False,
          "icone_promovido": False, "versao_avisada": ""}
LIMITES = {"inatividade": (1, 3600), "tamanho_halo": (16, 400)}
INTENSIDADES = {  # (nome, alcance em px, duração do movimento em s, pausa entre movimentos em s)
    "minima": ("Mínima", 4, (0.25, 0.35), (20, 40)),
    "leve": ("Leve", 15, (0.4, 0.7), (4, 8)),
    "normal": ("Normal", 50, (0.5, 1.1), (1.5, 3.0)),
    "ampla": ("Ampla", 120, (0.8, 1.5), (1.5, 3.0)),
}
HORARIOS = {  # (nome, dias 0=seg..6=dom, hora início, hora fim)
    "sempre": ("Sempre", None, 0, 24),
    "uteis_8_18": ("Dias úteis, 8h às 18h", (0, 1, 2, 3, 4), 8, 18),
    "uteis_9_18": ("Dias úteis, 9h às 18h", (0, 1, 2, 3, 4), 9, 18),
    "uteis_8_20": ("Dias úteis, 8h às 20h", (0, 1, 2, 3, 4), 8, 20),
    "todos_8_22": ("Todos os dias, 8h às 22h", (0, 1, 2, 3, 4, 5, 6), 8, 22),
}
CORES_HALO = {"verde": ("Verde", "#34c759"), "azul": ("Azul", "#0a84ff"), "roxo": ("Roxo", "#bf5af2"),
              "rosa": ("Rosa", "#ff375f"), "laranja": ("Laranja", "#ff9f0a"), "amarelo": ("Amarelo", "#ffd60a")}
PAUSAS_PAINEL = [(15, "15m"), (30, "30m"), (60, "1h"), (120, "2h"), (0, "Amanhã")]  # 0 = até amanhã às 8h
DESLIGAR_PAINEL = [(1, "1h"), (2, "2h"), (4, "4h"), (8, "8h"), (0, "Nunca")]
LIMITE_BATERIA = 20
MARGEM = 60

# ───────────────────────── idioma ─────────────────────────
IDIOMA = "pt"
IDIOMAS = {"auto": "Automático (do sistema)", "pt": "Português", "en": "English"}
EN = {
    "Desativar": "Turn off", "Ativar": "Turn on", "Pausar": "Pause", "Retomar": "Resume", "Amanhã": "Tomorrow",
    "Nunca": "Never", "Começar após": "Start after", "Desligar sozinho": "Turn off automatically",
    "Movimento": "Movement", "Mínima": "Minimal", "Leve": "Light", "Normal": "Normal", "Ampla": "Wide",
    "Horário": "Schedule", "Sempre": "Always", "Dias úteis, 8h às 18h": "Weekdays, 8 AM–6 PM",
    "Dias úteis, 9h às 18h": "Weekdays, 9 AM–6 PM", "Dias úteis, 8h às 20h": "Weekdays, 8 AM–8 PM",
    "Todos os dias, 8h às 22h": "Every day, 8 AM–10 PM", "Opções": "Options",
    "Não deixar o PC dormir": "Keep the PC awake", "Descansar com bateria < {n}%": "Rest when battery < {n}%",
    "Círculo no cursor": "Circle around the cursor", "Verde": "Green", "Azul": "Blue", "Roxo": "Purple",
    "Rosa": "Pink", "Laranja": "Orange", "Amarelo": "Yellow", "Cor do círculo": "Circle color",
    "Abrir ao iniciar o Windows": "Open when Windows starts", "Idioma": "Language",
    "Automático (do sistema)": "Automatic (system)", "Ver registro (log)": "View log",
    "Abrir pasta de dados": "Open data folder", "Procurar atualizações": "Check for updates",
    "Atualizar para a versão {v}": "Update to version {v}", "Desinstalar o {nome}…": "Uninstall {nome}…",
    "Sair do {nome}": "Quit {nome}", "Ajustes": "Settings", "Não mexer com estes apps na frente": "Don't move with these apps in front",
    "Adicionar “{app}”": "Add “{app}”", "Tirar “{app}” da lista": "Remove “{app}” from the list",
    "Use outro app e volte aqui para adicioná-lo": "Use another app, then come back here to add it",
    # estados
    "Desativado": "Off", "Pausado até {h}": "Paused until {h}", "Pausado até amanhã {h}": "Paused until tomorrow {h}",
    "Fora do horário — volta {quando}": "Outside working hours — back {quando}",
    "Bateria em {p}% — descansando": "Battery at {p}% — resting",
    "Parado: {app} está na frente": "Stopped: {app} is in front",
    "Tela bloqueada ou apagada — esperando você": "Screen locked or off — waiting for you",
    "Mexendo o mouse por você": "Moving the mouse for you", "Ativo — começa após {n}s parado": "Active — starts after {n}s idle",
    "Desliga às {h}": "Turns off at {h}", "Sem limite de tempo": "No time limit",
    "Hoje": "Today", "Ontem": "Yesterday", "hoje": "today", "seg": "Mon", "ter": "Tue", "qua": "Wed", "qui": "Thu",
    "sex": "Fri", "sáb": "Sat", "dom": "Sun", "de presença": "present", "movimentos": "moves",
    "Últimos 7 dias: {d} · {m}": "Last 7 days: {d} · {m}",
    "Hoje: {d} de presença · {m}": "Today: {d} present · {m}",
    "{n} movimento": "{n} move", "{n} movimentos": "{n} moves",
    # atualizações e instalação
    "O {nome} está atualizado": "{nome} is up to date", "Você está na versão mais nova ({v}).": "You're on the latest version ({v}).",
    "Nova versão do {nome}: {v}": "New {nome} version: {v}",
    "Clique aqui para atualizar.": "Click here to update.",
    "Você tem a {atual}. Atualizar agora? O {nome} fecha e abre de novo sozinho.":
        "You have {atual}. Update now? {nome} will close and reopen by itself.",
    "Não consegui procurar atualizações": "Couldn't check for updates",
    "Confira a internet e tente de novo.": "Check your internet connection and try again.",
    "Não consegui instalar a atualização": "Couldn't install the update",
    "A atualização não passou na conferência de assinatura e foi descartada.":
        "The update failed the signature check and was discarded.",
    "O {nome} foi instalado": "{nome} is installed",
    "Ele fica no ícone perto do relógio. Se não aparecer, clique na setinha ^ ao lado do relógio e arraste o ícone para a barra.":
        "It lives in the icon next to the clock. If you don't see it, click the ^ arrow next to the clock and drag the icon onto the taskbar.",
    "Desinstalar o {nome}? Seus ajustes também serão apagados.": "Uninstall {nome}? Your settings will be deleted too.",
    "O {nome} vai reabrir no novo idioma.": "{nome} will reopen in the new language.",
}


def tr(texto, **campos):
    saida = EN.get(texto, texto) if IDIOMA == "en" else texto
    return saida.format(**campos) if campos else saida


def qtd_movimentos(n):
    return tr("{n} movimento", n=n) if n == 1 else tr("{n} movimentos", n=n)


def hora(quando):
    """Hora do jeito de cada idioma: 17:32 em português, 5:32 PM em inglês. Aceita timestamp ou (h, min)."""
    h, m = quando if isinstance(quando, tuple) else time.localtime(quando)[3:5]
    if IDIOMA == "en":
        return f"{h % 12 or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"
    return f"{h:02d}:{m:02d}"


def idioma_do_sistema():
    if not WINDOWS:
        return "pt"
    import ctypes
    lang = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF  # idioma primário
    return "pt" if lang == 0x16 else "en"


def escolher_idioma(cfg):
    global IDIOMA
    escolha = cfg.get("idioma", "auto")
    IDIOMA = escolha if escolha in ("pt", "en") else idioma_do_sistema()
    return IDIOMA


# ───────────────────────── registro, config, estatísticas ─────────────────────────
def log(msg):
    try:
        PASTA_LOCAL.mkdir(parents=True, exist_ok=True)
        if ARQUIVO_LOG.exists() and ARQUIVO_LOG.stat().st_size > 1_000_000:
            ARQUIVO_LOG.replace(ARQUIVO_LOG.with_suffix(".log.1"))
        with open(ARQUIVO_LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def validar_config(cfg):
    """Qualquer valor estranho (arquivo editado à mão ou corrompido) volta ao padrão."""
    limpo = dict(PADRAO)
    for chave, padrao in PADRAO.items():
        valor = cfg.get(chave, padrao)
        if isinstance(padrao, bool):
            limpo[chave] = valor if isinstance(valor, bool) else padrao
        elif isinstance(padrao, int):
            ok = (isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor)
                  and (valor > 0 or padrao == 0))
            baixo, alto = LIMITES.get(chave, (0, 10 ** 10))
            limpo[chave] = int(valor) if ok and baixo <= valor <= alto else padrao
        elif isinstance(padrao, list):
            limpo[chave] = [str(v)[:100] for v in valor if isinstance(v, str)][:50] if isinstance(valor, list) else []
        elif isinstance(padrao, str):
            limpo[chave] = valor if isinstance(valor, str) else padrao
    if limpo["intensidade"] not in INTENSIDADES:
        limpo["intensidade"] = PADRAO["intensidade"]
    if limpo["horario"] not in HORARIOS:
        limpo["horario"] = PADRAO["horario"]
    if limpo["cor_halo"] not in CORES_HALO:
        limpo["cor_halo"] = PADRAO["cor_halo"]
    if limpo["idioma"] not in IDIOMAS:
        limpo["idioma"] = "auto"
    return limpo


def carregar_config():
    try:
        dados = json.loads(ARQUIVO_CONFIG.read_text(encoding="utf-8"))
        return validar_config(dados if isinstance(dados, dict) else {})
    except (OSError, ValueError):
        return dict(PADRAO)


_TRAVA_ARQUIVOS = threading.Lock()


def gravar_json(caminho, dados):
    """Grava inteiro ou não grava (arquivo temporário + troca). Com trava: o robô e a interface podem salvar
    ao mesmo tempo (ex.: "desligar sozinho" no robô e um clique no painel) sem um estragar o arquivo do outro."""
    try:
        texto = json.dumps(dados, indent=1, ensure_ascii=False)
        with _TRAVA_ARQUIVOS:
            caminho.parent.mkdir(parents=True, exist_ok=True)
            tmp = caminho.with_name(f"{caminho.name}.{os.getpid()}.tmp")
            tmp.write_text(texto, encoding="utf-8")
            os.replace(tmp, caminho)
    except (OSError, TypeError, ValueError) as e:
        log(f"não salvou {caminho.name}: {e!r}")


def salvar_config(cfg):
    gravar_json(ARQUIVO_CONFIG, dict(cfg))  # cópia: a outra thread pode mexer no dicionário enquanto grava


class Estatisticas:
    """Quanto o Greenbeard trabalhou por dia (guarda só os últimos 30 dias)."""

    def __init__(self):
        self.dias = {}
        try:
            dados = json.loads(ARQUIVO_ESTATISTICAS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            dados = {}
        for dia, d in (dados.items() if isinstance(dados, dict) else ()):
            if isinstance(dia, str) and isinstance(d, dict):
                m, s = d.get("movimentos", 0), d.get("segundos", 0)
                if all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= 0
                       for x in (m, s)):
                    self.dias[dia] = {"movimentos": int(m), "segundos": float(s)}
        self.sujo = False
        self.lock = threading.Lock()

    def hoje(self):
        return self.dias.setdefault(time.strftime("%Y-%m-%d"), {"movimentos": 0, "segundos": 0.0})

    def somar(self, movimentos=0, segundos=0.0):
        with self.lock:
            d = self.hoje()
            d["movimentos"] += movimentos
            d["segundos"] += segundos
            self.sujo = True

    def salvar(self):
        with self.lock:
            if not self.sujo:
                return
            for velho in sorted(self.dias)[:-30]:
                del self.dias[velho]
            dados = json.loads(json.dumps(self.dias))
            self.sujo = False
        gravar_json(ARQUIVO_ESTATISTICAS, dados)

    def semana(self):
        seg = mov = 0
        for d in range(7):
            dados = self.dias.get(time.strftime("%Y-%m-%d", time.localtime(time.time() - d * 86400)), {})
            seg += dados.get("segundos", 0)
            mov += dados.get("movimentos", 0)
        return seg, mov


def formatar_duracao(seg):
    seg = int(seg)
    if seg < 60:
        return f"{seg}s"
    if seg < 3600:
        return f"{seg // 60} min"
    return f"{seg // 3600}h{(seg % 3600) // 60:02d}"


# ───────────────────────── horário ─────────────────────────
def dentro_do_horario(cfg, agora=None):
    _, dias, ini, fim = HORARIOS.get(cfg.get("horario"), HORARIOS["sempre"])
    if dias is None:
        return True
    t = time.localtime(agora if agora is not None else time.time())
    return t.tm_wday in dias and ini <= t.tm_hour < fim


def proximo_inicio(cfg, agora=None):
    _, dias, ini, _fim = HORARIOS.get(cfg.get("horario"), HORARIOS["sempre"])
    base = agora if agora is not None else time.time()
    nomes = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
    for d in range(0, 8):
        t = time.localtime(base + d * 86400)
        inicio = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, ini, 0, 0, 0, 0, -1))
        if t.tm_wday in (dias or ()) and inicio > base:
            return (tr("hoje") if d == 0 else tr(nomes[t.tm_wday])) + " " + hora((ini, 0))
    return "?"


def amanha_8h(agora=None):
    t = time.localtime((agora or time.time()) + 86400)
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 8, 0, 0, 0, 0, -1))


# ───────────────────────── movimento (matemática pura, testável em qualquer sistema) ─────────────────────────
def destino(x, y, tela, ancora, alcance, aleatorio=random):
    """Para onde ir: perto de onde você deixou o cursor, sempre dentro da tela e longe das bordas."""
    tx, ty, tw, th = tela
    dx, dy = aleatorio.randint(-alcance, alcance), aleatorio.randint(-alcance, alcance)
    sorteio = aleatorio.random()
    if sorteio < 0.15:
        dx, dy = aleatorio.randint(-4, 4), aleatorio.randint(-4, 4)
    elif sorteio > 0.92:
        dx, dy = int(dx * 1.8), int(dy * 1.8)
    ax, ay = ancora
    if math.hypot(x - ax, y - ay) > alcance * 2:  # puxa de volta para perto de onde você deixou
        dx = int((ax - x) * 0.4 + dx * 0.3)
        dy = int((ay - y) * 0.4 + dy * 0.3)
    mx, my = min(MARGEM, tw / 4), min(MARGEM, th / 4)
    nx = max(tx + mx, min(tx + tw - mx, x + dx))
    ny = max(ty + my, min(ty + th - my, y + dy))
    return nx, ny


def caminho(x, y, nx, ny, passos, aleatorio=random):
    """Pontos de uma curva suave (Bézier quadrática, acelera e desacelera como mão de gente)."""
    dx, dy = nx - x, ny - y
    cx = x + dx / 2 + aleatorio.uniform(-0.3, 0.3) * dy
    cy = y + dy / 2 + aleatorio.uniform(-0.3, 0.3) * dx
    pontos = []
    for i in range(1, passos + 1):
        u = i / passos
        t = u * u * (3 - 2 * u)
        pontos.append(((1 - t) ** 2 * x + 2 * (1 - t) * t * cx + t * t * nx,
                       (1 - t) ** 2 * y + 2 * (1 - t) * t * cy + t * t * ny))
    return pontos


# ───────────────────────── atualizações (conferência testável em qualquer sistema) ─────────────────────────
def versao_numeros(v):
    """'1.2' e '1.2.0' são a mesma versão (zeros no fim não contam)."""
    try:
        n = [int(x) for x in str(v).split(".")]
    except ValueError:
        return (0,)
    while len(n) > 1 and n[-1] == 0:
        n.pop()
    return tuple(n)


def ler_release(dados):
    """Da resposta do GitHub, só aceita versão com .exe, manifesto e assinatura do repositório oficial."""
    import re
    try:
        versao = str(dados["tag_name"]).lstrip("v")
        if not re.fullmatch(r"\d+(\.\d+){0,2}", versao):
            return None
        base = f"https://github.com/{REPOSITORIO}/releases/download/"
        urls = {a.get("name"): str(a.get("browser_download_url", "")) for a in dados.get("assets", [])}
        nomes = {"exe": f"Greenbeard-{versao}.exe", "manifesto": f"greenbeard-{versao}.manifesto",
                 "assinatura": f"greenbeard-{versao}.manifesto.sig"}
        achou = {k: urls.get(n, "") for k, n in nomes.items()}
        if not all(u.startswith(base) for u in achou.values()):
            return None
        notas = str(dados.get("html_url", ""))
        return dict(achou, versao=versao, notas=notas if notas.startswith(f"https://github.com/{REPOSITORIO}/") else "")
    except (KeyError, TypeError, AttributeError):
        return None


def conferir_pacote(versao, exe, manifesto, assinatura, versao_atual=VERSAO):
    """O .exe baixado só vale se: a assinatura do manifesto bate com a chave das releases, o manifesto é desta
    versão (assinado, então ninguém troca o número) e o hash do .exe é o do manifesto. Devolve o motivo do erro
    ou None se está tudo certo."""
    import hashlib
    from assinatura import confere_sshsig
    if not confere_sshsig(manifesto, assinatura):
        return "assinatura inválida"
    linhas = manifesto.decode("utf-8", "replace").strip().split("\n")
    if len(linhas) != 3 or linhas[0] != "greenbeard-windows":
        return "manifesto estranho"
    if linhas[1] != versao:
        return f"manifesto é da versão {linhas[1]}, não {versao}"
    if versao_numeros(versao) <= versao_numeros(versao_atual):
        return "não é mais nova que a instalada"
    if hashlib.sha256(exe).hexdigest() != linhas[2].lower():
        return "o .exe não é o do manifesto"
    return None


def baixar(url, limite):
    """GET só por HTTPS (inclusive redirecionamentos), com tamanho máximo."""
    import urllib.request

    class SoHttps(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, novo):
            if not novo.lower().startswith("https://"):
                raise urllib.error.URLError("redirecionamento sem https recusado")
            return super().redirect_request(req, fp, code, msg, headers, novo)

    if not url.startswith("https://"):
        raise ValueError("só https")
    abridor = urllib.request.build_opener(SoHttps)
    pedido = urllib.request.Request(url, headers={"User-Agent": "Greenbeard-updater",
                                                  "Accept": "application/vnd.github+json, */*"})
    with abridor.open(pedido, timeout=30) as r:
        dados = r.read(limite + 1)
    if len(dados) > limite:
        raise ValueError("arquivo grande demais")
    return dados


def buscar_ultima_versao():
    try:
        dados = json.loads(baixar(f"https://api.github.com/repos/{REPOSITORIO}/releases/latest", 1_000_000))
        return ler_release(dados)
    except Exception as e:
        log(f"não consegui procurar atualização: {e!r}")
        return None


# ═════════════════════════ daqui para baixo, só Windows ═════════════════════════
if WINDOWS:
    import ctypes
    import subprocess
    import winreg
    from ctypes import wintypes as W

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    wtsapi32 = ctypes.WinDLL("wtsapi32", use_last_error=True)
    ULONG_PTR = ctypes.c_size_t
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("mouseData", W.DWORD), ("dwFlags", W.DWORD),
                    ("time", W.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", W.WORD), ("wScan", W.WORD), ("dwFlags", W.DWORD), ("time", W.DWORD),
                    ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", W.DWORD), ("wParamL", W.WORD), ("wParamH", W.WORD)]

    class _UNIAO(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", W.DWORD), ("u", _UNIAO)]

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", W.UINT), ("dwTime", W.DWORD)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT), ("dwFlags", W.DWORD)]

    class SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_ = [("ACLineStatus", W.BYTE), ("BatteryFlag", W.BYTE), ("BatteryLifePercent", W.BYTE),
                    ("SystemStatusFlag", W.BYTE), ("BatteryLifeTime", W.DWORD), ("BatteryFullLifeTime", W.DWORD)]

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", W.DWORD), ("Data2", W.WORD), ("Data3", W.WORD), ("Data4", W.BYTE * 8)]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", W.DWORD), ("hWnd", W.HWND), ("uID", W.UINT), ("uFlags", W.UINT),
                    ("uCallbackMessage", W.UINT), ("hIcon", W.HICON), ("szTip", W.WCHAR * 128),
                    ("dwState", W.DWORD), ("dwStateMask", W.DWORD), ("szInfo", W.WCHAR * 256),
                    ("uVersion", W.UINT), ("szInfoTitle", W.WCHAR * 64), ("dwInfoFlags", W.DWORD),
                    ("guidItem", GUID), ("hBalloonIcon", W.HICON)]

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", W.HINSTANCE), ("hIcon", W.HICON),
                    ("hCursor", W.HANDLE), ("hbrBackground", W.HBRUSH), ("lpszMenuName", W.LPCWSTR),
                    ("lpszClassName", W.LPCWSTR)]

    class POWERBROADCAST_SETTING(ctypes.Structure):
        _fields_ = [("PowerSetting", GUID), ("DataLength", W.DWORD), ("Data", W.BYTE * 4)]

    # assinaturas das funções (no Windows 64 bits, sem isso ponteiros e LPARAM estouram)
    user32.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
    user32.CreateWindowExW.restype = W.HWND
    user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    user32.RegisterClassW.restype = W.ATOM
    user32.LoadImageW.argtypes = [W.HINSTANCE, W.LPCWSTR, W.UINT, ctypes.c_int, ctypes.c_int, W.UINT]
    user32.LoadImageW.restype = W.HANDLE
    user32.SendInput.argtypes = [W.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = W.UINT
    user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
    user32.MonitorFromPoint.argtypes = [W.POINT, W.DWORD]
    user32.MonitorFromPoint.restype = W.HMONITOR
    user32.GetMonitorInfoW.argtypes = [W.HMONITOR, ctypes.POINTER(MONITORINFO)]
    user32.GetForegroundWindow.restype = W.HWND
    user32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
    user32.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
    user32.SendMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
    user32.SendMessageW.restype = LRESULT
    user32.FindWindowW.argtypes = [W.LPCWSTR, W.LPCWSTR]
    user32.FindWindowW.restype = W.HWND
    user32.RegisterWindowMessageW.argtypes = [W.LPCWSTR]
    user32.RegisterWindowMessageW.restype = W.UINT
    user32.OpenInputDesktop.restype = W.HANDLE
    user32.GetUserObjectInformationW.argtypes = [W.HANDLE, ctypes.c_int, W.LPVOID, W.DWORD, ctypes.POINTER(W.DWORD)]
    user32.CloseDesktop.argtypes = [W.HANDLE]
    user32.SetForegroundWindow.argtypes = [W.HWND]
    user32.GetWindowLongPtrW.argtypes = [W.HWND, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [W.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.RegisterPowerSettingNotification.argtypes = [W.HANDLE, ctypes.POINTER(GUID), W.DWORD]
    user32.RegisterPowerSettingNotification.restype = W.HANDLE
    user32.MessageBoxW.argtypes = [W.HWND, W.LPCWSTR, W.LPCWSTR, W.UINT]
    shell32.Shell_NotifyIconW.argtypes = [W.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
    shell32.Shell_NotifyIconW.restype = W.BOOL
    kernel32.GetModuleHandleW.argtypes = [W.LPCWSTR]
    kernel32.GetModuleHandleW.restype = W.HMODULE
    kernel32.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    kernel32.OpenProcess.restype = W.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
    kernel32.CloseHandle.argtypes = [W.HANDLE]
    kernel32.CreateMutexW.argtypes = [W.LPVOID, W.BOOL, W.LPCWSTR]
    kernel32.CreateMutexW.restype = W.HANDLE
    kernel32.GetTickCount.restype = W.DWORD
    kernel32.SetThreadExecutionState.argtypes = [W.DWORD]
    kernel32.SetThreadExecutionState.restype = W.DWORD
    kernel32.GetSystemPowerStatus.argtypes = [ctypes.POINTER(SYSTEM_POWER_STATUS)]
    wtsapi32.WTSRegisterSessionNotification.argtypes = [W.HWND, W.DWORD]

    WM_DESTROY, WM_CLOSE, WM_USER = 0x0002, 0x0010, 0x0400
    WM_LBUTTONUP, WM_RBUTTONUP = 0x0202, 0x0205
    WM_QUERYENDSESSION, WM_ENDSESSION, WM_SETTINGCHANGE = 0x0011, 0x0016, 0x001A
    NIN_BALLOONUSERCLICK = 0x0405
    WM_POWERBROADCAST, PBT_POWERSETTINGCHANGE = 0x0218, 0x8013
    WM_WTSSESSION_CHANGE, WTS_SESSION_LOCK, WTS_SESSION_UNLOCK = 0x02B1, 7, 8
    WM_BANDEJA = WM_USER + 20
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x00000001, 0x00000002
    CLASSE_JANELA = "GreenbeardBandeja"

    def guid(texto):
        import uuid
        u = uuid.UUID(texto)
        g = GUID()
        g.Data1, g.Data2, g.Data3 = u.fields[0], u.fields[1], u.fields[2]
        for i, b in enumerate(u.bytes[8:]):
            g.Data4[i] = b
        return g

    GUID_TELA = guid("6FE69556-704A-47A0-8F24-C28D936FDA47")  # GUID_CONSOLE_DISPLAY_STATE

    # ─────────── pequenas funções do sistema ───────────
    def posicao_mouse():
        p = W.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def area_da_tela(x, y, trabalho=True):
        """(x, y, largura, altura) do monitor do ponto; `trabalho` tira a barra de tarefas."""
        mon = user32.MonitorFromPoint(W.POINT(int(x), int(y)), 2)  # MONITOR_DEFAULTTONEAREST
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(mon, ctypes.byref(info))
        r = info.rcWork if trabalho else info.rcMonitor
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    def ultima_entrada():
        li = LASTINPUTINFO()
        li.cbSize = ctypes.sizeof(LASTINPUTINFO)
        user32.GetLastInputInfo(ctypes.byref(li))
        return li.dwTime

    def ms_desde(tick):
        return (kernel32.GetTickCount() - tick) & 0xFFFFFFFF

    def mover_para(x, y):
        """Move pelo SendInput (zera o contador de inatividade do Windows, como um mouse de verdade).
        SetCursorPos NÃO serve: muda o cursor mas o Windows (e o Teams) continua achando que você saiu."""
        vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
        vw, vh = max(2, user32.GetSystemMetrics(78)), max(2, user32.GetSystemMetrics(79))
        ent = INPUT(type=0)
        ent.u.mi = MOUSEINPUT(dx=int(round((x - vx) * 65535 / (vw - 1))), dy=int(round((y - vy) * 65535 / (vh - 1))),
                              mouseData=0, dwFlags=0x0001 | 0x8000 | 0x4000, time=0, dwExtraInfo=0x47424D52)
        return user32.SendInput(1, ctypes.byref(ent), ctypes.sizeof(INPUT)) == 1

    def botao_pressionado():
        return any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x01, 0x02, 0x04))

    def tela_bloqueada():
        """Área de trabalho de entrada não é a "Default" (tela de bloqueio, UAC, troca de usuário)."""
        h = user32.OpenInputDesktop(0, False, 0x0001)  # DESKTOP_READOBJECTS
        if not h:
            return True
        try:
            buf = ctypes.create_unicode_buffer(256)
            n = W.DWORD()
            user32.GetUserObjectInformationW(h, 2, buf, ctypes.sizeof(buf), ctypes.byref(n))  # UOI_NAME
            return buf.value.lower() != "default"
        finally:
            user32.CloseDesktop(h)

    def protetor_de_tela_ligado():
        ligado = W.BOOL()
        user32.SystemParametersInfoW(0x0072, 0, ctypes.byref(ligado), 0)  # SPI_GETSCREENSAVERRUNNING
        return bool(ligado.value)

    def ler_bateria():
        s = SYSTEM_POWER_STATUS()
        if not kernel32.GetSystemPowerStatus(ctypes.byref(s)) or s.BatteryLifePercent == 255 or s.BatteryFlag & 128:
            return False, 100  # sem bateria (PC de mesa) ou desconhecida
        return s.ACLineStatus == 0, int(s.BatteryLifePercent)

    def app_da_frente():
        """Nome do programa da janela da frente, ex.: 'Teams', 'chrome' (sem .exe)."""
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = W.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return ""
        h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = W.DWORD(1024)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                return Path(buf.value).stem
            return ""
        finally:
            kernel32.CloseHandle(h)

    def manter_acordado(sim):
        flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED if sim else 0)
        return kernel32.SetThreadExecutionState(flags) != 0

    def tema_claro():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
                barra = winreg.QueryValueEx(k, "SystemUsesLightTheme")[0]
                apps = winreg.QueryValueEx(k, "AppsUseLightTheme")[0]
                return bool(barra), bool(apps)
        except OSError:
            return False, True

    def abrir_ao_iniciar(sim=None, exe=None, nome_valor=NOME):
        """Lê (sim=None) ou liga/desliga o início automático (registro do usuário, sem administrador)."""
        # CreateKeyEx: em perfis novos a chave "Run" ainda não existe (OpenKey daria erro)
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, CHAVE_INICIO, 0,
                                winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            if sim is None:
                try:
                    return bool(winreg.QueryValueEx(k, nome_valor)[0])
                except OSError:
                    return False
            if sim:
                winreg.SetValueEx(k, nome_valor, 0, winreg.REG_SZ, f'"{exe or EXE_INSTALADO}"')
            else:
                try:
                    winreg.DeleteValue(k, nome_valor)
                except OSError:
                    pass
            return sim

    def promover_icone(exe):
        """Windows 11 esconde ícones novos atrás da setinha ^. O Explorer guarda a escolha em
        HKCU\\Control Panel\\NotifyIconSettings\\<n> (ExecutablePath, IsPromoted). Pomos o nosso na barra
        uma única vez; se você esconder depois, fica escondido. Devolve True se achou a entrada do Greenbeard."""
        alvo = os.path.normcase(str(exe))
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\NotifyIconSettings") as raiz:
                i = 0
                while True:
                    try:
                        sub = winreg.EnumKey(raiz, i)
                    except OSError:
                        return False
                    i += 1
                    with winreg.OpenKey(raiz, sub, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
                        try:
                            caminho = winreg.QueryValueEx(k, "ExecutablePath")[0]
                        except OSError:
                            continue
                        if os.path.normcase(str(caminho)) != alvo:
                            continue
                        winreg.SetValueEx(k, "IsPromoted", 0, winreg.REG_DWORD, 1)
                        return True
        except OSError:  # Windows 10 não tem essa chave
            return False

    def uso_do_processo():
        """(memória em MB, segundos de CPU) deste processo — para os testes medirem o consumo."""
        class PMC(ctypes.Structure):
            _fields_ = [("cb", W.DWORD), ("PageFaultCount", W.DWORD)] + [
                (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                               "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                               "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
        proc = ctypes.c_void_p(-1)  # GetCurrentProcess()
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        kernel32.K32GetProcessMemoryInfo(proc, ctypes.byref(pmc), pmc.cb)
        t = [ctypes.c_ulonglong() for _ in range(4)]
        kernel32.GetProcessTimes(proc, *[ctypes.byref(x) for x in t])
        return round(pmc.WorkingSetSize / 2 ** 20, 1), round((t[2].value + t[3].value) / 1e7, 2)

    def caixa(texto, titulo=NOME, botoes=0x40):
        """MessageBox nativa (0x40 = ícone de informação; 0x24 = pergunta Sim/Não). Devolve o botão."""
        return user32.MessageBoxW(None, texto, titulo, botoes | 0x00010000)  # MB_SETFOREGROUND

    def abrir_arquivo(caminho):
        os.startfile(str(caminho))

    def eh_congelado():
        return bool(getattr(sys, "frozen", False))

    # ─────────── o robô ───────────
    class Robo:
        def __init__(self, cfg, estat):
            self.cfg = cfg
            self.estat = estat
            self.bloqueada = False          # sessão bloqueada (aviso do Windows) — além da conferência direta
            self.tela_apagada = False       # aviso do Windows de que a tela desligou
            self.bateria = (False, 100)
            self.ultima_bateria = 0.0
            self.ultima_checagem = 0.0
            self.motivo_parado = None
            self.movendo = False
            self.app_excluido = None
            self.ultimo_app = ""            # último app de fora que esteve na frente (para a lista "não mexer")
            self.ancora = None
            self.ultimo_manual = time.time()
            self.pos_esperada = posicao_mouse()
            self.tick_robo = None           # GetLastInputInfo logo depois do último movimento do robô
            self.falhas_envio = 0
            self.parar = threading.Event()
            self.thread = threading.Thread(target=self.loop, daemon=True, name="robo")

        def iniciar(self):
            self.thread.start()

        # estado
        def pausado(self):
            return time.time() < self.cfg["pausado_ate"]

        def bateria_baixa(self):
            na_bateria, pct = self.bateria
            return self.cfg["poupar_bateria"] and na_bateria and pct <= LIMITE_BATERIA

        def tela_indisponivel(self):
            return self.bloqueada or self.tela_apagada

        def pode_mexer(self):
            return (self.cfg["ligado"] and not self.pausado() and not self.tela_indisponivel()
                    and dentro_do_horario(self.cfg) and not self.bateria_baixa() and not self.app_excluido)

        def usuario_ativo(self):
            """Você mexeu o mouse (cursor fora de onde o robô deixou) ou usou teclado/clique?"""
            agora = time.time()
            x, y = posicao_mouse()
            ex, ey = self.pos_esperada
            if abs(x - ex) > 2 or abs(y - ey) > 2:
                self.pos_esperada = (x, y)
                self.ultimo_manual = agora
                self.ancora = None
            if botao_pressionado():
                self.ultimo_manual = agora
            tick = ultima_entrada()
            if tick != self.tick_robo:  # a última entrada do Windows não foi nossa: foi você
                self.ultimo_manual = max(self.ultimo_manual, agora - ms_desde(tick) / 1000)
            return agora - self.ultimo_manual < self.cfg["inatividade"]

        def checar_sistema(self):
            agora = time.time()
            if agora - self.ultima_checagem > 1:
                self.ultima_checagem = agora
                self.bloqueada = tela_bloqueada() or protetor_de_tela_ligado()
                app = app_da_frente()
                if app and app.lower() not in ("explorer", "shellexperiencehost", "searchhost", "startmenuexperiencehost"):
                    self.ultimo_app = app
                excl = {a.lower() for a in self.cfg["apps_excluidos"]}
                self.app_excluido = app if app and app.lower() in excl else None
            if agora - self.ultima_bateria > 60:
                self.ultima_bateria = agora
                self.bateria = ler_bateria()
            desligar = self.cfg["desligar_em"]
            if desligar and agora >= desligar:
                self.cfg["ligado"] = False
                self.cfg["desligar_em"] = 0
                salvar_config(self.cfg)
                log("desligado pelo tempo escolhido")

        def loop(self):
            while not self.parar.is_set():
                try:
                    self.checar_sistema()
                    if self.pode_mexer() and not self.usuario_ativo():
                        self.passo()
                except Exception as e:  # nunca deixa o robô morrer
                    log(f"erro no robô: {e!r}")
                    self.movendo = False
                self.parar.wait(1.0 if self.pode_mexer() else 2.0)

        def passo(self):
            x, y = posicao_mouse()
            if self.ancora is None:
                self.ancora = (x, y)
            _, alcance, faixa_duracao, faixa_pausa = INTENSIDADES[self.cfg["intensidade"]]
            nx, ny = destino(x, y, area_da_tela(x, y), self.ancora, alcance)
            duracao = random.uniform(*faixa_duracao)
            pontos = caminho(x, y, nx, ny, max(8, int(duracao / 0.03)))
            inicio = time.time()
            self.movendo = True
            for px, py in pontos:
                if self.parar.is_set() or self.usuario_ativo() or not self.pode_mexer():
                    break
                if mover_para(px, py):
                    self.falhas_envio = 0
                else:
                    self.falhas_envio += 1
                    if self.falhas_envio == 1:
                        log("o Windows recusou o movimento (janela de administrador na frente?)")
                self.pos_esperada = posicao_mouse()
                self.tick_robo = ultima_entrada()
                time.sleep(duracao / len(pontos))
            self.movendo = False
            self.estat.somar(movimentos=1)
            pausa = random.uniform(*faixa_pausa) * (3 if random.random() < 0.1 else 1)
            fim = time.time() + pausa
            while time.time() < fim and self.pode_mexer() and not self.usuario_ativo() and not self.parar.is_set():
                time.sleep(0.1)
            self.estat.somar(segundos=time.time() - inicio)

    # ─────────── a interface ───────────
    import tkinter as tk

    def escala(root):
        return max(1.0, root.winfo_fpixels("1i") / 96.0)

    class Tema:
        def __init__(self, claro):
            self.claro = claro
            self.fundo = "#f3f3f3" if claro else "#202020"
            self.cartao = "#ffffff" if claro else "#2c2c2c"
            self.borda = "#e2e2e2" if claro else "#3a3a3a"
            self.texto = "#1b1b1b" if claro else "#f2f2f2"
            self.sub = "#5f5f5f" if claro else "#a8a8a8"
            self.botao = "#ececec" if claro else "#383838"
            self.botao_hover = "#e0e0e0" if claro else "#454545"
            self.verde = "#1f9d48" if claro else "#3fb950"
            self.verde_texto = "#ffffff" if claro else "#0d1117"

    class App:
        def __init__(self, autoteste=0):
            self.autoteste = autoteste
            # O que chega pela janela da bandeja (cliques, mensagens) vai para esta fila e é tratado pelo Tk.
            # NUNCA chamar o Tk de dentro de wndproc: ela roda no meio do loop do Tk e corromperia o estado
            # interno dele (Fatal Python error: PyEval_RestoreThread) — achado nos testes do Windows.
            self.fila = queue.SimpleQueue()
            self.cfg = carregar_config()
            escolher_idioma(self.cfg)
            self.estat = Estatisticas()
            self.robo = Robo(self.cfg, self.estat)
            self.versao_nova = None
            self.painel = None
            self.halo = None
            self.acordado = None
            self.estado_icone = None
            self.ultimo_salvamento = time.time()
            self.root = tk.Tk()
            self.root.withdraw()
            self.root.title(NOME)
            self.s = escala(self.root)
            self.fonte = ("Segoe UI", 9)
            self.fonte_titulo = ("Segoe UI Semibold", 11)
            self.fonte_peq = ("Segoe UI", 8)
            self.icones = {}
            self.criar_janela_bandeja()
            self.criar_halo()
            self.resultado = {"versao": VERSAO, "bandeja": self.bandeja_ok, "erros": [], "alternou": 0}

        # ── janela escondida que recebe os cliques da bandeja e os avisos do Windows ──
        def criar_janela_bandeja(self):
            self._proc = WNDPROC(self.wndproc)  # guardar a referência: senão o Python a libera e o Windows trava
            inst = kernel32.GetModuleHandleW(None)
            wc = WNDCLASSW()
            wc.lpfnWndProc = self._proc
            wc.hInstance = inst
            wc.lpszClassName = CLASSE_JANELA
            user32.RegisterClassW(ctypes.byref(wc))
            # as mensagens precisam existir ANTES da janela: o Windows já chama wndproc durante a criação
            self.msg_barra_recriada = user32.RegisterWindowMessageW("TaskbarCreated")
            self.msg_abrir = user32.RegisterWindowMessageW("Greenbeard-abrir-painel")
            self.msg_sair = user32.RegisterWindowMessageW("Greenbeard-sair")
            self.hwnd = user32.CreateWindowExW(0, CLASSE_JANELA, NOME, 0, 0, 0, 0, 0, None, None, inst, None)
            wtsapi32.WTSRegisterSessionNotification(self.hwnd, 0)  # NOTIFY_FOR_THIS_SESSION
            user32.RegisterPowerSettingNotification(self.hwnd, ctypes.byref(GUID_TELA), 0)
            self.carregar_icones()
            self.bandeja_ok = self.mostrar_icone(adicionar=True)

        def carregar_icones(self):
            pasta = pasta_recursos()
            barra_clara, _ = tema_claro()
            tom = "escuro" if barra_clara else "claro"  # ícone escuro numa barra clara, e vice-versa
            tam = user32.GetSystemMetrics(49)  # SM_CXSMICON (respeita a escala da tela)
            for estado, arquivo in (("ativo", "bandeja-ativo.ico"), ("mexendo", "bandeja-mexendo.ico"),
                                    ("parado", f"bandeja-parado-{tom}.ico"), ("desligado", f"bandeja-desligado-{tom}.ico")):
                h = user32.LoadImageW(None, str(pasta / arquivo), 1, tam, tam, 0x0010)  # IMAGE_ICON, LR_LOADFROMFILE
                self.icones[estado] = h
                if not h:
                    log(f"ícone não carregou: {arquivo}")

        def mostrar_icone(self, adicionar=False, estado="parado", dica=NOME):
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self.hwnd
            nid.uID = 1
            nid.uFlags = 0x1 | 0x2 | 0x4  # mensagem, ícone, dica
            nid.uCallbackMessage = WM_BANDEJA
            nid.hIcon = self.icones.get(estado) or self.icones.get("parado")
            nid.szTip = dica[:127]
            return bool(shell32.Shell_NotifyIconW(0 if adicionar else 1, ctypes.byref(nid)))

        def tirar_icone(self):
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self.hwnd
            nid.uID = 1
            shell32.Shell_NotifyIconW(2, ctypes.byref(nid))

        def trocar_tema(self):
            self.resultado["tema_trocado"] = self.resultado.get("tema_trocado", 0) + 1
            self.carregar_icones()
            self.estado_icone = None  # o próximo tique redesenha com o ícone do tema novo
            if self.painel is not None:
                self.reconstruir_painel()

        def avisar_balao(self, titulo, texto):
            """Aviso do Windows saindo do ícone (some sozinho; clicar nele abre a atualização)."""
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self.hwnd
            nid.uID = 1
            nid.uFlags = 0x10  # NIF_INFO
            nid.szInfoTitle = titulo[:63]
            nid.szInfo = texto[:255]
            nid.dwInfoFlags = 0x1  # NIIF_INFO
            return bool(shell32.Shell_NotifyIconW(1, ctypes.byref(nid)))

        def recolocar_icone(self):
            self.estado_icone = None
            self.mostrar_icone(adicionar=True)

        def bombear(self):
            """Trata, já dentro do Tk, o que a janela da bandeja pediu."""
            while True:
                try:
                    tarefa = self.fila.get_nowait()
                except queue.Empty:
                    break
                try:
                    tarefa()
                except Exception as e:
                    log(f"erro ao tratar pedido da bandeja: {e!r}")
            self.root.after(50, self.bombear)

        def wndproc(self, hwnd, msg, wparam, lparam):
            try:
                if msg == WM_BANDEJA:
                    if lparam == WM_LBUTTONUP:
                        self.fila.put(self.alternar_painel)
                    elif lparam == WM_RBUTTONUP:
                        self.fila.put(self.mostrar_menu)
                    elif lparam == NIN_BALLOONUSERCLICK:  # clicou no aviso de versão nova
                        self.fila.put(lambda: self.procurar_atualizacoes(True))
                    return 0
                if msg == WM_QUERYENDSESSION:
                    return 1  # pode desligar
                if msg == WM_ENDSESSION:
                    if wparam:  # o Windows vai desligar/reiniciar: salva agora (o tique dos 30s não chega a rodar)
                        self.estat.salvar()
                    return 0
                if msg == WM_SETTINGCHANGE and lparam:
                    if ctypes.wstring_at(lparam) == "ImmersiveColorSet":  # tema claro/escuro mudou
                        self.fila.put(self.trocar_tema)
                if msg == self.msg_barra_recriada:  # o Explorer reiniciou: põe o ícone de volta
                    self.fila.put(self.recolocar_icone)
                    return 0
                if msg == self.msg_abrir:  # alguém abriu o Greenbeard de novo: mostra o painel desta cópia
                    self.fila.put(self.abrir_painel)
                    return 0
                if msg == self.msg_sair:
                    self.fila.put(self.sair)
                    return 0
                if msg == WM_WTSSESSION_CHANGE:
                    if wparam == WTS_SESSION_LOCK:
                        self.robo.bloqueada = True
                    elif wparam == WTS_SESSION_UNLOCK:
                        self.robo.bloqueada = False
                        self.robo.ultimo_manual = time.time()
                    return 0
                if msg == WM_POWERBROADCAST and wparam == PBT_POWERSETTINGCHANGE and lparam:
                    s = ctypes.cast(lparam, ctypes.POINTER(POWERBROADCAST_SETTING)).contents
                    self.robo.tela_apagada = s.Data[0] == 0  # 0 = desligada, 1 = ligada, 2 = escurecida
                    return 1
            except Exception as e:
                log(f"erro na janela: {e!r}")
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        # ── estado e textos ──
        def texto_estado(self):
            r, c = self.robo, self.cfg
            if not c["ligado"]:
                return tr("Desativado")
            if r.pausado():
                h = hora(c["pausado_ate"])
                amanha = time.localtime(c["pausado_ate"]).tm_mday != time.localtime().tm_mday
                return tr("Pausado até amanhã {h}", h=h) if amanha else tr("Pausado até {h}", h=h)
            if not dentro_do_horario(c):
                return tr("Fora do horário — volta {quando}", quando=proximo_inicio(c))
            if r.bateria_baixa():
                return tr("Bateria em {p}% — descansando", p=r.bateria[1])
            if r.app_excluido:
                return tr("Parado: {app} está na frente", app=r.app_excluido)
            if r.tela_indisponivel():
                return tr("Tela bloqueada ou apagada — esperando você")
            if r.movendo:
                return tr("Mexendo o mouse por você")
            return tr("Ativo — começa após {n}s parado", n=c["inatividade"])

        def tique(self):
            """1x por segundo: ícone, manter acordado, estatísticas, painel."""
            try:
                r, c = self.robo, self.cfg
                estado = ("desligado" if not c["ligado"] else "mexendo" if r.movendo
                          else "ativo" if r.pode_mexer() else "parado")
                dica = f"{NOME} — {self.texto_estado()}"
                if (estado, dica) != self.estado_icone:
                    self.estado_icone = (estado, dica)
                    self.mostrar_icone(estado=estado, dica=dica)
                querer = r.pode_mexer() and c["manter_acordado"]  # fora do horário/pausado: o PC dorme normal
                if querer != self.acordado:
                    self.acordado = querer
                    manter_acordado(querer)
                if time.time() - self.ultimo_salvamento > 30:
                    self.ultimo_salvamento = time.time()
                    self.estat.salvar()
                if self.painel is not None:
                    self.atualizar_painel()
            except Exception as e:
                log(f"erro no tique: {e!r}")
            self.root.after(1000, self.tique)

        # ── círculo em volta do cursor ──
        def criar_halo(self):
            t = int(self.cfg["tamanho_halo"] * self.s)
            self.halo = tk.Toplevel(self.root)
            self.halo.overrideredirect(True)
            self.halo.attributes("-topmost", True)
            chave = "#010203"
            self.halo.configure(bg=chave)
            self.halo.attributes("-transparentcolor", chave)
            self.halo.attributes("-alpha", 0.85)
            self.halo_canvas = tk.Canvas(self.halo, width=t, height=t, bg=chave, highlightthickness=0)
            self.halo_canvas.pack()
            self.halo_tam = t
            self.desenhar_halo()
            self.halo.withdraw()
            self.halo.update_idletasks()
            hwnd = int(self.halo.wm_frame(), 16)
            estilo = user32.GetWindowLongPtrW(hwnd, -20)  # GWL_EXSTYLE
            # cliques passam direto, não rouba o foco, não aparece na barra de tarefas nem no Alt+Tab
            user32.SetWindowLongPtrW(hwnd, -20, estilo | 0x20 | 0x80000 | 0x08000000 | 0x80)
            self.halo_hwnd = hwnd
            self.halo_visivel = False

        def desenhar_halo(self):
            t = self.halo_tam
            cor = CORES_HALO[self.cfg["cor_halo"]][1]
            c = self.halo_canvas
            c.delete("all")
            c.config(width=t, height=t)
            c.create_oval(3, 3, t - 3, t - 3, outline="#202020", width=1)
            c.create_oval(5, 5, t - 5, t - 5, outline=cor, width=max(3, int(3 * self.s)))

        def mover_halo(self):
            try:
                querer = self.cfg["halo"] and self.robo.movendo
                if querer:
                    x, y = posicao_mouse()
                    t = self.halo_tam
                    self.halo.geometry(f"{t}x{t}+{x - t // 2}+{y - t // 2}")
                    if not self.halo_visivel:
                        self.halo.deiconify()
                        self.halo_visivel = True
                elif self.halo_visivel:
                    self.halo.withdraw()
                    self.halo_visivel = False
            except Exception as e:
                log(f"erro no círculo: {e!r}")
            self.root.after(30 if self.robo.movendo else 200, self.mover_halo)

        # ── menu do botão direito ──
        def mostrar_menu(self):
            c = self.cfg
            m = tk.Menu(self.root, tearoff=False)
            m.add_command(label=tr("Desativar") if c["ligado"] else tr("Ativar"), command=self.alternar_ligado)
            if self.robo.pausado():
                m.add_command(label=tr("Retomar"), command=lambda: self.pausar(None))
            else:
                pm = tk.Menu(m, tearoff=False)
                for minutos, rotulo in PAUSAS_PAINEL:
                    pm.add_command(label=tr(rotulo), command=lambda mi=minutos: self.pausar(mi))
                m.add_cascade(label=tr("Pausar"), menu=pm)
            hm = tk.Menu(m, tearoff=False)
            self._var_horario = tk.StringVar(value=c["horario"])
            for chave, (nome, *_r) in HORARIOS.items():
                hm.add_radiobutton(label=tr(nome), value=chave, variable=self._var_horario,
                                   command=lambda k=chave: self.mudar("horario", k))
            m.add_cascade(label=tr("Horário"), menu=hm)
            m.add_separator()
            am = tk.Menu(m, tearoff=False)
            app = self.robo.ultimo_app
            if app and app.lower() not in {a.lower() for a in c["apps_excluidos"]}:
                am.add_command(label=tr("Adicionar “{app}”", app=app), command=lambda: self.excluir_app(app, True))
            elif not c["apps_excluidos"]:
                am.add_command(label=tr("Use outro app e volte aqui para adicioná-lo"), state="disabled")
            for a in c["apps_excluidos"]:
                am.add_command(label=tr("Tirar “{app}” da lista", app=a), command=lambda a=a: self.excluir_app(a, False))
            m.add_cascade(label=tr("Não mexer com estes apps na frente"), menu=am)
            cm = tk.Menu(m, tearoff=False)
            self._var_cor = tk.StringVar(value=c["cor_halo"])
            for chave, (nome, _hex) in CORES_HALO.items():
                cm.add_radiobutton(label=tr(nome), value=chave, variable=self._var_cor,
                                   command=lambda k=chave: self.mudar("cor_halo", k))
            m.add_cascade(label=tr("Cor do círculo"), menu=cm)
            im = tk.Menu(m, tearoff=False)
            self._var_idioma = tk.StringVar(value=c["idioma"])
            for chave, nome in IDIOMAS.items():
                im.add_radiobutton(label=tr(nome), value=chave, variable=self._var_idioma,
                                   command=lambda k=chave: self.mudar_idioma(k))
            m.add_cascade(label=tr("Idioma") + " / Language", menu=im)
            try:
                inicio = abrir_ao_iniciar()
            except OSError:
                inicio = False
            self._var_inicio = tk.BooleanVar(value=inicio)
            m.add_checkbutton(label=tr("Abrir ao iniciar o Windows"), variable=self._var_inicio,
                              command=lambda: abrir_ao_iniciar(self._var_inicio.get(), self.exe_atual()))
            m.add_separator()
            m.add_command(label=(tr("Atualizar para a versão {v}", v=self.versao_nova["versao"]) if self.versao_nova
                                 else tr("Procurar atualizações")), command=lambda: self.procurar_atualizacoes(True))
            m.add_command(label=tr("Ver registro (log)"), command=lambda: abrir_arquivo(ARQUIVO_LOG))
            m.add_command(label=tr("Abrir pasta de dados"), command=lambda: abrir_arquivo(PASTA_DADOS))
            m.add_command(label=tr("Desinstalar o {nome}…", nome=NOME), command=self.desinstalar)
            m.add_separator()
            m.add_command(label=f"{NOME} {VERSAO}", state="disabled")
            m.add_command(label=tr("Sair do {nome}", nome=NOME), command=self.sair)
            x, y = posicao_mouse()
            # truque do Windows: a janela precisa estar na frente para o menu sumir ao clicar fora
            self.root.deiconify()
            self.root.geometry(f"1x1+{x}+{y}")
            self.root.attributes("-alpha", 0.0)
            user32.SetForegroundWindow(int(self.root.wm_frame(), 16))
            try:
                m.tk_popup(x, y)
            finally:
                m.grab_release()
                self.root.after(100, self.root.withdraw)

        # ── ações ──
        def mudar(self, chave, valor):
            self.cfg[chave] = valor
            salvar_config(self.cfg)
            if chave == "cor_halo":
                self.desenhar_halo()
            log(f"{chave}: {valor}")
            self.reconstruir_painel()

        def alternar_ligado(self):
            self.cfg["ligado"] = not self.cfg["ligado"]
            if self.cfg["ligado"]:
                self.cfg["pausado_ate"] = 0
            salvar_config(self.cfg)
            log("ativado" if self.cfg["ligado"] else "desativado")
            self.reconstruir_painel()

        def pausar(self, minutos):
            if minutos is None:
                self.cfg["pausado_ate"] = 0
            elif minutos == 0:
                self.cfg["pausado_ate"] = amanha_8h()
            else:
                self.cfg["pausado_ate"] = time.time() + minutos * 60
            salvar_config(self.cfg)
            self.reconstruir_painel()

        def desligar_em(self, horas):
            self.cfg["desligar_em"] = time.time() + horas * 3600 if horas else 0
            salvar_config(self.cfg)
            self.reconstruir_painel()

        def excluir_app(self, app, incluir):
            lista = [a for a in self.cfg["apps_excluidos"] if a.lower() != app.lower()]
            if incluir:
                lista.append(app)
            self.cfg["apps_excluidos"] = lista
            salvar_config(self.cfg)

        def mudar_idioma(self, escolha):
            self.cfg["idioma"] = escolha
            salvar_config(self.cfg)
            escolher_idioma(self.cfg)
            self.reconstruir_painel()

        def exe_atual(self):
            return Path(sys.executable) if eh_congelado() else EXE_INSTALADO

        # ── painel (clique no ícone) ──
        def alternar_painel(self):
            self.resultado["alternou"] += 1
            if self.painel is not None:
                self.fechar_painel()
            else:
                self.abrir_painel()

        def fechar_painel(self):
            if self.painel is not None:
                self.painel.destroy()
                self.painel = None

        def reconstruir_painel(self):
            if self.painel is not None:
                self.fechar_painel()
                self.abrir_painel()

        def abrir_painel(self):
            if self.painel is not None:
                self.painel.lift()
                return
            _, apps_claro = tema_claro()
            T = self.tema = Tema(apps_claro)
            s = self.s
            p = self.painel = tk.Toplevel(self.root)
            p.overrideredirect(True)
            p.attributes("-topmost", True)
            p.configure(bg=T.borda)
            corpo = tk.Frame(p, bg=T.fundo, padx=int(12 * s), pady=int(12 * s))
            corpo.pack(padx=1, pady=1, fill="both")
            self.widgets = {}
            largura = int(320 * s)

            def cartao(titulo=None):
                f = tk.Frame(corpo, bg=T.cartao, highlightbackground=T.borda, highlightthickness=1,
                             padx=int(10 * s), pady=int(8 * s))
                f.pack(fill="x", pady=(0, int(8 * s)))
                if titulo:
                    tk.Label(f, text=titulo, bg=T.cartao, fg=T.sub, font=self.fonte_peq, anchor="w").pack(fill="x")
                return f

            def segmentos(pai, opcoes, atual, acao):
                linha = tk.Frame(pai, bg=T.cartao)
                linha.pack(fill="x", pady=(int(4 * s), 0))
                for valor, rotulo in opcoes:
                    sel = valor == atual
                    b = tk.Label(linha, text=rotulo, bg=T.verde if sel else T.botao, fg=T.verde_texto if sel else T.texto,
                                 font=self.fonte, padx=int(6 * s), pady=int(3 * s), cursor="hand2")
                    b.pack(side="left", expand=True, fill="x", padx=1)
                    b.bind("<Button-1>", lambda _e, v=valor: acao(v))
                    if not sel:
                        b.bind("<Enter>", lambda _e, w=b: w.config(bg=T.botao_hover))
                        b.bind("<Leave>", lambda _e, w=b: w.config(bg=T.botao))
                return linha

            def opcao(pai, texto, chave):
                var = tk.BooleanVar(value=self.cfg[chave])
                cb = tk.Checkbutton(pai, text=texto, variable=var, bg=T.cartao, fg=T.texto, font=self.fonte,
                                    selectcolor=T.cartao, activebackground=T.cartao, activeforeground=T.texto,
                                    anchor="w", command=lambda: self.mudar(chave, var.get()))
                cb.pack(fill="x")
                return cb

            # cabeçalho: nome, estado e a chave de liga/desliga
            topo = tk.Frame(corpo, bg=T.fundo)
            topo.pack(fill="x", pady=(0, int(10 * s)))
            textos = tk.Frame(topo, bg=T.fundo)
            textos.pack(side="left", fill="x", expand=True)
            tk.Label(textos, text=NOME, bg=T.fundo, fg=T.texto, font=self.fonte_titulo, anchor="w").pack(fill="x")
            self.widgets["estado"] = tk.Label(textos, text="", bg=T.fundo, fg=T.sub, font=self.fonte, anchor="w",
                                              justify="left", wraplength=int(230 * s))
            self.widgets["estado"].pack(fill="x")
            chave = tk.Canvas(topo, width=int(44 * s), height=int(24 * s), bg=T.fundo, highlightthickness=0,
                              cursor="hand2")
            chave.pack(side="right")
            chave.bind("<Button-1>", lambda _e: self.alternar_ligado())
            self.widgets["chave"] = chave

            # estatísticas
            c = cartao()
            self.widgets["hoje"] = tk.Label(c, text="", bg=T.cartao, fg=T.texto, font=self.fonte, anchor="w")
            self.widgets["hoje"].pack(fill="x")
            self.widgets["semana"] = tk.Label(c, text="", bg=T.cartao, fg=T.sub, font=self.fonte_peq, anchor="w")
            self.widgets["semana"].pack(fill="x")

            c = cartao(tr("Começar após"))
            segmentos(c, [(t, f"{t}s" if t < 60 else f"{t // 60}m") for t in TEMPOS], self.cfg["inatividade"],
                      lambda v: self.mudar("inatividade", v))

            if self.robo.pausado():
                c = cartao(tr("Pausar"))
                b = tk.Label(c, text=tr("Retomar"), bg=T.verde, fg=T.verde_texto, font=self.fonte, pady=int(3 * s),
                             cursor="hand2")
                b.pack(fill="x", pady=(int(4 * s), 0))
                b.bind("<Button-1>", lambda _e: self.pausar(None))
            else:
                c = cartao(tr("Pausar"))
                segmentos(c, [(m, tr(r)) for m, r in PAUSAS_PAINEL], None, self.pausar)

            c = cartao(tr("Desligar sozinho"))
            self.widgets["desliga"] = tk.Label(c, text="", bg=T.cartao, fg=T.sub, font=self.fonte_peq, anchor="w")
            self.widgets["desliga"].pack(fill="x")
            segmentos(c, [(h, tr(r)) for h, r in DESLIGAR_PAINEL], None, self.desligar_em)

            c = cartao(tr("Movimento"))
            segmentos(c, [(k, tr(v[0])) for k, v in INTENSIDADES.items()], self.cfg["intensidade"],
                      lambda v: self.mudar("intensidade", v))

            c = cartao(tr("Opções"))
            opcao(c, tr("Não deixar o PC dormir"), "manter_acordado")
            opcao(c, tr("Descansar com bateria < {n}%", n=LIMITE_BATERIA), "poupar_bateria")
            opcao(c, tr("Círculo no cursor"), "halo")
            # horário: um botão que passa para a próxima opção (um menu suspenso tiraria o foco e fecharia o painel)
            linha = tk.Frame(c, bg=T.cartao)
            linha.pack(fill="x", pady=(int(4 * s), 0))
            tk.Label(linha, text=tr("Horário"), bg=T.cartao, fg=T.texto, font=self.fonte).pack(side="left")
            chaves = list(HORARIOS)
            prox = chaves[(chaves.index(self.cfg["horario"]) + 1) % len(chaves)]
            b = tk.Label(linha, text=tr(HORARIOS[self.cfg["horario"]][0]) + "  ›", bg=T.botao, fg=T.texto,
                         font=self.fonte, padx=int(6 * s), pady=int(2 * s), cursor="hand2")
            b.pack(side="right")
            b.bind("<Button-1>", lambda _e: self.mudar("horario", prox))
            self.widgets["horario"] = b

            # rodapé
            rod = tk.Frame(corpo, bg=T.fundo)
            rod.pack(fill="x")
            for texto, acao in ((f"⟳ {tr('Procurar atualizações')}", lambda: self.procurar_atualizacoes(True)),
                                (f"⚙ {tr('Ajustes')}", self.mostrar_menu)):
                b = tk.Label(rod, text=texto, bg=T.fundo, fg=T.sub, font=self.fonte_peq, cursor="hand2")
                b.pack(side="left", padx=(0, int(10 * s)))
                b.bind("<Button-1>", lambda _e, a=acao: (self.fechar_painel(), a()))
            b = tk.Label(rod, text=f"v{VERSAO}", bg=T.fundo, fg=T.sub, font=self.fonte_peq)
            b.pack(side="right")

            self.atualizar_painel()
            p.update_idletasks()
            p.geometry(f"{largura}x{p.winfo_reqheight()}")
            p.update_idletasks()
            self.posicionar_painel(largura, p.winfo_reqheight())
            p.bind("<FocusOut>", lambda _e: self.root.after(150, self.fechar_se_sem_foco))
            p.bind("<Escape>", lambda _e: self.fechar_painel())
            p.deiconify()
            p.lift()
            p.focus_force()
            try:
                user32.SetForegroundWindow(int(p.wm_frame(), 16))
            except Exception:
                pass

        def fechar_se_sem_foco(self):
            if self.painel is not None and self.autoteste == 0:
                foco = self.painel.focus_get()
                if foco is None:
                    self.fechar_painel()

        def posicionar_painel(self, w, h):
            """Perto do ícone: acima da barra de tarefas (ou abaixo/ao lado, se a barra estiver em outro lugar)."""
            x, y = posicao_mouse()
            ax, ay, aw, ah = area_da_tela(x, y)
            m = int(10 * self.s)
            px = min(max(ax + m, x - w // 2), ax + aw - w - m)
            if y >= ay + ah:          # barra embaixo (o normal)
                py = ay + ah - h - m
            elif y < ay:              # barra em cima
                py = ay + m
            else:                     # barra de lado ou clique de outro lugar
                py = min(max(ay + m, y - h // 2), ay + ah - h - m)
                px = ax + aw - w - m if x > ax + aw / 2 else ax + m
            self.painel.geometry(f"{w}x{h}+{int(px)}+{int(py)}")

        def atualizar_painel(self):
            if self.painel is None:
                return
            T, s, w = self.tema, self.s, self.widgets
            w["estado"].config(text=self.texto_estado(), fg=T.verde if self.robo.pode_mexer() else T.sub)
            hoje = self.estat.dias.get(time.strftime("%Y-%m-%d"), {"segundos": 0, "movimentos": 0})
            w["hoje"].config(text=tr("Hoje: {d} de presença · {m}", d=formatar_duracao(hoje["segundos"]),
                                     m=qtd_movimentos(hoje["movimentos"])))
            seg, mov = self.estat.semana()
            w["semana"].config(text=tr("Últimos 7 dias: {d} · {m}", d=formatar_duracao(seg), m=qtd_movimentos(mov)))
            d = self.cfg["desligar_em"]
            w["desliga"].config(text=tr("Desliga às {h}", h=hora(d)) if d
                                else tr("Sem limite de tempo"))
            ch = w["chave"]
            ch.delete("all")
            ligado = self.cfg["ligado"]
            W_, H_ = int(44 * s), int(24 * s)
            cor = T.verde if ligado else ("#c8c8c8" if T.claro else "#5a5a5a")
            r = H_ / 2
            ch.create_oval(0, 0, H_, H_, fill=cor, outline=cor)
            ch.create_oval(W_ - H_, 0, W_, H_, fill=cor, outline=cor)
            ch.create_rectangle(r, 0, W_ - r, H_, fill=cor, outline=cor)
            bx = W_ - H_ + 3 if ligado else 3
            ch.create_oval(bx, 3, bx + H_ - 6, H_ - 3, fill="#ffffff", outline="#ffffff")

        # ── atualizações ──
        def procurar_atualizacoes(self, avisar):
            threading.Thread(target=self._procurar, args=(avisar,), daemon=True).start()

        def _procurar(self, avisar):
            achou = buscar_ultima_versao()
            self.fila.put(lambda: self.resultado_da_busca(achou, avisar))  # só o Tk mexe no Tk

        def resultado_da_busca(self, achou, avisar):
            if achou is None:
                if avisar:
                    caixa(tr("Confira a internet e tente de novo."), tr("Não consegui procurar atualizações"), 0x30)
                return
            nova = versao_numeros(achou["versao"]) > versao_numeros(VERSAO)
            self.versao_nova = achou if nova else None
            if not avisar:
                if nova and self.cfg["versao_avisada"] != achou["versao"]:
                    self.cfg["versao_avisada"] = achou["versao"]
                    salvar_config(self.cfg)
                    self.avisar_balao(tr("Nova versão do {nome}: {v}", nome=NOME, v=achou["versao"]),
                                      tr("Clique aqui para atualizar."))
                return
            if not nova:
                caixa(tr("Você está na versão mais nova ({v}).", v=VERSAO), tr("O {nome} está atualizado", nome=NOME))
                return
            r = caixa(tr("Você tem a {atual}. Atualizar agora? O {nome} fecha e abre de novo sozinho.",
                         atual=VERSAO, nome=NOME), tr("Nova versão do {nome}: {v}", nome=NOME, v=achou["versao"]), 0x24)
            if r == 6:  # IDYES
                threading.Thread(target=self._instalar_atualizacao, args=(achou,), daemon=True).start()

        def _instalar_atualizacao(self, achou):
            try:
                exe = baixar(achou["exe"], 200_000_000)
                manifesto = baixar(achou["manifesto"], 10_000)
                assinatura = baixar(achou["assinatura"], 10_000).decode("ascii", "replace")
                erro = conferir_pacote(achou["versao"], exe, manifesto, assinatura)
                if erro:
                    log(f"atualização recusada: {erro}")
                    self.fila.put(lambda: caixa(tr("A atualização não passou na conferência de assinatura e foi descartada."),
                                                tr("Não consegui instalar a atualização"), 0x30))
                    return
                trocar_exe(self.exe_atual(), exe)
                log(f"atualizado para {achou['versao']}")
                self.fila.put(self.sair)
            except Exception as e:
                log(f"erro ao atualizar: {e!r}")
                self.fila.put(lambda: caixa(tr("Confira a internet e tente de novo."),
                                            tr("Não consegui instalar a atualização"), 0x30))

        # ── desinstalar e sair ──
        def desinstalar(self):
            if caixa(tr("Desinstalar o {nome}? Seus ajustes também serão apagados.", nome=NOME), NOME, 0x24) != 6:
                return
            abrir_ao_iniciar(False)
            import shutil
            shutil.rmtree(PASTA_DADOS, ignore_errors=True)
            exe = self.exe_atual()
            if eh_congelado() and exe.parent == PASTA_PROGRAMA:
                # apaga o .exe depois que este processo fechar
                subprocess.Popen(f'cmd /c ping -n 3 127.0.0.1 >nul & rmdir /s /q "{PASTA_PROGRAMA}" & '
                                 f'rmdir /s /q "{PASTA_LOCAL}"',
                                 creationflags=0x08000000)  # CREATE_NO_WINDOW
            log("desinstalado")
            self.sair()

        def sair(self):
            try:
                self.robo.parar.set()
                self.estat.somar()
                self.estat.salvar()
                manter_acordado(False)
                self.tirar_icone()
            finally:
                self.root.quit()

        # ── rodar ──
        def rodar(self):
            log(f"{NOME} {VERSAO} iniciado ({'exe' if eh_congelado() else 'python'}; idioma {IDIOMA})")
            self.robo.iniciar()
            self.root.after(50, self.bombear)
            self.root.after(500, self.tique)
            self.root.after(15_000, apagar_velho)  # a versão velha pode levar uns segundos para soltar o arquivo
            if eh_congelado() and not self.cfg["icone_promovido"]:
                for ms in (3000, 30_000, 120_000):  # o Explorer cria a entrada um pouco depois do ícone aparecer
                    self.root.after(ms, self.tentar_promover)
            self.root.after(200, self.mover_halo)
            if not self.autoteste:
                self.root.after(15_000, lambda: self.procurar_atualizacoes(False))
                self.root.after(24 * 3600 * 1000, self.checagem_diaria)
            else:
                self.root.after(1000, self.abrir_painel)
                # clique de verdade no ícone (pelo mesmo caminho do Windows): fecha e reabre o painel
                for ms in (2500, 3500):
                    self.root.after(ms, lambda: user32.PostMessageW(self.hwnd, WM_BANDEJA, 0, WM_LBUTTONUP))
                self.root.after(4500, self.autoteste_avisos)
                self.root.after(int(self.autoteste * 1000), self.terminar_autoteste)
            self.root.mainloop()

        def checagem_diaria(self):
            self.procurar_atualizacoes(False)
            self.root.after(24 * 3600 * 1000, self.checagem_diaria)

        def tentar_promover(self):
            if self.cfg["icone_promovido"]:
                return
            if promover_icone(Path(sys.executable).resolve()):
                self.cfg["icone_promovido"] = True
                salvar_config(self.cfg)
                self.resultado["icone_promovido"] = True
                log("ícone posto na barra de tarefas")

        def autoteste_avisos(self):
            """Os avisos do Windows pelo mesmo caminho de verdade: tema mudou, PC vai desligar, versão nova."""
            texto = ctypes.create_unicode_buffer("ImmersiveColorSet")
            user32.SendMessageW(self.hwnd, WM_SETTINGCHANGE, 0, ctypes.addressof(texto))
            self.estat.somar(segundos=0.001)
            user32.SendMessageW(self.hwnd, WM_ENDSESSION, 1, 0)
            self.resultado["salvou_ao_desligar"] = ARQUIVO_ESTATISTICAS.exists()
            self.resultado["balao"] = self.avisar_balao("Greenbeard", "teste")

        def terminar_autoteste(self):
            r = self.resultado
            r["painel_abriu"] = self.painel is not None and self.painel.winfo_ismapped()
            r["movimentos"] = self.estat.hoje()["movimentos"]
            r["estado"] = self.texto_estado()
            r["manter_acordado"] = self.acordado
            r["memoria_mb"], r["cpu_s"] = uso_do_processo()
            achou = buscar_ultima_versao()
            r["busca_versao"] = achou["versao"] if achou else None
            r["halo_clique_passa"] = bool(user32.GetWindowLongPtrW(self.halo_hwnd, -20) & 0x20)
            gravar_json(PASTA_LOCAL / "autoteste.json", r)
            self.sair()

    # ─────────── instalar (o .exe baixado se instala sozinho na primeira vez) ───────────
    def trocar_exe(destino_exe, conteudo):
        """Põe o .exe novo no lugar do que está rodando e abre o novo. O Windows deixa RENOMEAR um .exe em uso
        (só não deixa apagar): o atual vira Greenbeard.velho.exe e é apagado na próxima abertura."""
        destino_exe = Path(destino_exe)
        novo = destino_exe.with_name(f"{NOME}.novo.exe")
        velho = destino_exe.with_name(f"{NOME}.velho.exe")
        novo.write_bytes(conteudo)
        if velho.exists():
            velho.unlink()
        os.replace(destino_exe, velho)
        os.replace(novo, destino_exe)
        # --depois-de-atualizar: a cópia nova espera esta fechar (senão veria "já está aberto" e sairia)
        return subprocess.Popen([str(destino_exe), "--depois-de-atualizar"], close_fds=True,
                                creationflags=0x00000008)  # DETACHED_PROCESS

    def apagar_velho():
        """Sobra de uma atualização (não dava para apagar enquanto a versão velha rodava)."""
        if eh_congelado():
            try:
                Path(sys.executable).with_name(f"{NOME}.velho.exe").unlink(missing_ok=True)
            except OSError:
                pass

    def outra_copia_aberta():
        return bool(user32.FindWindowW(CLASSE_JANELA, None))

    def pedir_para_outra(mensagem):
        hwnd = user32.FindWindowW(CLASSE_JANELA, None)
        if hwnd:
            user32.PostMessageW(hwnd, user32.RegisterWindowMessageW(mensagem), 0, 0)
        return bool(hwnd)

    def instalar_se_preciso():
        """Rodando de fora da pasta de instalação (ex.: Downloads): copia para %LOCALAPPDATA%\\Programs\\Greenbeard,
        liga o início automático e abre a cópia instalada. Devolve True se esta cópia deve sair."""
        if not eh_congelado():
            return False
        atual = Path(sys.executable).resolve()
        if atual.parent == PASTA_PROGRAMA.resolve():
            velho = atual.with_name(f"{NOME}.velho.exe")
            if velho.exists():
                try:
                    velho.unlink()
                except OSError:
                    pass
            return False
        PASTA_PROGRAMA.mkdir(parents=True, exist_ok=True)
        if pedir_para_outra("Greenbeard-sair"):  # fecha a versão instalada antes de trocar o .exe
            for _ in range(50):
                if not outra_copia_aberta():
                    break
                time.sleep(0.1)
        import shutil
        tmp = EXE_INSTALADO.with_name(f"{NOME}.novo.exe")
        shutil.copy2(atual, tmp)
        os.replace(tmp, EXE_INSTALADO)
        abrir_ao_iniciar(True, EXE_INSTALADO)
        log(f"instalado em {EXE_INSTALADO}")
        subprocess.Popen([str(EXE_INSTALADO), "--recem-instalado"], close_fds=True, creationflags=0x00000008)
        return True

    def main():
        autoteste = 0
        if "--autoteste" in sys.argv:
            i = sys.argv.index("--autoteste")
            autoteste = float(sys.argv[i + 1]) if i + 1 < len(sys.argv) else 10
        # coordenadas em pixels de verdade em todos os monitores (senão o cursor "pula" com escala de 125%, 150%...)
        try:
            user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
        except Exception:
            pass
        if not autoteste and instalar_se_preciso():
            return 0
        mutex = kernel32.CreateMutexW(None, False, "Local\\Greenbeard")
        if "--depois-de-atualizar" in sys.argv:  # a versão velha ainda está fechando: espera até 15s
            for _ in range(150):
                if ctypes.get_last_error() != 183:
                    break
                kernel32.CloseHandle(mutex)
                time.sleep(0.1)
                mutex = kernel32.CreateMutexW(None, False, "Local\\Greenbeard")
        if ctypes.get_last_error() == 183 and not autoteste:  # ERROR_ALREADY_EXISTS: já está aberto
            pedir_para_outra("Greenbeard-abrir-painel")
            return 0
        apagar_velho()
        try:
            app = App(autoteste=autoteste)
            if "--recem-instalado" in sys.argv and not app.cfg["dica_mostrada"]:
                app.cfg["dica_mostrada"] = True
                salvar_config(app.cfg)
                app.root.after(1500, lambda: caixa(tr("Ele fica no ícone perto do relógio. Se não aparecer, clique na "
                                                      "setinha ^ ao lado do relógio e arraste o ícone para a barra."),
                                                   tr("O {nome} foi instalado", nome=NOME)))
            app.rodar()
        except Exception:
            log("travou:\n" + traceback.format_exc())
            return 1
        finally:
            kernel32.CloseHandle(mutex)
        return 0


if __name__ == "__main__":
    if not WINDOWS:
        print("O Greenbeard para Windows só roda no Windows. Para testar a lógica: python testes/teste_logica.py")
        sys.exit(2)
    sys.exit(main())
