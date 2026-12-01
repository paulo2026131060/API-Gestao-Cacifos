# Envio de emails pela API HTTPS do Brevo (porta 443: funciona também na rede
# da universidade, onde o SMTP está bloqueado).
#
# .env:
#   BREVO_API_KEY         chave da API (Brevo → SMTP & API → API Keys)
#   EMAIL_FROM            remetente confirmado no Brevo (Senders)
#   EMAIL_FROM_NAME       nome mostrado ao aluno (ex.: Cacifos UNIPS)
#   EMAIL_REPLY_TO        para onde vão as respostas (por omissão = EMAIL_FROM)
#   EMAIL_STUDENT_DOMAIN  domínio do email dos alunos (por omissão estudantes.ips.pt)
#
# Com remetentes gratuitos (Hotmail, Gmail...) o Brevo troca o endereço por
# ...@<id>.brevosend.com para o email não ir para o spam; o nome mantém-se e
# o Reply-To garante que as respostas chegam ao EMAIL_FROM.

import json
import os
import urllib.error
import urllib.request

from dotenv import load_dotenv

load_dotenv()

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


class EmailError(Exception):
    """O email não pôde ser enviado."""


def email_do_aluno(numero_aluno: str) -> str:
    dominio = os.getenv("EMAIL_STUDENT_DOMAIN", "estudantes.ips.pt")
    return f"{numero_aluno}@{dominio}"


def enviar_email(para: str, assunto: str, texto: str, html: str | None = None) -> str:
    """Envia um email e devolve o messageId do Brevo. Lança EmailError se falhar."""
    chave = os.getenv("BREVO_API_KEY", "")
    remetente = os.getenv("EMAIL_FROM", "")
    if not chave or not remetente:
        raise EmailError("BREVO_API_KEY ou EMAIL_FROM não definidos no .env")

    corpo = {
        "sender": {"name": os.getenv("EMAIL_FROM_NAME", "Cacifos"), "email": remetente},
        "replyTo": {"email": os.getenv("EMAIL_REPLY_TO", remetente)},
        "to": [{"email": para}],
        "subject": assunto,
        "textContent": texto,
    }
    if html:
        corpo["htmlContent"] = html

    pedido = urllib.request.Request(
        BREVO_URL,
        data=json.dumps(corpo).encode(),
        method="POST",
        headers={"api-key": chave, "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=20) as resposta:
            return json.loads(resposta.read() or b"{}").get("messageId", "")
    except urllib.error.HTTPError as erro:
        detalhe = erro.read().decode(errors="replace")[:300]
        raise EmailError(f"Brevo respondeu {erro.code}: {detalhe}") from erro
    except (urllib.error.URLError, TimeoutError) as erro:
        raise EmailError(f"Sem ligação ao Brevo: {getattr(erro, 'reason', erro)}") from erro
