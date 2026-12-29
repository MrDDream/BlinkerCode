// Éditeur de code : CodeMirror 6 (coloration, recherche et remplacement, numéros de ligne). Chargé seulement quand on ouvre un fichier.
import { CDN } from './load.js';
import { LANG } from './i18n.js';

const CM = `${CDN}codemirror6-c3773078/@codemirror/`;  // chemin donné par tools/vendor.py
// Textes de CodeMirror (en anglais d'origine) : traduits seulement quand l'interface est en français
const PHRASES = {
  Find: 'Rechercher', Replace: 'Remplacer', next: 'suivant', previous: 'précédent', all: 'tout', 'match case': 'casse', regexp: 'expression régulière', 'by word': 'mot entier',
  replace: 'remplacer', 'replace all': 'tout remplacer', close: 'fermer', 'current match': 'résultat actuel', 'on line': 'à la ligne', 'replaced $ matches': '$ remplacements', 'replaced match on line $': 'remplacé à la ligne $',
  'Go to line': 'Aller à la ligne', go: 'aller', 'Selection deleted': 'Sélection supprimée', 'Control character': 'Caractère de contrôle',
};
let ready = null;

function libs() {
  if (!ready) {
    const get = (f) => import(new URL(`${CM}${f}.js`, document.baseURI));
    ready = Promise.all(['view', 'state', 'language', 'commands', 'search', 'autocomplete', 'language-data', '../@lezer/highlight'].map(get))
      .then((m) => Object.assign({}, ...m)).catch((e) => { ready = null; throw e; });
  }
  return ready;
}

/** Familles de mots colorés : une classe par famille, les couleurs sont dans app.css. */
const colors = ({ HighlightStyle, tags: g }) => HighlightStyle.define([
  { tag: [g.keyword, g.modifier], class: 'hl-keyword' },
  { tag: [g.string, g.special(g.string), g.regexp], class: 'hl-string' },
  { tag: [g.number, g.bool, g.null, g.atom], class: 'hl-number' },
  { tag: [g.comment], class: 'hl-comment' },
  { tag: [g.definition(g.variableName), g.function(g.variableName), g.function(g.propertyName), g.labelName], class: 'hl-def' },
  { tag: [g.propertyName, g.attributeName], class: 'hl-prop' },
  { tag: [g.tagName, g.angleBracket], class: 'hl-tag' },
  { tag: [g.typeName, g.className, g.namespace, g.standard(g.name)], class: 'hl-type' },
  { tag: [g.meta, g.special(g.variableName), g.macroName, g.annotation], class: 'hl-meta' },
  { tag: [g.operator, g.quote], class: 'hl-soft' },
  { tag: [g.link, g.url], class: 'hl-link' },
  { tag: g.heading, class: 'hl-heading' },
  { tag: g.strong, class: 'hl-strong' },
  { tag: g.emphasis, class: 'hl-em' },
]);

/**
 * Crée un éditeur dans `box`, et renvoie { getValue, focus, view }.
 * options : value, path (pour la coloration), readOnly, line (ligne à surligner), onSave
 */
export async function createEditor(box, { value = '', path = '', readOnly = false, line = 0, onSave } = {}) {
  const cm = await libs();
  const { EditorView, EditorState, Compartment, keymap } = cm;
  const lang = new Compartment();
  const hit = cm.StateField.define({  // ligne demandée (résultat de recherche) : surlignée jusqu'à la première modification
    create: (s) => (line > 0 ? cm.Decoration.set([cm.Decoration.line({ class: 'cm-hit' }).range(s.doc.line(Math.min(line, s.doc.lines)).from)]) : cm.Decoration.none),
    update: (d, tr) => (tr.docChanged ? cm.Decoration.none : d),
    provide: (f) => EditorView.decorations.from(f),
  });
  const save = () => { if (onSave) onSave(); return true; };
  const state = EditorState.create({
    doc: value,
    extensions: [
      keymap.of([
        { key: 'Mod-s', run: save, preventDefault: true },
        { key: 'Mod-h', run: cm.openSearchPanel, preventDefault: true },
        { key: 'Ctrl-g', run: cm.gotoLine, preventDefault: true },
        // Tab écrit deux espaces ; Échap puis Tab sort de l'éditeur (clavier seul)
        { key: 'Tab', run: (v) => (v.state.readOnly ? false : v.state.selection.ranges.some((r) => !r.empty) ? cm.indentMore(v) : (v.dispatch(v.state.replaceSelection('  ')), true)), shift: cm.indentLess },
      ]),
      cm.lineNumbers(), cm.highlightSpecialChars(), cm.history(), cm.drawSelection(), cm.dropCursor(), cm.rectangularSelection(), cm.crosshairCursor(),
      EditorState.allowMultipleSelections.of(true), EditorState.tabSize.of(2), cm.indentUnit.of('  '), cm.indentOnInput(), cm.bracketMatching(),
      readOnly ? [EditorState.readOnly.of(true), EditorView.editable.of(false)] : [cm.closeBrackets(), cm.highlightActiveLine(), cm.highlightActiveLineGutter()],
      EditorView.contentAttributes.of({ 'aria-label': path, ...(readOnly ? { tabindex: '0' } : {}) }),
      cm.search({ top: true }), cm.syntaxHighlighting(colors(cm)), hit, lang.of([]),
      LANG === 'fr' ? EditorState.phrases.of(PHRASES) : [],
      keymap.of([...cm.closeBracketsKeymap, ...cm.defaultKeymap, ...cm.searchKeymap, ...cm.historyKeymap]),
    ],
  });
  box.innerHTML = '';
  const view = new EditorView({ state, parent: box });
  const name = path.split('/').pop() || '';
  const found = /^\.env/.test(name) ? cm.LanguageDescription.matchLanguageName(cm.languages, 'properties') : cm.LanguageDescription.matchFilename(cm.languages, name);
  if (found) found.load().then((l) => view.dispatch({ effects: lang.reconfigure(l) })).catch(() => { /* sans couleurs */ });
  if (line > 0) {
    const { from } = view.state.doc.line(Math.min(line, view.state.doc.lines));
    view.dispatch({ selection: { anchor: from }, effects: EditorView.scrollIntoView(from, { y: 'center' }) });
  }
  // L'éditeur compte en « \n » : un fichier Windows garde ses fins de ligne, et un fichier non modifié revient à l'identique
  const eol = value.includes('\r\n') ? '\r\n' : '\n';
  return { getValue: () => (view.state.doc.eq(state.doc) ? value : view.state.sliceDoc().replaceAll('\n', eol)), focus: () => view.focus(), view };
}
