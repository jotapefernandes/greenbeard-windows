"""Testes da lógica do Greenbeard para Windows que rodam em qualquer sistema (Mac, Linux, Windows).

Uso: python testes/teste_logica.py
"""
import os
import random
import re
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
os.environ["GREENBEARD_DADOS"] = tempfile.mkdtemp()  # nunca mexe nos ajustes de verdade
sys.path.insert(0, str(RAIZ))
import greenbeard_win as g  # noqa: E402

falhas = []


def confere(cond, nome):
    print(("  ok   " if cond else "  FALHA ") + nome)
    if not cond:
        falhas.append(nome)


def teste_config():
    cfg = g.validar_config({"inatividade": float("inf"), "tamanho_halo": 10 ** 9, "desligar_em": float("nan"),
                            "apps_excluidos": "x", "ligado": "sim", "intensidade": "turbo", "horario": "nunca",
                            "cor_halo": "#000", "idioma": "fr"})
    confere(cfg["inatividade"] == g.PADRAO["inatividade"] and cfg["tamanho_halo"] == g.PADRAO["tamanho_halo"]
            and cfg["desligar_em"] == 0 and cfg["apps_excluidos"] == [] and cfg["ligado"] is True
            and cfg["intensidade"] == "normal" and cfg["horario"] == "sempre" and cfg["cor_halo"] == "verde"
            and cfg["idioma"] == "auto", "config com valores absurdos volta ao padrão")
    confere(g.validar_config({"apps_excluidos": ["a" * 500] * 80})["apps_excluidos"] == ["a" * 100] * 50,
            "lista de apps tem tamanho limitado")
    confere(g.validar_config({"inatividade": 30})["inatividade"] == 30, "valor válido é mantido")
    g.ARQUIVO_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    g.ARQUIVO_CONFIG.write_text("{isso não é json", encoding="utf-8")
    confere(g.carregar_config() == g.PADRAO, "config ilegível volta ao padrão")


def teste_estatisticas():
    g.ARQUIVO_ESTATISTICAS.parent.mkdir(parents=True, exist_ok=True)
    g.ARQUIVO_ESTATISTICAS.write_text('{"2026-01-01": [1], "2026-01-02": {"movimentos": "abc"}, '
                                      '"2026-01-03": {"movimentos": 3, "segundos": 9}}', encoding="utf-8")
    e = g.Estatisticas()
    confere(list(e.dias) == ["2026-01-03"], "estatísticas corrompidas são descartadas sem travar")
    e.somar(movimentos=2, segundos=5)
    e.salvar()
    e2 = g.Estatisticas()
    confere(e2.hoje()["movimentos"] == 2 and e2.hoje()["segundos"] == 5, "estatísticas salvas e lidas de volta")
    confere(e2.semana()[1] >= 2, "soma da semana")
    confere(g.formatar_duracao(59) == "59s" and g.formatar_duracao(3600 + 120) == "1h02", "formato de duração")


def teste_horario():
    seg_10h = time.mktime((2026, 12, 7, 10, 0, 0, 0, 0, -1))   # segunda
    sab_10h = time.mktime((2026, 12, 12, 10, 0, 0, 0, 0, -1))  # sábado
    seg_19h = time.mktime((2026, 12, 7, 19, 0, 0, 0, 0, -1))
    cfg = {"horario": "uteis_8_18"}
    confere(g.dentro_do_horario(cfg, seg_10h), "dia útil 10h está no horário")
    confere(not g.dentro_do_horario(cfg, sab_10h), "sábado fica fora do horário")
    confere(not g.dentro_do_horario(cfg, seg_19h), "19h fica fora do horário 8h–18h")
    confere(g.dentro_do_horario({"horario": "sempre"}, sab_10h), "'Sempre' funciona no sábado")
    confere(g.proximo_inicio(cfg, sab_10h) == "seg 08:00", f"volta seg 08:00 ({g.proximo_inicio(cfg, sab_10h)})")
    confere(time.localtime(g.amanha_8h(seg_10h)).tm_hour == 8, "pausa até amanhã às 8h")


def teste_movimento():
    rnd = random.Random(7)
    telas = [(0, 0, 1920, 1040), (-1920, 0, 1920, 1080), (1920, -300, 1280, 1024), (0, 0, 800, 200)]
    fora = 0
    for tela in telas:
        tx, ty, tw, th = tela
        for _ in range(2000):
            x = rnd.randint(tx, tx + tw - 1)
            y = rnd.randint(ty, ty + th - 1)
            nx, ny = g.destino(x, y, tela, (x, y), 120, rnd)
            mx, my = min(g.MARGEM, tw / 4), min(g.MARGEM, th / 4)
            if not (tx + mx <= nx <= tx + tw - mx and ty + my <= ny <= ty + th - my):
                fora += 1
    confere(fora == 0, f"destino sempre dentro da tela e longe das bordas, até em 2 monitores ({fora} fora)")
    x, y, ancora = 900, 500, (900, 500)
    longe = 0
    for _ in range(300):
        x, y = g.destino(x, y, (0, 0, 1920, 1040), ancora, 50, rnd)
        longe = max(longe, abs(x - ancora[0]) + abs(y - ancora[1]))
    confere(longe < 400, f"em 300 movimentos fica perto de onde você deixou (máx {longe}px)")
    pts = g.caminho(100, 100, 200, 150, 20, rnd)
    confere(len(pts) == 20 and abs(pts[-1][0] - 200) < 1e-6 and abs(pts[-1][1] - 150) < 1e-6,
            "caminho termina exatamente no destino")


