import datetime
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from accounts.models import Account
from app.services.evolution_api import formatar_numero_whatsapp
from categories.models import Categorie
from finances.models import Profile, Transaction
from finances.tasks import (enviar_lembretes_vencimento,
                            enviar_lembrete_vencimento_transacao,
                            montar_mensagem_vencimento)


class SemSignalLembreteMixin:
    """Desliga o signal de lembrete imediato em classes que criam
    transações apenas para exercitar a varredura/tarefa — evita
    depender do broker do Celery nesses testes."""

    def setUp(self):
        signal_task = patch(
            'finances.signals.enviar_lembrete_vencimento_transacao')
        signal_task.start()
        self.addCleanup(signal_task.stop)
        super().setUp()


class FormatarNumeroWhatsappTest(TestCase):
    """Normalização do número do perfil para o formato da Evolution API."""

    def test_ddd_e_numero_recebem_codigo_do_pais(self):
        # formato documentado no help_text de Profile.phone_number
        self.assertEqual(formatar_numero_whatsapp('11999999999'),
                         '5511999999999')

    def test_formatacao_e_removida(self):
        self.assertEqual(formatar_numero_whatsapp('(21) 96414-9054'),
                         '5521964149054')

    def test_numero_com_codigo_do_pais_nao_duplica_prefixo(self):
        self.assertEqual(formatar_numero_whatsapp('5521964149054'),
                         '5521964149054')

    def test_numero_de_ddd_55_recebe_codigo_do_pais(self):
        # 11 dígitos: DDD 55 + celular, sem código do país
        self.assertEqual(formatar_numero_whatsapp('55912345678'),
                         '5555912345678')

    def test_vazio_ou_apenas_simbolos_retorna_vazio(self):
        self.assertEqual(formatar_numero_whatsapp(''), '')
        self.assertEqual(formatar_numero_whatsapp('( ) - .'), '')


