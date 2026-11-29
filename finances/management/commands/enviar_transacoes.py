from django.core.management.base import BaseCommand, CommandError

from finances.tasks import enviar_lembretes_vencimento


class Command(BaseCommand):
    help = ('Envia lembrete via WhatsApp das transações que vencem em N '
            'dia(s), para o telefone cadastrado no perfil do dono de cada '
            'transação. Dispara a mesma rotina da task '
            'finances.tasks.enviar_lembretes_vencimento.')

    def add_arguments(self, parser):
        parser.add_argument(
            '--dias', type=int, default=1,
            help='Antecedência em dias (padrão: 1 = vence amanhã).')

    def handle(self, *args, **options):
        dias = options['dias']
        if dias < 0:
            raise CommandError('--dias não pode ser negativo.')
        resumo = enviar_lembretes_vencimento(dias_antecedencia=dias)
        if 'Problemas' in resumo:
            self.stdout.write(self.style.WARNING(resumo))
        else:
            self.stdout.write(self.style.SUCCESS(resumo))
