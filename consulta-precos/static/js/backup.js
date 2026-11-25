/* Backup e segurança. */
(function () {
  'use strict';
  const { api, toast, esc, dataHora, confirmar, icone } = App;
  const $ = (id) => document.getElementById(id);

  const tamanho = (b) => (b < 1024 * 1024 ? `${(b / 1024).toFixed(0)} KB` : `${(b / 1024 / 1024).toFixed(1).replace('.', ',')} MB`);

  async function carregar() {
    try {
      const d = await api('/api/backup');
      $('cfg-ativo').checked = d.configuracao.ativo;
      $('cfg-frequencia').value = String(d.configuracao.frequencia_horas);
      if (!$('cfg-frequencia').value) {
        $('cfg-frequencia').insertAdjacentHTML('beforeend', `<option value="${d.configuracao.frequencia_horas}">A cada ${d.configuracao.frequencia_horas} horas</option>`);
        $('cfg-frequencia').value = String(d.configuracao.frequencia_horas);
      }
      $('cfg-manter').value = d.configuracao.manter_copias;
      $('cfg-proximo').textContent = d.proximo_automatico ? `Próximo backup automático: ${dataHora(d.proximo_automatico)}` : 'Backup automático desativado.';
      $('pasta-backups').textContent = `Pasta: ${d.pasta}`;
      $('tabela-backups').querySelector('tbody').innerHTML = d.backups.length ? d.backups.map((b) => `<tr>
          <td>${esc(dataHora(b.criado_em))}</td>
          <td><span class="selo selo-${esc(b.tipo)}">${esc(b.tipo_descricao)}</span></td>
          <td class="codigo">${esc(b.arquivo)}</td>
          <td class="num">${tamanho(b.tamanho_bytes)}</td>
          <td class="acoes">
            <a class="btn btn-secundario btn-pequeno" href="/api/backup/${encodeURIComponent(b.arquivo)}/download">${icone('download', 'ic ic-sm')} Baixar</a>
            <button class="btn btn-secundario btn-pequeno" data-restaurar="${esc(b.arquivo)}" data-data="${esc(b.criado_em)}">${icone('restaurar', 'ic ic-sm')} Restaurar</button>
          </td></tr>`).join('')
        : '<tr><td colspan="5" class="vazio">Nenhum backup ainda. Clique em “Criar backup agora”.</td></tr>';
    } catch (e) { toast(e.message, 'erro'); }
  }

  $('btn-backup-agora').onclick = async () => {
    const btn = $('btn-backup-agora');
    btn.disabled = true;
    try {
      const d = await api('/api/backup', { method: 'POST' });
      toast(`${d.mensagem} (${d.backup.resumo.produtos} produtos, ${d.backup.resumo.historico} registros de histórico)`, 'sucesso', 5000);
      carregar();
    } catch (e) { toast(e.message, 'erro'); } finally { btn.disabled = false; }
  };

  $('form-config').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const d = await api('/api/backup/configuracao', {
        method: 'PUT',
        body: { ativo: $('cfg-ativo').checked, frequencia_horas: $('cfg-frequencia').value, manter_copias: $('cfg-manter').value },
      });
      toast(d.mensagem, 'sucesso');
      carregar();
    } catch (err) { toast(err.message, 'erro'); }
  });

  $('tabela-backups').addEventListener('click', async (e) => {
    const b = e.target.closest('[data-restaurar]');
    if (!b) return;
    const nome = b.dataset.restaurar;
    let resumo;
    try { resumo = (await api(`/api/backup/${encodeURIComponent(nome)}/verificar`, { method: 'POST' })).resumo; } catch (err) { toast(err.message, 'erro', 8000); return; }
    const texto = await confirmar({
      titulo: 'Restaurar backup?',
      html: `<p>Os dados atuais serão substituídos pelo backup de <strong>${esc(dataHora(b.dataset.data))}</strong>
          (${resumo.produtos} produtos, ${resumo.historico} registros de histórico).</p>
        <p class="rotulo-pequeno">Antes de restaurar, uma cópia de segurança dos dados atuais será criada automaticamente.</p>`,
      confirmar: 'Restaurar', perigo: true, exigirTexto: 'RESTAURAR',
    });
    if (!texto) return;
    try {
      const d = await api(`/api/backup/${encodeURIComponent(nome)}/restaurar`, { method: 'POST', body: { confirmar: texto } });
      toast(`${d.mensagem} ${d.produtos} produtos e ${d.historico} registros de histórico conferidos. Cópia de segurança: ${d.copia_seguranca}`, 'sucesso', 9000);
      carregar();
    } catch (err) { toast(err.message, 'erro', 9000); }
  });

  $('form-enviar').addEventListener('submit', async (e) => {
    e.preventDefault();
    const arq = $('arquivo-backup').files[0];
    if (!arq) { toast('Selecione um arquivo de backup.', 'erro'); return; }
    const fd = new FormData();
    fd.append('arquivo', arq);
    try {
      const d = await api('/api/backup/enviar', { method: 'POST', body: fd });
      toast(d.mensagem, 'sucesso', 6000);
      $('arquivo-backup').value = '';
      carregar();
    } catch (err) { toast(err.message, 'erro', 8000); }
  });

  carregar();
})();
