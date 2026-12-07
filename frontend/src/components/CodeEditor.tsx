import { useEffect, useRef } from 'react';
import {
  autocompletion,
  closeBrackets,
  closeBracketsKeymap,
  completionKeymap,
} from '@codemirror/autocomplete';
import { defaultKeymap, history, historyKeymap, indentWithTab } from '@codemirror/commands';
import { python } from '@codemirror/lang-python';
import {
  bracketMatching,
  foldGutter,
  foldKeymap,
  indentOnInput,
} from '@codemirror/language';
import { Compartment, EditorState, Prec, type Extension } from '@codemirror/state';
import { oneDark } from '@codemirror/theme-one-dark';
import {
  crosshairCursor,
  drawSelection,
  EditorView,
  highlightActiveLine,
  highlightActiveLineGutter,
  highlightSpecialChars,
  keymap,
  lineNumbers,
  placeholder as cmPlaceholder,
  rectangularSelection,
} from '@codemirror/view';
import { Code2 } from 'lucide-react';

export interface CodeEditorProps {
  value: string;
  onChange?: (nextValue: string) => void;
  onRunShortcut?: () => void;
  onSubmitShortcut?: () => void;
  onSaveShortcut?: () => void;
  readOnly?: boolean;
  placeholder?: string;
  ariaLabel?: string;
  minHeight?: string;
  headerLabel?: string;
}

