# Configurador de Rotas VPN

Aplicativo para Windows que configura **split tunneling** em três tipos de VPN, cada um com a própria lista de rotas:

- **OpenVPN** — arquivos `.ovpn` (e injeção no OpenVPN Connect)
- **WireGuard** — arquivos `.conf` (e registro do túnel no WireGuard)
- **Windows** — conexões VPN nativas do sistema (`Add-VpnConnectionRoute`)

A internet em geral continua saindo pela rede local. Só as faixas informadas passam pela VPN.

## Requisitos

- Windows 10 ou 11
- Execução como administrador (o app pede elevação pelo UAC)
- Para a aba **VPN Windows**: conexões já cadastradas no Windows
- Para injeção nos apps: [OpenVPN Connect](https://openvpn.net/client/) e/ou [WireGuard](https://www.wireguard.com/install/) instalados
- Para rodar o código-fonte: Python 3 (usa apenas a biblioteca padrão, inclusive Tkinter)

## Como usar

1. Abra o aplicativo (ou rode `python app.pyw`).
2. Na aba **Rotas**, edite as listas. Uma rota por linha, em CIDR:

```text
10.0.0.0/8
172.16.0.0/32
192.168.0.0/16
100.0.0.0/8
```

3. **Salvar rotas** grava a configuração. **Restaurar padrão** volta as três listas para as faixas acima.
4. Aplique conforme o tipo:

| Aba | O que faz |
| --- | --- |
| **Rotas** | Define as faixas de OpenVPN, WireGuard e Windows de forma independente |
| **VPN Windows** | Ativa split tunneling e adiciona as rotas da lista Windows na conexão escolhida |
| **Arquivos .conf / .ovpn** | Gera arquivos com as rotas do tipo correspondente, ou injeta direto nos apps |

As rotas ficam em `%APPDATA%\ConfiguradorVPN\routes.json` e são recarregadas na próxima abertura.

Ao gerar ou injetar, o app usa o que está escrito na aba **Rotas** naquele momento, no formato de cada protocolo:

- OpenVPN: linhas `route <rede> <máscara>`, além de ignorar `redirect-gateway`
- WireGuard: `AllowedIPs = ...` na seção `[Peer]`
- Windows: prefixos CIDR via PowerShell (`Add-VpnConnectionRoute`)

Em arquivos `.ovpn`, a aba de arquivos também pede usuário e senha e inclui o bloco `auth-user-pass`.

## Executar a partir do código

```bat
python app.pyw
```

## Gerar o executável

Na pasta do projeto:

```bat
compilar.bat
```

O script instala o PyInstaller se precisar e gera `dist\ConfiguradorVPN.exe` (um único arquivo, sem console).

## Estrutura

```text
app.pyw            interface e lógica
compilar.py        build com PyInstaller
compilar.bat       atalho do build
icon.ico / icon.png
ConfiguradorVPN.spec
```

## Autor

Vitório
