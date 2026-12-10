import time
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from ingressos.models import Compra, Evento, Mensagem, Notificacao
from ingressos.services import reservar


class Command(BaseCommand):
    help = 'Verifica o fluxo real de três compras, usando broker e workers.'

    def add_arguments(self, parser):
        parser.add_argument('--timeout', type=int, default=120)

    def handle(self, *args, **options):
        evento = Evento.objects.create(
            nome=f'Verificação {timezone.now():%H:%M:%S}',
            descricao='Teste de integração', local='Campus',
            data_hora=timezone.now() + timedelta(days=30),
            valor=Decimal('20.00'), total=10, disponiveis=10,
        )
        inicio = time.monotonic()
        compras = [
            reservar(evento.pk, 'Teste aprovação', 'aprovado@example.com', 2, 'aprovar'),
            reservar(evento.pk, 'Teste recusa', 'recusado@example.com', 2, 'recusar'),
            reservar(evento.pk, 'Teste retry', 'retry@example.com', 1, 'falhar'),
        ]
        self.stdout.write(f'Reservas registradas em {time.monotonic() - inicio:.2f}s.')
        esperados = [Compra.Status.CONCLUIDO, Compra.Status.PAGAMENTO_RECUSADO, Compra.Status.CONCLUIDO]
        anteriores = None
        while True:
            for compra in compras:
                compra.refresh_from_db()
            estados = [compra.status for compra in compras]
            if estados != anteriores:
                self.stdout.write(' | '.join(estados))
                anteriores = estados
            if estados == esperados:
                break
            if Compra.Status.ERRO in estados or time.monotonic() - inicio > options['timeout']:
                raise CommandError(f'Fluxo não concluído: {estados}. Confira os logs dos workers.')
            time.sleep(1)

        evento.refresh_from_db()
        quantidades = [c.ingressos.count() for c in compras]
        if (evento.disponiveis != 7 or quantidades != [2, 0, 1]
                or compras[2].falhas_simuladas != 1
                or Notificacao.objects.filter(compra__in=compras).count() != 2
                or Mensagem.objects.filter(compra__in=compras, publicada_em__isnull=True).exists()):
            raise CommandError('Os dados finais não correspondem ao resultado esperado.')
        self.stdout.write(self.style.SUCCESS(
            f'Fluxo verificado em {time.monotonic() - inicio:.1f}s: estoque 7/10, 3 ingressos, 2 notificações.'
        ))
