/* Página inicial: consulta + indicadores reais do banco. */
(function () {
  'use strict';
  const { api, esc, reais, dataHora, variacao } = App;
  const $ = (id) => document.getElementById(id);

  async function carregarPainel() {
    let d;
    try { d = await api('/api/dashboard'); } catch (e) { App.toast(e.message, 'erro'); return; }
    $('ind-produtos').textContent = d.total_produtos.toLocaleString('pt-BR');
    $('ind-categorias').textContent = d.total_categorias.toLocaleString('pt-BR');
    $('ind-consultas').textContent = d.total_consultas.toLocaleString('pt-BR');
    $('ind-consultas-hoje').textContent = `· ${d.consultas_hoje.toLocaleString('pt-BR')} hoje`;
    $('ind-alteracoes').textContent = d.total_alteracoes.toLocaleString('pt-BR');

    $('lista-alteracoes').innerHTML = d.ultimas_alteracoes.length
      ? d.ultimas_alteracoes.map((h) => `<li><div><a class="nome" href="/historico?codigo=${encodeURIComponent(h.codigo_barras)}">${esc(h.nome_produto)}</a>
          <span class="rotulo-pequeno">${esc(dataHora(h.criado_em))} · ${esc(reais(h.preco_anterior_centavos))} → <strong>${esc(reais(h.preco_novo_centavos))}</strong></span></div>${variacao(h)}</li>`).join('')
      : '<li class="vazio">Nenhuma alteração de preço ainda.</li>';

    $('lista-recentes').innerHTML = d.produtos_recentes.length
      ? d.produtos_recentes.map((p) => `<li><div><a class="nome" href="/consultar?termo=${encodeURIComponent(p.codigo_barras)}">${esc(p.nome)}</a>
          <span class="rotulo-pequeno">${esc(dataHora(p.criado_em))}</span></div><strong>${esc(reais(p.preco_centavos))}</strong></li>`).join('')
      : '<li class="vazio">Nenhum produto cadastrado ainda.</li>';

    $('lista-nao-encontrados').innerHTML = d.nao_encontrados.length
      ? d.nao_encontrados.map((n) => `<li><div><span class="nome">${esc(n.codigo)}</span>
          <span class="rotulo-pequeno">${n.vezes}× · última em ${esc(dataHora(n.ultima_vez))}</span></div>
          <a class="btn btn-secundario btn-pequeno" href="/cadastrar?codigo=${encodeURIComponent(n.codigo)}">Cadastrar</a></li>`).join('')
      : '<li class="vazio">Nenhum código pendente.</li>';
  }

  Consulta.iniciar();
  if ($('painel')) {  // painel só aparece para administradores
    carregarPainel();
    document.addEventListener('consulta-realizada', App.debounce(carregarPainel, 400));
  }
})();