def release(versao="9.9", repo=None):
    repo = repo or g.REPOSITORIO
    base = f"https://github.com/{repo}/releases/download/v{versao}/"
    nomes = [f"Greenbeard-{versao}.exe", f"greenbeard-{versao}.manifesto", f"greenbeard-{versao}.manifesto.sig"]
    return {"tag_name": f"v{versao}", "html_url": f"https://github.com/{repo}/releases/tag/v{versao}",
            "assets": [{"name": n, "browser_download_url": base + n} for n in nomes]}


def teste_release():
    r = g.ler_release(release())
    confere(r and r["versao"] == "9.9" and r["exe"].endswith(".exe"), "aceita release do repositório oficial")
    sem = release()
    sem["assets"] = sem["assets"][:2]
    confere(g.ler_release(sem) is None, "recusa release sem assinatura")
    confere(g.ler_release(release(repo="x/greenbeard-windows")) is None, "recusa pacote de outro repositório")
    estranha = release()
    estranha["tag_name"] = "v9.9; del *"
    confere(g.ler_release(estranha) is None, "recusa versão com texto estranho")
    confere(g.ler_release(None) is None and g.ler_release({"assets": 3}) is None, "resposta quebrada não derruba")


def teste_assinatura():
    v = RAIZ / "testes" / "vetores"
    manifesto = (v / "manifesto.txt").read_bytes()
    sig = (v / "manifesto.txt.sig").read_text()
    exe = b"x"  # o manifesto de teste traz o sha256 de b"x"
    confere(g.conferir_pacote("9.9", exe, manifesto, sig) is None, "pacote assinado de verdade é aceito")
    confere(g.conferir_pacote("9.9", b"y", manifesto, sig) == "o .exe não é o do manifesto", "exe trocado é recusado")
    confere("assinatura" in g.conferir_pacote("9.9", exe, (v / "alterado.txt").read_bytes(),
                                               (v / "alterado.txt.sig").read_text()), "manifesto alterado é recusado")
    confere("assinatura" in g.conferir_pacote("9.9", exe, (v / "outra_chave.txt").read_bytes(),
                                               (v / "outra_chave.txt.sig").read_text()), "assinatura de outra chave é recusada")
    confere("versão" in g.conferir_pacote("9.8", exe, manifesto, sig),
            "release com número diferente do manifesto assinado é recusada")
    confere(g.conferir_pacote("9.9", exe, manifesto, sig, versao_atual="10.0") == "não é mais nova que a instalada",
            "não volta para versão mais velha")
    confere(g.conferir_pacote("9.9", exe, manifesto, "lixo") == "assinatura inválida", "assinatura ilegível é recusada")


def teste_versoes_e_gravacao():
    confere(g.versao_numeros("1.2.0") == g.versao_numeros("1.2") and g.versao_numeros("1.10") > g.versao_numeros("1.9"),
            "1.2 é igual a 1.2.0 e 1.10 é maior que 1.9")
    import json
    import threading
    alvo = g.PASTA_DADOS / "corrida.json"
    erros = []

    def gravar(n):
        try:
            for i in range(60):
                g.gravar_json(alvo, {"quem": n, "i": i, "lixo": "x" * 2000})
        except Exception as e:
            erros.append(e)
    ts = [threading.Thread(target=gravar, args=(n,)) for n in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    ok = not erros and json.loads(alvo.read_text(encoding="utf-8"))["i"] == 59
    sobras = list(g.PASTA_DADOS.glob("corrida.json.*.tmp"))
    confere(ok and not sobras, "gravação ao mesmo tempo por várias threads não estraga o arquivo")


def teste_downloads():
    try:
        g.baixar("http://example.com", 10)
        confere(False, "recusa download sem https")
    except ValueError:
        confere(True, "recusa download sem https")


def teste_traducoes():
    """Todo texto passado para tr() tem versão em inglês (a interface em inglês não fica pela metade)."""
    fonte = (RAIZ / "greenbeard_win.py").read_text(encoding="utf-8")
    usados = set(re.findall(r'tr\("((?:[^"\\]|\\.)*)"', fonte))
    usados |= {v[0] for v in g.HORARIOS.values()} | {v[0] for v in g.INTENSIDADES.values()}
    usados |= {v[0] for v in g.CORES_HALO.values()} | {r for _m, r in g.PAUSAS_PAINEL + g.DESLIGAR_PAINEL if not r[0].isdigit()}
    faltando = sorted(t for t in usados if t not in g.EN and t not in ("Normal",))
    # textos montados em duas linhas no código aparecem em pedaços: confere juntando os pedaços adjacentes
    faltando = [t for t in faltando if not any(k.startswith(t) for k in g.EN)]
    confere(not faltando, f"todos os textos têm inglês (faltando: {faltando})")
    g.IDIOMA = "en"
    confere(g.tr("Desativado") == "Off" and g.tr("Pausado até {h}", h="10:00") == "Paused until 10:00", "tr em inglês")
    confere(g.qtd_movimentos(1) == "1 move" and g.qtd_movimentos(3) == "3 moves", "singular e plural em inglês")
    confere(g.hora((17, 32)) == "5:32 PM" and g.hora((0, 5)) == "12:05 AM" and g.hora((12, 0)) == "12:00 PM",
            "hora em 12h no inglês")
    g.IDIOMA = "pt"
    confere(g.qtd_movimentos(1) == "1 movimento" and g.hora((17, 32)) == "17:32", "singular e 24h em português")
    g.IDIOMA = "pt"


for t in (teste_config, teste_estatisticas, teste_horario, teste_movimento, teste_release, teste_assinatura,
          teste_versoes_e_gravacao, teste_downloads, teste_traducoes):
    try:
        t()
    except Exception as e:
        import traceback
        traceback.print_exc()
        confere(False, f"{t.__name__} travou: {e!r}")

print("\nRESULTADO:", "TUDO OK" if not falhas else f"{len(falhas)} FALHA(S)")
sys.exit(1 if falhas else 0)
