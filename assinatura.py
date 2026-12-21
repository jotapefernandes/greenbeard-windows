"""
Confere assinaturas de release do Greenbeard (formato "SSH SIGNATURE" do ssh-keygen -Y sign, chave Ed25519).

Feito só com a biblioteca padrão do Python, para o Greenbeard.exe não depender de nada de fora para decidir
se uma atualização é de verdade. A verificação Ed25519 segue a implementação de referência da RFC 8032 (seção 6).
"""

import base64
import hashlib

# chave pública das releases (a mesma do Greenbeard para Mac); a privada fica só com o autor
CHAVE_RELEASES = "AAAAC3NzaC1lZDI1NTE5AAAAIBSoxQOEpOdmLixIsXIxdTkIMB7DkOQejZXTnR2Eyf1Q"

# ───────────── Ed25519 (RFC 8032, só verificação) ─────────────
_p = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_d = -121665 * pow(121666, _p - 2, _p) % _p
_I = pow(2, (_p - 1) // 4, _p)


def _inv(x):
    return pow(x, _p - 2, _p)


def _recuperar_x(y, sinal):
    if y >= _p:
        return None
    x2 = (y * y - 1) * _inv(_d * y * y + 1) % _p
    if x2 == 0:
        return None if sinal else 0
    x = pow(x2, (_p + 3) // 8, _p)
    if (x * x - x2) % _p != 0:
        x = x * _I % _p
    if (x * x - x2) % _p != 0:
        return None
    if (x & 1) != sinal:
        x = _p - x
    return x


def _somar(P, Q):
    A = (P[1] - P[0]) * (Q[1] - Q[0]) % _p
    B = (P[1] + P[0]) * (Q[1] + Q[0]) % _p
    C = 2 * P[3] * Q[3] * _d % _p
    D = 2 * P[2] * Q[2] % _p
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F % _p, G * H % _p, F * G % _p, E * H % _p)


def _multiplicar(s, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            Q = _somar(Q, P)
        P = _somar(P, P)
        s >>= 1
    return Q


def _iguais(P, Q):
    return (P[0] * Q[2] - Q[0] * P[2]) % _p == 0 and (P[1] * Q[2] - Q[1] * P[2]) % _p == 0


_gy = 4 * _inv(5) % _p
_gx = _recuperar_x(_gy, 0)
_G = (_gx, _gy, 1, _gx * _gy % _p)


def _descomprimir(s):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, "little")
    sinal = y >> 255
    y &= (1 << 255) - 1
    x = _recuperar_x(y, sinal)
    return None if x is None else (x, y, 1, x * y % _p)


def ed25519_confere(publica, mensagem, assinatura):
    if len(publica) != 32 or len(assinatura) != 64:
        return False
    A = _descomprimir(publica)
    R = _descomprimir(assinatura[:32])
    if A is None or R is None:
        return False
    s = int.from_bytes(assinatura[32:], "little")
    if s >= _L:
        return False
    h = int.from_bytes(hashlib.sha512(assinatura[:32] + publica + mensagem).digest(), "little") % _L
    return _iguais(_multiplicar(s, _G), _somar(R, _multiplicar(h, A)))


# ───────────── formato SSHSIG (ssh-keygen -Y sign) ─────────────
def _ler(buf, i):
    if i + 4 > len(buf):
        raise ValueError("curto")
    n = int.from_bytes(buf[i:i + 4], "big")
    i += 4
    if i + n > len(buf):
        raise ValueError("curto")
    return buf[i:i + n], i + n


def _campo(b):
    return len(b).to_bytes(4, "big") + b


def confere_sshsig(mensagem, assinatura_texto, chave_b64=CHAVE_RELEASES, namespace="file"):
    """True só se `assinatura_texto` (o .sig) for uma assinatura válida de `mensagem` pela chave dada."""
    try:
        linhas = [l.strip() for l in assinatura_texto.strip().splitlines() if l.strip()]
        if linhas[0] != "-----BEGIN SSH SIGNATURE-----" or linhas[-1] != "-----END SSH SIGNATURE-----":
            return False
        blob = base64.b64decode("".join(linhas[1:-1]), validate=True)
        if blob[:6] != b"SSHSIG" or int.from_bytes(blob[6:10], "big") != 1:
            return False
        i = 10
        chave, i = _ler(blob, i)
        ns, i = _ler(blob, i)
        reservado, i = _ler(blob, i)
        algoritmo, i = _ler(blob, i)
        sig, i = _ler(blob, i)
        if i != len(blob):
            return False
        if chave != base64.b64decode(chave_b64, validate=True) or ns != namespace.encode():
            return False
        if algoritmo not in (b"sha512", b"sha256"):
            return False
        tipo, j = _ler(chave, 0)
        publica, j = _ler(chave, j)
        if tipo != b"ssh-ed25519" or j != len(chave):
            return False
        tipo, j = _ler(sig, 0)
        bruta, j = _ler(sig, j)
        if tipo != b"ssh-ed25519" or j != len(sig):
            return False
        resumo = hashlib.new(algoritmo.decode(), mensagem).digest()
        dados = b"SSHSIG" + _campo(ns) + _campo(reservado) + _campo(algoritmo) + _campo(resumo)
        return ed25519_confere(publica, dados, bruta)
    except (ValueError, IndexError, TypeError):
        return False
