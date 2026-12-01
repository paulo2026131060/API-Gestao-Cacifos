# Gera docs/Configurar_ChirpStack.pdf (guia de configuração do ChirpStack e da API).
#
# Precisa do reportlab, que não faz parte da API: usar um ambiente à parte, ex.:
#   python -m venv .pdfenv
#   .\.pdfenv\Scripts\python.exe -m pip install reportlab
#   .\.pdfenv\Scripts\python.exe docs\gerar_pdf_chirpstack.py
# Usa as fontes Arial e Consolas do Windows.

import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

SAIDA = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).with_name("Configurar_ChirpStack.pdf"))

pdfmetrics.registerFont(TTFont("Arial", r"C:\Windows\Fonts\arial.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Bold", r"C:\Windows\Fonts\arialbd.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Italic", r"C:\Windows\Fonts\ariali.ttf"))
pdfmetrics.registerFont(TTFont("Consolas", r"C:\Windows\Fonts\consola.ttf"))
pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial-Italic",
                              boldItalic="Arial-Bold")

TEAL = colors.HexColor("#009697")
TEAL_CLARO = colors.HexColor("#E6F4F4")
CINZA = colors.HexColor("#555555")
CINZA_CLARO = colors.HexColor("#F3F3F3")
LINHA = colors.HexColor("#CCCCCC")
AVISO = colors.HexColor("#FFF6E0")
AVISO_BORDA = colors.HexColor("#E0A800")

base = ParagraphStyle("base", fontName="Arial", fontSize=10, leading=14.5, alignment=TA_LEFT,
                      spaceAfter=6)
titulo = ParagraphStyle("titulo", parent=base, fontName="Arial-Bold", fontSize=22, leading=27,
                        textColor=TEAL, spaceAfter=4)
subtitulo = ParagraphStyle("subtitulo", parent=base, fontSize=11.5, leading=15, textColor=CINZA,
                           spaceAfter=14)
h1 = ParagraphStyle("h1", parent=base, fontName="Arial-Bold", fontSize=14.5, leading=19,
                    textColor=TEAL, spaceBefore=12, spaceAfter=6, keepWithNext=1)
h2 = ParagraphStyle("h2", parent=base, fontName="Arial-Bold", fontSize=11, leading=15,
                    spaceBefore=6, spaceAfter=4, keepWithNext=1)
celula = ParagraphStyle("celula", parent=base, fontSize=9.2, leading=12.5, spaceAfter=0)
celula_b = ParagraphStyle("celula_b", parent=celula, fontName="Arial-Bold", textColor=colors.white)
lista = ParagraphStyle("lista", parent=base, leftIndent=14, bulletIndent=3, spaceAfter=3)
codigo = ParagraphStyle("codigo", fontName="Consolas", fontSize=8.6, leading=11.2)


def P(t, s=base):
    return Paragraph(t, s)


def c(t):
    """Texto em monoespaçado dentro de um parágrafo."""
    return f'<font face="Consolas" size="9">{t}</font>'


def tabela(linhas, larguras):
    dados = [[P(x, celula_b) for x in linhas[0]]] + [[P(x, celula) for x in l] for l in linhas[1:]]
    t = Table(dados, colWidths=larguras, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TEAL),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, CINZA_CLARO]),
        ("GRID", (0, 0), (-1, -1), 0.4, LINHA),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    return [t, Spacer(1, 8)]


