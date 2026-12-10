from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from celery.exceptions import Retry
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections, connections
from django.db.models.deletion import ProtectedError
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from .models import Compra, Evento, Ingresso, Mensagem, Notificacao
from .services import reservar, salvar_evento
from .tasks import emitir_ingressos, enviar_notificacao, processar_pagamento


def criar_evento(total=10):
    return Evento.objects.create(nome='Evento teste', descricao='Teste', local='Campus',
        data_hora=timezone.now() + timedelta(days=3), valor=Decimal('20.00'),
        total=total, disponiveis=total)


class CompraTests(TestCase):
    def setUp(self):
        self.evento = criar_evento()

    def comprar(self, simulacao='aprovar', quantidade=2):
        return reservar(self.evento.pk, 'Cliente', 'cliente@example.com', quantidade, simulacao)

    def test_reserva_e_publicacao_pendente(self):
        compra = self.comprar()
        self.evento.refresh_from_db()
        self.assertEqual(self.evento.disponiveis, 8)
        self.assertEqual(compra.valor_total, Decimal('40.00'))
        self.assertEqual(compra.status, Compra.Status.AGUARDANDO_PAGAMENTO)
        self.assertTrue(Mensagem.objects.filter(compra=compra, fila='pagamentos', publicada_em__isnull=True).exists())

    def test_estoque_insuficiente(self):
        with self.assertRaises(ValidationError):
            self.comprar(quantidade=11)
        self.evento.refresh_from_db()
        self.assertEqual(self.evento.disponiveis, 10)
        self.assertEqual(Compra.objects.count(), 0)

    @patch('ingressos.tasks.time.sleep')
    def test_fluxo_e_reprocessamento(self, pausa):
        compra = self.comprar()
        cid = str(compra.pk)
        emitir_ingressos.run(cid)
        self.assertEqual(Ingresso.objects.count(), 0)
        processar_pagamento.run(cid)
        processar_pagamento.run(cid)
        compra.refresh_from_db()
        self.assertEqual(compra.status, Compra.Status.PAGAMENTO_APROVADO)
        emitir_ingressos.run(cid)
        emitir_ingressos.run(cid)
        compra.refresh_from_db()
        self.assertEqual(compra.status, Compra.Status.AGUARDANDO_NOTIFICACAO)
        enviar_notificacao.run(cid)
        enviar_notificacao.run(cid)
        compra.refresh_from_db()
        self.assertEqual(compra.status, Compra.Status.CONCLUIDO)
        self.assertEqual(compra.ingressos.count(), 2)
        self.assertEqual(Notificacao.objects.count(), 1)
        self.assertEqual(Mensagem.objects.filter(compra=compra).count(), 3)
        self.assertEqual(pausa.call_count, 3)

    @patch('ingressos.tasks.time.sleep')
    def test_recusa_libera_uma_vez(self, pausa):
        compra = self.comprar('recusar')
        for _ in range(2):
            processar_pagamento.run(str(compra.pk))
        self.evento.refresh_from_db()
        compra.refresh_from_db()
        self.assertEqual(self.evento.disponiveis, 10)
        self.assertEqual(compra.status, Compra.Status.PAGAMENTO_RECUSADO)
        self.assertTrue(compra.reserva_liberada)
        self.assertFalse(Mensagem.objects.filter(compra=compra, fila='ingressos').exists())
        self.assertEqual(pausa.call_count, 1)

    @patch('ingressos.tasks.time.sleep')
    def test_falha_temporaria(self, pausa):
        compra = self.comprar('falhar')
        with patch.object(processar_pagamento, 'retry', side_effect=Retry()) as retry:
            with self.assertRaises(Retry):
                processar_pagamento.run(str(compra.pk))
            retry.assert_called_once()
            self.assertEqual(retry.call_args.kwargs['countdown'], 5)
        compra.refresh_from_db()
        self.assertEqual(compra.falhas_simuladas, 1)
        self.assertTrue(compra.erro)
        processar_pagamento.run(str(compra.pk))
        compra.refresh_from_db()
        self.assertEqual(compra.pagamento, Compra.Pagamento.APROVADO)
        self.assertEqual(compra.erro, '')

    @patch('ingressos.tasks.time.sleep', side_effect=RuntimeError('Falha definitiva'))
    def test_limite_de_tentativas(self, pausa):
        compra = self.comprar()
        processar_pagamento.push_request(retries=3)
        try:
            processar_pagamento.run(str(compra.pk))
        finally:
            processar_pagamento.pop_request()
        compra.refresh_from_db()
        self.evento.refresh_from_db()
        self.assertEqual(compra.status, Compra.Status.ERRO)
        self.assertEqual(self.evento.disponiveis, 10)

    def test_edicao_e_exclusao(self):
        self.comprar(quantidade=4)
        dados = {campo: getattr(self.evento, campo) for campo in ('nome', 'descricao', 'local', 'data_hora', 'valor', 'total', 'status')}
        dados['total'] = 3
        with self.assertRaises(ValidationError):
            salvar_evento(dados, self.evento.pk)
        dados['total'] = 12
        evento = salvar_evento(dados, self.evento.pk)
        self.assertEqual(evento.disponiveis, 8)
        with self.assertRaises(ProtectedError):
            evento.delete()

    def test_compra_http_nao_executa_worker(self):
        resposta = self.client.post(reverse('comprar', args=[self.evento.pk]), {
            'nome': 'Cliente', 'email': 'cliente@example.com', 'quantidade': 1, 'simulacao': 'aprovar',
        })
        self.assertEqual(resposta.status_code, 302)
        compra = Compra.objects.get()
        self.assertEqual(compra.status, Compra.Status.AGUARDANDO_PAGAMENTO)
        self.assertEqual(Ingresso.objects.count(), 0)
        dados = self.client.get(reverse('status_compra', args=[compra.pk])).json()
        self.assertEqual(dados['status'], Compra.Status.AGUARDANDO_PAGAMENTO)

    def test_painel_requer_login(self):
        self.assertEqual(self.client.get(reverse('painel')).status_code, 302)
        user = get_user_model().objects.create_user('teste', password='senha-local', is_staff=True)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('painel')).status_code, 200)
        self.assertEqual(self.client.get(reverse('dados_painel')).json()['totais']['eventos'], 1)


class ConcorrenciaTests(TransactionTestCase):
    def test_ultimos_ingressos(self):
        evento = criar_evento(total=3)
        barreira = Barrier(2)

        def pedido(numero):
            close_old_connections()
            try:
                barreira.wait(timeout=10)
                reservar(evento.pk, f'Cliente {numero}', f'c{numero}@example.com', 2)
                return True
            except ValidationError:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            resultados = list(pool.map(pedido, (1, 2)))
        self.assertEqual(sorted(resultados), [False, True])
        evento.refresh_from_db()
        self.assertEqual(evento.disponiveis, 1)
        self.assertEqual(Compra.objects.count(), 1)
