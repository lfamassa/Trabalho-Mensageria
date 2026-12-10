import uuid
from django.db import models
from django.db.models import F, Q


class Evento(models.Model):
    class Status(models.TextChoices):
        ATIVO = 'ATIVO', 'Ativo'
        INATIVO = 'INATIVO', 'Inativo'
        CANCELADO = 'CANCELADO', 'Cancelado'

    nome = models.CharField(max_length=150)
    descricao = models.TextField()
    local = models.CharField(max_length=150)
    data_hora = models.DateTimeField()
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.PositiveIntegerField()
    disponiveis = models.PositiveIntegerField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ATIVO)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(disponiveis__lte=F('total')), name='estoque_ate_total'),
            models.CheckConstraint(condition=Q(valor__gte=0), name='valor_nao_negativo'),
        ]

    def __str__(self):
        return self.nome


class Compra(models.Model):
    class Status(models.TextChoices):
        AGUARDANDO_PAGAMENTO = 'AGUARDANDO_PAGAMENTO', 'Aguardando pagamento'
        PROCESSANDO_PAGAMENTO = 'PROCESSANDO_PAGAMENTO', 'Processando pagamento'
        PAGAMENTO_APROVADO = 'PAGAMENTO_APROVADO', 'Pagamento aprovado'
        PAGAMENTO_RECUSADO = 'PAGAMENTO_RECUSADO', 'Pagamento recusado'
        EMITINDO_INGRESSOS = 'EMITINDO_INGRESSOS', 'Emitindo ingressos'
        AGUARDANDO_NOTIFICACAO = 'AGUARDANDO_NOTIFICACAO', 'Aguardando notificação'
        CONCLUIDO = 'CONCLUIDO', 'Concluído'
        ERRO = 'ERRO', 'Erro'

    class Pagamento(models.TextChoices):
        PENDENTE = 'PENDENTE', 'Pendente'
        APROVADO = 'APROVADO', 'Aprovado'
        RECUSADO = 'RECUSADO', 'Recusado'

    class Simulacao(models.TextChoices):
        APROVAR = 'aprovar', 'Aprovar'
        RECUSAR = 'recusar', 'Recusar'
        FALHAR = 'falhar', 'Falha temporária no pagamento'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    evento = models.ForeignKey(Evento, on_delete=models.PROTECT)
    nome = models.CharField(max_length=150)
    email = models.EmailField()
    quantidade = models.PositiveIntegerField()
    valor_total = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.AGUARDANDO_PAGAMENTO)
    pagamento = models.CharField(max_length=10, choices=Pagamento.choices, default=Pagamento.PENDENTE)
    simulacao = models.CharField(max_length=10, choices=Simulacao.choices, default=Simulacao.APROVAR)
    reserva_liberada = models.BooleanField(default=False)
    falhas_simuladas = models.PositiveIntegerField(default=0)
    erro = models.TextField(blank=True)
    criada_em = models.DateTimeField(auto_now_add=True)
    atualizada_em = models.DateTimeField(auto_now=True)
    finalizada_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantidade__gt=0), name='compra_quantidade_positiva')]


class Ingresso(models.Model):
    compra = models.ForeignKey(Compra, on_delete=models.PROTECT, related_name='ingressos')
    evento = models.ForeignKey(Evento, on_delete=models.PROTECT)
    nome_cliente = models.CharField(max_length=150)
    numero = models.PositiveIntegerField()
    codigo = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    emitido_em = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=12, default='EMITIDO')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['compra', 'numero'], name='ingresso_compra_numero_unico')]


class Notificacao(models.Model):
    compra = models.OneToOneField(Compra, on_delete=models.PROTECT, related_name='notificacao')
    destinatario = models.EmailField()
    mensagem = models.TextField()
    enviada_em = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=12, default='ENVIADA')


class Mensagem(models.Model):
    compra = models.ForeignKey(Compra, on_delete=models.PROTECT)
    fila = models.CharField(max_length=20)
    criada_em = models.DateTimeField(auto_now_add=True)
    publicada_em = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['compra', 'fila'], name='uma_mensagem_por_etapa')]
