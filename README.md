# Greenbeard para Windows

Mantém seu status do Teams verde: quando você para de mexer no computador, o Greenbeard mexe o mouse
devagarinho por você. É a versão Windows do [Greenbeard para Mac](https://github.com/jotapefernandes/greenbeard-macos).

*English below.*

## Instalar

Abra o **PowerShell** (tecla Windows, digite `powershell`, Enter) e cole:

```powershell
irm https://raw.githubusercontent.com/jotapefernandes/greenbeard-windows/main/instalar.ps1 | iex
```

Não precisa de administrador. O ícone aparece perto do relógio; se não aparecer, clique na setinha **^** ao lado
do relógio.

Também dá para baixar o `Greenbeard-X.Y.exe` da [última versão](https://github.com/jotapefernandes/greenbeard-windows/releases/latest)
e abrir. Como o programa não tem certificado pago da Microsoft, o Windows pode mostrar "O Windows protegeu o
computador": clique em **Mais informações → Executar assim mesmo**. O instalador pelo PowerShell não passa por isso.

## Usar

- **Clique** no ícone: abre o painel (ligar/desligar, tempo parado antes de começar, pausar, desligar
  sozinho, intensidade do movimento, horário de trabalho, círculo em volta do cursor).
- **Botão direito** no ícone: menu rápido, idioma, apps que fazem o Greenbeard parar, desinstalar.
- Ele para sozinho quando você mexe no mouse ou no teclado, quando a tela está bloqueada ou apagada,
  fora do horário escolhido e com bateria abaixo de 20% (se você quiser).
- Abre junto com o Windows e se atualiza pelo botão **Procurar atualizações**.

## Desinstalar

Botão direito no ícone → **Desinstalar**. Ou, no PowerShell:

```powershell
irm https://raw.githubusercontent.com/jotapefernandes/greenbeard-windows/main/desinstalar.ps1 | iex
```

## Segurança

- Um arquivo só, sem administrador, sem serviço e sem driver. Fica em `%LOCALAPPDATA%\Programs\Greenbeard`.
- Só fala com a internet para procurar atualizações no GitHub (só HTTPS, inclusive nos redirecionamentos,
  com limite de tamanho).
- Toda atualização tem a assinatura conferida antes de ser instalada (Ed25519, a mesma chave das versões do Mac).
- O `instalar.ps1` também confere essa assinatura antes de rodar o `.exe` baixado: um `.exe` trocado na release é recusado.
  O manifesto assinado diz o nome do projeto, o número da versão e o SHA-256 do `.exe`. Pacote de outro projeto,
  versão mais velha, número trocado ou `.exe` diferente são recusados.
- O `.exe` é montado e testado no GitHub Actions num Windows de verdade, com as ferramentas de montagem
  conferidas por hash e as actions fixadas por commit.
- O que ainda não tem: certificado de assinatura de código da Microsoft (por isso o aviso do SmartScreen no
  download pelo navegador). Antivírus às vezes desconfiam de programas feitos com PyInstaller.

## Para desenvolvedores

```
python testes/teste_logica.py        # a lógica (roda em qualquer sistema)
python testes/teste_windows.py       # no Windows: mouse de verdade, bandeja, painel, consumo
python ferramentas/montar.py         # monta dist/Greenbeard.exe (precisa de requirements-build.txt)
```

## Licença

[MIT](LICENSE): pode usar, copiar, modificar e distribuir à vontade, inclusive comercialmente, desde que mantenha o aviso de copyright. Sem garantia. O `.exe` inclui o Python (licença PSF) e o Tcl/Tk (licença BSD).

## Versões

| Versão | O que mudou |
|---|---|
| 1.3 | Aviso quando sai versão nova; ícone acompanha o tema claro/escuro; estatísticas salvas ao desligar o PC; config não se estraga com duas gravações ao mesmo tempo; 1.2 = 1.2.0 |
| 1.2 | Desinstalar apaga também o registro (log); testes: uma cópia só depois de atualizar e conferência da release publicada no GitHub |
| 1.1 | Atualizar não fecha mais o app; versão velha apagada depois da troca; ícone vai para a barra do Windows 11; "1 move" e hora em 12h no inglês; instalador e desinstalador pelo PowerShell; testes do ciclo instalar → atualizar → desinstalar |
| 1.0 | Primeira versão para Windows |

---

# Greenbeard for Windows (English)

Keeps your Teams status green: when you stop using the computer, Greenbeard gently moves the mouse for you.

**Install** — open PowerShell and paste:

```powershell
irm https://raw.githubusercontent.com/jotapefernandes/greenbeard-windows/main/instalar.ps1 | iex
```

No admin rights needed. The icon shows up next to the clock (if not, click the **^** arrow). You can also
download `Greenbeard-X.Y.exe` from the [latest release](https://github.com/jotapefernandes/greenbeard-windows/releases/latest);
since it isn't signed with a paid Microsoft certificate, SmartScreen may warn you: click **More info → Run anyway**.

**Use** — click the icon for the panel; right-click for the menu (language, apps that pause it, uninstall).
It stops when you use the mouse or keyboard, when the screen is locked or off, outside your working hours,
and on low battery.

**Uninstall** — right-click the icon → **Uninstall**, or:

```powershell
irm https://raw.githubusercontent.com/jotapefernandes/greenbeard-windows/main/desinstalar.ps1 | iex
```

**Security** — single file, no admin, no service. Updates are only installed after their Ed25519 signature is
verified (same key as the Mac releases), and `instalar.ps1` checks the same signature before running the
downloaded `.exe`. Built and tested on real Windows in GitHub Actions with hash-pinned build
tools. Not code-signed with a Microsoft certificate yet.

**License** — [MIT](LICENSE).
