from django import forms
from .models import Compra, Evento


class CompraForm(forms.Form):
    nome = forms.CharField(label='Nome completo', max_length=150)
    email = forms.EmailField(label='E-mail')
    quantidade = forms.IntegerField(min_value=1, max_value=100)
    simulacao = forms.ChoiceField(label='Pagamento simulado', choices=Compra.Simulacao.choices)


class EventoForm(forms.Form):
    nome = forms.CharField(max_length=150)
    descricao = forms.CharField(label='Descrição', widget=forms.Textarea(attrs={'rows': 3}))
    local = forms.CharField(max_length=150)
    data_hora = forms.DateTimeField(label='Data e horário', widget=forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type': 'datetime-local'}), input_formats=['%Y-%m-%dT%H:%M'])
    valor = forms.DecimalField(label='Valor unitário (R$)', min_value=0, max_digits=10, decimal_places=2)
    total = forms.IntegerField(label='Total de ingressos', min_value=1, max_value=1000000)
    status = forms.ChoiceField(choices=Evento.Status.choices)

    @classmethod
    def dados_evento(cls, evento):
        return {campo: getattr(evento, campo) for campo in cls.base_fields}