def bloco_codigo(texto):
    t = Table([[Preformatted(texto, codigo)]], colWidths=[170 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CINZA_CLARO),
        ("BOX", (0, 0), (-1, -1), 0.4, LINHA),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return [t, Spacer(1, 8)]


def caixa(texto, fundo=TEAL_CLARO, borda=TEAL, rotulo="Nota"):
    t = Table([[P(f"<b>{rotulo}:</b> {texto}", ParagraphStyle("cx", parent=base, spaceAfter=0))]],
              colWidths=[170 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), fundo),
        ("LINEBEFORE", (0, 0), (0, -1), 3, borda),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return [t, Spacer(1, 8)]


def aviso(texto):
    return caixa(texto, AVISO, AVISO_BORDA, "Importante")


def numerados(itens):
    return [Paragraph(t, lista, bulletText=f"{i}.") for i, t in enumerate(itens, 1)] + [Spacer(1, 4)]


def bullets(itens):
    return [Paragraph(t, lista, bulletText="•") for t in itens] + [Spacer(1, 4)]


def rodape(canvas, doc):
    canvas.saveState()
    canvas.setFont("Arial", 8)
    canvas.setFillColor(CINZA)
    canvas.drawString(20 * mm, 12 * mm, "Smart Lockers · Configuração do ChirpStack do IPS")
    canvas.drawRightString(190 * mm, 12 * mm, f"Página {doc.page}")
    canvas.setStrokeColor(LINHA)
    canvas.line(20 * mm, 15 * mm, 190 * mm, 15 * mm)
    canvas.restoreState()


s = []

# --------------------------------------------------------------------------- capa / intro
s += [P("Configurar o ChirpStack do IPS", titulo),
      P("Guia passo a passo para ligar o cacifo (XIAO ESP32S3 + Wio-SX1262) ao servidor LoRaWAN "
        "do IPS e entregar os uplinks à API de gestão de cacifos", subtitulo)]

s += [P("Visão geral", h1),
      P("O IPS tem um servidor LoRaWAN próprio (ChirpStack). O gateway do IPS recebe as mensagens "
        "rádio do cacifo e entrega-as ao ChirpStack, que as decifra, descodifica com o codec e "
        "publica no seu broker MQTT. A API subscreve esse broker e atualiza a base de dados.")]
s += bloco_codigo(
    "[Cacifo: XIAO ESP32S3 + Wio-SX1262]\n"
    "        |  LoRa 868 MHz (LoRaWAN 1.0.3, ABP)\n"
    "        v\n"
    "[Gateway LoRaWAN do IPS  7076ff0056082d11]\n"
    "        v\n"
    "[ChirpStack do IPS  193.137.46.43]  -- codec: bytes -> JSON\n"
    "        |  MQTT, porta 1883, tópico application/<ID>/device/+/event/up\n"
    "        v\n"
    "[API FastAPI  mqtt_chirpstack.py -> process_uplink()]\n"
    "        v\n"
    "[Base de dados PostgreSQL (Neon)]")
s += [P("A API aceita o TTN e o ChirpStack ao mesmo tempo: os uplinks do ChirpStack são convertidos "
        "para o mesmo formato e passam pela mesma função <b>process_uplink</b>. No sentido contrário, "
        "a API usa a mesma ligação MQTT para enviar <b>downlinks</b> ao cacifo: trancar e destrancar "
        "o trinco (passo 8).")]

s += [P("O que é preciso", h1)]
s += tabela([
    ["Item", "Valor / onde obter"],
    ["Consola web do ChirpStack", c("http://193.137.46.43:8080")],
    ["Conta na consola", "Utilizador e password do IPS (dados pelo professor)"],
    ["VPN do IPS", "Ligada, para aceder ao ChirpStack fora da universidade. Encripta o tráfego "
     "entre o PC e a rede do IPS"],
    ["Broker MQTT", f"Servidor {c('193.137.46.43')}, porta {c('1883')}, sem TLS (protegido pela VPN), "
     "com o mesmo login"],
    ["Firmware", f"{c('cacifo_lorawan_abp.ino')} + {c('secrets.h')} (RadioLib 7.4.0)"],
    ["API", "Projeto API-Gestão-Cacifos com o .venv instalado"],
], [50 * mm, 120 * mm])

s += [P("Parâmetros do firmware", h2),
      P("A configuração do ChirpStack tem de corresponder ao que o firmware faz:")]
s += tabela([
    ["Parâmetro", "Valor no firmware"],
    ["Ativação", "<b>ABP</b> (sem join), " + c("node.beginABP(devAddr, NULL, NULL, nwkSKey, appSKey)")],
    ["Versão LoRaWAN", "1.0.x (só NwkSKey e AppSKey; as chaves da 1.1 ficam a NULL)"],
    ["Região", "EU868"],
    ["Classe", "A"],
    ["ADR", "Desligado " + c("node.setADR(false)")],
    ["Data rate", "DR1 / SF11 em casa; DR5 / SF7 perto da universidade"],
    ["FPort", "1 (uplink e downlink)"],
    ["Payload", "1 byte: bit 0 porta fechada, bit 1 trancado, bit 2 alerta, bit 3 ocupado"],
], [40 * mm, 130 * mm])

# --------------------------------------------------------------------------- 1. device profile
s += [P("1. Criar o device profile", h1),
      P("O device profile descreve <i>como</i> o dispositivo fala LoRaWAN e como o payload é "
        "descodificado. Menu lateral <b>Device profiles</b> → <b>Add device profile</b>.")]

s += [P("Separador General", h2)]
s += tabela([
    ["Campo", "Valor", "Porquê"],
    ["Name", c("cacifo-abp"), "Nome livre"],
    ["Region", c("EU868"), "Banda europeia 863–870 MHz"],
    ["MAC version", c("LoRaWAN 1.0.3"), "O firmware usa LoRaWAN 1.0.x"],
    ["Regional parameters revision", c("A"), "Revisão correspondente à 1.0.3"],
    ["ADR algorithm", "Por omissão", "O firmware desliga o ADR"],
    ["Expected uplink interval (secs)", c("900"), "Heartbeat de 15 minutos"],
], [55 * mm, 40 * mm, 75 * mm])

s += [P("Separador Join (OTAA / ABP)", h2)]
s += tabela([
    ["Campo", "Valor", "Porquê"],
    ["Device supports OTAA", "<b>Desligado</b>", "O dispositivo usa ABP"],
    ["RX1 delay", c("1"), "Valor por omissão do LoRaWAN (1 s)"],
    ["RX1 DR offset", c("0"), "Por omissão"],
    ["RX2 DR", c("0"), "SF12, igual ao plano EU868"],
    ["RX2 frequency (Hz)", c("869525000"), "Frequência RX2 do EU868"],
], [55 * mm, 40 * mm, 75 * mm])

s += [P("Separador Class-B / Class-C", h2),
      P("Deixar tudo desligado: o cacifo é classe A (só recebe downlinks logo a seguir a um uplink).")]

s += [P("Separador Codec", h2),
      P("Em <b>Payload codec</b> escolher <b>JavaScript functions</b> e colar a função abaixo "
        "(é a mesma usada no TTN). Se já existir uma função " + c("encodeDownlink") +
        " de exemplo, pode ficar.")]
s += bloco_codigo(
    "function decodeUplink(input) {\n"
    "  var b = input.bytes[0];\n"
    "  return {\n"
    "    data: {\n"
    "      porta:   (b & 0x01) ? \"FECHADA\" : \"ABERTA\",\n"
    "      trinco:  (b & 0x02) ? \"TRANCADO\" : \"DESTRANCADO\",\n"
    "      alerta:  (b & 0x04) ? true : false,\n"
    "      ocupado: (b & 0x08) ? true : false\n"
    "    }\n"
    "  };\n"
    "}")
s += aviso("sem codec, os uplinks chegam à API sem o campo " + c("object") + " e são ignorados "
           "(aparece " + c("[ChirpStack] Uplink sem 'object'") + " no terminal).")
s += [P("Carregar em <b>Submit</b>.")]

# --------------------------------------------------------------------------- 2. application
s += [P("2. Criar a application", h1)]
s += numerados([
    "Menu lateral <b>Applications</b> → <b>Add application</b>.",
    "Name: " + c("cacifos") + " → <b>Submit</b>.",
    "Abrir a application e copiar o seu <b>ID</b> (um UUID, ex.: " +
    c("82aafe4f-03ff-4289-a5f2-...") + "). Aparece no URL do browser e no topo da página.",
])
s += caixa("não é preciso ativar nada em <b>Integrations</b>: a integração MQTT está sempre ativa no "
           "ChirpStack. Basta subscrever o tópico da application (passo 6).")

# --------------------------------------------------------------------------- 3. device
s += [P("3. Adicionar o device (cacifo)", h1),
      P("Dentro da application: separador <b>Devices</b> → <b>Add device</b>.")]
s += tabela([
    ["Campo", "Valor", "Porquê"],
    ["Name", c("cacifo-01"), "Nome livre"],
    ["Device EUI (EUI64)", c("70B3D57ED0079EC6"),
     "É o DevEUI associado ao cacifo 1 na base de dados (" + c("lockers.dev_eui") + "). "
     "A API encontra o cacifo por este valor."],
    ["Join EUI (EUI64)", c("0000000000000000"), "Não é usado em ABP"],
    ["Device profile", c("cacifo-abp"), "O criado no passo 1"],
    ["Disable frame-counter validation", "<b>Ligado</b>", "Ver aviso abaixo"],
], [50 * mm, 45 * mm, 75 * mm])
s += aviso("em ABP o XIAO recomeça os contadores de frames a 0 sempre que reinicia. Sem "
           "<b>Disable frame-counter validation</b>, o ChirpStack descarta todos os uplinks depois "
           "de um reinício (é o equivalente ao <i>Resets frame counters</i> do TTN). Em produção "
           "deve-se guardar o contador na memória do XIAO e voltar a ativar a validação.")
s += [P("Carregar em <b>Submit</b>.")]

# --------------------------------------------------------------------------- 4. activation
s += [P("4. Gerar as chaves ABP (separador Activation)", h1),
      P("No device acabado de criar, abrir o separador <b>Activation</b>:")]
s += tabela([
    ["Campo", "O que fazer"],
    ["Device address", "Carregar em <b>Generate</b> (gera um DevAddr da rede do IPS)"],
    ["Network session key (LoRaWAN 1.0)", "Carregar em <b>Generate</b>"],
    ["Application session key (LoRaWAN 1.0)", "Carregar em <b>Generate</b>"],
], [65 * mm, 105 * mm])
s += [P("Carregar em <b>(Re)activate device</b>.")]

# --------------------------------------------------------------------------- 5. firmware
s += [P("5. Atualizar o firmware do XIAO", h1)]
s += numerados([
    "Copiar os três valores do separador Activation para o " + c("secrets.h") +
    " (" + c("devAddr") + ", " + c("nwkSKey") + ", " + c("appSKey") +
    "), no mesmo formato que já lá está.",
    "Escolher o data rate em " + c("cacifo_lorawan_abp.ino") + ": " + c("setDatarate(5)") +
    " (SF7) perto da universidade, " + c("setDatarate(1)") + " (SF11) mais longe.",
    "Carregar o firmware no XIAO (placa XIAO_ESP32S3, USB CDC On Boot: Enabled).",
    "No Serial Monitor (115200) deve aparecer " + c("Sessão ABP ativa") +
    " e o " + c("DevAddr em uso") + " igual ao gerado no ChirpStack.",
])
s += aviso("o " + c("secrets.h") + " está no " + c(".gitignore") + ": as chaves nunca vão para o "
           "GitHub. Depois de trocar as chaves, os uplinks deixam de chegar ao TTN (uma sessão ABP só "
           "funciona numa rede). Para voltar ao TTN basta repor as chaves antigas.")

# --------------------------------------------------------------------------- 6. API
s += [P("6. Configurar a API", h1),
      P("No ficheiro " + c(".env") + " da pasta do projeto (nunca vai para o Git):")]
s += bloco_codigo(
    "CHIRPSTACK_MQTT_HOST=193.137.46.43\n"
    "CHIRPSTACK_MQTT_PORT=1883\n"
    "CHIRPSTACK_MQTT_TLS=false\n"
    "CHIRPSTACK_MQTT_USER=<utilizador da consola do ChirpStack>\n"
    "CHIRPSTACK_MQTT_PASSWORD=<password da consola do ChirpStack>\n"
    "CHIRPSTACK_MQTT_TOPIC=application/<ID da application>/device/+/event/up")
s += bullets([
    c("CHIRPSTACK_MQTT_HOST") + " aceita só o IP ou o URL da consola (" +
    c("http://193.137.46.43:8080/") + "): a API usa apenas o endereço.",
    "Com o tópico restrito ao ID da application, a API só recebe os uplinks do próprio grupo.",
    "Sem " + c("CHIRPSTACK_MQTT_HOST") + " a integração fica desligada e a API funciona só com o TTN.",
])
s += [P("Arrancar a API", h2)]
s += bloco_codigo(
    ".\\.venv\\Scripts\\Activate.ps1\n"
    "python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload")
s += [P("No terminal devem aparecer, por esta ordem:", ParagraphStyle("kw", parent=base, keepWithNext=1))]
s += bloco_codigo(
    "[DB] Porta 5432 indisponível: ligação à Neon por WebSocket (wss://, porta 443)\n"
    "[ChirpStack] Ligado a 193.137.46.43:1883. A subscrever application/<ID>/device/+/event/up\n"
    "[ChirpStack] Subscrição aceite: à espera de uplinks.")
s += caixa("a linha " + c("[DB] ... WebSocket") + " só aparece em redes que bloqueiam a porta 5432 "
           "(como a da universidade) e é normal. Na mesma rede aparece também o aviso de que o MQTT "
           "do TTN não liga (porta 8883 bloqueada): não afeta o ChirpStack.")

# --------------------------------------------------------------------------- 7. testar
s += [P("7. Testar de ponta a ponta", h1)]
s += numerados([
    "No Serial Monitor do XIAO escrever " + c("e") + " (envia o estado). Também se pode abrir/fechar "
    "a porta ou usar " + c("a") + " / " + c("f") + " para destrancar/trancar.",
    "No ChirpStack, no device, separador <b>LoRaWAN frames</b>: aparece o frame recebido pelo gateway.",
    "No separador <b>Events</b>: aparece um evento <b>up</b> com o payload descodificado.",
    "No terminal da API: aparecem as linhas do quadro abaixo e a base de dados é atualizada.",
])
s += bloco_codigo(
    "[ChirpStack] Uplink em application/<ID>/device/70b3d57ed0079ec6/event/up\n"
    "[20:31:41] 70B3D57ED0079EC6: door=FECHADA latch=TRANCADO locker=EMPTY")

s += [P("Onde está o payload?", h2)]
s += tabela([
    ["Separador", "O que mostra"],
    ["LoRaWAN frames", "O pacote rádio em bruto. O " + c("frm_payload") + " está <b>encriptado</b> "
     "(ex.: " + c("06ffff") + "), por isso não é legível. Serve para confirmar que o gateway recebeu "
     "a mensagem, o DevAddr, o " + c("f_cnt") + ", o RSSI e o SNR."],
    ["Events → up", "A mensagem já decifrada: " + c("data") + " (bytes em base64, ex.: " + c("Aw==") +
     " = 0x03) e " + c("object") + " (resultado do codec, ex.: porta FECHADA, trinco TRANCADO). "
     "É isto que o ChirpStack publica no MQTT e que a API recebe."],
], [35 * mm, 135 * mm])

s += [P("Testar sem o XIAO", h2),
      P("Para testar só a API → base de dados, sem rádio, usar o endpoint de testes (com a API a correr, "
        "na pasta do projeto). O " + c("/uplink") + " exige o cabeçalho " + c("X-Uplink-Key") +
        " com a " + c("UPLINK_API_KEY") + " do " + c(".env") + "; a primeira linha lê-a:")]
s += bloco_codigo(
    "$chave = ((Get-Content .env | Where-Object { $_ -like 'UPLINK_API_KEY=*' }) -split '=',2)[1]\n"
    "Invoke-RestMethod -Uri http://localhost:8000/uplink -Method Post `\n"
    "  -ContentType \"application/json\" -Headers @{ \"X-Uplink-Key\" = $chave } `\n"
    "  -Body '{\"end_device_ids\":{\"dev_eui\":\"70B3D57ED0079EC6\"},\n"
    "          \"uplink_message\":{\"decoded_payload\":{\"porta\":\"FECHADA\",\n"
    "          \"trinco\":\"TRANCADO\",\"alerta\":false,\"ocupado\":false}}}'")
s += caixa("o " + c("/uplink") + " escreve diretamente o estado do cacifo e gera eventos (alertas, "
           "portas abertas). Sem a chave responde 401; se o servidor não tiver " + c("UPLINK_API_KEY") +
           " no " + c(".env") + ", responde 503. A chave é diferente da " + c("MANAGER_API_KEY") + ".")

# --------------------------------------------------------------------------- 8. lock / unlock
s += [P("8. Trancar e destrancar o cacifo (downlink)", h1),
      P("A app Android (ou o <b>/docs</b> da API) pede à API para trancar ou destrancar. A API publica "
        "um downlink no MQTT do ChirpStack, que o entrega ao XIAO pelo gateway. A app nunca fala "
        "diretamente com o ChirpStack: só usa a " + c("X-API-Key") + " que já tem.")]
s += bloco_codigo(
    "App Android --HTTPS + X-API-Key--> API  POST /api/lockers/1/unlock\n"
    "                                    |  MQTT (a mesma ligação dos uplinks)\n"
    "                                    v\n"
    "        application/<ID>/device/70b3d57ed0079ec6/command/down\n"
    "        {\"devEui\": \"70b3d57ed0079ec6\", \"fPort\": 1, \"confirmed\": false, \"data\": \"AQ==\"}\n"
    "                                    |\n"
    "                                    v\n"
    "        ChirpStack (fila) --> gateway do IPS --> XIAO (servo do trinco)")

s += [P("Endpoints", h2)]
s += tabela([
    ["Endpoint", "Byte", "data (base64)", "No XIAO"],
    [c("POST /api/lockers/{id}/unlock"), c("01"), c("AQ=="), "Servo a 90°: trinco aberto"],
    [c("POST /api/lockers/{id}/lock"), c("00"), c("AA=="), "Servo a 0°: trinco fechado"],
], [62 * mm, 16 * mm, 28 * mm, 64 * mm])
s += bullets([
    "Os dois endpoints exigem o cabeçalho " + c("X-API-Key") + " (como os outros endpoints do gestor).",
    "São os mesmos comandos que " + c("a") + " / " + c("f") + " no Serial Monitor, mas enviados à "
    "distância por LoRaWAN, no FPort 1.",
    "O ID da application vem do " + c("CHIRPSTACK_MQTT_TOPIC") + " do " + c(".env") +
    " (ou de " + c("CHIRPSTACK_APPLICATION_ID") + ").",
    "Cada pedido fica no histórico do cacifo como " + c("unlock_requested") + " ou " +
    c("lock_requested") + " (" + c("GET /api/lockers/{id}/events") + ").",
])
s += aviso("o XIAO é <b>classe A</b>: só abre a janela de receção logo a seguir a enviar um uplink. "
           "O comando fica na fila do ChirpStack e só chega ao cacifo <b>depois do próximo uplink</b>. "
           "Com o heartbeat de 15 minutos, o trinco pode demorar até 15 minutos a reagir, a não ser "
           "que o cacifo envie um uplink antes (porta aberta/fechada, ou " + c("e") +
           " no Serial Monitor).")

s += [P("Testar", h2)]
s += numerados([
    "Com a VPN do IPS ligada e a API a correr, abrir " + c("http://localhost:8000/docs") +
    ", carregar em <b>Authorize</b> e colar a " + c("MANAGER_API_KEY") + ".",
    "Chamar " + c("POST /api/lockers/1/unlock") + ". A resposta deve ser " +
    c('{"success": true, "queued": true, ...}') + " e no terminal da API aparece " +
    c("[ChirpStack] Downlink 01 (FPort 1) em fila para 70B3D57ED0079EC6") + ".",
    "Na consola do ChirpStack, no device, separador <b>Queue</b>: o downlink tem de aparecer lá.",
    "Enviar um uplink do XIAO (" + c("e") + " no Serial Monitor). Logo a seguir aparece " +
    c("Downlink recebido: 01") + " e o trinco abre.",
    "O uplink seguinte do XIAO já reporta " + c("trinco=DESTRANCADO") + ", e " +
    c("GET /api/lockers/1") + " passa a mostrar " + c('"locked": false') + ".",
])
s += caixa("o broker pode aceitar a publicação mesmo sem permissão para esse tópico, e o MQTT não "
           "avisa: a API responde \"sucesso\" na mesma. Por isso o passo 3 (ver a <b>Queue</b> do "
           "device) é a confirmação de que o comando chegou ao ChirpStack.")

s += [P("Respostas de erro", h2)]
s += tabela([
    ["Código", "Significado"],
    ["401", "Falta o cabeçalho " + c("X-API-Key") + " ou a chave está errada"],
    ["404", "O cacifo não existe"],
    ["409", "O cacifo não tem dispositivo associado (" + c("lockers.dev_eui") + " vazio)"],
    ["503", "Sem ligação ao broker do ChirpStack: VPN desligada, " + c("CHIRPSTACK_MQTT_HOST") +
     " vazio no " + c(".env") + ", ou falta o ID da application no tópico"],
], [20 * mm, 150 * mm])

# --------------------------------------------------------------------------- 9. apagar / desativar
s += [P("9. Apagar pedidos e alunos, desativar cacifos", h1),
      P("O gestor pode limpar dados pela app, sem editar a base de dados à mão. As regras impedem "
        "apagar o que está em uso: um pedido ativo (<b>Approved</b> ou <b>Deposited</b>) tem um cacifo "
        "atribuído e, talvez, material lá dentro.")]
s += tabela([
    ["Endpoint", "Permitido quando", "O que faz"],
    [c("DELETE /api/requests/{id}"), "Pedido <b>Pending</b>, <b>Rejected</b> ou <b>Collected</b>",
     "Apaga o pedido; o histórico (eventos) fica"],
    [c("DELETE /api/students/{número}"), "O aluno não tem nenhum pedido ativo",
     "Apaga o aluno e todos os pedidos dele (ex.: pedido do aluno, RGPD); o histórico fica. "
     "Devolve " + c("deleted_requests")],
    [c("PUT /api/lockers/{id}/deactivate"), "O cacifo não tem pedido ativo",
     "Esconde o cacifo das listas, dos livres e do dashboard; deixa de poder ser atribuído"],
    [c("PUT /api/lockers/{id}/activate"), "Sempre", "Volta a mostrar o cacifo"],
], [58 * mm, 46 * mm, 66 * mm])
s += bullets([
    "Os quatro endpoints exigem o cabeçalho " + c("X-API-Key") + ".",
    "Os cacifos <b>não se apagam</b>, desativam-se: apagar um cacifo faria perder o histórico dos "
    "pedidos que passaram por ele. Um cacifo desativado continua visível no detalhe (" +
    c('"active": false') + ") e em " + c("GET /api/lockers?include_inactive=true") + ".",
    "<b>O histórico nunca é apagado</b>: os eventos de um pedido apagado ficam com o número do "
    "pedido antigo, e é gravado um evento " + c("request_deleted") + ". "
    + c("GET /api/requests/{id}/events") + " continua a funcionar para pedidos apagados. Os eventos "
    "não guardam nomes nem números de aluno (RGPD).",
    "Desativar e reativar fica no histórico do cacifo (" + c("locker_deactivated") + " / " +
    c("locker_activated") + ").",
    "Um cacifo desativado continua ligado ao ChirpStack: os uplinks continuam a atualizar o estado "
    "do hardware e o " + c("lock") + " / " + c("unlock") + " continuam a funcionar (útil em manutenção).",
    "Para libertar um cacifo ocupado: " + c("PUT /api/requests/{id}/unassign") +
    " (pedido Approved) ou levar o pedido até <b>Collected</b>.",
])
s += [P("Respostas de erro", h2)]
s += tabela([
    ["Código", "Significado"],
    ["404", "O pedido, o aluno ou o cacifo não existe"],
    ["409", "Pedido ativo: não se pode apagar o pedido, apagar o aluno dele, nem desativar o "
     "cacifo. Também ao atribuir um cacifo desativado"],
], [20 * mm, 150 * mm])

# --------------------------------------------------------------------------- 10. feed de eventos
s += [P("10. Feed global de eventos (notificações na app)", h1),
      P("O histórico por pedido e por cacifo obrigaria a app a consultar cada um. O feed devolve os "
        "eventos de <b>todos</b> os pedidos e cacifos numa só lista, do mais antigo para o mais "
        "recente, para a app saber o que mudou: alertas do sensor, pedidos novos, portas abertas, "
        "ações de outros gestores.")]
s += bloco_codigo(
    "GET /api/events?after_id=34\n"
    "\n"
    "[\n"
    "  {\"id\": 35, \"event_date\": \"2026-12-01T14:02:10+00:00\", \"event_type\": \"request_created\",\n"
    "   \"source\": \"student_form\", \"request_id\": 26, \"locker_id\": null, \"student\": \"Ana Silva\", ...},\n"
    "  {\"id\": 36, \"event_date\": \"2026-12-01T14:05:41+00:00\", \"event_type\": \"alert\",\n"
    "   \"source\": \"sensor\", \"request_id\": 2, \"locker_id\": 1,\n"
    "   \"description\": \"Forced opening detected\", ...}\n"
    "]")
s += [P("Como a app usa o feed (polling)", h2)]
s += numerados([
    "Ao abrir, a app pede " + c("GET /api/events?limit=20") + " (últimos 20, para o ecrã "
    "\"Atividade recente\") e guarda o maior " + c("id") + " recebido.",
    "De 10 em 10 ou de 20 em 20 segundos pede " + c("GET /api/events?after_id=&lt;último id&gt;") +
    ". Lista vazia (" + c("[]") + ") quer dizer que não aconteceu nada.",
    "Para cada evento novo: mostra uma notificação (ex.: " + c("alert") + " → \"Abertura forçada "
    "no cacifo 1\") e recarrega o ecrã afetado (" + c("locker_id") + " / " + c("request_id") + ").",
    "Guarda o novo último " + c("id") + " e repete.",
])
s += caixa("usa-se o " + c("id") + " e não a data porque os ids nunca se repetem nem andam para trás: "
           "nenhum evento se perde nem aparece duas vezes, mesmo com dois eventos no mesmo instante "
           "ou o relógio do telemóvel desacertado.")
s += [P("Parâmetros", h2)]
s += tabela([
    ["Parâmetro", "O que faz"],
    [c("after_id"), "Só eventos com " + c("id") + " maior. Sem ele: os últimos " + c("limit") + " eventos"],
    [c("type"), "Filtra pelo tipo; repetir para vários: " + c("?type=alert&amp;type=door_opened") +
     ". Tipo desconhecido → 422"],
    [c("source"), c("student_form") + ", " + c("manager") + " ou " + c("sensor")],
    [c("locker_id") + " / " + c("request_id"), "Só os eventos de um cacifo / de um pedido"],
    [c("limit"), "1 a 500 (por omissão 100). Se vierem " + c("limit") + " eventos, pode haver mais: "
     "pedir de novo com o último id"],
], [40 * mm, 130 * mm])
s += [P("Cada evento traz também " + c("student") + ", o nome do aluno do pedido (" + c("null") +
        " se o pedido foi apagado ou se o evento não é de um pedido). Como os outros endpoints do "
        "gestor, exige o cabeçalho " + c("X-API-Key") + ".")]
s += [P("Leituras dos sensores (GET /api/readings)", h2),
      P("Os eventos só guardam as <b>mudanças</b> (porta abriu, alerta começou). A tabela " +
        c("readings") + " guarda <b>todas</b> as mensagens recebidas, incluindo os heartbeats: uma "
        "linha por uplink, com o estado do cacifo e a qualidade do sinal que o ChirpStack (ou o TTN) "
        "mediu no gateway. Serve para gráficos e para ver quando o cacifo comunicou.")]
s += bloco_codigo(
    "GET /api/readings?locker_id=1&limit=2\n"
    "\n"
    "[\n"
    "  {\"id\": 42, \"locker_id\": 1, \"door_open\": false, \"locked\": true, \"has_item\": true,\n"
    "   \"alert\": false, \"rssi\": -87, \"snr\": 7.5, \"sf\": 7,\n"
    "   \"received_at\": \"2027-01-02T10:15:00+00:00\"},\n"
    "  {\"id\": 41, \"locker_id\": 1, \"door_open\": true, ... \"received_at\": \"2027-01-02T10:00:00+00:00\"}\n"
    "]")
s += tabela([
    ["Campo", "Significado"],
    [c("rssi") + " / " + c("snr"), "Força do sinal (dBm) e relação sinal/ruído (dB) no gateway. "
     "Perto de -120 dBm ou SNR muito negativo = sinal fraco. " + c("null") + " em modo Wi-Fi"],
    [c("sf"), "Spreading factor usado (7 a 12). " + c("null") + " em modo Wi-Fi"],
    [c("received_at"), "Hora a que o ChirpStack recebeu a mensagem (ou a API, se não vier)"],
    [c("locker_id") + " / " + c("limit"), "Parâmetros: só um cacifo; 1 a 1000 linhas (por omissão 100), "
     "da mais recente para a mais antiga"],
], [40 * mm, 130 * mm])
s += caixa("a mesma mensagem recebida duas vezes (mesmo DevEUI e mesma hora) só é gravada uma vez.")

# --------------------------------------------------------------------------- 11. emails ao aluno
s += [P("11. Emails ao aluno (PIN e pedido rejeitado)", h1),
      P("A API envia emails ao aluno para " + c("&lt;número de aluno&gt;@estudantes.ips.pt") +
        " através da API HTTPS do <b>Brevo</b> (porta 443, por isso também funciona na rede da "
        "universidade, onde o SMTP está bloqueado). O código está em " + c("email_brevo.py") + ".")]
s += tabela([
    ["Quando", "Assunto", "Conteúdo", "Eventos"],
    ["Pedido <b>Rejected</b> (" + c("PUT .../reject") + ")", "Pedido #N não aceite",
     "Diz que o pedido não foi aceite e pede ao aluno para <b>submeter um novo pedido</b> (com o link "
     "do formulário, se " + c("FORM_URL") + " estiver no " + c(".env") + ")",
     c("rejection_sent") + " /<br/>" + c("rejection_email_failed")],
    ["Pedido <b>Deposited</b> (" + c("PUT .../deposited") + ")", "Material pronto no cacifo N",
     "Número do cacifo, material e o <b>PIN</b> de 6 dígitos para abrir o cacifo",
     c("pin_sent") + " /<br/>" + c("pin_email_failed")],
], [34 * mm, 30 * mm, 62 * mm, 44 * mm])
s += bullets([
    "A resposta do endpoint diz o que aconteceu ao email: " + c('"email"') + " (rejeição) ou " +
    c('"pin_email"') + " (PIN), com " + c("sent") + ", " + c("failed") + " ou " + c("no_email") +
    " (pedido antigo sem número de aluno).",
    "<b>Se o email falhar, a mudança de estado mantém-se</b> (o pedido fica Rejected ou Deposited) e o "
    "motivo fica no histórico. Os eventos aparecem também no feed (passo 10).",
])
s += [P("Segurança do PIN", h2)]
s += bullets([
    "O PIN é aleatório e a base de dados guarda só o <b>hash</b> (" + c("requests.pin_hash") +
    ", pbkdf2 com salt), nunca o PIN. Também não aparece em nenhuma resposta da API nem no terminal.",
    c("POST /api/requests/{id}/resend-pin") + " (só em Deposited) gera um <b>PIN novo</b> e envia-o; "
    "o antigo deixa de valer. Se o envio falhar responde 502.",
    "Ao passar a <b>Collected</b> o PIN é apagado e deixa de valer.",
    "A validação do PIN para abrir o cacifo (teclado no cacifo ou página web) ainda está por decidir.",
])
s += [P("Configurar o Brevo", h2)]
s += numerados([
    "Criar conta gratuita em " + c("https://www.brevo.com") + " (300 emails/dia).",
    "<b>Senders, Domains &amp; Dedicated IPs → Senders → Add a sender</b>: nome " +
    c("Cacifos UNIPS") + " e o email do remetente; confirmar o link que chega a esse email.",
    "<b>SMTP &amp; API → API Keys → Generate a new API key</b> e copiar a chave (só aparece uma vez).",
    "<b>Security → Authorised IPs</b>: desativar a restrição de IPs (o IP de casa e da escola muda; "
    "sem isto o Brevo responde 401 \"unrecognised IP address\").",
    "Pôr no " + c(".env") + " (reiniciar a API depois):",
])
s += bloco_codigo(
    "BREVO_API_KEY=xkeysib-...\n"
    "EMAIL_FROM=<remetente confirmado no Brevo>\n"
    "EMAIL_FROM_NAME=Cacifos UNIPS\n"
    "EMAIL_REPLY_TO=<opcional; por omissão = EMAIL_FROM>\n"
    "EMAIL_STUDENT_DOMAIN=estudantes.ips.pt      # opcional\n"
    "FORM_URL=http://<IP-do-PC>:8000/             # opcional: link no email de rejeição")
s += caixa("com um remetente gratuito (Hotmail, Gmail) o Brevo envia de " +
           c("...@&lt;id&gt;.brevosend.com") + " para o email não ir para o spam. O aluno vê o nome "
           "\"Cacifos UNIPS\" e as respostas vão para o " + c("EMAIL_REPLY_TO") + ". Para aparecer um "
           "endereço próprio é preciso um domínio autenticado no Brevo.")
s += aviso("nas demonstrações usar números de aluno do grupo: os emails são reais e vão para a caixa "
           "do IPS desse número.")

# --------------------------------------------------------------------------- 12. problemas
s += [P("12. Resolução de problemas", h1)]
s += tabela([
    ["Sintoma", "Causa provável", "Solução"],
    ["Nada em <b>LoRaWAN frames</b>", "O gateway não recebeu o pacote, ou não encaminha para este "
     "ChirpStack", "Confirmar em <b>Gateways</b> que o gateway está online; aproximar-se do gateway "
     "ou usar SF11; perguntar ao professor"],
    ["Frame em LoRaWAN frames mas nenhum evento <b>up</b>", "Chaves erradas (MIC inválido) ou "
     "contador de frames rejeitado", "Confirmar NwkSKey/AppSKey no " + c("secrets.h") +
     "; ligar <b>Disable frame-counter validation</b>"],
    ["Evento up sem " + c("object"), "Codec em falta ou com erro",
     "Separador Codec do device profile (passo 1)"],
    [c("[ChirpStack] Falha na ligação: Not authorized"), "Login MQTT recusado",
     "Confirmar " + c("CHIRPSTACK_MQTT_USER") + "/" + c("PASSWORD") + "; pedir credenciais MQTT ao "
     "professor"],
    [c("[ChirpStack] O broker RECUSOU a subscrição"), "Sem permissão para o tópico",
     "Usar o ID da application em " + c("CHIRPSTACK_MQTT_TOPIC")],
    [c("[ChirpStack] Não foi possível ligar"), "VPN do IPS desligada, ou a rede bloqueia a porta 1883",
     "Ligar a VPN do IPS (ou estar na rede da universidade)"],
    ["Evento up no ChirpStack mas nada no terminal da API", "Tópico de outra application, ou API "
     "não reiniciada", "Confirmar o ID no tópico; reiniciar a API (Ctrl+C e arrancar de novo)"],
    [c("No locker linked to device ...") + " na API", "O DevEUI não está associado a nenhum cacifo",
     c("UPDATE lockers SET dev_eui = '70B3D57ED0079EC6' WHERE id = 1;")],
    ["Uplinks deixam de chegar após reiniciar o XIAO", "Validação do contador de frames ativa",
     "Ligar <b>Disable frame-counter validation</b> no device"],
    [c("unlock") + " / " + c("lock") + " respondem <b>503</b>", "API sem ligação ao broker do "
     "ChirpStack", "Ligar a VPN; confirmar " + c("CHIRPSTACK_MQTT_HOST") + " e o ID no " +
     c("CHIRPSTACK_MQTT_TOPIC") + "; reiniciar a API"],
    ["API responde sucesso mas nada na <b>Queue</b> do device", "O broker não deixa publicar no "
     "tópico " + c("command/down"), "Pedir ao professor permissão de publicação para o tópico da "
     "application"],
    ["Downlink na Queue mas o trinco não reage", "O XIAO ainda não enviou nenhum uplink (classe A)",
     "Forçar um uplink (" + c("e") + " no Serial Monitor) e esperar pela janela de receção"],
    ["Um cacifo desapareceu da lista da app", "O cacifo foi desativado",
     c("GET /api/lockers?include_inactive=true") + " para o ver; " +
     c("PUT /api/lockers/{id}/activate") + " para o reativar"],
    ["Cacifo aparece livre mas atribuir dá 409", "Flag " + c("occupied") + " dessincronizada "
     "(edição manual na Neon) e o cacifo já tem pedido ativo", "Corrigir a flag " + c("occupied") +
     " ou retirar o cacifo do pedido antigo"],
    [c("pin_email") + " / " + c("email") + " = " + c("failed"), "Chave do Brevo errada, em falta ou "
     "IP não autorizado (o motivo está no histórico do pedido)", "Confirmar " + c("BREVO_API_KEY") +
     " e " + c("EMAIL_FROM") + "; desativar Authorised IPs; depois " + c("resend-pin")],
    ["O aluno não recebe o email", "Foi para o lixo/spam, ou o número de aluno está errado",
     "Ver o spam; no Brevo, <b>Transactional → Logs</b> mostra se foi entregue ou recusado"],
    [c("/uplink") + " responde <b>401</b>", "Falta o cabeçalho " + c("X-Uplink-Key") + " ou a chave "
     "está errada", "Usar a " + c("UPLINK_API_KEY") + " do " + c(".env") + " (não a " +
     c("MANAGER_API_KEY") + ")"],
    [c("pin_email") + " = " + c("no_email"), "Pedido antigo sem número de aluno",
     "Não há para onde enviar: dar o PIN ao aluno por outro meio (" + c("resend-pin") + " não resolve)"],
], [52 * mm, 50 * mm, 68 * mm])

# --------------------------------------------------------------------------- resumo
s += [P("Resumo", h1)]
s += tabela([
    ["Onde", "O quê"],
    ["Device profile", "EU868 · LoRaWAN 1.0.3 · rev. A · sem OTAA · RX1 delay 1 · RX2 DR0 869525000 Hz · "
     "codec JavaScript"],
    ["Application", c("cacifos") + " → copiar o ID"],
    ["Device", "DevEUI " + c("70B3D57ED0079EC6") + " · profile " + c("cacifo-abp") +
     " · frame-counter validation desligada"],
    ["Activation", "Generate DevAddr, NwkSKey, AppSKey → (Re)activate"],
    ["Firmware", "Chaves no " + c("secrets.h") + " → carregar no XIAO"],
    [".env da API", c("CHIRPSTACK_MQTT_*") + " com o host, login e tópico da application"],
    ["Teste", c("e") + " no Serial Monitor → Events: up → " + c("[ChirpStack] Uplink em ...")],
    ["Trancar / destrancar", c("POST /api/lockers/{id}/lock") + " · " + c("/unlock") +
     " → Queue do device → entregue após o próximo uplink"],
    ["Limpar dados", c("DELETE") + " pedidos (não ativos) e alunos (sem pedidos ativos) · cacifos: " +
     c("deactivate") + " / " + c("activate")],
    ["Notificações", c("GET /api/events?after_id=&lt;último id&gt;") + " de X em X segundos → eventos novos"],
    ["Leituras", c("GET /api/readings?locker_id=1") + " → todas as mensagens do cacifo, com RSSI/SNR/SF"],
    ["Emails", "Rejected → email a pedir novo pedido · Deposited → email com o PIN (Brevo, " +
     c("BREVO_API_KEY") + " no " + c(".env") + ")"],
], [35 * mm, 135 * mm])

doc = SimpleDocTemplate(SAIDA, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                        topMargin=18 * mm, bottomMargin=22 * mm,
                        title="Configurar o ChirpStack do IPS", author="Smart Lockers",
                        subject="Guia de configuração do ChirpStack")
doc.build(s, onFirstPage=rodape, onLaterPages=rodape)
print("OK", SAIDA)