@patch('finances.tasks.EvolutionAPI')
class EnviarLembretesVencimentoTest(SemSignalLembreteMixin, TestCase):
    """A varredura diária envia o lembrete para o telefone cadastrado no
    perfil do DONO da transação, usando a data de vencimento — nunca
    para todos os perfis (comportamento anterior, que vazava as contas
    de um usuário para todos os outros)."""

    def setUp(self):
        super().setUp()
        self.leo = User.objects.create_user(
            username='leo', email='leo@example.com', password='senha-123')
        perfil_leo = Profile.objects.get(user=self.leo)
        perfil_leo.phone_number = '11988887777'
        perfil_leo.save()

        self.maria = User.objects.create_user(
            username='maria', email='maria@example.com', password='senha-123')
        perfil_maria = Profile.objects.get(user=self.maria)
        perfil_maria.phone_number = '21999998888'
        perfil_maria.save()

        self.conta_leo = Account.objects.create(
            user=self.leo, name='Conta Corrente',
            categorie='conta corrente', value=1000)
        self.categoria_leo = Categorie.objects.create(
            user=self.leo, category='Mercado', category_type='expense')
        self.conta_maria = Account.objects.create(
            user=self.maria, name='Carteira', categorie='dinheiro', value=50)
        self.categoria_maria = Categorie.objects.create(
            user=self.maria, category='Lazer', category_type='expense')

    @property
    def amanha(self):
        return timezone.localdate() + datetime.timedelta(days=1)

    def criar_transacao(self, user, account, category, due_date, **kwargs):
        defaults = dict(
            user=user, value=150.0, description='Compra no mercado',
            due_date=due_date, account=account, category=category)
        defaults.update(kwargs)
        return Transaction.objects.create(**defaults)

    def test_mensagem_contem_dados_da_transacao(self, evolution_api_cls):
        transacao = self.criar_transacao(
            self.leo, self.conta_leo, self.categoria_leo, self.amanha,
            value=1800.5, description='Aluguel do apartamento')
        mensagem = montar_mensagem_vencimento(transacao)
        self.assertIn('Aluguel do apartamento', mensagem)
        self.assertIn('Mercado', mensagem)
        self.assertIn('Conta Corrente', mensagem)
        self.assertIn('R$ 1800.50', mensagem)
        self.assertIn(self.amanha.strftime('%d/%m/%Y'), mensagem)

    def test_lembrete_vai_so_para_o_telefone_do_dono(self, evolution_api_cls):
        self.criar_transacao(
            self.leo, self.conta_leo, self.categoria_leo, self.amanha)
        self.criar_transacao(
            self.maria, self.conta_maria, self.categoria_maria, self.amanha,
            description='Cinema', value=45.0)

        resumo = enviar_lembretes_vencimento()

        send = evolution_api_cls.return_value.send_whatsapp_message
        numeros = sorted(c.kwargs['number'] for c in send.call_args_list)
        # cada dono recebe apenas na própria linha (não 2 mensagens por perfil)
        self.assertEqual(numeros, ['11988887777', '21999998888'])
        self.assertIn('2 lembrete(s) enviados', resumo)
        # e cada mensagem cita apenas a transação do dono
        for call in send.call_args_list:
            mensagem = call.kwargs['message']
            if call.kwargs['number'] == '11988887777':
                self.assertIn('Compra no mercado', mensagem)
                self.assertNotIn('Cinema', mensagem)
            else:
                self.assertIn('Cinema', mensagem)
                self.assertNotIn('Compra no mercado', mensagem)

    def test_transacao_que_nao_vence_em_um_dia_nao_gera_lembrete(
            self, evolution_api_cls):
        ontem = timezone.localdate() - datetime.timedelta(days=1)
        em_tres_dias = timezone.localdate() + datetime.timedelta(days=3)
        self.criar_transacao(
            self.leo, self.conta_leo, self.categoria_leo, ontem)
        self.criar_transacao(
            self.leo, self.conta_leo, self.categoria_leo, em_tres_dias)

        resumo = enviar_lembretes_vencimento()

        evolution_api_cls.return_value \
            .send_whatsapp_message.assert_not_called()
        self.assertIn('Nenhuma transação', resumo)

    def test_dias_zero_avisa_vencimentos_de_hoje(self, evolution_api_cls):
        self.criar_transacao(
            self.leo, self.conta_leo, self.categoria_leo, timezone.localdate())

        resumo = enviar_lembretes_vencimento(dias_antecedencia=0)

        send = evolution_api_cls.return_value.send_whatsapp_message
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args.kwargs['number'], '11988887777')

    def test_usuario_sem_telefone_no_perfil_e_ignorado(self, evolution_api_cls):
        perfil_maria = Profile.objects.get(user=self.maria)
        perfil_maria.phone_number = ''
        perfil_maria.save()
        self.criar_transacao(
            self.maria, self.conta_maria, self.categoria_maria, self.amanha)

        resumo = enviar_lembretes_vencimento()

        evolution_api_cls.return_value \
            .send_whatsapp_message.assert_not_called()
        self.assertIn('sem telefone', resumo)

    def test_usuario_sem_perfil_nao_quebra_a_task(self, evolution_api_cls):
        Profile.objects.get(user=self.leo).delete()
        self.criar_transacao(
            self.leo, self.conta_leo, self.categoria_leo, self.amanha)

        resumo = enviar_lembretes_vencimento()

        evolution_api_cls.return_value \
            .send_whatsapp_message.assert_not_called()
        self.assertIn('sem telefone', resumo)

    def test_falha_em_um_envio_nao_para_os_demais(self, evolution_api_cls):
        send = evolution_api_cls.return_value.send_whatsapp_message

        def lado(message, number):
            if number == '11988887777':
                raise RuntimeError('API fora do ar')

        send.side_effect = lado
        self.criar_transacao(
            self.leo, self.conta_leo, self.categoria_leo, self.amanha)
        self.criar_transacao(
            self.maria, self.conta_maria, self.categoria_maria, self.amanha)

        resumo = enviar_lembretes_vencimento()

        self.assertEqual(send.call_count, 2)
        self.assertIn('1 lembrete(s) enviados', resumo)
        self.assertIn('Problemas', resumo)
        self.assertIn('API fora do ar', resumo)

    def test_comando_enviar_transacoes_dispara_os_lembretes(
            self, evolution_api_cls):
        self.criar_transacao(
            self.leo, self.conta_leo, self.categoria_leo, self.amanha)
        saida = StringIO()

        call_command('enviar_transacoes', '--dias=1', stdout=saida)

        send = evolution_api_cls.return_value.send_whatsapp_message
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args.kwargs['number'], '11988887777')
        self.assertIn('1 lembrete(s) enviados', saida.getvalue())


