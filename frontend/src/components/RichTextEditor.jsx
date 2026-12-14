import { useEffect } from 'react'
import { EditorContent, useEditor, useEditorState } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import TextAlign from '@tiptap/extension-text-align'
import Placeholder from '@tiptap/extension-placeholder'
import clsx from 'clsx'
import {
  AlignCenter, AlignLeft, AlignRight, Bold, Heading1, Heading2, Italic, Link2, List, ListOrdered, Minus,
  Quote, Redo2, RemoveFormatting, Strikethrough, Underline, Undo2, Unlink,
} from 'lucide-react'

function Tool({ onClick, active, disabled, title, icon: Icon }) {
  return (
    <button type="button" title={title} aria-label={title} disabled={disabled}
      onMouseDown={(e) => e.preventDefault()} onClick={onClick}
      className={clsx('grid size-8 place-items-center rounded-lg transition disabled:opacity-30',
        active ? 'bg-brand-100 text-brand-700' : 'text-slate-500 hover:bg-slate-100 hover:text-slate-800')}>
      <Icon className="size-4" strokeWidth={2.2} />
    </button>
  )
}

const Sep = () => <span className="mx-1 h-5 w-px bg-slate-200" />

export default function RichTextEditor({ value, onChange, disabled }) {
  const editor = useEditor({
    extensions: [
      StarterKit.configure({ heading: { levels: [1, 2, 3] }, link: { openOnClick: false, autolink: true, defaultProtocol: 'https' } }),
      TextAlign.configure({ types: ['heading', 'paragraph'] }),
      Placeholder.configure({ placeholder: 'Write your email… The same message goes to every recipient individually.' }),
    ],
    content: value || '',
    editable: !disabled,
    editorProps: { attributes: { class: 'prose-email px-5 py-4' } },
    onUpdate: ({ editor }) => onChange(editor.isEmpty ? '' : editor.getHTML()),
  })

  // keep in sync when the value is loaded asynchronously
  useEffect(() => {
    if (editor && value !== undefined && value !== editor.getHTML() && !(editor.isEmpty && !value)) {
      editor.commands.setContent(value || '', { emitUpdate: false })
    }
  }, [value, editor])
  useEffect(() => { editor?.setEditable(!disabled) }, [disabled, editor])

  const s = useEditorState({
    editor,
    selector: ({ editor: e }) => e ? ({
      bold: e.isActive('bold'), italic: e.isActive('italic'), underline: e.isActive('underline'), strike: e.isActive('strike'),
      h1: e.isActive('heading', { level: 1 }), h2: e.isActive('heading', { level: 2 }), ul: e.isActive('bulletList'),
      ol: e.isActive('orderedList'), quote: e.isActive('blockquote'), link: e.isActive('link'),
      left: e.isActive({ textAlign: 'left' }), center: e.isActive({ textAlign: 'center' }), right: e.isActive({ textAlign: 'right' }),
      undo: e.can().undo(), redo: e.can().redo(),
    }) : {},
  })

  if (!editor) return <div className="input min-h-[340px]" />
  const c = () => editor.chain().focus()
  const setLink = () => {
    const prev = editor.getAttributes('link').href
    const url = window.prompt('Link URL', prev || 'https://')
    if (url === null) return
    if (url === '' || url === 'https://') return c().extendMarkRange('link').unsetLink().run()
    c().extendMarkRange('link').setLink({ href: url }).run()
  }

  return (
    <div className={clsx('overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs transition focus-within:border-brand-400 focus-within:ring-4 focus-within:ring-brand-100', disabled && 'opacity-70')}>
      <div className="flex flex-wrap items-center gap-0.5 border-b border-slate-100 bg-slate-50/70 px-2 py-1.5">
        <Tool title="Bold" icon={Bold} active={s.bold} onClick={() => c().toggleBold().run()} />
        <Tool title="Italic" icon={Italic} active={s.italic} onClick={() => c().toggleItalic().run()} />
        <Tool title="Underline" icon={Underline} active={s.underline} onClick={() => c().toggleUnderline().run()} />
        <Tool title="Strikethrough" icon={Strikethrough} active={s.strike} onClick={() => c().toggleStrike().run()} />
        <Sep />
        <Tool title="Heading 1" icon={Heading1} active={s.h1} onClick={() => c().toggleHeading({ level: 1 }).run()} />
        <Tool title="Heading 2" icon={Heading2} active={s.h2} onClick={() => c().toggleHeading({ level: 2 }).run()} />
        <Tool title="Bullet list" icon={List} active={s.ul} onClick={() => c().toggleBulletList().run()} />
        <Tool title="Numbered list" icon={ListOrdered} active={s.ol} onClick={() => c().toggleOrderedList().run()} />
        <Tool title="Quote" icon={Quote} active={s.quote} onClick={() => c().toggleBlockquote().run()} />
        <Sep />
        <Tool title="Align left" icon={AlignLeft} active={s.left} onClick={() => c().setTextAlign('left').run()} />
        <Tool title="Align center" icon={AlignCenter} active={s.center} onClick={() => c().setTextAlign('center').run()} />
        <Tool title="Align right" icon={AlignRight} active={s.right} onClick={() => c().setTextAlign('right').run()} />
        <Sep />
        <Tool title="Insert link" icon={Link2} active={s.link} onClick={setLink} />
        <Tool title="Remove link" icon={Unlink} disabled={!s.link} onClick={() => c().unsetLink().run()} />
        <Tool title="Divider" icon={Minus} onClick={() => c().setHorizontalRule().run()} />
        <Tool title="Clear formatting" icon={RemoveFormatting} onClick={() => c().unsetAllMarks().clearNodes().run()} />
        <span className="ml-auto flex">
          <Tool title="Undo" icon={Undo2} disabled={!s.undo} onClick={() => c().undo().run()} />
          <Tool title="Redo" icon={Redo2} disabled={!s.redo} onClick={() => c().redo().run()} />
        </span>
      </div>
      <EditorContent editor={editor} className="max-h-[560px] overflow-y-auto" />
    </div>
  )
}
