/* Histórico de preços: tabela filtrável + gráficos. */
(function () {
  'use strict';
  const { api, toast, esc, reais, dataHora, variacao, ORIGENS, icone } = App;
  const $ = (id) => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  const estado = { pagina: 1, q: '', inicio: '', fim: '', tipo: '', codigo: params.get('codigo') || '' };

  function filtrosQS(extra = {}) {
    const qs = new URLSearchParams();
    ['q', 'inicio', 'fim', 'tipo', 'codigo'].forEach((k) => { if (estado[k]) qs.set(k, estado[k]); });
    Object.entries(extra).forEach(([k, v]) => qs.set(k, v));
    return qs.toString();
  }

  async function carregarTabela() {
    const tbody = $('tabela-historico').querySelector('tbody');
    try {
      const d = await api('/api/historico?' + filtrosQS({ pagina: estado.pagina, por_pagina: 30 }));
      tbody.innerHTML = d.itens.length ? d.itens.map((h) => `<tr>
          <td>${esc(dataHora(h.criado_em))}</td>
          <td>${h.produto_id ? esc(h.nome_produto) : `${esc(h.nome_produto)} <span class="selo" title="Produto excluído do cadastro">excluído</span>`}</td>
          <td class="codigo">${esc(h.codigo_barras)}</td>
          <td class="num">${esc(reais(h.preco_anterior_centavos))}</td>
          <td class="num preco">${esc(reais(h.preco_novo_centavos))}</td>
          <td class="num">${h.diferenca_centavos === null ? '–' : esc(reais(h.diferenca_centavos))}</td>
          <td class="num">${variacao(h, true)}</td>
          <td>${esc(ORIGENS[h.origem] || h.origem)}</td>
          <td>${esc(h.usuario || '–')}</td>
          <td class="acoes">${estado.codigo ? '' : `<button class="btn-icone" data-codigo="${esc(h.codigo_barras)}" title="Ver evolução deste produto" aria-label="Ver evolução">${icone('grafico')}</button>`}</td>
        </tr>`).join('')
        : '<tr><td colspan="10" class="vazio">Nenhum registro encontrado com esses filtros.</td></tr>';
      App.paginacao($('paginacao'), d, (p) => { estado.pagina = p; carregarTabela(); });
    } catch (e) { toast(e.message, 'erro'); }
  }

  async function carregarGraficos() {
    if (estado.codigo) {
      const d = await api('/api/historico/produto/' + encodeURIComponent(estado.codigo));
      const ultimo = d.itens[d.itens.length - 1];
      $('aviso-produto').hidden = false;
      $('graficos-gerais').hidden = true;
      $('ap-nome').textContent = ultimo ? ultimo.nome_produto : 'Sem registros';
      $('ap-codigo').textContent = `Código ${estado.codigo} · ${d.itens.length} registro(s)`;
      Graficos.evolucao('grafico-produto', d.itens);
      return;
    }
    $('aviso-produto').hidden = true;
    $('graficos-gerais').hidden = false;
    const qs = new URLSearchParams();
    ['q', 'inicio', 'fim'].forEach((k) => { if (estado[k]) qs.set(k, estado[k]); });
    const s = await api('/api/historico/estatisticas?' + qs);
    Graficos.tipos('grafico-tipos', s.aumentos, s.reducoes);
    Graficos.maiores('grafico-maiores', s.maiores_alteracoes, (item) => verProduto(item.codigo_barras));
  }

  function atualizarExportar() {
    $('btn-exportar').href = '/api/historico/exportar.csv?' + filtrosQS();
  }

  function recarregar() {
    estado.pagina = 1;
    atualizarExportar();
    carregarTabela();
    carregarGraficos().catch((e) => toast(e.message, 'erro'));
  }

  function verProduto(codigo) {
    estado.codigo = codigo;
    history.replaceState(null, '', codigo ? '/historico?codigo=' + encodeURIComponent(codigo) : '/historico');
    recarregar();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  $('tabela-historico').addEventListener('click', (e) => {
    const b = e.target.closest('[data-codigo]');
    if (b) verProduto(b.dataset.codigo);
  });
  $('ap-limpar').onclick = () => verProduto('');
  $('f-q').addEventListener('input', App.debounce(() => { estado.q = $('f-q').value.trim(); recarregar(); }, 300));
  ['inicio', 'fim', 'tipo'].forEach((k) => {
    $('f-' + k).addEventListener('change', () => {
      estado[k] = $('f-' + k).value;
      if (estado.inicio && estado.fim && estado.inicio > estado.fim) { toast('A data inicial é maior que a final.', 'erro'); return; }
      recarregar();
    });
  });
  $('filtros').addEventListener('submit', (e) => e.preventDefault());

  recarregar();
})();
