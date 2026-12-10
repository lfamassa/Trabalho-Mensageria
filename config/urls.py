from django.contrib.auth import views as auth_views
from django.urls import path
from ingressos import views

urlpatterns = [
    path('', views.eventos, name='eventos'),
    path('comprar/<int:evento_id>/', views.comprar, name='comprar'),
    path('compra/<uuid:compra_id>/', views.acompanhar, name='acompanhar'),
    path('api/compra/<uuid:compra_id>/', views.status_compra, name='status_compra'),
    path('painel/', views.painel, name='painel'),
    path('api/painel/', views.dados_painel, name='dados_painel'),
    path('painel/evento/novo/', views.editar_evento, name='novo_evento'),
    path('painel/evento/<int:evento_id>/', views.editar_evento, name='editar_evento'),
    path('painel/evento/<int:evento_id>/excluir/', views.excluir_evento, name='excluir_evento'),
    path('painel/simular/', views.simular, name='simular'),
    path('entrar/', auth_views.LoginView.as_view(), name='login'),
    path('sair/', auth_views.LogoutView.as_view(), name='logout'),
]
