# baterna.ia no iPhone (sem o PC)

```
 [pads + pedais] ── Arduino ── cabo USB-C ↔ micro-USB ── iPhone (app baterna.ia)
                     │                                     │
                     └ manda as batidas por MIDI ─────────►└ toca o som, mostra o 3D, as músicas
                       guarda os ajustes nele mesmo          manda ajustes de volta (MIDI SysEx)
```

O que funciona no iPhone: tocar com todos os kits, modo estúdio, 3D, treino, trilha, músicas já separadas,
presets e ajustes de cada pad.
O que fica só no PC: separar música nova, calibração automática, monitor serial e detectar pedais.
O 3D e as fontes precisam de internet na primeira vez.

## 1. Uma vez: gravar o firmware novo no Arduino (pelo PC)

Ele passa a guardar os ajustes dentro dele. Depois de gravar, abra o painel do PC uma vez:
o painel manda todos os ajustes e o Arduino guarda sozinho (aparece `SAVED` no monitor serial).

## 2. Uma vez: a casca do app (GitHub)

O GitHub monta o app num Mac de graça (o código está em `ios/`).

```
 no seu repositório no GitHub → Actions → "App iPhone (casca)" → última execução ✓
   └ lá embaixo, em Artifacts: casca-ipa  ──► baixa e descompacta: casca.ipa
```

## 3. Montar o app com seus arquivos (no PC)

```powershell
.venv\Scripts\python tools\montar_app.py --casca "$HOME\Downloads\casca.ipa"
```

Gera `%USERPROFILE%\Badrums-app\baterna.ia.ipa` (~570 MB com as 20 músicas escolhidas; `--sem-musicas` fica ~250 MB).
Quais músicas vão: `app_musicas.txt`, um id por linha (o nome da pasta em `painel/sounds/suas`). Sem esse arquivo, vão todas.
Rode de novo sempre que separar música nova ou mudar o painel. A casca não precisa ser baixada de novo.

Passe o `baterna.ia.ipa` para o iPhone copiando para o iCloud Drive.
Ele aparece no iPhone em Arquivos › iCloud Drive › Badrums.
OneDrive, Google Drive ou Telegram também servem: o SideStore só precisa achar o arquivo no app Arquivos.

## Jeito que funcionou: instalar direto pelo iloader (sem SideStore)

O login do SideStore deu "ADI native error" em todos os servidores. Instalar direto pelo iloader resolve:

```
 PC: app "Apple Devices" (Microsoft Store) + iloader      cabo no iPhone → "Confiar"
 iloader → entra com o Apple ID → escolhe o iPhone → "Import IPA" → baterna.ia.ipa
 iPhone: Ajustes › Geral › VPN e Gerenc. de Dispositivos › seu Apple ID › Confiar
         Ajustes › Privacidade e Segurança › Modo de Desenvolvedor: ligar (só na 1ª vez)
```

Não precisa de VPN. Vale 7 dias: depois disso, faça o "Import IPA" de novo com o cabo (as configurações ficam salvas).
Para atualizar o app, gere o `baterna.ia.ipa` de novo (passo 3) e faça o mesmo "Import IPA".

## 4. Uma vez: instalar o SideStore

No PC (Windows 64 bits):
1. iTunes, baixado direto da Apple: apple.com/itunes/download/win64
2. iloader: iloader.app

No iPhone (iOS 15 ou mais novo, com senha):
3. Instale o **LocalDevVPN** da App Store. Abra, toque em Connect e depois em Permitir.

```
 PC (iloader)                                  iPhone
 ─────────────────────────────                 ────────────────────────────────────────────
 4. cabo no iPhone → "Confiar"                  6. Ajustes › Geral › VPN e Gerenc. de Dispositivos
 5. entra com o Apple ID,                          › seu Apple ID › Confiar
    escolhe o iPhone,                           7. Ajustes › Privacidade e Segurança
    "Install SideStore (Stable)"                   › Modo de Desenvolvedor: ligar (reinicia)
                                                8. LocalDevVPN: Connect
                                                9. SideStore: entra com o MESMO Apple ID
                                               10. My Apps › toque em "7 DAYS" do SideStore
```

Dica: pode usar um Apple ID secundário. Ele não precisa ser o do iPhone.

## 5. Instalar o baterna.ia

```
 LocalDevVPN ligado → SideStore → My Apps → [+] → Arquivos → baterna.ia.ipa → espera instalar
```

Ligue o Arduino no iPhone com o cabo e abra o baterna.ia. Embaixo, à esquerda, aparece
**Conectado · Arduino Leonardo**. Bata num pad.

## Toda semana

Apps instalados assim valem 7 dias. Com o LocalDevVPN ligado, o SideStore renova sozinho em segundo plano.
Para renovar na mão: SideStore › My Apps › toque em "7 DAYS".
Com Apple ID grátis o limite é 3 apps contando o SideStore, ou seja: SideStore + baterna.ia + mais 1.

## Se der problema

- **"Desconectado" com o cabo ligado:** tire e ponha o cabo de novo. O iPhone precisa dar energia ao Arduino.
  Se não der, use um adaptador USB-C com entrada de carregador.
- **Sem som:** toque na tela uma vez (o iPhone só libera o som depois de um toque).
- **O SideStore reclama do pairing file:** no iloader use "Manage Pairing File" › Place.
