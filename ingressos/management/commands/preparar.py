from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone
from ingressos.models import Evento


class Command(BaseCommand):
    help = 'Cria dados iniciais para a apresentação.'

    def handle(self, *args, **options):
        User = get_user_model()
        if not User.objects.filter(username='admin').exists():
            User.objects.create_superuser('admin', 'admin@example.com', 'admin12345')
        Evento.objects.get_or_create(nome='Festival Universitário', defaults={
            'descricao': 'Evento de demonstração do sistema de ingressos.',
            'local': 'Campus universitário', 'data_hora': timezone.now() + timedelta(days=30),
            'valor': Decimal('35.00'), 'total': 500, 'disponiveis': 500,
        })
        self.stdout.write('Dados de demonstração preparados.')
