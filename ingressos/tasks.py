import logging
import time

from celery import shared_task
from django.db import transaction
from django.utils import timezone
from .models import Compra, Ingresso, Notificacao
from .services import enfileirar, liberar_reserva

logger = logging.getLogger(__name__)
S = Compra.Status
P = Compra.Pagamento


def iniciar(compra_id, permitidos, status):
    with transaction.atomic():
        compra = Compra.objects.select_for_update().get(pk=compra_id)
        if compra.status not in permitidos:
            return False
        if compra.status != status:
            compra.status = status
            compra.save(update_fields=['status', 'atualizada_em'])
        return True


def tratar_erro(task, compra_id, erro, permitidos):
    logger.exception('Falha na compra %s, tentativa %s', compra_id, task.request.retries + 1)
    with transaction.atomic():
        compra = Compra.objects.select_for_update().get(pk=compra_id)
        if compra.status not in permitidos:
            return
        compra.erro = str(erro)
        if task.request.retries >= task.max_retries:
            if compra.pagamento != P.APROVADO:
                liberar_reserva(compra)
            compra.status = S.ERRO
            compra.finalizada_em = timezone.now()
        compra.save()
    if task.request.retries < task.max_retries:
        raise task.retry(exc=erro, countdown=5)


@shared_task(bind=True, max_retries=3)
def processar_pagamento(self, compra_id):
    permitidos = (S.AGUARDANDO_PAGAMENTO, S.PROCESSANDO_PAGAMENTO)
    try:
        if not iniciar(compra_id, permitidos, S.PROCESSANDO_PAGAMENTO):
            return
        with transaction.atomic():
            compra = Compra.objects.select_for_update().get(pk=compra_id)
            if compra.status != S.PROCESSANDO_PAGAMENTO or compra.pagamento != P.PENDENTE:
                return
            if compra.simulacao == Compra.Simulacao.FALHAR and compra.falhas_simuladas == 0:
                compra.falhas_simuladas += 1
                compra.save(update_fields=['falhas_simuladas'])
                falhou = True
            else:
                falhou = False
                time.sleep(6)
                if compra.simulacao == Compra.Simulacao.RECUSAR:
                    compra.pagamento = P.RECUSADO
                    compra.status = S.PAGAMENTO_RECUSADO
                    compra.finalizada_em = timezone.now()
                    liberar_reserva(compra)
                else:
                    compra.pagamento = P.APROVADO
                    compra.status = S.PAGAMENTO_APROVADO
                    enfileirar(compra, 'ingressos')
                compra.erro = ''
                compra.save()
        if falhou:
            raise RuntimeError('Falha temporária simulada no pagamento.')
    except Exception as erro:
        tratar_erro(self, compra_id, erro, permitidos)


@shared_task(bind=True, max_retries=3)
def emitir_ingressos(self, compra_id):
    permitidos = (S.PAGAMENTO_APROVADO, S.EMITINDO_INGRESSOS)
    try:
        if not iniciar(compra_id, permitidos, S.EMITINDO_INGRESSOS):
            return
        with transaction.atomic():
            compra = Compra.objects.select_for_update().get(pk=compra_id)
            if compra.status != S.EMITINDO_INGRESSOS or compra.pagamento != P.APROVADO:
                return
            time.sleep(4)
            for numero in range(1, compra.quantidade + 1):
                Ingresso.objects.get_or_create(compra=compra, numero=numero, defaults={
                    'evento_id': compra.evento_id, 'nome_cliente': compra.nome,
                })
            compra.status = S.AGUARDANDO_NOTIFICACAO
            compra.erro = ''
            compra.save()
            enfileirar(compra, 'notificacoes')
    except Exception as erro:
        tratar_erro(self, compra_id, erro, permitidos)


@shared_task(bind=True, max_retries=3)
def enviar_notificacao(self, compra_id):
    permitidos = (S.AGUARDANDO_NOTIFICACAO,)
    try:
        with transaction.atomic():
            compra = Compra.objects.select_for_update().get(pk=compra_id)
            if compra.status != S.AGUARDANDO_NOTIFICACAO:
                return
            time.sleep(1)
            Notificacao.objects.get_or_create(compra=compra, defaults={
                'destinatario': compra.email,
                'mensagem': f'Compra confirmada. Você recebeu {compra.quantidade} ingresso(s).',
            })
            compra.status = S.CONCLUIDO
            compra.erro = ''
            compra.finalizada_em = timezone.now()
            compra.save()
    except Exception as erro:
        tratar_erro(self, compra_id, erro, permitidos)
