"""Agenda no django-celery-beat a varredura diária de lembretes.

Cria (se ainda não existir) um PeriodicTask às 09:00 (fuso
America/Sao_Paulo) apontando para finances.tasks.enviar_lembretes_
vencimento. Se já existir agendamento para a task antiga
(teste_task) ou para a nova, apenas re-aponta e mantém um único
registro habilitado — nunca duplica.
"""

from django.db import migrations

NOVA_TASK = 'finances.tasks.enviar_lembretes_vencimento'
TASK_ANTIGA = 'finances.tasks.teste_task'
NOME_AGENDAMENTO = 'Lembretes de vencimento diários'


def criar_agendamento(apps, schema_editor):
    CrontabSchedule = apps.get_model('django_celery_beat', 'CrontabSchedule')
    PeriodicTask = apps.get_model('django_celery_beat', 'PeriodicTask')

    # Re-aponta agendamentos existentes (task antiga ou nova) sem
    # duplicar: o primeiro fica habilitado, os demais são desligados.
    existentes = list(PeriodicTask.objects.filter(
        task__in=[NOVA_TASK, TASK_ANTIGA]))
    if existentes:
        for posicao, agendamento in enumerate(existentes):
            agendamento.task = NOVA_TASK
            agendamento.enabled = posicao == 0
            agendamento.save()
        return

    crontab, _ = CrontabSchedule.objects.get_or_create(
        minute='0',
        hour='9',
        day_of_month='*',
        month_of_year='*',
        day_of_week='*',
        timezone='America/Sao_Paulo',
    )
    PeriodicTask.objects.update_or_create(
        name=NOME_AGENDAMENTO,
        defaults={
            'task': NOVA_TASK,
            'crontab': crontab,
            'enabled': True,
            'description': (
                'Varredura diária (09:00): envia via WhatsApp, para o '
                'telefone do perfil de cada dono, as transações que '
                'vencem amanhã. Lembretes de cadastros de última hora '
                'saem na hora via signal; este agendamento é a rede de '
                'segurança para contas cadastradas antes.'),
        },
    )


def remover_agendamento(apps, schema_editor):
    # Remove apenas o registro criado aqui; agendamentos re-apontados
    # de outras origens permanecem (são dados do usuário).
    PeriodicTask = apps.get_model('django_celery_beat', 'PeriodicTask')
    PeriodicTask.objects.filter(
        task=NOVA_TASK, name=NOME_AGENDAMENTO).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('finances', '0038_alter_transaction_account_and_more'),
        # garante que as tabelas do django_celery_beat existem
        ('django_celery_beat', '0019_alter_periodictasks_options'),
    ]

    operations = [
        migrations.RunPython(criar_agendamento, remover_agendamento),
    ]
