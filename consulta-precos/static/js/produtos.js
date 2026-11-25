/* Listagem e gerenciamento de produtos. */
(function () {
  'use strict';
  const { api, toast, esc, reais, dataHora, confirmar, icone } = App;
  const $ = (id) => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  const estado = { pagina: 1, q: params.get('q') || '', categoria: params.get('categoria') || '', ordem: params.get('ordem') === 'atualizado' ? 'atualizado:desc' : 'nome:asc' };
  let itensAtuais = [];
  const ehAdmin = !!(window.USUARIO && window.USUARIO.papel === 'admin');

  $('f-q').value = estado.q;
  $('f-ordem').value = estado.ordem;

  async function carregarCategorias() {
    const cats = await App.preencherListas();
    $('f-categoria').innerHTML = '<option value="">Todas</option><option value="sem">Sem categoria</option>' +
      cats.map((c) => `<option value="${c.id}">${esc(c.nome)} (${c.produtos})</option>`).join('');
    $('f-categoria').value = estado.categoria;
  }

  async function carregar() {
    const [ordem, direcao] = estado.ordem.split(':');
    const qs = new URLSearchParams({ q: estado.q, categoria: estado.categoria, ordem, direcao, pagina: estado.pagina, por_pagina: 25 });
    const tbody = $('tabela-produtos').querySelector('tbody');
    try {
      const d = await api('/api/produtos?' + qs);
      itensAtuais = d.itens;
      $('total-produtos').textContent = `${d.total.toLocaleString('pt-BR')} produto(s)${estado.q || estado.categoria ? ' encontrados com os filtros' : ' cadastrados'}`;
      tbody.innerHTML = d.itens.length ? d.itens.map((p) => `<tr>
          <td><a href="#" class="link-produto" data-ver="${p.id}">${esc(p.nome)}</a></td>
          <td class="codigo">${esc(p.codigo_barras)}</td>
          <td>${esc(p.categoria || '–')}</td>
          <td>${esc(p.marca || '–')}</td>
          <td class="num preco">${esc(reais(p.preco_centavos))}</td>
          <td>${esc(dataHora(p.atualizado_em))}</td>
          <td class="acoes">
            <button class="btn-icone" data-ver="${p.id}" title="Ver detalhes" aria-label="Ver detalhes">${icone('olho')}</button>
            <a class="btn-icone" href="/produtos/${p.id}/editar" title="${ehAdmin ? 'Editar / alterar preço' : 'Editar dados'}" aria-label="Editar">${icone('editar')}</a>
            ${ehAdmin ? `<button class="btn-icone perigo" data-excluir="${p.id}" title="Excluir" aria-label="Excluir">${icone('lixo')}</button>` : ''}
          </td></tr>`).join('')
        : `<tr><td colspan="7" class="vazio">${estado.q || estado.categoria ? 'Nenhum produto encontrado com esses filtros.' : 'Nenhum produto cadastrado ainda. <a href="/cadastrar">Cadastre o primeiro</a> ou <a href="/importar">importe uma planilha</a>.'}</td></tr>`;
      App.paginacao($('paginacao'), d, (p) => { estado.pagina = p; carregar(); window.scrollTo(0, 0); });
    } catch (e) { toast(e.message, 'erro'); }
  }

  async function excluir(id) {
    const p = itensAtuais.find((x) => String(x.id) === String(id));
    if (!p) return;
    const ok = await confirmar({
      titulo: 'Excluir produto?',
      html: `<p>Você vai excluir <strong>${esc(p.nome)}</strong> (${esc(p.codigo_barras)}).</p>
        <p class="rotulo-pequeno">O produto deixará de aparecer nas consultas. O histórico de preços dele continuará guardado.</p>`,
      confirmar: 'Excluir produto', perigo: true,
    });
    if (!ok) return;
    try {
      const d = await api('/api/produtos/' + id, { method: 'DELETE', body: { confirmar_codigo: p.codigo_barras } });
      toast(d.mensagem, 'sucesso');
      carregar();
      carregarCategorias();
    } catch (e) { toast(e.message, 'erro'); }
  }

  async function detalhes(id) {
    try {
      const { produto: p } = await api('/api/produtos/' + id);
      $('det-nome').textContent = p.nome;
      $('det-preco').innerHTML = `<span class="rotulo-pequeno">Preço atual</span><span class="valor">${esc(reais(p.preco_centavos))}</span>`;
      $('det-dados').innerHTML = [
        ['Código', p.codigo_barras], ['Categoria', p.categoria || '–'], ['Marca', p.marca || '–'],
        ['Descrição', p.descricao || '–'], ['Cadastrado em', dataHora(p.criado_em)], ['Atualizado em', dataHora(p.atualizado_em)],
      ].map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join('');
      $('det-historico').href = '/historico?codigo=' + encodeURIComponent(p.codigo_barras);
      $('det-editar').href = `/produtos/${p.id}/editar`;
      if (!ehAdmin) $('det-editar').lastChild.textContent = ' Editar dados';
      $('modal-detalhes').hidden = false;
      const h = await api('/api/historico/produto/' + encodeURIComponent(p.codigo_barras));
      Graficos.evolucao('det-grafico', h.itens);
    } catch (e) { toast(e.message, 'erro'); }
  }

  const modal = $('modal-detalhes');
  modal.querySelector('[data-fechar]').onclick = () => { modal.hidden = true; };
  modal.addEventListener('click', (e) => { if (e.target === modal) modal.hidden = true; });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') modal.hidden = true; });

  $('tabela-produtos').addEventListener('click', (e) => {
    const ver = e.target.closest('[data-ver]');
    const exc = e.target.closest('[data-excluir]');
    if (ver) { e.preventDefault(); detalhes(ver.dataset.ver); }
    if (exc) excluir(exc.dataset.excluir);
  });

  const filtrar = () => { estado.pagina = 1; carregar(); };
  $('f-q').addEventListener('input', App.debounce(() => { estado.q = $('f-q').value.trim(); filtrar(); }, 300));
  $('f-categoria').addEventListener('change', () => { estado.categoria = $('f-categoria').value; filtrar(); });
  $('f-ordem').addEventListener('change', () => { estado.ordem = $('f-ordem').value; filtrar(); });
  $('filtros').addEventListener('submit', (e) => e.preventDefault());
  // Leitor físico com foco fora dos campos: pesquisa direto pelo código
  App.capturarLeitorFisico((codigo) => { $('f-q').value = codigo; estado.q = codigo; filtrar(); });

  carregarCategorias();
  carregar();
})();
