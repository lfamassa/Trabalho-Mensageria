async function consultar(url) {
    const resposta = await fetch(url, {cache: 'no-store'});
    if (!resposta.ok) throw new Error('Falha ao consultar o servidor');
    return resposta.json();
}

function acompanhar(url) {
    const niveis = {AGUARDANDO_PAGAMENTO: 1, PROCESSANDO_PAGAMENTO: 2,
        PAGAMENTO_APROVADO: 2, EMITINDO_INGRESSOS: 3, AGUARDANDO_NOTIFICACAO: 4,
        CONCLUIDO: 4, PAGAMENTO_RECUSADO: 1, ERRO: 1};
    async function atualizar() {
        try {
            const dados = await consultar(url);
            document.querySelector('#status').textContent = dados.descricao;
            document.querySelector('#erro').textContent = dados.erro;
            document.querySelectorAll('#etapas span').forEach((el, i) => {
                el.classList.toggle('ativa', i < niveis[dados.status]);
            });
            const lista = document.querySelector('#lista-ingressos');
            lista.replaceChildren();
            if (!dados.ingressos.length) {
                const li = document.createElement('li');
                li.textContent = 'Nenhum ingresso emitido.';
                lista.append(li);
            }
            dados.ingressos.forEach(ingresso => {
                const li = document.createElement('li');
                li.textContent = ingresso.codigo + ' · ' + ingresso.status;
                lista.append(li);
            });
        } catch (erro) { console.warn(erro); }
        setTimeout(atualizar, 1000);
    }
    atualizar();
}

function painel(url) {
    const rotulos = {eventos: 'Eventos', total: 'Compras', pendentes: 'Pendentes',
        concluidas: 'Concluídas', aprovados: 'Pagamentos aprovados', recusados: 'Pagamentos recusados',
        ingressos: 'Ingressos emitidos', falhas: 'Compras com falha', mensagens: 'A publicar'};
    async function atualizar() {
        try {
            const dados = await consultar(url);
            const indicadores = document.querySelector('#indicadores');
            indicadores.replaceChildren();
            Object.entries(rotulos).forEach(([chave, rotulo]) => {
                const card = document.createElement('article');
                const nome = document.createElement('span');
                const valor = document.createElement('strong');
                nome.textContent = rotulo;
                valor.textContent = dados.totais[chave];
                card.append(nome, valor);
                indicadores.append(card);
            });
            dados.estoque.forEach(evento => {
                const celula = document.querySelector('#estoque-' + evento.id);
                if (celula) celula.textContent = evento.disponiveis;
            });
            const tabela = document.querySelector('#compras');
            tabela.replaceChildren();
            dados.compras.forEach(compra => {
                const tr = document.createElement('tr');
                const td = document.createElement('td');
                const link = document.createElement('a');
                link.href = compra.url;
                link.textContent = compra.nome;
                td.append(link);
                tr.append(td);
                [compra.evento, compra.status, compra.erro].forEach(texto => {
                    const celula = document.createElement('td');
                    celula.textContent = texto;
                    tr.append(celula);
                });
                tabela.append(tr);
            });
        } catch (erro) { console.warn(erro); }
        setTimeout(atualizar, 2000);
    }
    atualizar();
}
