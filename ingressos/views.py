from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.db.models.deletion import ProtectedError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from .forms import CompraForm, EventoForm
from .models import Compra, Evento, Ingresso, Mensagem
from .services import reservar, salvar_evento

admin = user_passes_test(lambda u: u.is_active and u.is_staff, login_url='login')
S = Compra.Status


def eventos(request):
    lista = Evento.objects.filter(status=Evento.Status.ATIVO, data_hora__gt=timezone.now()).order_by('data_hora')
    return render(request, 'ingressos/eventos.html', {'eventos': lista})


def comprar(request, evento_id):
    evento = get_object_or_404(Evento, pk=evento_id)
    form = CompraForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            compra = reservar(evento.pk, **form.cleaned_data)
            return redirect('acompanhar', compra_id=compra.pk)
        except ValidationError as erro:
            form.add_error(None, erro)
    return render(request, 'ingressos/comprar.html', {'evento': evento, 'form': form})


def acompanhar(request, compra_id):
    compra = get_object_or_404(Compra.objects.select_related('evento'), pk=compra_id)
    return render(request, 'ingressos/acompanhar.html', {'compra': compra})


def status_compra(request, compra_id):
    compra = get_object_or_404(Compra, pk=compra_id)
    return JsonResponse({
        'status': compra.status, 'descricao': compra.get_status_display(),
        'pagamento': compra.get_pagamento_display(), 'erro': 'Falha no processamento. Aguarde a próxima tentativa ou consulte o suporte.' if compra.erro else '',
        'ingressos': [{'codigo': str(i.codigo), 'status': i.status} for i in compra.ingressos.order_by('numero')],
    })


@admin
def painel(request):
    return render(request, 'ingressos/painel.html', {'eventos': Evento.objects.order_by('nome')})


@admin
def dados_painel(request):
    compras = Compra.objects.all()
    contagem = compras.aggregate(
        total=Count('id'), pendentes=Count('id', filter=~Q(status__in=[S.CONCLUIDO, S.PAGAMENTO_RECUSADO, S.ERRO])),
        concluidas=Count('id', filter=Q(status=S.CONCLUIDO)),
        aprovados=Count('id', filter=Q(pagamento=Compra.Pagamento.APROVADO)),
        recusados=Count('id', filter=Q(pagamento=Compra.Pagamento.RECUSADO)),
        falhas=Count('id', filter=Q(status=S.ERRO)),
    )
    contagem.update(eventos=Evento.objects.count(), ingressos=Ingresso.objects.count(),
                    mensagens=Mensagem.objects.filter(publicada_em__isnull=True).count())
    linhas = [{'id': str(c.pk), 'nome': c.nome, 'evento': c.evento.nome, 'status': c.get_status_display(),
               'url': reverse('acompanhar', args=[c.pk]), 'erro': c.erro} for c in compras.select_related('evento').order_by('-criada_em')[:200]]
    estoque = list(Evento.objects.values('id', 'disponiveis', 'total', 'status'))
    return JsonResponse({'totais': contagem, 'compras': linhas, 'estoque': estoque})


@admin
def editar_evento(request, evento_id=None):
    evento = get_object_or_404(Evento, pk=evento_id) if evento_id else None
    form = EventoForm(request.POST or None, initial=EventoForm.dados_evento(evento) if evento else None)
    if request.method == 'POST' and form.is_valid():
        try:
            salvar_evento(form.cleaned_data, evento_id)
            messages.success(request, 'Evento salvo.')
            return redirect('painel')
        except ValidationError as erro:
            form.add_error(None, erro)
    return render(request, 'ingressos/editar.html', {'form': form, 'evento': evento})


@admin
@require_POST
def excluir_evento(request, evento_id):
    try:
        with transaction.atomic():
            evento = get_object_or_404(Evento.objects.select_for_update(), pk=evento_id)
            evento.delete()
        messages.success(request, 'Evento excluído.')
    except ProtectedError:
        messages.error(request, 'O evento possui compras e não pode ser excluído. Altere seu status.')
    return redirect('painel')


@admin
@require_POST
def simular(request):
    try:
        quantidade = int(request.POST.get('quantidade', 0))
        evento_id = int(request.POST.get('evento', 0))
        if quantidade not in (10, 50, 100):
            raise ValueError
    except ValueError:
        messages.error(request, 'Selecione um evento e 10, 50 ou 100 solicitações.')
        return redirect('painel')
    get_object_or_404(Evento, pk=evento_id)
    aceitas = 0
    for numero in range(quantidade):
        try:
            reservar(evento_id, f'Cliente teste {numero + 1}', f'teste{numero + 1}@example.com', 1)
            aceitas += 1
        except ValidationError:
            pass
    messages.success(request, f'{aceitas} solicitações aceitas; {quantidade - aceitas} rejeitadas.')
    return redirect('painel')
