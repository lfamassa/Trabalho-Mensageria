from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from config.celery import app
from ingressos.management.commands.publicar import TAREFAS
from ingressos.models import Compra


class Command(BaseCommand):
    help = 'Reenvia uma tarefa para demonstrar idempotência.'

    def add_arguments(self, parser):
        parser.add_argument('compra')
        parser.add_argument('fila', choices=TAREFAS)

    def handle(self, *args, **options):
        try:
            compra = Compra.objects.get(pk=options['compra'])
        except (Compra.DoesNotExist, ValidationError):
            raise CommandError('Compra não encontrada.')
        fila = options['fila']
        app.send_task(TAREFAS[fila], args=[str(compra.pk)], queue=fila)
        self.stdout.write(f'Tarefa reenviada: {fila} / {compra.pk}')
