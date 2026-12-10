import uuid
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(name='Evento', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('nome', models.CharField(max_length=150)), ('descricao', models.TextField()),
            ('local', models.CharField(max_length=150)), ('data_hora', models.DateTimeField()),
            ('valor', models.DecimalField(decimal_places=2, max_digits=10)),
            ('total', models.PositiveIntegerField()), ('disponiveis', models.PositiveIntegerField()),
            ('status', models.CharField(choices=[('ATIVO','Ativo'),('INATIVO','Inativo'),('CANCELADO','Cancelado')], default='ATIVO', max_length=12)),
        ], options={'constraints': [models.CheckConstraint(condition=models.Q(disponiveis__lte=models.F('total')), name='estoque_ate_total'), models.CheckConstraint(condition=models.Q(valor__gte=0), name='valor_nao_negativo')]}),
        migrations.CreateModel(name='Compra', fields=[
            ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ('nome', models.CharField(max_length=150)), ('email', models.EmailField(max_length=254)),
            ('quantidade', models.PositiveIntegerField()), ('valor_total', models.DecimalField(decimal_places=2, max_digits=14)),
            ('status', models.CharField(choices=[('AGUARDANDO_PAGAMENTO','Aguardando pagamento'),('PROCESSANDO_PAGAMENTO','Processando pagamento'),('PAGAMENTO_APROVADO','Pagamento aprovado'),('PAGAMENTO_RECUSADO','Pagamento recusado'),('EMITINDO_INGRESSOS','Emitindo ingressos'),('AGUARDANDO_NOTIFICACAO','Aguardando notificação'),('CONCLUIDO','Concluído'),('ERRO','Erro')], default='AGUARDANDO_PAGAMENTO', max_length=30)),
            ('pagamento', models.CharField(choices=[('PENDENTE','Pendente'),('APROVADO','Aprovado'),('RECUSADO','Recusado')], default='PENDENTE', max_length=10)),
            ('simulacao', models.CharField(choices=[('aprovar','Aprovar'),('recusar','Recusar'),('falhar','Falha temporária no pagamento')], default='aprovar', max_length=10)),
            ('reserva_liberada', models.BooleanField(default=False)), ('falhas_simuladas', models.PositiveIntegerField(default=0)),
            ('erro', models.TextField(blank=True)), ('criada_em', models.DateTimeField(auto_now_add=True)),
            ('atualizada_em', models.DateTimeField(auto_now=True)), ('finalizada_em', models.DateTimeField(blank=True, null=True)),
            ('evento', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='ingressos.evento')),
        ], options={'constraints': [models.CheckConstraint(condition=models.Q(quantidade__gt=0), name='compra_quantidade_positiva')]}),
        migrations.CreateModel(name='Ingresso', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('nome_cliente', models.CharField(max_length=150)), ('numero', models.PositiveIntegerField()),
            ('codigo', models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
            ('emitido_em', models.DateTimeField(auto_now_add=True)), ('status', models.CharField(default='EMITIDO', max_length=12)),
            ('compra', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='ingressos', to='ingressos.compra')),
            ('evento', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='ingressos.evento')),
        ], options={'constraints': [models.UniqueConstraint(fields=('compra','numero'), name='ingresso_compra_numero_unico')]}),
        migrations.CreateModel(name='Notificacao', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('destinatario', models.EmailField(max_length=254)), ('mensagem', models.TextField()),
            ('enviada_em', models.DateTimeField(auto_now_add=True)), ('status', models.CharField(default='ENVIADA', max_length=12)),
            ('compra', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='notificacao', to='ingressos.compra')),
        ]),
        migrations.CreateModel(name='Mensagem', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('fila', models.CharField(max_length=20)), ('criada_em', models.DateTimeField(auto_now_add=True)),
            ('publicada_em', models.DateTimeField(blank=True, db_index=True, null=True)),
            ('compra', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='ingressos.compra')),
        ], options={'constraints': [models.UniqueConstraint(fields=('compra','fila'), name='uma_mensagem_por_etapa')]}),
    ]
