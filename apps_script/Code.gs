/**
 * Triagem de TC de urgência: recebe os registros da aplicação e grava na aba "Registros".
 *
 * Instalação (resumo; detalhes no README):
 * 1. Na planilha: Extensões > Apps Script, cole este arquivo.
 * 2. Configurações do projeto > Propriedades do script: crie TOKEN com um valor longo e aleatório.
 * 3. Implantar > Nova implantação > App da Web: executar como "Eu", acesso "Qualquer pessoa".
 * 4. Copie a URL da implantação para SHEETS_WEBHOOK_URL no Render e o TOKEN para SHEETS_TOKEN.
 * 5. Página do GitHub Pages: crie também TOKEN_ESCRITA com o valor que está em docs/index.html.
 *    Esse token só grava classificações e avaliações; listar os registros continua exigindo TOKEN.
 */
const ABA = 'Registros';
const CAB = ['id', 'data_hora', 'versao_regras', 'modo', 'lote_id', 'origem', 'indicacao', 'exame',
  'nivel', 'exame_pode_ficar_amanha', 'laudo_pode_esperar', 'criterios', 'criterio_principal',
  'alertas', 'falta_no_pedido', 'alternativas',
  'avaliacao', 'nivel_radiologista', 'funcao_avaliador', 'comentario', 'avaliado_em', 'solicitacao_aghu'];
const MAX_LINHAS_ESCRITA = 20;   // por chamada com TOKEN_ESCRITA
const MAX_TEXTO = 4000;

function resposta_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

// Retorna '' quando o token confere; senão, a mensagem de erro.
// escrita = true aceita também TOKEN_ESCRITA (gravar e avaliar, sem listar).
function erroToken_(token, escrita) {
  const props = PropertiesService.getScriptProperties();
  const t = String(props.getProperty('TOKEN') || '').trim();
  const w = String(props.getProperty('TOKEN_ESCRITA') || '').trim();
  const v = String(token || '').trim();
  if (!t && !w) return 'Propriedade TOKEN não encontrada no script (Configurações do projeto > Propriedades do script)';
  if (t && v === t) return '';
  if (escrita && w && v === w) return '';
  return 'Token inválido (o valor enviado não confere com a propriedade TOKEN' + (escrita ? ' nem com TOKEN_ESCRITA)' : ')');
}

function soEscrita_(token) {
  const t = String(PropertiesService.getScriptProperties().getProperty('TOKEN') || '').trim();
  return !t || String(token || '').trim() !== t;
}

// Evita que um texto vire fórmula na planilha e limita o tamanho.
function limpo_(v) {
  let s = (v === undefined || v === null) ? '' : String(v).slice(0, MAX_TEXTO);
  if (/^[=+\-@]/.test(s)) s = "'" + s;
  return s;
}

function aba_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(ABA);
  if (!sh) {
    sh = ss.insertSheet(ABA);
    sh.getRange(1, 1, 1, CAB.length).setValues([CAB]).setFontWeight('bold');
    sh.setFrozenRows(1);
  } else if (sh.getLastColumn() < CAB.length) {
    // planilha criada antes da coluna solicitacao_aghu: completa o cabeçalho
    sh.getRange(1, 1, 1, CAB.length).setValues([CAB]).setFontWeight('bold');
  }
  return sh;
}

function doPost(e) {
  let d;
  try { d = JSON.parse(e.postData.contents); } catch (err) { return resposta_({ ok: false, erro: 'JSON inválido' }); }
  const errP = erroToken_(d.token, true);
  const restrito = soEscrita_(d.token);
  if (errP) return resposta_({ ok: false, erro: errP });
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const sh = aba_();
    if (d.acao === 'registrar') {
      let entrada = d.linhas || [];
      if (restrito && entrada.length > MAX_LINHAS_ESCRITA) return resposta_({ ok: false, erro: 'Lote grande demais' });
      const linhas = entrada.map(l => CAB.map(k => limpo_(l[k])));
      if (linhas.length) sh.getRange(sh.getLastRow() + 1, 1, linhas.length, CAB.length).setValues(linhas);
      return resposta_({ ok: true, gravadas: linhas.length });
    }
    if (d.acao === 'avaliar') {
      const achado = sh.getRange('A:A').createTextFinder(String(d.id)).matchEntireCell(true).findNext();
      if (!achado) return resposta_({ ok: false, erro: 'Registro não encontrado' });
      const linha = achado.getRow();
      const ini = CAB.indexOf('avaliacao') + 1;
      sh.getRange(linha, ini, 1, 5).setValues([[limpo_(d.avaliacao), limpo_(d.nivel_radiologista),
        limpo_(d.funcao_avaliador), limpo_(d.comentario).slice(0, 500), limpo_(d.avaliado_em)]]);
      return resposta_({ ok: true });
    }
    return resposta_({ ok: false, erro: 'Ação desconhecida' });
  } finally {
    lock.releaseLock();
  }
}

function doGet(e) {
  const p = e.parameter || {};
  const errG = erroToken_(p.token, false);
  if (errG) return resposta_({ ok: false, erro: errG });
  if (p.acao !== 'listar') return resposta_({ ok: false, erro: 'Ação desconhecida' });
  const sh = aba_();
  const ultima = sh.getLastRow();
  if (ultima < 2) return resposta_({ ok: true, linhas: [] });
  const limite = Math.min(Math.max(parseInt(p.limite || '1000', 10), 1), 5000);
  const ini = Math.max(2, ultima - limite + 1);
  const valores = sh.getRange(ini, 1, ultima - ini + 1, CAB.length).getDisplayValues();
  const linhas = valores.map(v => Object.fromEntries(CAB.map((k, i) => [k, v[i]]))).reverse();
  return resposta_({ ok: true, linhas: linhas });
}
