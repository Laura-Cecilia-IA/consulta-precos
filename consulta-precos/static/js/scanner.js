/* Leitura de código de barras pela câmera (biblioteca ZXing, funciona offline).
 *
 * Uso: Scanner.abrir((codigo) => { ... })
 * Formatos priorizados: EAN-13, EAN-8, UPC-A, UPC-E; também Code 128, Code 39 e ITF.
 */
(function () {
  'use strict';
  let leitor = null;
  let aoLer = null;
  let dispositivoAtual = null;
  let ativo = false;

  const $ = (id) => document.getElementById(id);

  function status(msg, erro = false) {
    const el = $('scanner-status');
    el.textContent = msg;
    el.classList.toggle('erro', erro);
  }

  function criarLeitor() {
    const Z = window.ZXing;
    const hints = new Map();
    hints.set(Z.DecodeHintType.POSSIBLE_FORMATS, [
      Z.BarcodeFormat.EAN_13, Z.BarcodeFormat.EAN_8, Z.BarcodeFormat.UPC_A, Z.BarcodeFormat.UPC_E,
      Z.BarcodeFormat.CODE_128, Z.BarcodeFormat.CODE_39, Z.BarcodeFormat.ITF,
    ]);
    hints.set(Z.DecodeHintType.TRY_HARDER, true);
    return new Z.BrowserMultiFormatReader(hints, 150);
  }

  function mensagemErro(e) {
    const nome = e && e.name;
    if (nome === 'NotAllowedError' || nome === 'SecurityError') return 'Permissão para usar a câmera foi negada. Libere o acesso à câmera nas configurações do navegador (ícone de cadeado na barra de endereço) e tente de novo.';
    if (nome === 'NotFoundError' || nome === 'OverconstrainedError' || nome === 'DevicesNotFoundError') return 'Nenhuma câmera foi encontrada neste aparelho. Use o leitor de código de barras ou digite o código.';
    if (nome === 'NotReadableError' || nome === 'TrackStartError') return 'A câmera está sendo usada por outro programa. Feche-o e tente novamente.';
    return 'Não foi possível iniciar a câmera. ' + (e && e.message ? e.message : '');
  }

  function bip() {
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.frequency.value = 1100; g.gain.value = 0.08;
      o.connect(g); g.connect(ctx.destination);
      o.start(); o.stop(ctx.currentTime + 0.12);
      o.onended = () => ctx.close();
    } catch (_) { /* sem áudio */ }
    if (navigator.vibrate) navigator.vibrate(80);
  }

  async function listarCameras() {
    const sel = $('scanner-camera');
    try {
      const todos = await navigator.mediaDevices.enumerateDevices();
      const cams = todos.filter((d) => d.kind === 'videoinput');
      if (cams.length < 2) { sel.hidden = true; return; }
      const trilha = $('scanner-video').srcObject && $('scanner-video').srcObject.getVideoTracks()[0];
      const atualId = dispositivoAtual || (trilha && trilha.getSettings().deviceId);
      sel.innerHTML = cams.map((c, i) => {
        let rotulo = c.label || `Câmera ${i + 1}`;
        if (/back|rear|traseira|environment/i.test(rotulo)) rotulo += ' (traseira)';
        else if (/front|frontal|user|facetime/i.test(rotulo)) rotulo += ' (frontal)';
        return `<option value="${App.esc(c.deviceId)}" ${c.deviceId === atualId ? 'selected' : ''}>${App.esc(rotulo)}</option>`;
      }).join('');
      sel.hidden = false;
    } catch (_) { sel.hidden = true; }
  }

  async function iniciar() {
    parar(false);
    if (!window.isSecureContext) {
      status('A câmera só funciona em conexão segura. Abra o sistema por http://localhost neste computador, ou inicie com "iniciar_celular.bat" (HTTPS) para usar no celular.', true);
      return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      status('Este navegador não permite acesso à câmera. Use Chrome, Edge ou Firefox atualizados.', true);
      return;
    }
    if (!window.ZXing) { status('Biblioteca de leitura não carregada. Recarregue a página.', true); return; }
    status('Solicitando permissão para usar a câmera…');
    leitor = criarLeitor();
    ativo = true;
    const video = dispositivoAtual
      ? { deviceId: { exact: dispositivoAtual } }
      : { facingMode: { ideal: 'environment' } };
    const constraints = { audio: false, video: { ...video, width: { ideal: 1280 }, height: { ideal: 720 } } };
    try {
      await leitor.decodeFromConstraints(constraints, $('scanner-video'), (resultado) => {
        if (!ativo || !resultado) return;
        const codigo = resultado.getText().trim();
        if (!codigo) return;
        ativo = false;
        bip();
        status(`Código lido: ${codigo}`);
        const cb = aoLer;
        fechar();
        cb && cb(codigo);
      });
      status('Aponte a câmera para o código de barras, dentro do retângulo.');
      listarCameras();
    } catch (e) {
      ativo = false;
      status(mensagemErro(e), true);
    }
  }

  function parar(limparStatus = true) {
    ativo = false;
    if (leitor) { try { leitor.reset(); } catch (_) { /* ok */ } leitor = null; }
    const v = $('scanner-video');
    if (v && v.srcObject) { v.srcObject.getTracks().forEach((t) => t.stop()); v.srcObject = null; }
    if (limparStatus) status('');
  }

  function fechar() {
    parar();
    $('modal-scanner').hidden = true;
    document.removeEventListener('keydown', teclaEsc);
  }

  function teclaEsc(e) { if (e.key === 'Escape') fechar(); }

  function abrir(callback) {
    aoLer = callback;
    $('modal-scanner').hidden = false;
    document.addEventListener('keydown', teclaEsc);
    iniciar();
  }

  document.addEventListener('DOMContentLoaded', () => {
    const modal = $('modal-scanner');
    if (!modal) return;
    modal.querySelectorAll('[data-scanner="fechar"]').forEach((b) => { b.onclick = fechar; });
    modal.addEventListener('click', (e) => { if (e.target === modal) fechar(); });
    $('scanner-camera').addEventListener('change', (e) => { dispositivoAtual = e.target.value; iniciar(); });
  });

  window.Scanner = { abrir, fechar };
})();
