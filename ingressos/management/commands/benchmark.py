import base64
import json
import time
from datetime import timedelta
from decimal import Decimal
from urllib.request import Request, urlopen

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from ingressos.models import Compra, Evento, Mensagem
from ingressos.services import reservar

FILAS = ('pagamentos', 'ingressos', 'notificacoes')
TERMINAIS = (Compra.Status.CONCLUIDO, Compra.Status.PAGAMENTO_RECUSADO, Compra.Status.ERRO)


def consultar_filas():
    dados = {}
    token = base64.b64encode(b'ingressos:ingressos_local').decode()
    for fila in FILAS:
        req = Request(f'http://rabbitmq:15672/api/queues/%2F/{fila}',
                      headers={'Authorization': f'Basic {token}'})
        with urlopen(req, timeout=5) as resposta:
            estado = json.load(resposta)
        dados[fila] = {
            'ready': estado.get('messages_ready', 0),
            'unacked': estado.get('messages_unacknowledged', 0),
            'consumers': estado.get('consumers', 0),
        }
    return dados


class Command(BaseCommand):
    help = 'Mede um lote de compras com o RabbitMQ e os workers ativos.'

    def add_arguments(self, parser):
        parser.add_argument('--quantidade', type=int, choices=(10, 50, 100), default=10)
        parser.add_argument('--workers', type=int, choices=(1, 2, 3), required=True)
        parser.add_argument('--timeout', type=int, default=1800)

    def handle(self, *args, **options):
        n = options['quantidade']
        esperado = options['workers']
        try:
            filas = consultar_filas()
        except Exception as erro:
            raise CommandError(f'Não foi possível consultar o RabbitMQ: {erro}')
        if filas['pagamentos']['consumers'] != esperado or any(filas[f]['consumers'] != 1 for f in FILAS[1:]):
            raise CommandError(f'Consumidores inesperados: {filas}. Ajuste a escala antes de testar.')
        if (any(f['ready'] or f['unacked'] for f in filas.values())
                or Mensagem.objects.filter(publicada_em__isnull=True).exists()
                or Compra.objects.exclude(status__in=TERMINAIS).exists()):
            raise CommandError('Ainda há compras ou mensagens pendentes. Aguarde as filas esvaziarem.')

        evento = Evento.objects.create(nome=f'Teste {n} compras / {esperado} workers / {timezone.now():%H:%M:%S}',
            descricao='Lote de escalabilidade', local='Campus', data_hora=timezone.now() + timedelta(days=30),
            valor=Decimal('10.00'), total=n, disponiveis=n)
        inicio = time.monotonic()
        for i in range(n):
            reservar(evento.pk, f'Teste {i+1}', f'teste{i+1}@example.com', 1)
        tempo_reservas = time.monotonic() - inicio
        pico_ready = dict.fromkeys(FILAS, 0)
        pico_unacked = dict.fromkeys(FILAS, 0)
        tempo_pagamentos = None
        compras = Compra.objects.filter(evento=evento)
        while True:
            agora = time.monotonic() - inicio
            aprovadas = compras.filter(pagamento=Compra.Pagamento.APROVADO).count()
            finalizadas = compras.filter(status__in=TERMINAIS).count()
            if aprovadas == n and tempo_pagamentos is None:
                tempo_pagamentos = agora
            try:
                filas = consultar_filas()
                for fila in FILAS:
                    pico_ready[fila] = max(pico_ready[fila], filas[fila]['ready'])
                    pico_unacked[fila] = max(pico_unacked[fila], filas[fila]['unacked'])
            except Exception as erro:
                raise CommandError(f'Falha na coleta das filas: {erro}')
            if finalizadas == n:
                concluidas = compras.filter(status=Compra.Status.CONCLUIDO).count()
                if concluidas != n or aprovadas != n:
                    raise CommandError(f'Lote incompleto: {concluidas}/{n} compras concluídas.')
                break
            if agora > options['timeout']:
                raise CommandError(f'Tempo limite atingido: {finalizadas}/{n} finalizadas.')
            self.stderr.write(f'{agora:.1f}s | pagamentos {aprovadas}/{n} | concluídas {finalizadas}/{n}')
            time.sleep(1)
        self.stdout.write(json.dumps({
            'evento': evento.pk, 'solicitacoes': n, 'workers_pagamento': esperado,
            'concorrencia_por_worker': 1, 'tempo_pagamento_simulado_s': 6,
            'tempo_emissao_simulado_s': 4, 'tempo_notificacao_simulado_s': 1,
            'tempo_reservas_s': round(tempo_reservas, 2),
            'tempo_pagamentos_s': round(tempo_pagamentos, 2),
            'tempo_total_s': round(agora, 2), 'concluidas': concluidas,
            'pico_ready_observado': pico_ready, 'pico_unacked_observado': pico_unacked,
        }, ensure_ascii=False))
