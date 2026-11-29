import datetime
import logging

from celery import shared_task
from django.utils import timezone

from app.services.evolution_api import EvolutionAPI

from .models import Profile, Transaction

logger = logging.getLogger(__name__)


def montar_mensagem_vencimento(transaction):
    """Mensagem de lembrete com os dados da transação que está vencendo."""
    return (
        '🔔 LEMBRETE DE VENCIMENTO\n'
        f'Descrição: {transaction.description}\n'
        f'Categoria: {transaction.category.category}\n'
        f'Conta: {transaction.account.name}\n'
        f'Valor: R$ {transaction.value:.2f}\n'
        f'Data de Vencimento: '
        f'{transaction.due_date.strftime("%d/%m/%Y")}'
    )


def _enviar_lembrete(evolution_api, transacao):
    """Envia o lembrete de UMA transação para o telefone do perfil do
    dono. Retorna None se enviou, ou uma string descrevendo o problema
    (perfil sem telefone cadastrado, falha no envio...)."""
    perfil = Profile.objects.filter(user=transacao.user).first()
    telefone = perfil.phone_number if perfil else ''
    if not telefone:
        return f'{transacao}: perfil sem telefone cadastrado'
    try:
        evolution_api.send_whatsapp_message(
            message=montar_mensagem_vencimento(transacao),
            number=telefone,
        )
    except Exception as erro:
        logger.warning(
            'Falha ao enviar lembrete para %s: %s', telefone, erro)
        return f'{transacao} ({telefone}): {erro}'
    return None


@shared_task
def enviar_lembretes_vencimento(dias_antecedencia=1):
    """Varredura diária: avisa cada usuário, via WhatsApp, das
    transações que vencem em ``dias_antecedencia`` dia(s).

    O número de destino é o ``Profile.phone_number`` do DONO da
    transação: cada usuário só recebe o lembrete das suas próprias contas.
    """
    evolution_api = EvolutionAPI()
    # localdate respeita TIME_ZONE (America/Sao_Paulo) — date.today()
    # usaria o fuso do servidor/container.
    vencendo_em = timezone.localdate() + datetime.timedelta(
        days=dias_antecedencia)
    transacoes = list(
        Transaction.objects
        .filter(due_date=vencendo_em)
        .select_related('account', 'category', 'user')
    )

    if not transacoes:
        return f'Nenhuma transação vence em {dias_antecedencia} dia(s).'

    enviadas = 0
    problemas = []
    for transacao in transacoes:
        problema = _enviar_lembrete(evolution_api, transacao)
        if problema:
            problemas.append(problema)
        else:
            enviadas += 1

    resumo = f'{enviadas} lembrete(s) enviados.'
    if problemas:
        resumo += ' Problemas: ' + '; '.join(problemas)
        logger.warning('Resumo da varredura de lembretes: %s', resumo)
    return resumo


@shared_task
def enviar_lembrete_vencimento_transacao(transaction_id):
    """Lembrete imediato: envia na hora o aviso de UMA transação para o
    telefone do perfil do dono.

    Disparado pelo signal ``agendar_lembrete_imediato`` quando a
    transação é cadastrada já vencendo hoje ou amanhã — vencimentos mais
    distantes ficam por conta da varredura diária.
    """
    transacao = (
        Transaction.objects
        .select_related('account', 'category', 'user')
        .filter(pk=transaction_id)
        .first()
    )
    if transacao is None:
        return f'Transação {transaction_id} não encontrada (removida?).'
    problema = _enviar_lembrete(EvolutionAPI(), transacao)
    if problema:
        return problema
    return f'Lembrete da transação {transacao} enviado ao dono.'
