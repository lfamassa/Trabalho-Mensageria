import logging
import time
from django.core.management.base import BaseCommand
from django.db import transaction, close_old_connections
from django.utils import timezone
from config.celery import app
from ingressos.models import Mensagem

logger = logging.getLogger(__name__)
TAREFAS = {
    'pagamentos': 'ingressos.tasks.processar_pagamento',
    'ingressos': 'ingressos.tasks.emitir_ingressos',
    'notificacoes': 'ingressos.tasks.enviar_notificacao',
}


class Command(BaseCommand):
    help = 'Publica no RabbitMQ as mensagens registradas no banco.'

    def handle(self, *args, **options):
        self.stdout.write('Publicador iniciado.')
        while True:
            close_old_connections()
            try:
                with transaction.atomic():
                    mensagem = Mensagem.objects.select_for_update(skip_locked=True).filter(
                        publicada_em__isnull=True,
                    ).order_by('id').first()
                    if mensagem:
                        app.send_task(TAREFAS[mensagem.fila], args=[str(mensagem.compra_id)],
                                      queue=mensagem.fila, retry=False)
                        mensagem.publicada_em = timezone.now()
                        mensagem.save(update_fields=['publicada_em'])
                        logger.warning('Publicada %s: %s', mensagem.fila, mensagem.compra_id)
                if not mensagem:
                    time.sleep(0.5)
            except Exception:
                logger.exception('Publicação falhou; nova tentativa em 3 segundos.')
                time.sleep(3)