@patch('finances.tasks.EvolutionAPI')
class EnviarLembreteVencimentoTransacaoTest(SemSignalLembreteMixin, TestCase):
    """Lembrete imediato (uma única transação, disparo no cadastro)."""

    def setUp(self):
        super().setUp()
        self.leo = User.objects.create_user(
            username='leo', email='leo@example.com', password='senha-123')
        perfil_leo = Profile.objects.get(user=self.leo)
        perfil_leo.phone_number = '11988887777'
        perfil_leo.save()

        self.maria = User.objects.create_user(
            username='maria', email='maria@example.com', password='senha-123')
        # maria fica sem telefone no perfil

        self.conta_leo = Account.objects.create(
            user=self.leo, name='Conta Corrente',
            categorie='conta corrente', value=1000)
        self.categoria_leo = Categorie.objects.create(
            user=self.leo, category='Mercado', category_type='expense')
        self.conta_maria = Account.objects.create(
            user=self.maria, name='Carteira', categorie='dinheiro', value=50)
        self.categoria_maria = Categorie.objects.create(
            user=self.maria, category='Lazer', category_type='expense')

    def test_envia_para_o_telefone_do_dono(self, evolution_api_cls):
        amanha = timezone.localdate() + datetime.timedelta(days=1)
        transacao = Transaction.objects.create(
            user=self.leo, value=99.0, description='Boleto da luz',
            due_date=amanha, account=self.conta_leo,
            category=self.categoria_leo)

        resultado = enviar_lembrete_vencimento_transacao(transacao.pk)

        send = evolution_api_cls.return_value.send_whatsapp_message
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args.kwargs['number'], '11988887777')
        mensagem = send.call_args.kwargs['message']
        self.assertIn('Boleto da luz', mensagem)
        self.assertIn(amanha.strftime('%d/%m/%Y'), mensagem)
        self.assertIn('enviado ao dono', resultado)

    def test_dono_sem_telefone_retorna_problema(self, evolution_api_cls):
        amanha = timezone.localdate() + datetime.timedelta(days=1)
        transacao = Transaction.objects.create(
            user=self.maria, value=99.0, description='Cinema',
            due_date=amanha, account=self.conta_maria,
            category=self.categoria_maria)

        resultado = enviar_lembrete_vencimento_transacao(transacao.pk)

        evolution_api_cls.return_value \
            .send_whatsapp_message.assert_not_called()
        self.assertIn('sem telefone', resultado)

    def test_transacao_inexistente_nao_quebra(self, evolution_api_cls):
        resultado = enviar_lembrete_vencimento_transacao(999999)

        self.assertIn('não encontrada', resultado)
        evolution_api_cls.return_value \
            .send_whatsapp_message.assert_not_called()


@patch('finances.signals.enviar_lembrete_vencimento_transacao')
class AgendarLembreteImediatoSignalTest(TestCase):
    """Cadastrar transação que já vence hoje ou amanhã agenda o lembrete
    imediato em background; nunca quebra o cadastro."""

    def setUp(self):
        self.leo = User.objects.create_user(
            username='leo', email='leo@example.com', password='senha-123')
        self.conta = Account.objects.create(
            user=self.leo, name='Conta Corrente',
            categorie='conta corrente', value=1000)
        self.categoria = Categorie.objects.create(
            user=self.leo, category='Mercado', category_type='expense')

    def criar_transacao(self, due_date):
        return Transaction.objects.create(
            user=self.leo, value=99.0, description='Boleto da luz',
            due_date=due_date, account=self.conta, category=self.categoria)

    def test_cadastro_vencendo_amanha_agenda_lembrete(self, task_mock):
        amanha = timezone.localdate() + datetime.timedelta(days=1)
        transacao = self.criar_transacao(amanha)
        task_mock.delay.assert_called_once_with(transacao.pk)

    def test_cadastro_vencendo_hoje_agenda_lembrete(self, task_mock):
        transacao = self.criar_transacao(timezone.localdate())
        task_mock.delay.assert_called_once_with(transacao.pk)

    def test_vencimento_distante_nao_agenda(self, task_mock):
        em_cinco_dias = timezone.localdate() + datetime.timedelta(days=5)
        self.criar_transacao(em_cinco_dias)
        task_mock.delay.assert_not_called()

    def test_transacao_vencida_nao_agenda(self, task_mock):
        ontem = timezone.localdate() - datetime.timedelta(days=1)
        self.criar_transacao(ontem)
        task_mock.delay.assert_not_called()

    def test_atualizar_transacao_nao_redispara(self, task_mock):
        amanha = timezone.localdate() + datetime.timedelta(days=1)
        transacao = self.criar_transacao(amanha)
        task_mock.delay.reset_mock()

        transacao.value = 150.0
        transacao.save()

        task_mock.delay.assert_not_called()

    def test_broker_fora_do_ar_nao_quebra_o_cadastro(self, task_mock):
        # signal é best-effort: sem RabbitMQ, a transação é criada mesmo
        # assim e o erro vai apenas para o log
        task_mock.delay.side_effect = ConnectionError('broker fora do ar')
        amanha = timezone.localdate() + datetime.timedelta(days=1)
        transacao = self.criar_transacao(amanha)

        self.assertTrue(
            Transaction.objects.filter(pk=transacao.pk).exists())
