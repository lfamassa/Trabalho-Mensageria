from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from .models import Compra, Evento, Mensagem


def enfileirar(compra, fila):
    Mensagem.objects.get_or_create(compra=compra, fila=fila)


@transaction.atomic
def reservar(evento_id, nome, email, quantidade, simulacao='aprovar'):
    if not isinstance(quantidade, int) or quantidade < 1:
        raise ValidationError('Informe uma quantidade positiva.')
    try:
        evento = Evento.objects.select_for_update().get(pk=evento_id)
    except Evento.DoesNotExist:
        raise ValidationError('Evento não encontrado.')
    if evento.status != Evento.Status.ATIVO or evento.data_hora <= timezone.now():
        raise ValidationError('Evento indisponível para compras.')
    if quantidade > evento.disponiveis:
        raise ValidationError('Não há ingressos suficientes.')
    if simulacao not in Compra.Simulacao.values:
        raise ValidationError('Simulação inválida.')
    evento.disponiveis -= quantidade
    evento.save(update_fields=['disponiveis'])
    compra = Compra.objects.create(
        evento=evento, nome=nome, email=email, quantidade=quantidade,
        valor_total=evento.valor * quantidade, simulacao=simulacao,
    )
    enfileirar(compra, 'pagamentos')
    return compra


def liberar_reserva(compra):
    if not compra.reserva_liberada:
        evento = Evento.objects.select_for_update().get(pk=compra.evento_id)
        evento.disponiveis += compra.quantidade
        evento.save(update_fields=['disponiveis'])
        compra.reserva_liberada = True


@transaction.atomic
def salvar_evento(dados, evento_id=None):
    if evento_id is None:
        return Evento.objects.create(**dados, disponiveis=dados['total'])
    evento = Evento.objects.select_for_update().get(pk=evento_id)
    reservados = evento.total - evento.disponiveis
    if dados['total'] < reservados:
        raise ValidationError('O total não pode ser menor que as reservas existentes.')
    for campo, valor in dados.items():
        setattr(evento, campo, valor)
    evento.disponiveis = evento.total - reservados
    evento.save()
    return evento