export function CodeEditor({
  value,
  onChange,
  onRunShortcut,
  onSubmitShortcut,
  onSaveShortcut,
  readOnly = false,
  placeholder = '# Escreva sua solução Python aqui...',
  ariaLabel = 'Editor de código Python',
  minHeight = '20rem',
  headerLabel = 'Python 3.12 · CodeMirror 6',
}: CodeEditorProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const viewRef = useRef<EditorView | null>(null);
  const readOnlyCompartmentRef = useRef(new Compartment());
  const themeCompartmentRef = useRef(new Compartment());

  const onChangeRef = useRef(onChange);
  const onRunRef = useRef(onRunShortcut);
  const onSubmitRef = useRef(onSubmitShortcut);
  const onSaveRef = useRef(onSaveShortcut);
  const latestValueRef = useRef(value);
  const latestReadOnlyRef = useRef(readOnly);
  const latestMinHeightRef = useRef(minHeight);

  onChangeRef.current = onChange;
  onRunRef.current = onRunShortcut;
  onSubmitRef.current = onSubmitShortcut;
  onSaveRef.current = onSaveShortcut;
  latestValueRef.current = value;
  latestReadOnlyRef.current = readOnly;
  latestMinHeightRef.current = minHeight;

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    const buildTheme = (heightValue: string): Extension =>
      EditorView.theme(
        {
          '&': {
            minHeight: heightValue,
            backgroundColor: '#0b101a',
            color: '#e2e8f0',
          },
          '.cm-scroller': {
            minHeight: heightValue,
            fontFamily: "var(--font-mono, 'JetBrains Mono', monospace)",
            lineHeight: '1.55',
          },
          '.cm-content': {
            paddingBlock: '0.75rem',
            caretColor: '#38bdf8',
          },
          '.cm-gutters': {
            backgroundColor: '#0f1623',
            color: '#64748b',
            borderRight: '1px solid #233044',
          },
          '.cm-activeLine': {
            backgroundColor: 'rgba(24, 34, 52, 0.55)',
          },
          '.cm-activeLineGutter': {
            backgroundColor: '#182234',
            color: '#38bdf8',
          },
          '&.cm-focused': {
            outline: '2px solid #38bdf8',
            outlineOffset: '-2px',
          },
        },
        { dark: true },
      );

    const shortcutKeymap = Prec.highest(
      keymap.of([
        {
          key: 'Mod-Enter',
          run: () => {
            if (onRunRef.current) {
              onRunRef.current();
              return true;
            }
            return false;
          },
        },
        {
          key: 'Mod-Shift-Enter',
          run: () => {
            if (onSubmitRef.current) {
              onSubmitRef.current();
              return true;
            }
            return false;
          },
        },
        {
          key: 'Mod-s',
          run: () => {
            if (onSaveRef.current) {
              onSaveRef.current();
              return true;
            }
            return false;
          },
        },
      ]),
    );

    const extensions: Extension[] = [
      lineNumbers(),
      highlightActiveLineGutter(),
      highlightSpecialChars(),
      history(),
      foldGutter(),
      drawSelection(),
      EditorState.allowMultipleSelections.of(true),
      indentOnInput(),
      bracketMatching(),
      closeBrackets(),
      autocompletion(),
      rectangularSelection(),
      crosshairCursor(),
      highlightActiveLine(),
      python(),
      oneDark,
      themeCompartmentRef.current.of(buildTheme(latestMinHeightRef.current)),
      cmPlaceholder(placeholder),
      EditorView.contentAttributes.of({ 'aria-label': ariaLabel }),
      readOnlyCompartmentRef.current.of([
        EditorState.readOnly.of(latestReadOnlyRef.current),
        EditorView.editable.of(!latestReadOnlyRef.current),
      ]),
      shortcutKeymap,
      keymap.of([
        indentWithTab,
        ...closeBracketsKeymap,
        ...defaultKeymap,
        ...historyKeymap,
        ...foldKeymap,
        ...completionKeymap,
      ]),
      EditorView.updateListener.of((update) => {
        if (update.docChanged) {
          onChangeRef.current?.(update.state.doc.toString());
        }
      }),
    ];

    const state = EditorState.create({
      doc: latestValueRef.current,
      extensions,
    });

    const view = new EditorView({
      state,
      parent: host,
    });
    viewRef.current = view;

    return () => {
      view.destroy();
      viewRef.current = null;
    };
  }, [ariaLabel, placeholder]);

  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    const current = view.state.doc.toString();
    if (current !== value) {
      view.dispatch({
        changes: { from: 0, to: current.length, insert: value },
      });
    }
  }, [value]);

  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    view.dispatch({
      effects: readOnlyCompartmentRef.current.reconfigure([
        EditorState.readOnly.of(readOnly),
        EditorView.editable.of(!readOnly),
      ]),
    });
  }, [readOnly]);

  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    view.dispatch({
      effects: themeCompartmentRef.current.reconfigure(
        EditorView.theme(
          {
            '&': {
              minHeight,
              backgroundColor: '#0b101a',
              color: '#e2e8f0',
            },
            '.cm-scroller': {
              minHeight,
              fontFamily: "var(--font-mono, 'JetBrains Mono', monospace)",
              lineHeight: '1.55',
            },
            '.cm-content': {
              paddingBlock: '0.75rem',
              caretColor: '#38bdf8',
            },
            '.cm-gutters': {
              backgroundColor: '#0f1623',
              color: '#64748b',
              borderRight: '1px solid #233044',
            },
            '.cm-activeLine': {
              backgroundColor: 'rgba(24, 34, 52, 0.55)',
            },
            '.cm-activeLineGutter': {
              backgroundColor: '#182234',
              color: '#38bdf8',
            },
            '&.cm-focused': {
              outline: '2px solid #38bdf8',
              outlineOffset: '-2px',
            },
          },
          { dark: true },
        ),
      ),
    });
  }, [minHeight]);

  return (
    <div className="code-editor-shell">
      <div className="code-editor-header">
        <span className="code-editor-title">
          <Code2 size={15} aria-hidden="true" />
          <span>{headerLabel}</span>
          {readOnly ? <span className="badge">Somente leitura</span> : null}
        </span>
        {!readOnly && (onRunShortcut || onSubmitShortcut || onSaveShortcut) ? (
          <span className="code-editor-shortcuts">
            {onRunShortcut ? (
              <span>
                <kbd>Ctrl</kbd>+<kbd>Enter</kbd> testar
              </span>
            ) : null}
            {onSubmitShortcut ? (
              <span>
                <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Enter</kbd> submeter
              </span>
            ) : null}
          </span>
        ) : null}
      </div>
      <div ref={hostRef} className="code-editor-body" />
    </div>
  );
}
