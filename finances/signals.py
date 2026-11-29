import datetime
import logging

from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from finances.models import Profile, Transaction
from finances.tasks import enviar_lembrete_vencimento_transacao

logger = logging.getLogger(__name__)


@receiver(signal=post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """
    Signal para criar profile do usuário automaticamente.
    Se o profile já existir (criado pelo form), não sobrescreve.
    """
    if created:
        # Verifica se o profile já foi criado pelo formulário
        if not hasattr(instance, 'profile'):
            Profile.objects.get_or_create(user=instance)


@receiver(signal=post_save, sender=Transaction)
def agendar_lembrete_imediato(sender, instance, created, **kwargs):
    """
    Ao CADASTRAR uma transação que já vence hoje ou amanhã, agenda na
    hora o lembrete via WhatsApp (task Celery em background), para o
    telefone do perfil do dono.

    - Atualizações não re-disparam (só ``created``).
    - Vencimentos mais distantes ficam por conta da varredura diária
      (``enviar_lembretes_vencimento``, agendada no celery-beat).
    - Best-effort: se o broker do Celery estiver fora do ar, o
      CADASTRO NÃO PODE QUEBRAR — só registra o aviso no log.
    """
    if not created:
        return
    hoje = timezone.localdate()
    amanha = hoje + datetime.timedelta(days=1)
    if not hoje <= instance.due_date <= amanha:
        return
    try:
        enviar_lembrete_vencimento_transacao.delay(instance.pk)
    except Exception as erro:
        logger.warning(
            'Não foi possível agendar o lembrete imediato da transação '
            '%s (broker do Celery acessível?): %s', instance, erro)
