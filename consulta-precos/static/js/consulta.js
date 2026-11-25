/* Consulta rápida de produtos (página inicial e "Consultar produto"). */
(function () {
  'use strict';
  const { api, esc, reais, dataHora, toast } = App;
  const toque = window.matchMedia('(pointer: coarse)').matches;
  const ehAdmin = !!(window.USUARIO && window.USUARIO.papel === 'admin');
  let input, resultado, buscando = false;

  function precoHtml(centavos) {
    const s = reais(centavos, false);
    return `<span class="valor"><span class="rs">R$</span>${esc(s)}</span>`;
  }

  function cartaoProduto(p) {
    const meta = [
      `<span class="codigo">${esc(p.codigo_barras)}</span>`,
      p.categoria ? `<span>${esc(p.categoria)}</span>` : '<span>Sem categoria</span>',
      p.marca ? `<span>${esc(p.marca)}</span>` : '',
    ].join('');
    return `<article class="produto-card" data-id="${p.id}">
      <div>
        <h2>${esc(p.nome)}</h2>
        <div class="produto-meta">${meta}</div>
        <div class="rotulo-pequeno" style="margin-top:6px">Atualizado em ${esc(dataHora(p.atualizado_em))}</div>
      </div>
      <div class="preco-destaque">${precoHtml(p.preco_centavos)}</div>
      ${p.descricao ? `<p class="produto-descricao">${esc(p.descricao)}</p>` : ''}
      ${ehAdmin ? `<div class="produto-acoes">
        <a class="btn btn-primario" href="/alterar-preco?id=${p.id}">${App.icone('etiqueta')} Alterar preço</a>
        <a class="btn btn-secundario" href="/historico?codigo=${encodeURIComponent(p.codigo_barras)}">${App.icone('historico')} Ver histórico</a>
        <a class="btn btn-link" href="/produtos/${p.id}/editar">${App.icone('editar')} Editar dados</a>
      </div>` : ''}
    </article>`;
  }

  function naoEncontrado(r) {
    const porCodigo = r.por_codigo;
    const param = porCodigo ? `codigo=${encodeURIComponent(r.codigo)}` : `nome=${encodeURIComponent(r.termo)}`;
    return `<div class="nao-encontrado">
      <div>
        <h2>Produto não encontrado</h2>
        <p>${porCodigo ? `Nenhum produto com o código <strong>${esc(r.codigo)}</strong>.` : `Nenhum produto com o nome “${esc(r.termo)}”.`}</p>
      </div>
      ${ehAdmin ? `<a class="btn btn-primario" href="/cadastrar?${param}">${App.icone('mais')} Cadastrar agora</a>`
        : '<p class="rotulo-pequeno">Avise o administrador para cadastrar este produto.</p>'}
    </div>`;
  }

  function lista(produtos) {
    return `<div class="lista-resultados">
      <p class="titulo">${produtos.length === 20 ? 'Mostrando os 20 primeiros resultados — refine a busca' : `${produtos.length} produtos encontrados`}. Escolha um:</p>
      ${produtos.map((p) => `<button type="button" data-id="${p.id}">
        <span><strong>${esc(p.nome)}</strong><br><span class="rotulo-pequeno">${esc(p.codigo_barras)}${p.categoria ? ' · ' + esc(p.categoria) : ''}</span></span>
        <span class="preco">${esc(reais(p.preco_centavos))}</span>
      </button>`).join('')}
    </div>`;
  }

  function prepararProxima() {
    if (!toque) { input.focus(); input.select(); }
  }

  async function buscar(termo) {
    termo = (termo || '').trim();
    if (!termo) { toast('Digite um código de barras ou o nome do produto.', 'erro'); input.focus(); return; }
    if (buscando) return;
    buscando = true;
    input.value = termo;
    resultado.innerHTML = '<p class="rotulo-pequeno centro">Consultando…</p>';
    try {
      const r = await api('/api/consulta?termo=' + encodeURIComponent(termo));
      if (r.tipo === 'produto') resultado.innerHTML = cartaoProduto(r.produto);
      else if (r.tipo === 'lista') {
        resultado.innerHTML = lista(r.produtos);
        resultado.querySelectorAll('button[data-id]').forEach((b) => {
          b.onclick = async () => {
            const d = await api('/api/produtos/' + b.dataset.id);
            resultado.innerHTML = cartaoProduto(d.produto);
          };
        });
      } else resultado.innerHTML = naoEncontrado(r);
      document.dispatchEvent(new CustomEvent('consulta-realizada'));
    } catch (e) {
      resultado.innerHTML = '';
      toast(e.message, 'erro');
    } finally {
      buscando = false;
      prepararProxima();
    }
  }

  function iniciar(opcoes = {}) {
    input = document.getElementById('consulta-termo');
    resultado = document.getElementById('consulta-resultado');
    document.getElementById('consulta-form').addEventListener('submit', (e) => { e.preventDefault(); buscar(input.value); });
    document.getElementById('btn-escanear').addEventListener('click', () => Scanner.abrir(buscar));
    App.capturarLeitorFisico(buscar);
    const termo = new URLSearchParams(location.search).get('termo');
    if (termo) buscar(termo);
    if (opcoes.autoScan) Scanner.abrir(buscar);
  }

  window.Consulta = { iniciar, buscar };
})();
