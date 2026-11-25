/* Importação de planilhas: arquivo -> prévia -> confirmação -> relatório. */
(function () {
  'use strict';
  const { api, toast, esc, reais, dataHora, confirmar } = App;
  const $ = (id) => document.getElementById(id);
  let previa = null;
  let filtro = 'todos';
  const marcados = new Set();

  const STATUS = {
    novo: ['Novo', 'selo-novo'],
    atualizar: ['Já existe · preço diferente', 'selo-atualizar'],
    igual: ['Já existe · sem alteração', ''],
    erro: ['Erro', 'selo-erro'],
    duplicado: ['Duplicado na planilha', 'selo-erro'],
  };

  function etapa(nome) {
    ['arquivo', 'previa', 'relatorio'].forEach((e) => { $('etapa-' + e).hidden = e !== nome; });
    window.scrollTo(0, 0);
  }

  // ------------------------------------------------------------ arquivo
  const input = $('arquivo');
  const area = $('area-arquivo');
  function escolher(arquivo) {
    if (!arquivo) return;
    if (!/\.(xlsx|csv)$/i.test(arquivo.name)) {
      toast('Formato não suportado. Envie um arquivo .xlsx ou .csv.', 'erro');
      input.value = ''; $('arquivo-nome').textContent = ''; $('btn-previa').disabled = true;
      return;
    }
    $('arquivo-nome').textContent = arquivo.name;
    $('btn-previa').disabled = false;
  }
  input.addEventListener('change', () => escolher(input.files[0]));
  ['dragenter', 'dragover'].forEach((ev) => area.addEventListener(ev, (e) => { e.preventDefault(); area.classList.add('arrastando'); }));
  ['dragleave', 'drop'].forEach((ev) => area.addEventListener(ev, (e) => { e.preventDefault(); area.classList.remove('arrastando'); }));
  area.addEventListener('drop', (e) => {
    if (!e.dataTransfer.files.length) return;
    input.files = e.dataTransfer.files;
    escolher(input.files[0]);
  });

  $('form-arquivo').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!input.files[0]) return;
    const btn = $('btn-previa');
    btn.disabled = true;
    btn.textContent = 'Processando…';
    const fd = new FormData();
    fd.append('arquivo', input.files[0]);
    try {
      previa = await api('/api/importacao/previa', { method: 'POST', body: fd });
      marcados.clear();
      filtro = 'todos';
      mostrarPrevia();
    } catch (err) {
      toast(err.message, 'erro', 10000);
    } finally {
      btn.disabled = false;
      btn.innerHTML = 'Ver prévia';
    }
  });

  // ------------------------------------------------------------ prévia
  function resumoHtml(itens) {
    return itens.map(([n, rot, cls]) => `<div class="resumo-item ${cls || ''}"><strong>${n.toLocaleString('pt-BR')}</strong><span>${rot}</span></div>`).join('');
  }

  function mostrarPrevia() {
    const c = previa.contagem;
    $('pv-arquivo').textContent = previa.arquivo;
    $('pv-resumo').innerHTML = resumoHtml([
      [previa.total, 'Linhas lidas'], [c.novo, 'Novos produtos', 'novo'], [c.atualizar, 'Já existem com preço diferente', 'atualizar'],
      [c.igual, 'Já existem sem alteração'], [c.erro + c.duplicado, 'Com erros (serão ignorados)', 'erro'],
    ]);
    $('pv-aviso-atualizar').hidden = c.atualizar === 0;
    $('pv-marcar-todos').checked = false;
    const temErros = c.erro + c.duplicado > 0;
    $('pv-erros').hidden = !temErros;
    $('pv-erros').href = `/api/importacao/previa/${previa.token}/erros.csv`;
    const abas = [['todos', `Todos (${previa.total})`], ['novo', `Novos (${c.novo})`], ['atualizar', `Preço diferente (${c.atualizar})`], ['igual', `Sem alteração (${c.igual})`], ['erros', `Erros (${c.erro + c.duplicado})`]];
    $('pv-abas').innerHTML = abas.map(([k, r]) => `<button type="button" class="aba ${k === filtro ? 'ativa' : ''}" data-f="${k}">${r}</button>`).join('');
    $('pv-abas').querySelectorAll('[data-f]').forEach((b) => { b.onclick = () => { filtro = b.dataset.f; mostrarPrevia(); }; });
    renderTabela();
    atualizarBotao();
    etapa('previa');
  }

  function renderTabela() {
    const regs = previa.registros.filter((r) => filtro === 'todos' || r.status === filtro || (filtro === 'erros' && (r.status === 'erro' || r.status === 'duplicado')));
    const limite = 1000;
    $('pv-tabela').querySelector('tbody').innerHTML = (regs.length ? regs.slice(0, limite).map((r) => {
      const [rot, cls] = STATUS[r.status];
      let preco = r.preco_centavos ? esc(reais(r.preco_centavos)) : esc(r.preco_texto || '–');
      if (r.status === 'atualizar') {
        const dif = r.preco_centavos - r.preco_atual_centavos;
        preco = `<span class="rotulo-pequeno" style="text-decoration:line-through">${esc(reais(r.preco_atual_centavos))}</span> → <strong>${esc(reais(r.preco_centavos))}</strong> <span class="var ${dif > 0 ? 'var-aumento' : 'var-reducao'}">${dif > 0 ? '▲' : '▼'}</span>`;
      }
      const check = r.status === 'atualizar' ? `<input type="checkbox" data-linha="${r.linha}" ${marcados.has(r.linha) ? 'checked' : ''} aria-label="Atualizar preço">` : '';
      const nomeExtra = r.status === 'atualizar' && r.nome_atual && r.nome_atual !== r.nome ? `<br><span class="rotulo-pequeno">No sistema: ${esc(r.nome_atual)}</span>` : '';
      return `<tr><td>${check}</td><td>${r.linha}</td><td>${esc(r.nome || '–')}${nomeExtra}${r.erros.length ? `<div class="erros-linha">${r.erros.map(esc).join('<br>')}</div>` : ''}</td>
        <td class="codigo">${esc(r.codigo_barras || '–')}</td><td class="num">${preco}</td><td><span class="selo ${cls}">${rot}</span></td></tr>`;
    }).join('') : '<tr><td colspan="6" class="vazio">Nenhum registro nesta aba.</td></tr>')
      + (regs.length > limite ? `<tr><td colspan="6" class="vazio">Mostrando ${limite} de ${regs.length} linhas. Todas serão processadas.</td></tr>` : '');
  }

  $('pv-tabela').addEventListener('change', (e) => {
    const cb = e.target.closest('[data-linha]');
    if (!cb) return;
    const linha = Number(cb.dataset.linha);
    cb.checked ? marcados.add(linha) : marcados.delete(linha);
    const total = previa.contagem.atualizar;
    $('pv-marcar-todos').checked = marcados.size === total;
    atualizarBotao();
  });
  $('pv-marcar-todos').addEventListener('change', (e) => {
    marcados.clear();
    if (e.target.checked) previa.registros.forEach((r) => { if (r.status === 'atualizar') marcados.add(r.linha); });
    renderTabela();
    atualizarBotao();
  });

  function atualizarBotao() {
    const novos = previa.contagem.novo;
    const btn = $('pv-confirmar');
    btn.disabled = novos + marcados.size === 0;
    btn.innerHTML = `${App.icone('check')} Importar ${novos} novo(s)${marcados.size ? ` e atualizar ${marcados.size} preço(s)` : ''}`;
  }

  $('pv-cancelar').onclick = async () => {
    try { await api('/api/importacao/cancelar', { method: 'POST', body: { token: previa.token } }); } catch (_) { /* já expirada */ }
    toast('Importação cancelada. Nada foi gravado.');
    previa = null;
    input.value = ''; $('arquivo-nome').textContent = ''; $('btn-previa').disabled = true;
    etapa('arquivo');
  };

  $('pv-confirmar').onclick = async () => {
    const ignorados = previa.contagem.atualizar - marcados.size;
    const ok = await confirmar({
      titulo: 'Confirmar importação',
      html: `<ul>
        <li><strong>${previa.contagem.novo}</strong> produto(s) novo(s) serão cadastrados.</li>
        <li><strong>${marcados.size}</strong> preço(s) serão atualizados (registrados no histórico).</li>
        ${ignorados ? `<li>${ignorados} produto(s) com preço diferente <strong>não</strong> serão alterados.</li>` : ''}
        <li>${previa.contagem.erro + previa.contagem.duplicado} linha(s) com erro serão ignoradas.</li></ul>`,
      confirmar: 'Importar agora',
    });
    if (!ok) return;
    const btn = $('pv-confirmar');
    btn.disabled = true;
    btn.textContent = 'Importando…';
    try {
      const r = await api('/api/importacao/confirmar', { method: 'POST', body: { token: previa.token, atualizar_linhas: [...marcados] } });
      $('rel-resumo').innerHTML = resumoHtml([
        [r.inseridos, 'Produtos importados', 'novo'], [r.atualizados, 'Produtos atualizados', 'atualizar'],
        [r.ignorados, 'Ignorados'], [r.erros, 'Registros com erros', 'erro'],
      ]);
      $('rel-erros').hidden = r.erros === 0;
      $('rel-erros').href = `/api/importacao/${r.importacao_id}/erros.csv`;
      etapa('relatorio');
      toast('Importação concluída com sucesso.', 'sucesso');
      carregarHistorico();
    } catch (err) {
      toast(err.message, 'erro', 10000);
      atualizarBotao();
    }
  };

  $('rel-nova').onclick = () => {
    previa = null;
    input.value = ''; $('arquivo-nome').textContent = ''; $('btn-previa').disabled = true;
    etapa('arquivo');
  };

  async function carregarHistorico() {
    try {
      const d = await api('/api/importacao/historico');
      $('lista-importacoes').innerHTML = d.itens.length ? d.itens.map((i) => `<li><div><span class="nome">${esc(i.arquivo)}</span>
        <span class="rotulo-pequeno">${esc(dataHora(i.criado_em))} · ${i.inseridos} novos · ${i.atualizados} atualizados · ${i.ignorados} ignorados · ${i.erros} erros</span></div>
        ${i.erros ? `<a class="btn btn-link btn-pequeno" href="/api/importacao/${i.id}/erros.csv">Erros</a>` : ''}</li>`).join('')
        : '<li class="vazio">Nenhuma importação realizada.</li>';
    } catch (e) { toast(e.message, 'erro'); }
  }
  carregarHistorico();
})();
